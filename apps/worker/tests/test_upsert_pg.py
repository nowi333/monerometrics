"""La reindexation d'un bloc ne doit jamais affaiblir une preuve.

Test contre un vrai Postgres, ignore si PG_TEST_URL n'est pas defini :
    docker run -d --rm -p 55432:5432 -e POSTGRES_PASSWORD=test postgres:17-alpine
    PG_TEST_URL=postgresql://postgres:test@127.0.0.1:55432/postgres pytest tests/test_upsert_pg.py
"""
import os

import pytest

psycopg = pytest.importorskip('psycopg')
URL = os.getenv('PG_TEST_URL')
pytestmark = pytest.mark.skipif(not URL, reason='PG_TEST_URL not set')

import indexer

HDR = {'hash': 'a' * 64, 'height': 1, 'prev_hash': 'p' * 64, 'timestamp': 1_700_000_000,
       'difficulty': 5, 'num_txes': 1, 'block_size': 100, 'reward': 600_000_000_000}


@pytest.fixture
def conn():
    with psycopg.connect(URL) as c:
        with c.cursor() as cur:
            cur.execute('DROP TABLE IF EXISTS blocks')
            cur.execute("""CREATE TABLE blocks (
                hash CHAR(64) PRIMARY KEY, height BIGINT, prev_hash CHAR(64), timestamp_unix BIGINT,
                timestamp_human TIMESTAMPTZ, difficulty NUMERIC(40,0), tx_count INT, size_bytes INT,
                miner_address TEXT, miner_pool TEXT, reward_xmr NUMERIC(20,12), is_canonical BOOLEAN,
                pool_source TEXT, merge_mining SMALLINT, proof_ref TEXT)""")
        yield c


def _row(c):
    with c.cursor() as cur:
        cur.execute('SELECT miner_pool, pool_source, proof_ref, is_canonical FROM blocks')
        return cur.fetchone()


def test_proof_survives_weaker_reindex(conn):
    indexer._insert_canonical(conn, HDR, 'p2pool', 'sidechain_proof', None, 'r:root')
    indexer._insert_canonical(conn, HDR, 'p2pool', 'pool_api', None, None)
    assert _row(conn) == ('p2pool', 'sidechain_proof', 'r:root', True)
    indexer._insert_canonical(conn, HDR, 'unknown', None, None, None)
    assert _row(conn) == ('p2pool', 'sidechain_proof', 'r:root', True)


def test_claim_does_not_switch_pool_at_equal_strength(conn):
    indexer._insert_canonical(conn, HDR, 'nanopool.org', 'pool_api')
    indexer._insert_canonical(conn, HDR, 'c3pool.com', 'pool_api')
    assert _row(conn)[:2] == ('nanopool.org', 'pool_api')


def test_stronger_evidence_replaces(conn):
    indexer._insert_canonical(conn, HDR, 'unknown', None)
    indexer._insert_canonical(conn, HDR, 'kryptex.com', 'coinbase_heuristic')
    indexer._insert_canonical(conn, HDR, 'qubic', 'viewkey_proof', None, '4abc')
    assert _row(conn) == ('qubic', 'viewkey_proof', '4abc', True)


def test_orphan_turning_canonical_keeps_its_proof(conn):
    indexer._insert_block(conn, HDR, 'supportxmr.com', 'viewkey_proof', canonical=False, ref='467Z')
    assert _row(conn) == ('supportxmr.com', 'viewkey_proof', '467Z', False)
    indexer._insert_canonical(conn, HDR, 'supportxmr.com', 'pool_api')
    assert _row(conn) == ('supportxmr.com', 'viewkey_proof', '467Z', True)


def test_autovacuum_settings_are_applied_once(conn):
    indexer.ensure_autovacuum(conn)
    with conn.cursor() as cur:
        cur.execute("SELECT reloptions FROM pg_class WHERE relname = 'blocks' AND relkind = 'r'")
        assert 'autovacuum_vacuum_insert_threshold=2000' in cur.fetchone()[0]
        cur.execute("SELECT xmin::text FROM pg_class WHERE relname = 'blocks' AND relkind = 'r'")
        before = cur.fetchone()
    indexer.ensure_autovacuum(conn)
    with conn.cursor() as cur:
        cur.execute("SELECT xmin::text FROM pg_class WHERE relname = 'blocks' AND relkind = 'r'")
        assert cur.fetchone() == before
