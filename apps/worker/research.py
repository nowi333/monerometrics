"""Veille des publications qui pourraient affaiblir la cryptographie de Monero.

Toutes les dix minutes, le worker lit les archives (IACR ePrint, arXiv, HAL),
les tickets du Monero Research Lab et les blogs des labos et chercheurs ou un
resultat de ce genre serait annonce. Ce qui parle de logarithme discret, de
courbes elliptiques, de factorisation ou de post-quantique, ET d'attaque ou de
cout, entre en base avec le statut `pending`.

La lecture d'un article pour dire ce qu'il change pour Monero n'est pas faite
dans review.py, par Claude : l'article passe en `reviewed`, `dismissed` s'il
est hors sujet, ou `held` si sa note est elevee et attend une relecture humaine.
Le releve ne touche jamais un article deja en base.
"""
import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape

import httpx
import psycopg

log = logging.getLogger('research')

ATOM = '{http://www.w3.org/2005/Atom}'
UA = {'User-Agent': 'monerometrics research watch (+https://monerometrics.net)'}
# Un vieil article qui reapparait dans un flux (mise a jour, republication)
# n'est pas une nouvelle : on ne retient que ce qui a moins d'un mois.
MAX_AGE = timedelta(days=30)

ARXIV = ('https://export.arxiv.org/api/query?search_query=%28cat:cs.CR+OR+cat:math.NT+OR+cat:cs.CC+OR+cat:quant-ph%29'
         '+AND+%28abs:%22discrete+logarithm%22+OR+abs:factoring+OR+abs:factorization+OR+abs:ECDLP+OR+abs:RSA'
         '+OR+abs:%22elliptic+curve%22+OR+abs:%22number+field+sieve%22+OR+abs:%22exponential+time+hypothesis%22%29'
         '&sortBy=submittedDate&sortOrder=descending&max_results=80')
HAL = ('https://api.archives-ouvertes.fr/search/?q=%22discrete%20logarithm%22%20OR%20%22number%20field%20sieve%22'
       '%20OR%20%22integer%20factorization%22%20OR%20ECDLP&sort=submittedDate_tdate%20desc&rows=40'
       '&fl=halId_s,title_s,authFullName_s,uri_s,submittedDate_s,abstract_s')
MRL = 'https://api.github.com/repos/monero-project/research-lab/issues?state=all&sort=created&direction=desc&per_page=30'

# (nom affiche, url, format)
SOURCES = [
    ('IACR ePrint', 'https://eprint.iacr.org/rss/rss.xml', 'eprint'),
    ('arXiv', ARXIV, 'arxiv'),
    ('HAL', HAL, 'hal'),
    ('Monero Research Lab', MRL, 'mrl'),
    ('Google Research', 'https://research.google/blog/rss/', 'feed'),
    ('Google DeepMind', 'https://deepmind.google/blog/rss.xml', 'feed'),
    ('OpenAI', 'https://openai.com/news/rss.xml', 'feed'),
    ('Quantinuum', 'https://www.quantinuum.com/blog/rss.xml', 'feed'),
    ('Cloudflare Research', 'https://blog.cloudflare.com/tag/research/rss', 'feed'),
    ('Trail of Bits', 'https://blog.trailofbits.com/feed/', 'feed'),
    ('ECCC', 'https://eccc.weizmann.ac.il/feeds/reports/', 'feed'),
    ('Quantum journal', 'https://quantum-journal.org/feed/', 'feed'),
    ('Scott Aaronson', 'https://scottaaronson.blog/?feed=rss2', 'feed'),
    ("Gödel's Lost Letter", 'https://rjlipton.com/feed/', 'feed'),
    ('Gil Kalai', 'https://gilkalai.wordpress.com/feed/', 'feed'),
    ('Computational Complexity', 'https://blog.computationalcomplexity.org/feeds/posts/default', 'feed'),
    ('NSA', 'https://www.nsa.gov/DesktopModules/ArticleCS/RSS.ashx?ContentType=1&Site=920&max=10', 'feed'),
]

