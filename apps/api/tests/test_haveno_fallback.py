"""haveno.markets muet : le carnet de notre noeud prend le relais, vite."""
import asyncio

import httpx

import main

BOOK = {'asks': [{'price': '400', 'amount': '2', 'payment_method': 'SEPA'}],
        'bids': [{'price': '380', 'amount': '1', 'payment_method': 'SEPA'}]}


def test_silent_upstream_serves_our_book(monkeypatch):
    seen = []

    class Silent:
        def __init__(self, timeout=None, **_):
            seen.append(timeout)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def get(self, *_, **__):
            raise httpx.ConnectTimeout('')

    async def ours():
        return BOOK

    async def spot():
        return 390.0

    async def no_alert():
        return None

    monkeypatch.setattr(main.httpx, 'AsyncClient', Silent)
    monkeypatch.setattr(main, '_book_from_worker', ours)
    monkeypatch.setattr(main, '_spot_usd', spot)
    monkeypatch.setattr(main, '_haveno_alert', no_alert)
    monkeypatch.setattr(main, '_agg_cache_get', lambda *_: None)
    monkeypatch.setattr(main, '_agg_cache_set', lambda *_: None)
    monkeypatch.setattr(main, '_last_book', None)

    book = asyncio.run(main.haveno_book())
    assert book.asks[0].price == 400
    assert book.bids[0].price == 380
    depth = asyncio.run(main._haveno_depth())
    assert depth['best_ask'] == 400
    assert asyncio.run(main._haveno_best()) == (None, None)
    assert seen == [main.HAVENO_TIMEOUT] * 3
    assert main.HAVENO_TIMEOUT <= 5
