import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import alerts


def test_pool_levels():
    assert alerts.pool_level(39.9) == 0
    assert alerts.pool_level(40) == 1
    assert alerts.pool_level(50.1) == 2


def test_pool_alert_only_on_change():
    assert alerts.pool_alert(1, 1, 'p', 45, 'd') is None
    up = alerts.pool_alert(1, 2, 'p', 51, 'd')
    assert up['severity'] == 'critical' and '50%' in up['body']
    down = alerts.pool_alert(2, 0, 'p', 30, 'd')
    assert down['severity'] == 'info' and down['dedup_key'] != up['dedup_key']


def test_nakamoto():
    assert alerts.nakamoto([60, 20, 20], 100) == 1
    assert alerts.nakamoto([30, 30, 20, 20], 100) == 2
    assert alerts.nakamoto([], 100) == 0
    assert alerts.nakamoto_level(2) == 1 and alerts.nakamoto_level(3) == 0
    assert alerts.nakamoto_alert(0, 1, 2, 'd')['severity'] == 'warning'
    assert alerts.nakamoto_alert(0, 1, 1, 'd')['severity'] == 'critical'


def test_orphan_spike():
    base = [1, 0, 2, 1, 1, 0, 1, 2, 1, 0]
    assert not alerts.orphan_spike(3, base)
    assert alerts.orphan_spike(8, base)
    assert not alerts.orphan_spike(8, base[:3])


def test_reorg_alert():
    a = alerts.reorg_alert({'id': 7, 'depth': 3, 'fork_point_height': 100, 'affected_tx_count': 4,
                            'old_chain_tip_hash': 'a', 'new_chain_tip_hash': 'b'})
    assert a['dedup_key'] == 'reorg:7' and a['severity'] == 'warning'


def test_research_alert():
    a = alerts.research_alert('x', 'https://arxiv.org/abs/1', {'level': 2, 'title': 'T', 'text': {'en': 'E'}})
    assert a['title'] == 'Research watch (moderate): T' and a['body'] == 'E'


def test_url_rules():
    assert alerts.valid_url('https://example.com/hook')
    assert not alerts.valid_url('http://example.com/hook')
    assert not alerts.valid_url('https://example.com:8443/hook')
    assert not alerts.valid_url('https://u:p@example.com/')


def test_public_address_rejects_private(monkeypatch):
    def fake(addrs):
        return lambda *a, **k: [(0, 0, 0, '', (x, 443)) for x in addrs]
    monkeypatch.setattr(alerts.socket, 'getaddrinfo', fake(['93.184.216.34']))
    assert alerts.public_address('h') == '93.184.216.34'
    for bad in (['10.0.0.1'], ['93.184.216.34', '127.0.0.1'], ['100.64.1.2'], ['::ffff:192.168.1.1'], ['169.254.169.254']):
        monkeypatch.setattr(alerts.socket, 'getaddrinfo', fake(bad))
        assert alerts.public_address('h') is None, bad


def test_signature():
    assert alerts.sign('s', b'{}') == 'sha256=' + __import__('hmac').new(b's', b'{}', 'sha256').hexdigest()


def replay(levels, step=300):
    """Rejoue des paliers releves toutes les `step` secondes, rend les annonces."""
    sent, pending, out = 0, '', []
    for i, level in enumerate(levels):
        publish, pending = alerts.settle(sent, pending, level, 1_000_000 + i * step)
        if publish:
            out.append((i, sent, level))
            sent, pending = level, ''
    return out


def test_a_level_must_hold_before_it_is_announced():
    hold = alerts.HOLD // 300
    assert replay([0, 1, 0, 1, 0, 1] * 20) == []
    assert replay([1] * (hold + 1)) == [(hold, 0, 1)]
    assert replay([1] * hold) == []
    # Le pire palier n'attend pas trois heures.
    assert replay([2] * 7) == [(6, 0, 2)]


def test_the_return_to_normal_is_always_announced():
    # Le 24/12/2026 : descente annoncee, puis des allers-retours, puis un retour
    # durable a 3 le meme jour, perdu par la cle « palier:jour ».
    hold = alerts.HOLD // 300
    out = replay([1] * (hold + 1) + [0, 1, 0, 1] + [0] * (hold + 1))
    assert [(a, b) for _, a, b in out] == [(0, 1), (1, 0)]
    a = alerts.nakamoto_alert(0, 1, 2, '1766563200')
    b = alerts.nakamoto_alert(0, 1, 2, '1766606400')
    assert a['dedup_key'] != b['dedup_key']
