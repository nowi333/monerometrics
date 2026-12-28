"""Alertes de reorganisation et de centralisation, publiees en RSS et par webhook.

Toutes les cinq minutes, le worker relit ce qui est deja en base et compare a
l'etat precedent. Il ecrit une alerte quand quelque chose change de palier :
- une reorganisation de profondeur 2 ou plus (toutes celles vues depuis aout
  2026 font 1 bloc, une seule de plus est deja inhabituelle) ;
- un nombre de blocs orphelins sur 24 h nettement au-dessus de la normale des
  30 jours precedents ;
- la part du plus gros pool sur 24 h qui franchit 40 % ou 50 %, dans un sens
  comme dans l'autre ;
- le coefficient de Nakamoto sur 24 h qui tombe a 2 ou moins, ou en remonte ;
- un article de la veille note « moderate » ou plus pour la cryptographie de
  Monero, une fois relu (les notes hautes attendent la relecture humaine).

Une alerte ne part qu'au changement de palier : un pool qui reste a 45 % pendant
une semaine en donne une, pas deux mille. Pour les pools, le nouveau palier doit
en plus tenir HOLD secondes : la part sur 24 h oscille autour du seuil, et sur
161 jours le coefficient a change 312 fois a chaud contre 22 fois ainsi. On
compare toujours au dernier palier annonce, jamais au dernier vu : un abonne ne
reste donc pas sur une alerte qui n'est plus vraie. L'etat vit dans `alert_state`.

Les webhooks recoivent un POST JSON signe (HMAC-SHA256 du corps avec le secret
remis a l'inscription). Le worker voit la base, OpenBao et le RPC complet de
monerod : une adresse d'abonne ne doit jamais pouvoir le faire parler a
l'interieur. On n'accepte donc que https sur le port 443, on resout le nom
nous-memes au moment d'ouvrir le socket (PinnedBackend), on refuse toute
adresse non publique, et on ne suit aucune redirection. L'URL garde le nom :
le certificat est verifie normalement.
"""
import hashlib
import hmac
import ipaddress
import json
import logging
import socket
import statistics
import time
from urllib.parse import urlsplit

import httpcore
import httpx
import psycopg

log = logging.getLogger('alerts')

REORG_MIN_DEPTH = 2
POOL_LEVELS = (40.0, 50.0)
NAKAMOTO_LEVEL = 2
# Un pic d'orphelins : au moins ORPHAN_MIN sur 24 h, et au-dessus de la moyenne
# des 30 jours precedents plus trois ecarts types.
ORPHAN_MIN = 4
ORPHAN_SIGMA = 3.0
# Moins de blocs que ca sur 24 h, la part d'un pool ne veut rien dire.
MIN_BLOCKS = 300
RESEARCH_MIN_LEVEL = 2
RESEARCH_LEVELS = {2: 'moderate', 3: 'high', 4: 'critical'}
# Duree pendant laquelle un nouveau palier doit tenir avant d'etre annonce. Le
# plus grave (un seul pool a la moitie des blocs) n'attend que 30 minutes.
HOLD = 3 * 3600
HOLD_CRITICAL = 1800
MAX_FAILURES = 20
TIMEOUT = 5.0

SITE = 'https://monerometrics.net'


