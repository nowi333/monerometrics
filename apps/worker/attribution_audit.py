"""Contrôles automatiques de l'attribution des blocs aux pools.

Ces contrôles ne corrigent jamais une attribution : ils signalent, et coupent
une empreinte (heuristique) au premier désaccord. Une preuve cryptographique
n'est pas concernée. Les résultats vont dans la table attribution_audit et
dans des métriques surveillées par Prometheus.

Réactiver une empreinte coupée se fait à la main, après vérification :
UPDATE attribution_guard SET enabled = true WHERE name = 'kryptex.com';
"""
import json
import logging
import os
import time

import psycopg
from prometheus_client import Gauge

import pool_proofs
import pools

log = logging.getLogger('monerometrics-worker')

AUDIT_INTERVAL = int(os.getenv('ATTRIBUTION_AUDIT_INTERVAL', '21600'))
COVERAGE_INTERVAL = int(os.getenv('ATTRIBUTION_COVERAGE_INTERVAL', '600'))

M_AUDIT_FAIL = Gauge('monerometrics_attribution_audit_failures',
                     "Desaccords trouves par le dernier audit d'attribution", ['check'])
M_AUDIT_LAST = Gauge('monerometrics_attribution_audit_last_unixtime', "Dernier audit d'attribution termine")
M_UNATTRIBUTED = Gauge('monerometrics_unattributed_share_24h', 'Part des blocs des dernieres 24 h sans pool attribue')
M_GUARD = Gauge('monerometrics_fingerprint_enabled', "1 si l'empreinte de coinbase est active", ['pool'])

FINGERPRINTS = ('kryptex.com',)
_enabled = {name: True for name in FINGERPRINTS}
_last_audit = 0.0
_last_coverage = 0.0
_tables_ready = False


def fingerprint_enabled(name: str) -> bool:
    return _enabled.get(name, False)


