from thorchain import summarize


def test_not_listed():
    s = summarize([{'asset': 'BTC.BTC'}], [{'chain': 'BTC', 'halted': False}], {})
    assert s['live'] is False and s['pool'] is None and not s['inbound_address']


def test_live():
    s = summarize([{'asset': 'XMR.XMR', 'status': 'Available', 'balance_asset': '150000000', 'balance_rune': '0'}],
                  [{'chain': 'XMR', 'halted': False}], {'HALTXMRCHAIN': 0})
    assert s['live'] and s['pool']['xmr_depth'] == 1.5


def test_halted():
    s = summarize([{'asset': 'XMR.XMR', 'status': 'Available'}], [{'chain': 'XMR', 'halted': False}], {'HALTXMRTRADING': 1})
    assert s['halted'] and not s['live']


def test_upgrade_countdown():
    from thorchain import upgrade
    u = upgrade([{'name': '3.22.0', 'height': 29048000, 'approved': True, 'approved_percent': '74.74'}],
                {'current': '3.21.6'}, 29037293, 1000)
    assert not u['active'] and u['blocks_left'] == 10707 and u['eta'] == 1000 + 10707 * 6
    assert u['approved_percent'] == 74.74


def test_upgrade_done():
    from thorchain import upgrade
    u = upgrade([{'name': '3.22.0', 'height': 29048000, 'approved': True}], {'current': '3.22.0'}, 29048010, 0)
    assert u['active'] and u['name'] == '3.22.0'


def test_readiness():
    from thorchain import readiness
    nodes = [{'status': 'Active', 'version': '3.22.0', 'observe_chains': [{'chain': 'BTC'}, {'chain': 'XMR'}]},
             {'status': 'Active', 'version': '3.22.0', 'observe_chains': [{'chain': 'BTC'}]},
             {'status': 'Active', 'version': '3.21.6', 'observe_chains': None},
             {'status': 'Standby', 'version': '3.22.0', 'observe_chains': [{'chain': 'XMR'}]}]
    votes = [{'key': 'HaltXMRChain', 'value': 0}, {'key': 'HALTXMRCHAIN', 'value': 0}, {'key': 'HaltETHChain', 'value': 1}]
    r = readiness(nodes, votes)
    assert r['active'] == 3 and r['xmr_observing'] == 1 and r['quorum'] == 2
    assert r['versions'] == {'3.22.0': 2, '3.21.6': 1}
    assert r['xmr_votes'] == [{'key': 'HALTXMRCHAIN', 'value': '0', 'nodes': 2}]
    assert r['keygen_votes'] == 0


def test_keygen_vote():
    from thorchain import readiness, summarize
    votes = [{'key': 'EnableMonovaultKeygen', 'value': 1}] * 3 + [{'key': 'EnableMonovaultKeygen', 'value': 0}]
    assert readiness([], votes)['keygen_votes'] == 3
    split = [{'key': 'EnableMonovaultKeygen', 'value': 1}] * 2 + [{'key': 'EnableMonovaultKeygen', 'value': 2}]
    assert readiness([], split)['keygen_votes'] == 2
    assert summarize([], [], {'ENABLEMONOVAULTKEYGEN': 1})['keygen_enabled'] is True
    assert summarize([], [], {})['keygen_enabled'] is False
