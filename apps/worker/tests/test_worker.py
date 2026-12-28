import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import indexer
import pools

def test_difficulty_of_prefers_wide():
    assert indexer._difficulty_of({'wide_difficulty': '0x1a', 'difficulty': 1}) == 26

def test_difficulty_of_fallback():
    assert indexer._difficulty_of({'difficulty': 456}) == 456

def test_difficulty_of_missing_is_zero():
    assert indexer._difficulty_of({}) == 0

def test_difficulty_of_bad_wide_falls_back():
    assert indexer._difficulty_of({'wide_difficulty': 'zzz', 'difficulty': 7}) == 7

def test_count_groups_contiguous():
    changed = [(100, 'a', 5, 'A'), (101, 'b', 3, 'B'), (102, 'c', 2, 'C')]
    assert indexer._count_groups(changed) == 1

def test_count_groups_split():
    changed = [(100, 'a', 5, 'A'), (101, 'b', 3, 'B'), (110, 'd', 1, 'D')]
    assert indexer._count_groups(changed) == 2

def test_count_groups_empty():
    assert indexer._count_groups([]) == 0

def test_parse_standard():
    data = [{'height': 100, 'hash': 'AbC'}, {'height': 101, 'hash': 'DeF'}]
    assert pools.parse_pool_response('standard', data) == [(100, 'abc'), (101, 'def')]

def test_parse_nanopool():
    data = {'data': [{'block_number': 200, 'hash': 'FF'}]}
    assert pools.parse_pool_response('nanopool', data) == [(200, 'ff')]

def test_parse_kryptex():
    data = {'results': [{'height': 300, 'hash': 'Ab12'}]}
    assert pools.parse_pool_response('kryptex', data) == [(300, 'ab12')]

def test_parse_herominers_alternating():
    h64 = 'a' * 64
    data = {'pool': {'blocks': [f'{h64}:123:456', 400]}}
    assert pools.parse_pool_response('herominers', data) == [(400, h64)]

def test_parse_ignores_incomplete_rows():
    data = [{'height': 100}, {'hash': 'ab'}, {'height': 101, 'hash': 'Cd'}]
    assert pools.parse_pool_response('standard', data) == [(101, 'cd')]


def test_partial_refresh_keeps_full_count(monkeypatch):
    pools.LAST_STATUS.clear()
    pools.LAST_STATUS['supportxmr.com'] = {'url': 'u', 'ok': True, 'blocks': 9000, 'checked_at': 0}
    monkeypatch.setattr(pools, 'POOL_APIS', {'supportxmr.com': ('u?limit={limit}', 'standard')})
    monkeypatch.setattr(pools, 'fetch_pool_blocks', lambda *a, **k: [(1, 'a' * 64), (2, 'b' * 64)])
    index = pools.build_pool_index(None, 200, max_pages=1)
    assert len(index) == 2
    assert pools.LAST_STATUS['supportxmr.com']['blocks'] == 9000


def test_full_refresh_resets_count(monkeypatch):
    pools.LAST_STATUS.clear()
    pools.LAST_STATUS['supportxmr.com'] = {'url': 'u', 'ok': True, 'blocks': 9000, 'checked_at': 0}
    monkeypatch.setattr(pools, 'POOL_APIS', {'supportxmr.com': ('u?limit={limit}', 'standard')})
    monkeypatch.setattr(pools, 'fetch_pool_blocks', lambda *a, **k: [(1, 'a' * 64)])
    pools.build_pool_index(None, 10000)
    assert pools.LAST_STATUS['supportxmr.com']['blocks'] == 1


def test_output_count_alone_is_not_p2pool(monkeypatch):
    # Un coinbase a nombreuses sorties n'est pas une preuve de P2Pool : trois
    # blocs de cette forme n'etaient sur aucune sidechain publique.
    monkeypatch.setattr(indexer, '_pool_index', {})
    monkeypatch.setattr(indexer.pool_proofs, 'identify_proof', lambda mt, ts=None: None)
    block = {'block_header': {'hash': 'c' * 64}, 'json': '{"miner_tx": {"vout": [{}, {}, {}]}}'}
    assert indexer.detect_pool(block) == ('unknown', None)
    block['json'] = '{"miner_tx": {"vout": [' + ','.join(['{}'] * 20) + ']}}'
    assert indexer.detect_pool(block) == ('unknown', None)


class _Resp:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self._data


class _AltClient:
    def post(self, url, json=None, timeout=None):
        if json['method'] == 'get_alternate_chains':
            return _Resp({'result': {'chains': [{'block_hashes': ['a' * 64, 'b' * 64]}]}})
        h = json['params']['hash']
        header = {'hash': h, 'height': 10, 'prev_hash': 'p' * 64, 'timestamp': 1_700_000_000,
                  'difficulty': 5, 'num_txes': 2, 'block_size': 100, 'reward': 600_000_000_000}
        return _Resp({'result': {'block_header': header, 'json': '{"miner_tx": {"vout": [{}], "extra": []}}'}})