def ensure_tables(conn: psycopg.Connection) -> None:
    global _tables_ready
    if _tables_ready:
        return
    with conn.cursor() as cur:
        # L'indexeur ecrit proof_ref a chaque bloc : la colonne doit exister
        # avant le premier, pas seulement apres la premiere lecture des listes.
        cur.execute('ALTER TABLE blocks ADD COLUMN IF NOT EXISTS proof_ref TEXT')
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attribution_guard (
                name        TEXT PRIMARY KEY,
                enabled     BOOLEAN NOT NULL,
                reason      TEXT,
                changed_at  TIMESTAMPTZ NOT NULL DEFAULT now()
            )""")
        cur.execute("""
            CREATE TABLE IF NOT EXISTS attribution_audit (
                run_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
                check_name TEXT NOT NULL,
                ok       BOOLEAN NOT NULL,
                details  JSONB
            )""")
        cur.execute('CREATE INDEX IF NOT EXISTS attribution_audit_run_idx ON attribution_audit (run_at DESC)')
        for name in FINGERPRINTS:
            cur.execute('INSERT INTO attribution_guard (name, enabled) VALUES (%s, true) ON CONFLICT DO NOTHING', (name,))
    conn.commit()
    _tables_ready = True


def load_guards(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute('SELECT name, enabled FROM attribution_guard')
        for name, enabled in cur.fetchall():
            if name in _enabled:
                _enabled[name] = bool(enabled)
    for name, on in _enabled.items():
        M_GUARD.labels(pool=name).set(1 if on else 0)


def _disable(conn: psycopg.Connection, name: str, reason: str) -> None:
    _enabled[name] = False
    M_GUARD.labels(pool=name).set(0)
    with conn.cursor() as cur:
        cur.execute('UPDATE attribution_guard SET enabled = false, reason = %s, changed_at = now() WHERE name = %s',
                    (reason[:2000], name))
    log.error(f'fingerprint for {name} DISABLED: {reason}')


def _record(conn: psycopg.Connection, check: str, problems: list) -> None:
    M_AUDIT_FAIL.labels(check=check).set(len(problems))
    with conn.cursor() as cur:
        cur.execute('INSERT INTO attribution_audit (check_name, ok, details) VALUES (%s, %s, %s)',
                    (check, not problems, json.dumps(problems[:200])))
    if problems:
        log.error(f'attribution audit {check}: {len(problems)} problem(s), first: {problems[:3]}')


def check_kryptex_fingerprint(conn, pool_index: dict, get_miner_tx) -> list:
    """The fingerprint must match Kryptex's own list exactly, both ways.

    Over the height range its list covers, every listed block must carry the
    fingerprint and every block carrying it must be listed. One miss either way
    means the fingerprint no longer identifies Kryptex alone.
    """
    official = {h for h, p in pool_index.items() if p == 'kryptex.com'}
    stats = pools.SOURCE_BLOCKS.get('kryptex.com') or []
    if len(stats) < 20:
        return [{'skipped': 'Kryptex list unavailable'}]
    lo, hi = min(h for h, _ in stats), max(h for h, _ in stats)
    with conn.cursor() as cur:
        cur.execute('SELECT height, hash, timestamp_unix FROM blocks WHERE is_canonical AND height BETWEEN %s AND %s',
                    (lo, hi))
        rows = cur.fetchall()
    problems = []
    for height, h, ts in rows:
        if ts < pool_proofs.KRYPTEX_FINGERPRINT_SINCE:
            continue
        mt = get_miner_tx(height)
        if mt is None:
            continue
        marked = pool_proofs.kryptex_fingerprint(mt, ts)
        listed = h.lower() in official
        if marked != listed:
            problems.append({'height': height, 'hash': h, 'fingerprint': marked, 'listed_by_kryptex': listed})
    return problems


def check_list_conflicts() -> list:
    """Blocks that two pools' own lists both claim.

    Such a block is left out of the index (neither claim counts), but two pools
    claiming the same block means one list is wrong, and that list may be wrong
    elsewhere too. The nonce bytes nodejs-pool writes per server look like a
    process counter, not a pool fingerprint: they repeat across pools by chance
    and are not compared here.
    """
    return [{'hash': h} for h in sorted(pools.LAST_CONFLICTS)]


def update_coverage(conn) -> float | None:
    with conn.cursor() as cur:
        cur.execute("""
            SELECT COUNT(*) FILTER (WHERE COALESCE(miner_pool, 'unknown') = 'unknown'), COUNT(*)
            FROM blocks WHERE is_canonical AND timestamp_human >= now() - interval '24 hours'""")
        unknown, total = cur.fetchone()
    if not total:
        return None
    share = unknown / total
    M_UNATTRIBUTED.set(share)
    return share


def maybe_run(conn, pool_index: dict, get_miner_tx) -> None:
    """Coverage every few minutes, full audit every AUDIT_INTERVAL."""
    global _last_audit, _last_coverage
    ensure_tables(conn)
    now = time.time()
    if now - _last_coverage >= COVERAGE_INTERVAL:
        load_guards(conn)
        update_coverage(conn)
        _last_coverage = now
    if now - _last_audit < AUDIT_INTERVAL or not pool_index:
        conn.commit()
        return
    _last_audit = now

    cache = {}

    def mt_of(height):
        if height not in cache:
            try:
                cache[height] = get_miner_tx(height)
            except Exception:
                cache[height] = None
        return cache[height]

    kx = check_kryptex_fingerprint(conn, pool_index, mt_of)
    real = [p for p in kx if 'skipped' not in p]
    _record(conn, 'kryptex_fingerprint', real)
    if real and fingerprint_enabled('kryptex.com'):
        _disable(conn, 'kryptex.com', f'{len(real)} disagreement(s) with Kryptex list, e.g. {real[0]}')

    _record(conn, 'list_conflicts', check_list_conflicts())
    conn.commit()
    M_AUDIT_LAST.set(time.time())
