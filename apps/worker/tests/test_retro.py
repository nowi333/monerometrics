"""Le rattrapage de l'historique : chaque decision et sa reverification."""
import json
import os

import pytest

import retro_attribution as ra

FX = json.load(open(os.path.join(os.path.dirname(__file__), 'fixtures', 'coinbases.json')))


@pytest.fixture(autouse=True)
def _init():
    ra._init_worker()


def _job(name, pool, source, obs=None, sky=False):
    fx = FX[name]
    return (fx['height'], fx['hash'], fx['timestamp'], pool, source), fx['miner_tx'], obs, sky


def _obs(name):
    k, r = FX[name]['p2pool_proof']
    return {'sidechain': 'mini', 'coinbase_private_key': k, 'root_hash': r, 'side_template_id': None}


def test_ownblock_payout_becomes_p2pool_and_reverifies():
    c = ra.decide(_job('p2pool_ownblock_paid', 'ownblock.xyz', 'viewkey_proof', _obs('p2pool_ownblock_paid')))
    assert (c['status'], c['to']) == ('apply', ['p2pool', 'sidechain_proof'])
    assert ra.verify_change(c, FX['p2pool_ownblock_paid']['miner_tx'])
    # La meme ligne ne passe pas contre un autre bloc.
    assert not ra.verify_change(c, FX['p2pool_main_ownblock_paid']['miner_tx'])


def test_real_ownblock_block_is_untouched():
    assert ra.decide(_job('ownblock', 'ownblock.xyz', 'viewkey_proof')) is None


def test_heuristic_removed_only_when_all_observers_deny():
    c = ra.decide(_job('private_p2pool_shape', 'p2pool', 'coinbase_heuristic', {'none': True}))
    assert (c['status'], c['to']) == ('apply', ['unknown', None])
    c = ra.decide(_job('private_p2pool_shape', 'p2pool', 'coinbase_heuristic', None))
    assert c['status'] == 'held'


def test_unknown_qubic_block_gets_its_wallet():
    c = ra.decide(_job('qubic', 'unknown', None))
    assert c['to'] == ['qubic', 'viewkey_proof'] and c['proof_ref']
    assert ra.verify_change(c, FX['qubic']['miner_tx'])
    c['proof_ref'] = '4' + 'x' * 94
    assert not ra.verify_change(c, FX['qubic']['miner_tx'])


def test_listed_block_upgraded_by_its_own_key():
    c = ra.decide(_job('supportxmr', 'supportxmr.com', 'pool_api'))
    assert (c['status'], c['to']) == ('apply', ['supportxmr.com', 'viewkey_proof'])


def test_list_contradicted_by_a_proof_gives_way():
    c = ra.decide(_job('qubic', 'nanopool.org', 'pool_api'))
    assert (c['status'], c['to']) == ('apply', ['qubic', 'viewkey_proof'])


def test_listed_but_not_proven_by_its_own_key():
    c = ra.decide(_job('kryptex_new', 'supportxmr.com', 'pool_api'))
    assert (c['status'], c['to']) == ('apply', ['supportxmr.com', 'pool_api_unproven'])
    assert ra.verify_change(c, FX['kryptex_new']['miner_tx'])
    assert not ra.verify_change(c, FX['supportxmr']['miner_tx'])


def test_kryptex_fingerprint_backfill_reverifies():
    c = ra.decide(_job('kryptex_new', 'unknown', None))
    assert c['to'] == ['kryptex.com', 'coinbase_heuristic']
    assert ra.verify_change(c, FX['kryptex_new']['miner_tx'])
    assert not ra.verify_change(c, FX['kryptex_old']['miner_tx'])


def test_list_claim_is_never_replaced_by_the_fingerprint():
    assert ra.decide(_job('kryptex_new', 'nanopool.org', 'pool_api')) is None


def test_skypool_claim_conflicting_with_another_list_is_reported():
    c = ra.decide(_job('nanopool', 'nanopool.org', 'pool_api', sky=True))
    assert c['status'] == 'conflict'