TOPIC = re.compile(r'discrete[ -]logarithm|ECDLP|\bDLP\b|elliptic[ -]curve|integer factori[sz]|\bRSA\b|number field sieve'
                   r'|index calculus|pairing-friendly|pairing-based|bilinear pairing|Ed25519|Curve25519|secp256k1|P-256'
                   r'|Pollard|exponential time hypothesis|Shor.s algorithm|ML-KEM|ML-DSA|SLH-DSA|FN-DSA|Kyber|Dilithium'
                   r'|post-quantum cryptography|module lattice|structured lattice', re.I)
ATTACK = re.compile(r'attack|break|cryptanaly|recover|solv|algorithm|complexity|subexponential|cost|resource|estimat'
                    r'|factor|refut|faster|record|weak|qubit', re.I)
# Les attaques par canal auxiliaire visent une implementation, pas les
# mathematiques : elles ne disent rien de la solidite d'Ed25519.
HARDWARE = re.compile(r'side[- ]channel|fault (attack|injection)|electromagnetic|power analysis|single[- ]trace|timing attack', re.I)


def ensure_tables(database_url: str) -> None:
    with psycopg.connect(database_url, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS research_items (
                id          TEXT PRIMARY KEY,
                source      TEXT NOT NULL,
                url         TEXT NOT NULL,
                title       TEXT NOT NULL,
                authors     TEXT,
                published   TIMESTAMPTZ,
                abstract    TEXT,
                found_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                status      TEXT NOT NULL DEFAULT 'pending'
                            CHECK (status IN ('pending', 'held', 'reviewed', 'dismissed')),
                review      JSONB,
                reviewed_at TIMESTAMPTZ
            )
        """)
        cur.execute('CREATE INDEX IF NOT EXISTS research_items_status_idx ON research_items (status, found_at DESC)')
        cur.execute("""
            CREATE TABLE IF NOT EXISTS research_sources (
                name        TEXT PRIMARY KEY,
                ok          BOOLEAN NOT NULL,
                items       INTEGER NOT NULL,
                error       TEXT,
                checked_at  TIMESTAMPTZ NOT NULL
            )
        """)


def clean(text) -> str:
    text = unescape(text or '')
    text = re.sub(r'<[^>]+>', ' ', text)
    return ' '.join(text.split())


def parse_date(value):
    if not value:
        return None
    v = value.strip()
    try:
        d = datetime.fromisoformat(v.replace('Z', '+00:00'))
    except ValueError:
        try:
            d = parsedate_to_datetime(v)
        except (TypeError, ValueError):
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _item(id_, source, url, title, published, abstract='', authors=''):
    return {'id': id_, 'source': source, 'url': url, 'title': clean(title)[:500],
            'published': parse_date(published), 'abstract': clean(abstract)[:4000], 'authors': clean(authors)[:300]}


def parse_eprint(raw: bytes, name: str):
    for i in ET.fromstring(raw).iter('item'):
        link = (i.findtext('link') or '').strip()
        ref = link.split('eprint.iacr.org/')[-1]
        if not re.fullmatch(r'\d{4}/\d+', ref):
            continue
        yield _item(f'eprint:{ref}', name, f'https://eprint.iacr.org/{ref}', i.findtext('title'), i.findtext('pubDate'),
                    i.findtext('description'), i.findtext('{http://purl.org/dc/elements/1.1/}creator') or '')


def parse_arxiv(raw: bytes, name: str):
    for e in ET.fromstring(raw).iter(f'{ATOM}entry'):
        aid = re.sub(r'v\d+$', '', (e.findtext(f'{ATOM}id') or '').split('/abs/')[-1])
        if not aid:
            continue
        authors = ', '.join(a.findtext(f'{ATOM}name') or '' for a in e.findall(f'{ATOM}author'))
        yield _item(f'arxiv:{aid}', name, f'https://arxiv.org/abs/{aid}', e.findtext(f'{ATOM}title'),
                    e.findtext(f'{ATOM}published'), e.findtext(f'{ATOM}summary'), authors)


def parse_hal(raw: bytes, name: str):
    for d in json.loads(raw)['response']['docs']:
        yield _item(f"hal:{d['halId_s']}", name, d.get('uri_s', ''), (d.get('title_s') or [''])[0],
                    d.get('submittedDate_s', '').replace(' ', 'T'), (d.get('abstract_s') or [''])[0],
                    ', '.join(d.get('authFullName_s', [])))


def parse_mrl(raw: bytes, name: str):
    for d in json.loads(raw):
        if 'pull_request' in d:
            continue
        yield _item(f"mrl:{d['number']}", name, d['html_url'], d['title'], d['created_at'],
                    (d.get('body') or '')[:4000], d['user']['login'])


def parse_feed(raw: bytes, name: str):
    """RSS 2.0 ou Atom : l'identifiant est le lien de l'article."""
    for i in ET.fromstring(raw).iter():
        tag = i.tag.split('}')[-1]
        if tag not in ('item', 'entry'):
            continue
        link = (i.findtext('link') or '').strip()
        if not link:
            el = i.find(f'{ATOM}link[@rel="alternate"]')
            el = el if el is not None else i.find(f'{ATOM}link')
            link = (el.get('href') or '').strip() if el is not None else ''
        if not link.startswith('https://'):
            continue
        title = i.findtext('title') or i.findtext(f'{ATOM}title')
        body = (i.findtext('description') or i.findtext(f'{ATOM}summary') or i.findtext(f'{ATOM}content')
                or i.findtext('{http://purl.org/rss/1.0/modules/content/}encoded') or '')
        date = i.findtext('pubDate') or i.findtext(f'{ATOM}published') or i.findtext(f'{ATOM}updated')
        yield _item(link, name, link, title, date, body)


PARSERS = {'eprint': parse_eprint, 'arxiv': parse_arxiv, 'hal': parse_hal, 'mrl': parse_mrl, 'feed': parse_feed}


def relevant(item: dict) -> bool:
    text = f"{item['title']} {item['abstract']}"
    if not TOPIC.search(text) or HARDWARE.search(text):
        return False
    # Au MRL, tout ce qui touche la cryptographie de Monero compte, attaque ou non.
    return item['source'] == 'Monero Research Lab' or bool(ATTACK.search(text))


def recent(item: dict, now: datetime) -> bool:
    return item['published'] is None or now - item['published'] <= MAX_AGE


def check(database_url: str, client: httpx.Client) -> int:
    """Lit toutes les sources une fois. Rend le nombre d'articles nouveaux en attente."""
    now = datetime.now(timezone.utc)
    found, status = [], []
    for name, url, kind in SOURCES:
        try:
            r = client.get(url, headers=UA, timeout=20, follow_redirects=True)
            r.raise_for_status()
            items = list(PARSERS[kind](r.content, name))
            status.append((name, True, len(items), None))
            found += [i for i in items if i['id'] and relevant(i) and recent(i, now)]
        except Exception as e:
            status.append((name, False, 0, str(e)[:300]))
            log.warning(f'research source {name} failed: {e}')
        time.sleep(0.5)
    added = 0
    with psycopg.connect(database_url, autocommit=True) as conn, conn.cursor() as cur:
        for i in found:
            cur.execute("""
                INSERT INTO research_items (id, source, url, title, authors, published, abstract)
                VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING
            """, (i['id'], i['source'], i['url'], i['title'], i['authors'], i['published'], i['abstract']))
            added += cur.rowcount
        for name, ok, n, err in status:
            cur.execute("""
                INSERT INTO research_sources (name, ok, items, error, checked_at) VALUES (%s, %s, %s, %s, NOW())
                ON CONFLICT (name) DO UPDATE SET ok = EXCLUDED.ok, items = EXCLUDED.items,
                    error = EXCLUDED.error, checked_at = EXCLUDED.checked_at
            """, (name, ok, n, err))
        # Une source retiree de la liste ne doit pas rester affichee comme lue.
        cur.execute('DELETE FROM research_sources WHERE NOT (name = ANY(%s))', ([s[0] for s in SOURCES],))
    return added
