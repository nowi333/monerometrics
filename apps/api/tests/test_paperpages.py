import asyncio
import io

import cards
import paperpages
import pytest
import research
from fastapi import HTTPException
from PIL import Image

L = lambda s: {'en': s, 'fr': f'{s} fr', 'es': f'{s} es'}  # noqa: E731


def item(tone='gray', amount=1):
    return {'label': L('label'), 'value': L('value'), 'amount': amount, 'tone': tone}


def detail(kind='bars', n=2):
    return {'question': L('Is it <broken>?'), 'lead': L('No.'), 'answer': L('Not today.'), 'summary': [L('a'), L('b'), L('c')],
            'impact_head': L('Nothing to do.'), 'impact': L('No change.'), 'caution': L(''),
            'figure': {'type': kind, 'title': L('Fig'), 'sub': L('sub'), 'note': L(''), 'term': L(''), 'term_text': L(''),
                       'items': [item('missing' if i else 'amber', 10 ** i) for i in range(n)]}}


def paper(**kw):
    return {'slug': '2026-1', 'source': 'IACR ePrint', 'url': 'https://eprint.iacr.org/2026/1', 'title': 'T', 'date': '2026-12-01',
            'og': 'https://x/og.png', 'review': {'level': 2, 'practical_break': False, 'detail': detail(**kw)}}


def test_slugs():
    assert paperpages.slug('eprint:2026/3420') == '2026-3420'
    assert paperpages.slug('arxiv:2612.13694') == '2612.13694'
    assert paperpages.slug('https://blog.example.org/2026/12/cryptography-primer.html') == 'cryptography-primer'
    assert paperpages.slug('eccc:TR26-012') == 'eccc-tr26-012'


def test_only_moderate_papers_with_an_explanation_have_a_page():
    assert paperpages.has_page({'level': 2, 'detail': detail()})
    assert not paperpages.has_page({'level': 1, 'detail': detail()})
    assert not paperpages.has_page({'level': 3})


@pytest.mark.parametrize('lang', paperpages.LANGS)
@pytest.mark.parametrize('kind,n', [('bars', 3), ('squares', 2), ('chain', 3), ('dots', 2), ('crossover', 4), ('none', 0)])
def test_every_figure_renders_and_text_is_escaped(kind, n, lang):
    html = paperpages.body(paper(kind=kind, n=n), lang)
    assert '<broken>' not in html and '&lt;broken&gt;' in html
    assert ('Fig' in html) == (kind != 'none')


def test_unsafe_url_is_not_linked():
    assert 'javascript:' not in paperpages.body({**paper(), 'url': 'javascript:alert(1)'}, 'en')


def test_card_is_a_share_image():
    png = paperpages.card('A rather long question about whether anything is broken at all?', 'No.', 'x ' * 120, 2, 'fr')
    assert Image.open(io.BytesIO(png)).size == (1200, 630)


def test_unknown_paper_is_404(monkeypatch):
    async def none():
        return {}
    monkeypatch.setattr(paperpages, 'papers', none)
    with pytest.raises(HTTPException):
        asyncio.run(paperpages._render('nope', 'en'))


def test_page_registers_its_card(monkeypatch):
    async def one():
        return {'2026-1': paper()}
    monkeypatch.setattr(paperpages, 'papers', one)
    r = asyncio.run(paperpages._render('2026-1', 'fr'))
    assert b'/seo/og/paper-fr-2026-1.png' in r.body and b'hreflang="es"' in r.body
    assert callable(cards._cards['paper-fr-2026-1'])


def test_api_links_to_the_page():
    row = {'id': 'eprint:2026/1', 'source': 's', 'url': 'u', 'title': 't', 'published': None, 'abstract': '', 'found_at': None,
           'status': 'reviewed', 'reviewed_at': None}
    d = research.build([{**row, 'review': {'level': 2, 'detail': detail()}},
                        {**row, 'id': 'eprint:2026/2', 'title': 'u', 'review': {'level': 1, 'detail': detail()}}], [])
    assert [p['page'] for p in d['papers']] == ['https://monerometrics.net/paper/2026-1', None]


def test_language_links_are_relative():
    assert 'href="../fr/paper/x"' in paperpages.switcher('x', 'en')
    assert 'href="../../paper/x"' in paperpages.switcher('x', 'fr')
    assert 'href="../../es/paper/x"' in paperpages.switcher('x', 'fr')
