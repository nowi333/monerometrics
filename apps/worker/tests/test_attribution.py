"""Regressions de l'attribution, sur des coinbases reels lus sur notre noeud.

Chaque cas reproduit une erreur trouvee dans l'historique (decembre 2026) ou
une regle qui l'empeche de revenir.
"""
import json
import os

import pytest

import indexer
import pool_proofs
import pools

FX = json.load(open(os.path.join(os.path.dirname(__file__), 'fixtures', 'coinbases.json')))


def _block(name):
    fx = FX[name]
    return {'block_header': {'hash': fx['hash'], 'height': fx['height'], 'timestamp': fx['timestamp']},
            'json': json.dumps({'miner_tx': fx['miner_tx']})}


@pytest.fixture(autouse=True)
def _clean(monkeypatch):
    monkeypatch.setattr(indexer, '_pool_index', {})
    monkeypatch.setattr(pools, 'P2POOL_PROOFS', {})
    monkeypatch.setattr(indexer.attribution_audit, '_enabled', {'kryptex.com': True})


@pytest.mark.parametrize('name', ['p2pool_ownblock_paid', 'p2pool_main_ownblock_paid'])
def test_p2pool_block_paying_ownblock_is_not_ownblock(name):
    # 82 blocs P2Pool etaient attribues a ownblock, gros mineur P2Pool paye
    # dans leur coinbase : sa cle de vue y trouvait sa part.
    assert indexer.detect_pool(_block(name)) == ('unknown', None)


@pytest.mark.parametrize('name', ['p2pool_ownblock_paid', 'p2pool_main_ownblock_paid'])
def test_p2pool_sidechain_proof(monkeypatch, name):
    fx = FX[name]
    key, root = fx['p2pool_proof']
    assert pool_proofs.p2pool_proven(fx['miner_tx'], key, root)
    pools.P2POOL_PROOFS[fx['hash']] = (key, root)
    # La liste d'ownblock le revendique : la preuve de la sidechain l'emporte.
    indexer._pool_index[fx['hash']] = 'ownblock.xyz'
    assert indexer.detect_pool(_block(name)) == ('p2pool', 'sidechain_proof')


def test_p2pool_proof_must_match_the_block():
    fx = FX['p2pool_ownblock_paid']
    key, root = fx['p2pool_proof']
    other = FX['p2pool_main_ownblock_paid']['p2pool_proof']
    assert not pool_proofs.p2pool_proven(fx['miner_tx'], other[0], root)
    assert not pool_proofs.p2pool_proven(fx['miner_tx'], key, other[1])
    assert not pool_proofs.p2pool_proven(fx['miner_tx'], None, root)


def test_p2pool_material_that_does_not_match_is_ignored():
    fx = FX['p2pool_ownblock_paid']
    pools.P2POOL_PROOFS[fx['hash']] = FX['p2pool_main_ownblock_paid']['p2pool_proof']
    assert indexer.detect_pool(_block('p2pool_ownblock_paid')) == ('unknown', None)


def test_p2pool_listed_but_unproven():
    fx = FX['private_p2pool_shape']
    indexer._pool_index[fx['hash']] = 'p2pool'
    assert indexer.detect_pool(_block('private_p2pool_shape')) == ('p2pool', 'pool_api_unproven')


def test_ownblock_own_block_is_proven():
    pool, source, ref = indexer.detect_pool_full(_block('ownblock'))
    assert (pool, source) == ('ownblock.xyz', 'viewkey_proof')
    assert ref and ref.startswith('42n8')


def test_qubic_proven_by_its_epoch_wallet():
    pool, source, ref = indexer.detect_pool_full(_block('qubic'))
    assert (pool, source) == ('qubic', 'viewkey_proof')
    wallets = {w['address'] for w in pool_proofs.load_pools()['qubic']['wallets']}
    assert ref in wallets


def test_qubic_wallet_outside_its_window_is_not_tried():
    fx = FX['qubic']
    assert pool_proofs.identify_proof(fx['miner_tx'], fx['timestamp']) is not None
    assert pool_proofs.identify_proof(fx['miner_tx'], fx['timestamp'] + 400 * 86400) is None


def test_viewkey_proofs_still_hold():
    assert indexer.detect_pool(_block('supportxmr')) == ('supportxmr.com', 'viewkey_proof')


def test_nanopool_shape_is_not_attributed_without_its_list():
    # 22 blocs prouves Qubic ont la meme forme de coinbase que nanopool.
    assert indexer.detect_pool(_block('nanopool')) == ('unknown', None)
    fx = FX['nanopool']
    indexer._pool_index[fx['hash']] = 'nanopool.org'
    assert indexer.detect_pool(_block('nanopool')) == ('nanopool.org', 'pool_api')


def test_kryptex_new_format_fingerprint():
    assert indexer.detect_pool(_block('kryptex_new')) == ('kryptex.com', 'coinbase_heuristic')


def test_kryptex_old_format_needs_the_list():
    assert indexer.detect_pool(_block('kryptex_old')) == ('unknown', None)
    fx = FX['kryptex_old']
    indexer._pool_index[fx['hash']] = 'kryptex.com'
    assert indexer.detect_pool(_block('kryptex_old')) == ('kryptex.com', 'pool_api')


def test_kryptex_fingerprint_switched_off_by_audit(monkeypatch):
    monkeypatch.setattr(indexer.attribution_audit, '_enabled', {'kryptex.com': False})
    assert indexer.detect_pool(_block('kryptex_new')) == ('unknown', None)