class _Cur:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def execute(self, sql, params=None):
        self.log.append((sql, params))

    def fetchall(self):
        return [('a' * 64,)]


class _Conn:
    def __init__(self):
        self.log = []
        self.commits = 0

    def cursor(self):
        return _Cur(self.log)

    def commit(self):
        self.commits += 1


def test_alternate_blocks_are_recorded_as_orphans(monkeypatch):
    monkeypatch.setattr(indexer, 'MONEROD_ADMIN_URL', 'http://monerod:18083')
    monkeypatch.setattr(indexer, '_alt_seen', set())
    monkeypatch.setattr(indexer, '_pool_index', {})
    monkeypatch.setattr(indexer.pool_proofs, 'identify_proof', lambda mt, ts=None: None)
    conn = _Conn()
    assert indexer.record_alternate_blocks(_AltClient(), conn) == 1
    inserts = [p for sql, p in conn.log if 'INSERT INTO blocks' in sql]
    assert len(inserts) == 1 and inserts[0][0] == 'b' * 64
    assert 'FALSE' in [sql for sql, _ in conn.log if 'INSERT INTO blocks' in sql][0]
    # Deja vus : aucun nouvel appel au tour suivant.
    assert indexer.record_alternate_blocks(_AltClient(), conn) == 0


def test_alternate_blocks_skipped_without_admin_port(monkeypatch):
    monkeypatch.setattr(indexer, 'MONEROD_ADMIN_URL', '')
    assert indexer.record_alternate_blocks(None, None) == 0


def test_block_claimed_by_two_pools_is_left_out(monkeypatch):
    pools.LAST_STATUS.clear()
    monkeypatch.setattr(pools, 'POOL_APIS', {'supportxmr.com': ('u', 'standard'), 'kryptex.com': ('v', 'standard')})
    shared, own = 'a' * 64, 'b' * 64
    answers = {'supportxmr.com': [(1, shared), (2, own)], 'kryptex.com': [(1, shared)]}
    monkeypatch.setattr(pools, 'fetch_pool_blocks', lambda client, name, *a, **k: answers[name])
    index = pools.build_pool_index(None, 100)
    assert index == {own: 'supportxmr.com'}
    assert pools.LAST_CONFLICTS == {shared}


def test_p2pool_sidechains_are_not_a_conflict(monkeypatch):
    pools.LAST_STATUS.clear()
    monkeypatch.setattr(pools, 'POOL_APIS', {'p2pool': ('u', 'standard'), 'p2pool-mini': ('v', 'standard')})
    h = 'c' * 64
    monkeypatch.setattr(pools, 'fetch_pool_blocks', lambda *a, **k: [(1, h)])
    assert pools.build_pool_index(None, 100) == {h: 'p2pool'}


def _reattribute(monkeypatch, rows, blocks, index, admin='http://monerod:18083'):
    """Joue une passe et rend les mises a jour ecrites et les hash demandes."""
    asked = []

    class Client:
        def post(self, url, json=None, timeout=None):
            key = json['params'].get('hash') or json['params']['height']
            asked.append(key)
            b = blocks.get(key)
            return _Resp({'result': {'block_header': {'hash': b, 'height': 1, 'timestamp': 1},
                                     'json': '{"miner_tx": {"vout": [{}], "extra": []}}'}} if b else
                         {'error': {'message': 'not found'}})

    class Cur(_Cur):
        def fetchall(self):
            return rows

    class Conn(_Conn):
        def cursor(self):
            return Cur(self.log)

    monkeypatch.setattr(indexer, 'MONEROD_ADMIN_URL', admin)
    monkeypatch.setattr(indexer, '_proof_tried', {})
    monkeypatch.setattr(indexer, '_pool_index', index)
    monkeypatch.setattr(indexer.pool_proofs, 'identify_proof', lambda mt, ts=None: None)
    monkeypatch.setattr(indexer.pool_proofs, 'kryptex_fingerprint', lambda mt, ts=None: False)
    conn = Conn()
    for _ in range(2):
        indexer.reattribute_recent_unknown(Client(), conn, 10_000)
    return [p for sql, p in conn.log if sql.startswith('UPDATE blocks')], asked


def test_an_old_orphan_named_later_by_a_pool_is_attributed(monkeypatch):
    h = 'c' * 64
    updates, asked = _reattribute(monkeypatch, [(5, h, 'unknown', None, False)], {h: h}, {h: 'nanopool.org'})
    assert updates[0] == ('nanopool.org', 'pool_api', None, h)
    assert asked == [h]  # lu par son hash, une seule fois


def test_an_orphan_the_node_lost_is_not_asked_again(monkeypatch):
    h = 'd' * 64
    updates, asked = _reattribute(monkeypatch, [(5, h, 'unknown', None, False)], {}, {h: 'nanopool.org'})
    assert updates == [] and asked == [h]


def test_a_height_that_changed_block_is_left_alone(monkeypatch):
    h, other = 'e' * 64, 'f' * 64
    updates, _ = _reattribute(monkeypatch, [(9_999, h, 'unknown', None, True)], {9_999: other}, {other: 'nanopool.org'})
    assert updates == []
