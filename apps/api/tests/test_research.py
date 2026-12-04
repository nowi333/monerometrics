from datetime import datetime, timezone

import research

T = datetime(2026, 12, 1, tzinfo=timezone.utc)


def row(id_, status, review=None):
    return {'id': id_, 'source': 'IACR ePrint', 'url': f'https://e/{id_}', 'title': id_, 'published': T,
            'abstract': 'a' * 3000, 'found_at': T, 'status': status, 'review': review, 'reviewed_at': T}


def test_papers_sorted_by_effect_and_summary():
    d = research.build([
        row('low', 'reviewed', {'level': 1, 'text': {'en': 'x'}}),
        row('mod', 'reviewed', '{"level": 2, "text": {"en": "y"}, "title": "Better title"}'),
        row('new', 'pending'),
    ], [{'name': 'arXiv', 'ok': True, 'checked_at': T}])
    assert [p['id'] for p in d['papers']] == ['mod', 'low']
    assert d['papers'][0]['title'] == 'Better title'
    assert d['papers'][0]['monero']['label'] == 'moderate'
    assert d['summary'] == {'papers': 2, 'pending': 1, 'touch_ed25519': 1, 'highest': 'moderate', 'practical_break': False}
    assert len(d['pending'][0]['abstract']) == 1500
    assert d['checked_at'] == int(T.timestamp())


def test_empty_watch():
    d = research.build([], [])
    assert d['summary']['highest'] == 'none' and d['checked_at'] is None


def test_same_paper_from_two_sources_shown_once():
    d = research.build([
        row('arxiv:1', 'reviewed', {'level': 1, 'title': 'LPN Reductions', 'text': {'en': 'x'}}),
        row('eccc:1', 'reviewed', {'level': 1, 'title': 'LPN reductions.', 'text': {'en': 'y'}}),
    ], [])
    assert len(d['papers']) == 1 and d['summary']['papers'] == 1