def test_kryptex_fingerprint_needs_exact_shape():
    mt = json.loads(json.dumps(FX['kryptex_new']['miner_tx']))
    ts = FX['kryptex_new']['timestamp']
    assert pool_proofs.kryptex_fingerprint(mt, ts)
    assert not pool_proofs.kryptex_fingerprint(mt, pool_proofs.KRYPTEX_FINGERPRINT_SINCE - 1)
    mt['vout'] = mt['vout'] * 2
    assert not pool_proofs.kryptex_fingerprint(mt, ts)
    for name in ('supportxmr', 'nanopool', 'qubic', 'ownblock', 'kryptex_old'):
        assert not pool_proofs.kryptex_fingerprint(FX[name]['miner_tx'], FX[name]['timestamp']), name


def test_a_viewkey_must_belong_to_its_address():
    p = pool_proofs.load_pools()
    sx = p['supportxmr.com']
    assert pool_proofs.viewkey_matches_address(bytes.fromhex(sx['viewkey']), sx['address'])
    other = p['hashvault.pro']['viewkey']
    assert not pool_proofs.viewkey_matches_address(bytes.fromhex(other), sx['address'])


def test_every_published_key_belongs_to_its_address():
    for name, p in pool_proofs.load_pools().items():
        for w in p.get('wallets') or [p]:
            assert pool_proofs.viewkey_matches_address(bytes.fromhex(w['viewkey']), w['address']), name


def test_parse_kryptex_stats():
    data = {'last_blocks_found': [{'date': '2026-12-19T10:00:00Z', 'kind': 'pps', 'height': 3831000, 'hash': 'AB' * 32}]}
    assert pools.parse_pool_response('kryptex_stats', data) == [(3831000, 'ab' * 32)]


def test_parse_p2pool_found_keeps_proof_material(monkeypatch):
    data = [{'main_block': {'id': 'CD' * 32, 'height': 5, 'coinbase_private_key': '11' * 32, 'root_hash': '22' * 32}},
            {'main_block': {'id': 'EF' * 32, 'height': 6}}]
    assert pools.parse_pool_response('p2pool_found', data) == [(5, 'cd' * 32), (6, 'ef' * 32)]
    assert pools.P2POOL_PROOFS == {'cd' * 32: ('11' * 32, '22' * 32)}


class _AuditCur:
    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def execute(self, sql, params=None):
        pass

    def fetchall(self):
        return self.rows


class _AuditConn:
    def __init__(self, rows):
        self.rows = rows

    def cursor(self):
        return _AuditCur(self.rows)


def test_audit_flags_fingerprint_disagreement_both_ways(monkeypatch):
    kx, sx = FX['kryptex_new'], FX['supportxmr']
    stats = [(kx['height'] + i, f'{i:064x}') for i in range(30)]
    monkeypatch.setattr(pools, 'SOURCE_BLOCKS', {'kryptex.com': stats})
    rows = [(kx['height'], kx['hash'], kx['timestamp']), (kx['height'] + 1, sx['hash'], kx['timestamp'])]
    by_height = {kx['height']: kx['miner_tx'], kx['height'] + 1: sx['miner_tx']}
    conn = _AuditConn(rows)
    # Kryptex liste son bloc, pas celui de supportxmr : accord.
    assert indexer.attribution_audit.check_kryptex_fingerprint(conn, {kx['hash']: 'kryptex.com'}, by_height.get) == []
    # Un bloc a l'empreinte que Kryptex ne liste pas : desaccord.
    assert len(indexer.attribution_audit.check_kryptex_fingerprint(conn, {}, by_height.get)) == 1
    # Kryptex liste un bloc sans l'empreinte : desaccord.
    both = {kx['hash']: 'kryptex.com', sx['hash']: 'kryptex.com'}
    assert len(indexer.attribution_audit.check_kryptex_fingerprint(conn, both, by_height.get)) == 1


class _KxResp:
    def __init__(self, data, status=200):
        self.data, self.status = data, status

    def raise_for_status(self):
        if self.status != 200:
            raise RuntimeError(self.status)

    def json(self):
        return self.data


class _KxClient:
    def __init__(self):
        self.urls = []

    def get(self, url, **kw):
        self.urls.append(url)
        if 'internal.host' in url:
            raise RuntimeError('unresolvable')
        page = 2 if 'page=2' in url else 1
        if page == 1:
            return _KxResp({'next': 'http://internal.host/api/v1/pool/blocks?limit=100&page=2',
                            'results': [{'height': 10, 'hash': 'a' * 64}]})
        return _KxResp({'next': 'http://internal.host/api/v1/pool/blocks?limit=100&page=3',
                        'results': [{'height': 9, 'hash': 'b' * 64}]}) if page == 2 else None


def test_kryptex_next_link_is_rewritten_to_the_public_host(monkeypatch):
    c = _KxClient()
    url, parser = pools.POOL_APIS['kryptex-solo']
    blocks = pools.fetch_pool_blocks(c, 'kryptex-solo', url, parser, 100, max_pages=2)
    assert blocks == [(10, 'a' * 64), (9, 'b' * 64)]
    assert all(u.startswith('https://pool.kryptex.com/') for u in c.urls)


def test_kryptex_failed_later_page_keeps_earlier_pages():
    c = _KxClient()
    url, parser = pools.POOL_APIS['kryptex-solo']
    blocks = pools.fetch_pool_blocks(c, 'kryptex-solo', 'http://internal.host/x?limit={limit}'.replace('http://internal.host/x', url.split('?')[0]), parser, 100, max_pages=5)
    assert (10, 'a' * 64) in blocks