def ensure_tables(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute('''
            CREATE TABLE IF NOT EXISTS alerts (
                id          BIGSERIAL PRIMARY KEY,
                created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                kind        TEXT NOT NULL,
                severity    TEXT NOT NULL,
                dedup_key   TEXT NOT NULL UNIQUE,
                title       TEXT NOT NULL,
                body        TEXT NOT NULL,
                data        JSONB NOT NULL DEFAULT '{}',
                delivered   BOOLEAN NOT NULL DEFAULT false
            )''')
        cur.execute('CREATE INDEX IF NOT EXISTS alerts_created_idx ON alerts (created_at DESC)')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS alert_state (
                key    TEXT PRIMARY KEY,
                value  TEXT NOT NULL
            )''')
        cur.execute('''
            CREATE TABLE IF NOT EXISTS alert_webhooks (
                id            UUID PRIMARY KEY,
                url           TEXT NOT NULL,
                kinds         TEXT[] NOT NULL,
                secret        TEXT NOT NULL,
                token_hash    TEXT NOT NULL,
                created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_ok_at    TIMESTAMPTZ,
                failures      INTEGER NOT NULL DEFAULT 0,
                disabled_at   TIMESTAMPTZ
            )''')


# --- Paliers, sans acces a la base -------------------------------------------

def pool_level(share: float) -> int:
    """Indice du palier atteint : 0 sous 40 %, 1 entre 40 et 50 %, 2 au-dela."""
    return sum(1 for lvl in POOL_LEVELS if share >= lvl)


def nakamoto_level(coef: int) -> int:
    """0 au-dessus de 2, 1 a 2, 2 a 1 : passer de 2 a 1 merite sa propre alerte."""
    if coef <= 0 or coef > NAKAMOTO_LEVEL:
        return 0
    return NAKAMOTO_LEVEL - coef + 1


def orphan_spike(last_24h: int, previous_days: list[int]) -> bool:
    if last_24h < ORPHAN_MIN or len(previous_days) < 7:
        return False
    mean = statistics.fmean(previous_days)
    sd = statistics.pstdev(previous_days)
    return last_24h > mean + ORPHAN_SIGMA * max(sd, 1.0)


def settle(sent: int, pending: str, level: int, now: int) -> tuple[bool, str]:
    """Le palier `level` doit-il etre annonce, et quoi retenir d'ici la.

    `sent` est le dernier palier annonce, `pending` le palier en attente et
    l'heure ou il est apparu (« 1:1766563200 »), vide si rien n'attend.
    """
    if level == sent:
        return False, ''
    waiting, _, since = pending.partition(':')
    if waiting != str(level):
        return False, f'{level}:{now}'
    held = now - int(since)
    return held >= (HOLD_CRITICAL if level == 2 else HOLD), pending


def pool_alert(prev: int, cur: int, pool: str, share: float, day: str):
    if cur == prev:
        return None
    if cur > prev:
        sev = 'critical' if cur == 2 else 'warning'
        title = f'{pool} mined {share:.1f}% of blocks in the last 24 h'
        body = (f'The largest pool, {pool}, crossed {POOL_LEVELS[cur - 1]:.0f}% of the blocks found in the '
                f'last 24 hours ({share:.1f}%).')
        if cur == 2:
            body += ' A single pool above 50% could reorganize the chain or censor transactions.'
    else:
        sev = 'info'
        title = f'Largest pool share back to {share:.1f}%'
        body = f'The largest pool ({pool}) is back under {POOL_LEVELS[cur]:.0f}% of 24 h blocks ({share:.1f}%).'
    return {'kind': 'pool_share', 'severity': sev, 'dedup_key': f'pool_share:{cur}:{day}',
            'title': title, 'body': body, 'data': {'pool': pool, 'share': round(share, 2), 'level': cur}}


def nakamoto_alert(prev: int, cur: int, coef: int, day: str):
    if cur == prev:
        return None
    if cur > prev:
        sev = 'critical' if coef == 1 else 'warning'
        title = f'Nakamoto coefficient down to {coef}'
        body = (f'Over the last 24 hours, {coef} pool{"s" if coef > 1 else ""} found more than half of the blocks.')
    else:
        sev = 'info'
        title = f'Nakamoto coefficient back to {coef}'
        body = f'It now takes {coef} pools to reach half of the last 24 h blocks.'
    return {'kind': 'nakamoto', 'severity': sev, 'dedup_key': f'nakamoto:{cur}:{day}',
            'title': title, 'body': body, 'data': {'coefficient': coef}}


def reorg_alert(row: dict):
    depth = row['depth']
    sev = 'critical' if depth >= 10 else 'warning'
    return {'kind': 'reorg', 'severity': sev, 'dedup_key': f'reorg:{row["id"]}',
            'title': f'{depth}-block reorg at height {row["fork_point_height"]}',
            'body': (f'The chain reorganized {depth} blocks deep from height {row["fork_point_height"]}, '
                     f'{row["affected_tx_count"]} transaction(s) in the replaced blocks.'),
            'data': {'depth': depth, 'fork_point_height': row['fork_point_height'],
                     'affected_tx_count': row['affected_tx_count'],
                     'old_tip': row['old_chain_tip_hash'], 'new_tip': row['new_chain_tip_hash']}}


def orphan_alert(count: int, previous_days: list[int], day: str):
    mean = statistics.fmean(previous_days)
    return {'kind': 'orphans', 'severity': 'warning', 'dedup_key': f'orphans:{day}',
            'title': f'{count} orphan blocks in 24 h',
            'body': f'{count} orphan blocks in the last 24 hours, against {mean:.1f} per day on average over the previous 30 days.',
            'data': {'count': count, 'baseline_mean': round(mean, 2)}}


def research_alert(item_id: str, url: str, review: dict):
    level = review['level']
    name = RESEARCH_LEVELS.get(level, 'moderate')
    title = review.get('title') or 'New paper'
    text = review.get('text') or {}
    text = text.get('en', '') if isinstance(text, dict) else str(text)
    sev = {2: 'info', 3: 'warning'}.get(level, 'critical')
    return {'kind': 'research', 'severity': sev, 'dedup_key': f'research:{item_id}',
            'title': f'Research watch ({name}): {title}',
            'body': text or f'A new paper rated {name} for Monero cryptography.',
            'data': {'level': level, 'rating': name, 'paper_url': url, 'source': review.get('source'),
                     'ref': review.get('ref'), 'practical_break': bool(review.get('practical_break'))}}


def nakamoto(counts: list[int], total: int) -> int:
    cumulative = 0
    for i, c in enumerate(sorted(counts, reverse=True), 1):
        cumulative += c
        if cumulative * 100.0 / total > 50:
            return i
    return 0


# --- Detection ----------------------------------------------------------------

def _state(cur, key: str, default: str) -> str:
    cur.execute('SELECT value FROM alert_state WHERE key = %s', (key,))
    row = cur.fetchone()
    return row[0] if row else default


def _set_state(cur, key: str, value) -> None:
    cur.execute('INSERT INTO alert_state (key, value) VALUES (%s, %s) '
                'ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value', (key, str(value)))


def _insert(cur, alert: dict) -> bool:
    cur.execute('INSERT INTO alerts (kind, severity, dedup_key, title, body, data) '
                'VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (dedup_key) DO NOTHING',
                (alert['kind'], alert['severity'], alert['dedup_key'], alert['title'], alert['body'],
                 json.dumps(alert['data'])))
    return cur.rowcount == 1


def _sent_level(cur, kind: str) -> int:
    """Dernier palier annonce, lu dans l'alerte elle-meme."""
    cur.execute('SELECT data FROM alerts WHERE kind = %s ORDER BY id DESC LIMIT 1', (kind,))
    row = cur.fetchone()
    if not row:
        return 0
    data = json.loads(row[0]) if isinstance(row[0], str) else row[0]
    return int(data['level']) if kind == 'pool_share' else nakamoto_level(int(data['coefficient']))


def _level_change(cur, kind: str, level: int, build) -> int:
    """Annonce le palier `level` s'il differe du dernier annonce et qu'il tient."""
    sent = _sent_level(cur, kind)
    publish, pending = settle(sent, _state(cur, f'{kind}_pending', ''), level, int(time.time()))
    if publish:
        # L'heure d'apparition identifie le changement : deux dans la meme
        # journee sont deux alertes, un meme changement relu n'en fait qu'une.
        n = _insert(cur, build(sent, pending.partition(':')[2]))
        _set_state(cur, f'{kind}_pending', '')
        return int(n)
    _set_state(cur, f'{kind}_pending', pending)
    return 0


def detect(dsn: str) -> int:
    """Ecrit les nouvelles alertes, rend leur nombre."""
    new = 0
    day = time.strftime('%Y-%m-%d', time.gmtime())
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        # Reorganisations : on reprend apres la derniere vue. Au premier tour on
        # part de la plus recente, pour ne pas annoncer l'historique.
        cur.execute('SELECT COALESCE(MAX(id), 0) FROM reorgs_detected')
        max_id = cur.fetchone()[0]
        last_id = int(_state(cur, 'reorg_last_id', str(max_id)))
        cur.execute('SELECT id, fork_point_height, depth, old_chain_tip_hash, new_chain_tip_hash, '
                    'affected_tx_count FROM reorgs_detected WHERE id > %s AND depth >= %s ORDER BY id',
                    (last_id, REORG_MIN_DEPTH))
        cols = [d.name for d in cur.description]
        for r in cur.fetchall():
            new += _insert(cur, reorg_alert(dict(zip(cols, r))))
        _set_state(cur, 'reorg_last_id', max_id)

        # Pools sur 24 h. Le denominateur compte les blocs non attribues, comme
        # le panneau du site.
        cur.execute("""SELECT COALESCE(miner_pool, 'unknown'), COUNT(*) FROM blocks
                       WHERE is_canonical AND timestamp_human >= NOW() - INTERVAL '24 hours'
                       GROUP BY 1""")
        rows = cur.fetchall()
        total = sum(n for _p, n in rows)
        named = sorted(((p, n) for p, n in rows if p != 'unknown'), key=lambda x: x[1], reverse=True)
        if total >= MIN_BLOCKS and named:
            top, top_n = named[0]
            share = top_n * 100.0 / total
            lvl = pool_level(share)
            new += _level_change(cur, 'pool_share', lvl,
                                 lambda sent, since: pool_alert(sent, lvl, top, share, since))

            coef = nakamoto([n for _p, n in named], total)
            nlvl = nakamoto_level(coef)
            new += _level_change(cur, 'nakamoto', nlvl,
                                 lambda sent, since: nakamoto_alert(sent, nlvl, coef, since))

        # Veille : les articles relus depuis le dernier tour. Au premier tour on
        # part de maintenant, pour ne pas annoncer les anciens.
        cur.execute("SELECT to_char(NOW() AT TIME ZONE 'UTC', 'YYYY-MM-DD HH24:MI:SS.US')")
        now = cur.fetchone()[0]
        since = _state(cur, 'research_since', now)
        cur.execute("""SELECT id, url, review FROM research_items
                       WHERE status = 'reviewed' AND reviewed_at > %s::timestamp AT TIME ZONE 'UTC'
                         AND reviewed_at <= %s::timestamp AT TIME ZONE 'UTC'
                         AND (review->>'level')::int >= %s ORDER BY reviewed_at""",
                    (since, now, RESEARCH_MIN_LEVEL))
        for item_id, url, review in cur.fetchall():
            review = json.loads(review) if isinstance(review, str) else review
            new += _insert(cur, research_alert(item_id, url, review))
        _set_state(cur, 'research_since', now)

        # Orphelins : 24 h glissantes contre les 30 jours d'avant, jour par jour.
        cur.execute("""SELECT COUNT(*) FROM blocks WHERE NOT is_canonical
                       AND timestamp_human >= NOW() - INTERVAL '24 hours'""")
        last = cur.fetchone()[0]
        cur.execute("""SELECT d::date, COUNT(b.height) FROM
                         generate_series(NOW() - INTERVAL '31 days', NOW() - INTERVAL '2 days', INTERVAL '1 day') d
                       LEFT JOIN blocks b ON NOT b.is_canonical
                         AND b.timestamp_human >= d AND b.timestamp_human < d + INTERVAL '1 day'
                       GROUP BY 1""")
        previous = [n for _d, n in cur.fetchall()]
        if orphan_spike(last, previous):
            new += _insert(cur, orphan_alert(last, previous, day))
        conn.commit()
    return new


# --- Livraison ----------------------------------------------------------------

def public_address(host: str) -> str | None:
    """Premiere adresse publique du nom, ou None si une seule ne l'est pas : un
    nom qui pointe a la fois dehors et dedans est refuse en entier."""
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        return None
    addrs = [info[4][0] for info in infos]
    if not addrs:
        return None
    for a in addrs:
        ip = ipaddress.ip_address(a.split('%')[0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            return None
    return addrs[0]


class PinnedBackend(httpcore.SyncBackend):
    """Ouvre le socket sur une adresse verifiee publique, resolue ici meme :
    pas d'ecart entre la verification et la connexion ou glisser un
    changement de DNS."""

    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        addr = public_address(host)
        if addr is None or port != 443:
            raise httpcore.ConnectError(f'refused destination {host}:{port}')
        return super().connect_tcp(addr, port, timeout=timeout, local_address=local_address,
                                   socket_options=socket_options)


def make_client() -> httpx.Client:
    transport = httpx.HTTPTransport(retries=0)
    transport._pool = httpcore.ConnectionPool(ssl_context=httpx.create_ssl_context(),
                                              network_backend=PinnedBackend())
    return httpx.Client(transport=transport, follow_redirects=False, trust_env=False)


def valid_url(url: str) -> bool:
    try:
        u = urlsplit(url)
    except ValueError:
        return False
    return (u.scheme == 'https' and bool(u.hostname) and u.port in (None, 443)
            and not u.username and not u.password and len(url) <= 512)


def sign(secret: str, body: bytes) -> str:
    return 'sha256=' + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def payload(alert: dict) -> dict:
    return {'id': alert['id'], 'kind': alert['kind'], 'severity': alert['severity'],
            'title': alert['title'], 'body': alert['body'], 'data': alert['data'],
            'created_at': alert['created_at'], 'url': f'{SITE}/alerts'}


def post(client: httpx.Client, url: str, secret: str, data: dict) -> bool:
    if not valid_url(url):
        return False
    body = json.dumps(data, separators=(',', ':')).encode()
    try:
        r = client.post(url, content=body, timeout=TIMEOUT,
                        headers={'Content-Type': 'application/json',
                                 'User-Agent': 'monerometrics-alerts/1 (+https://monerometrics.net/alerts)',
                                 'X-Monerometrics-Event': data['kind'],
                                 'X-Monerometrics-Signature': sign(secret, body)})
        return 200 <= r.status_code < 300
    except httpx.HTTPError:
        return False


def deliver(dsn: str, client: httpx.Client) -> int:
    sent = 0
    with psycopg.connect(dsn) as conn, conn.cursor() as cur:
        cur.execute("""SELECT id, kind, severity, title, body, data,
                              to_char(created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"')
                       FROM alerts WHERE NOT delivered ORDER BY id""")
        pending = [dict(zip(('id', 'kind', 'severity', 'title', 'body', 'data', 'created_at'), r))
                   for r in cur.fetchall()]
        if not pending:
            return 0
        cur.execute('SELECT id, url, kinds, secret FROM alert_webhooks WHERE disabled_at IS NULL')
        hooks = cur.fetchall()
        for alert in pending:
            for hook_id, url, kinds, secret in hooks:
                if alert['kind'] not in kinds:
                    continue
                if post(client, url, secret, payload(alert)):
                    sent += 1
                    cur.execute('UPDATE alert_webhooks SET failures = 0, last_ok_at = NOW() WHERE id = %s',
                                (hook_id,))
                else:
                    cur.execute('UPDATE alert_webhooks SET failures = failures + 1, '
                                'disabled_at = CASE WHEN failures + 1 >= %s THEN NOW() END WHERE id = %s',
                                (MAX_FAILURES, hook_id))
            cur.execute('UPDATE alerts SET delivered = true WHERE id = %s', (alert['id'],))
            conn.commit()
    return sent
