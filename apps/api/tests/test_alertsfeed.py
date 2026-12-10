from datetime import datetime, timezone
import xml.etree.ElementTree as ET

import alertsfeed


def test_valid_url():
    assert alertsfeed.valid_url('https://hooks.example.org/x?y=1')
    for bad in ('http://a.com/', 'https://localhost/', 'https://10.0.0.1/', 'https://a.com:81/',
                'https://x.svc.cluster.local/', 'https://u@a.com/', 'ftp://a.com/', 'https://nodot/'):
        assert not alertsfeed.valid_url(bad), bad


def test_all_public():
    assert alertsfeed.all_public(['1.1.1.1', '2606:4700::1111'])
    assert not alertsfeed.all_public(['1.1.1.1', '192.168.0.1'])
    assert not alertsfeed.all_public([])


def test_rss_is_valid_xml_and_escaped():
    out = alertsfeed.rss([{'id': 1, 'title': 'a < b & c', 'kind': 'reorg', 'severity': 'warning',
                           'body': '<script>', 'created_at': datetime(2026, 12, 10, tzinfo=timezone.utc)}],
                         'https://api.monerometrics.net/alerts/rss')
    root = ET.fromstring(out.encode())
    item = root.find('channel/item')
    assert item.findtext('title') == 'a < b & c'
    assert item.findtext('description') == '[warning] <script>'
    assert item.findtext('pubDate').endswith('GMT')
