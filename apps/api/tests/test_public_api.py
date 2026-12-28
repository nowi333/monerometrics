"""Ce que voit un client de l'API : hauteurs, CORS, orphelins, rapports, reorgs."""
import asyncio
import re
import sys
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import insights  # noqa: E402
import main  # noqa: E402
import seo  # noqa: E402

NOW = datetime(2026, 12, 25, 4, 22, tzinfo=timezone.utc)
OWN = 'https://monerometrics.net'
OTHER = 'https://example.org'


class Conn:
    """Base factice : rend les colonnes demandees, et garde les requetes."""

    def __init__(self, rows=(), row=None, val=None):
        self.rows, self.row, self.val, self.sql = rows, row, val, []

    async def fetch(self, sql, *a, timeout=None):
        self.sql.append(sql)
        return self.rows(sql) if callable(self.rows) else self.rows

    async def fetchrow(self, sql, *a, timeout=None):
        self.sql.append(sql)
        return self.row(sql, *a) if callable(self.row) else self.row

    async def fetchval(self, sql, *a, timeout=None):
        self.sql.append(sql)
        return self.val


class Pool:
    def __init__(self, conn):
        self.conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self.conn


def call(method, path, **headers):
    async def go():
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url='http://test') as c:
            return await c.request(method, path, headers={k.replace('_', '-'): v for k, v in headers.items()})
    return asyncio.run(go())


@pytest.mark.parametrize('origin', [OWN, OTHER])
def test_get_is_readable_from_any_page(origin):
    r = call('GET', '/reports/1999-01', origin=origin)
    assert r.headers['access-control-allow-origin'] == '*'
    assert 'access-control-allow-credentials' not in r.headers


@pytest.mark.parametrize('method', ['POST', 'DELETE'])
def test_write_preflight_stays_on_our_site(method):
    ask = {'access_control_request_method': method, 'access_control_request_headers': 'content-type'}
    ok = call('OPTIONS', '/alerts/webhooks', origin=OWN, **ask)
    assert ok.status_code == 200 and ok.headers['access-control-allow-origin'] == OWN
    no = call('OPTIONS', '/alerts/webhooks', origin=OTHER, **ask)
    assert no.status_code == 400 and 'access-control-allow-origin' not in no.headers


def test_write_response_is_not_readable_elsewhere():
    assert 'access-control-allow-origin' not in call('POST', '/chain/search', origin=OTHER).headers
    assert call('POST', '/chain/search', origin=OWN).headers['access-control-allow-origin'] == OWN


def test_get_preflight_is_open():
    r = call('OPTIONS', '/info', origin=OTHER, access_control_request_method='GET')
    assert r.status_code == 200 and r.headers['access-control-allow-origin'] == '*'


@pytest.mark.parametrize('target,want', [(0, 3837902), (3837903, 3837902), (3838000, 3837999)])
def test_block_height_is_the_height_of_the_latest_block(monkeypatch, target, want):
    async def info():
        return {'height': 3837903, 'target_height': target, 'top_block_hash': 'ab', 'difficulty': 120, 'synchronized': True}

    class Client:
        def __init__(self, **k): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass

        async def post(self, *a, **k):
            return httpx.Response(200, json={'result': {'block_header': {'timestamp': 1}}})

    monkeypatch.setattr(main, 'monerod_get_info', info)
    monkeypatch.setattr(main.httpx, 'AsyncClient', Client)
    monkeypatch.setitem(main._network_info_cache, 'data', None)
    r = asyncio.run(main.network_info())
    monkeypatch.setitem(main._network_info_cache, 'data', None)
    assert (r.block_height, r.target_height) == (3837902, want)


def test_orphans_carry_attribution(monkeypatch):
    full = {'height': 5, 'orphan_hash': 'a', 'canonical_hash': 'b', 'timestamp_human': NOW, 'miner_pool': 'p2pool',
            'pool_source': 'sidechain_proof', 'merge_mining': 1, 'tx_count': 3}
    # Comme Postgres : seules les colonnes nommees dans la requete reviennent.
    conn = Conn(rows=lambda sql: [{k: v for k, v in full.items() if re.search(rf'\b{k}\b', sql)}])
    monkeypatch.setattr(main, 'get_pool', lambda: Pool(conn))
    o = asyncio.run(main.orphans_recent(window='30d', limit=5)).orphans[0]
    assert (o.pool_source, o.merge_mining) == ('sidechain_proof', 1)


@pytest.mark.parametrize('month', ['1999-01', 'nonsense'])
def test_missing_report_says_so(month):
    r = call('GET', f'/reports/{month}')
    assert r.status_code == 404
    assert 'no report for this month' in r.json()['detail']
    assert insights.available_months()[0] in r.json()['detail']


def test_unknown_path_still_lists_the_interfaces():
    assert call('GET', '/nope').json()['error'] == 'not_found'


def test_reorgs_page_links_to_the_replaced_block(monkeypatch):
    seo._cache.clear()
    conn = Conn(rows=[{'detected_at': NOW, 'fork_point_height': 3835417, 'depth': 1, 'affected_tx_count': 30}], val=NOW)
    monkeypatch.setattr(seo, 'get_pool', lambda: Pool(conn))
    html = asyncio.run(seo.reorgs_page()).body.decode()
    seo._cache.clear()
    assert 'href="/block/3835417"' in html and '/block/3835418' not in html


@pytest.mark.parametrize('height,rewritten', [(99, False), (100, True), (101, True), (102, False)])
def test_block_page_marks_the_rewritten_heights(monkeypatch, height, rewritten):
    seo._cache.clear()
    block = {'hash': 'h', 'prev_hash': 'p', 'timestamp_unix': 1, 'difficulty': '1', 'tx_count': 0, 'size_bytes': 1,
             'miner_pool': None, 'pool_source': None, 'merge_mining': 0, 'reward': '0.6', 'is_canonical': True}

    def fork(sql, h):
        # Evalue la vraie clause WHERE pour une reorg de profondeur 2 a 100.
        where = re.search(r'WHERE (.*?) ORDER', sql)[1].replace('$1', str(h))
        where = where.replace('fork_point_height', '100').replace('depth', '2').replace('AND', 'and')
        return {'depth': 2, 'detected_at': NOW} if eval(where) else None

    monkeypatch.setattr(seo, 'get_pool', lambda: Pool(Conn(rows=[block], row=fork, val=500)))
    html = asyncio.run(seo.block_page(height)).body.decode()
    seo._cache.clear()
    assert ('This height was rewritten' in html) is rewritten


def test_sitemap_lists_the_replaced_height(monkeypatch):
    seo._cache.clear()
    conn = Conn(rows=[])

    async def none():
        return []
    import paperpages
    monkeypatch.setattr(paperpages, 'papers', none)
    monkeypatch.setattr(seo, 'get_pool', lambda: Pool(conn))
    asyncio.run(seo.sitemap())
    seo._cache.clear()
    assert any('SELECT fork_point_height FROM' in s for s in conn.sql)
