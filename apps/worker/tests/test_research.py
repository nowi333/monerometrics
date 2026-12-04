import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import research  # noqa: E402

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>A faster ECDLP attack</title><link>https://example.org/a</link>
<description>We give an algorithm that solves the elliptic curve discrete logarithm faster.</description>
<pubDate>Tue, 01 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>No link</title><description>x</description></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Post</title><link rel="alternate" href="https://example.org/b"/><updated>2026-12-02T00:00:00Z</updated>
<summary>hello</summary></entry></feed>"""


def test_rss_and_atom_items_use_https_links_as_ids():
    items = list(research.parse_feed(RSS, 'Blog'))
    assert [i['id'] for i in items] == ['https://example.org/a']
    assert items[0]['published'].year == 2026
    assert [i['id'] for i in research.parse_feed(ATOM, 'Blog')] == ['https://example.org/b']


def test_filter_keeps_attacks_on_the_math_only():
    item = lambda t, a='': {'title': t, 'abstract': a, 'source': 'IACR ePrint'}
    assert research.relevant(item('A subexponential algorithm for the discrete logarithm problem'))
    assert not research.relevant(item('Elliptic curve arithmetic in hardware'))
    assert not research.relevant(item('A single-trace side-channel attack on ML-KEM'))
    assert research.relevant({'title': 'Post-quantum cryptography for Monero', 'abstract': 'proposal', 'source': 'Monero Research Lab'})


def test_old_items_are_not_news():
    now = datetime.now(timezone.utc)
    assert research.recent({'published': now - timedelta(days=2)}, now)
    assert not research.recent({'published': now - timedelta(days=90)}, now)
    assert research.recent({'published': None}, now)
