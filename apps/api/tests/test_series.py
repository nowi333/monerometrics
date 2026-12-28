"""Chaque chiffre affiche, compare a son calcul direct sur la meme serie."""
import asyncio
import random
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import insights  # noqa: E402
import main  # noqa: E402
import series  # noqa: E402
from test_public_api import Conn, Pool, call  # noqa: E402

DAY = 86400


def test_decimate_never_loses_a_peak():
    rnd = random.Random(1)
    points = [(i, rnd.random(), -rnd.random()) for i in range(8000)]
    points[4321] = (4321, 24.9, 0)
    points[77] = (77, -5.45, -9)
    kept = series.decimate(points, 1500, lambda p: p[1], lambda p: p[2])
    assert len(kept) <= 1500
    assert kept[0] == points[0] and kept[-1] == points[-1]
    assert [p[0] for p in kept] == sorted({p[0] for p in kept})
    for k in (1, 2):
        assert max(p[k] for p in kept) == max(p[k] for p in points)
        assert min(p[k] for p in kept) == min(p[k] for p in points)


def test_decimate_leaves_short_series_and_holes_alone():
    assert series.decimate([1, 2, 3], 3, lambda p: p) == [1, 2, 3]
    holes = [None if i % 2 else i for i in range(100)]
    kept = series.decimate(holes, 20, lambda p: p)
    assert max(p for p in kept if p is not None) == 98


def test_stats_describe_the_displayed_value():
    values = list(range(100))
    s = series.series_stats(values, [i * DAY for i in values], current=68)
    assert (s.current, s.percentile, s.first, s.change) == (68, 68, 0, 68)
    assert s.mean == statistics.fmean(values) and s.span_days == 99
    assert series.series_stats(values).percentile == 99
    # Une valeur affichee plus haute que tout l'historique est son maximum.
    assert series.series_stats(values, current=150).maximum == 150


def test_change_is_in_points_for_a_series_in_percent():
    s = series.series_stats([2.0] * 23 + [4.0, 11.56])
    assert s.change == pytest.approx(9.56) and s.change_pct == pytest.approx(478)


@pytest.mark.parametrize('seed', range(4))
def test_histogram_median_is_the_median(seed):
    rnd = random.Random(seed)
    values = [round(rnd.expovariate(1 / 120)) for _ in range(2001)]
    counts = {v: values.count(v) for v in set(values)}
    assert series.histogram_median(counts.items()) == statistics.median(values)
    assert series.histogram_median([]) == 0


def test_top_share_history_matches_a_direct_count():
    rows = [(d * DAY, p, n) for d, day in enumerate([{'a': 60, 'b': 40}, {'a': 10, 'b': 80, 'unknown': 10},
                                                     {'b': 50, 'unknown': 50}]) for p, n in day.items()]
    assert series.top_share_history(rows, 1) == [(0, 60.0), (DAY, 80.0), (2 * DAY, 50.0)]
    # Deux jours : b = 120 sur 200, puis 130 sur 200. L'inconnu ne mene jamais.
    assert series.top_share_history(rows, 2) == [(DAY, 60.0), (2 * DAY, 65.0)]


def test_blocktime_median_counts_intervals_not_daily_averages(monkeypatch):
    day = datetime(2026, 12, 1, tzinfo=timezone.utc)

    def rows(sql):
        if 'LAG' in sql:
            return [{'delta': 60, 'n': 6}, {'delta': 240, 'n': 3}, {'delta': 0, 'n': 1}, {'delta': 1163, 'n': 1}]
        return [{'bucket': day + timedelta(days=i), 't0': 0, 't1': 1200, 'n': 11} for i in range(3)]
    conn = Conn(rows=rows, row=lambda sql, *a: {'n': 12, 't0': 0, 't1': 1320})
    monkeypatch.setattr(main, 'get_pool', lambda: Pool(conn))
    r = asyncio.run(main._blocktime('1y'))
    assert (r.median_delta, r.avg_delta, r.min_delta, r.max_delta) == (60, 120.0, 0, 1163)


def test_mempool_percentile_uses_the_value_on_display(monkeypatch):
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    rows = [{'bucket': start + timedelta(hours=i), 'tx_count': i, 'tx_min': 0, 'tx_max': i * 3} for i in range(50)]
    conn = Conn(rows=rows, val=34)
    monkeypatch.setattr(main, 'get_pool', lambda: Pool(conn))
    r = asyncio.run(main._mempool('7d'))
    assert r.current == 34 and r.stats.current == 34 and r.stats.percentile == 68
    assert r.points[10].tx_max == 30
    assert (r.stats.minimum, r.stats.maximum) == (0, 147)
    assert all('2026-07-19' in q for q in conn.sql if 'WHERE' in q)


def test_price_premium_is_the_index(monkeypatch):
    async def official(): return 386.32, -1.4, 'coingecko'
    async def best(): return 370.0, 385.76
    async def depth(): return {}
    async def index(weeks): return {'current_7d': {'index_pct': 8.13, 'trades': 26}}
    for name, fn in (('_official_price', official), ('_haveno_best', best), ('_haveno_depth', depth)):
        monkeypatch.setattr(main, name, fn)
    monkeypatch.setattr(insights, 'haveno_index', index)
    main._agg_cache.pop('price', None)
    p = asyncio.run(main._refresh_price())
    main._agg_cache.pop('price', None)
    assert (p.premium_pct, p.haveno_usd, p.haveno_trades_7d) == (8.13, 417.73, 26)
    assert p.ask_premium_pct == -0.14


def test_price_survives_without_the_index(monkeypatch):
    async def official(): return 386.32, None, 'coingecko'
    async def best(): return None, None
    async def depth(): return {}
    async def index(weeks): raise RuntimeError('db down')
    for name, fn in (('_official_price', official), ('_haveno_best', best), ('_haveno_depth', depth)):
        monkeypatch.setattr(main, name, fn)
    monkeypatch.setattr(insights, 'haveno_index', index)
    main._agg_cache.pop('price', None)
    p = asyncio.run(main._refresh_price())
    main._agg_cache.pop('price', None)
    assert p.official_usd == 386.32 and p.premium_pct is None and p.haveno_usd is None


def test_long_windows_are_served_while_being_refreshed():
    key, calls = 'test:1y', []

    async def slow():
        calls.append(1)
        return f'v{len(calls)}'

    async def boom():
        raise RuntimeError('timeout')

    async def go():
        main._agg_cache.pop(key, None)
        assert await main._serve(key, 1800, slow) == 'v1'
        main._agg_cache[key] = ('v1', time.time() - 7200)
        assert await main._serve(key, 1800, slow) == 'v1'
        await asyncio.sleep(0.01)
        assert await main._serve(key, 1800, slow) == 'v2' and len(calls) == 2
        # Un calcul qui echoue ne remplace pas la derniere valeur connue.
        main._agg_cache[key] = ('v2', time.time() - 7200)
        assert await main._serve(key, 1800, boom) == 'v2'
        await asyncio.sleep(0.01)
        assert main._agg_cache[key][0] == 'v2'
        # Une fenetre courte n'est jamais servie avec des heures de retard.
        main._agg_cache[key] = ('vieux', time.time() - 7200)
        assert await main._serve(key, 60, slow) == 'v3'
    asyncio.run(go())


@pytest.mark.parametrize('path', ['/seo/pool/x', '/seo/learn/x', '/seo/block/99999999999999999999', '/seo/block/abc',
                                  '/seo/reports/1999-01', '/seo/nope'])
def test_missing_page_is_a_page(path, monkeypatch):
    monkeypatch.setattr(main.seo, 'get_pool', lambda: Pool(Conn()))
    r = call('GET', path)
    assert r.status_code == 404 and r.headers['content-type'].startswith('text/html')
    assert '/seo/' not in r.text and 'Page not found' in r.text


def test_btc_market_is_gone():
    assert call('GET', '/haveno/trades?currency=BTC').status_code == 422


def test_largest_pool_change_only_compares_the_same_pool():
    base = {'blocks': 10, 'largest_pool': 'a', 'largest_share_pct': 30.0, 'nakamoto': 3, 'proven_pct': 50, 'reorgs': 0,
            'haveno': {'index_pct': None, 'trades': 0}}
    assert 'up 2.0 points' in insights.highlights(base, {**base, 'largest_share_pct': 28.0})[0]
    other = insights.highlights(base, {**base, 'largest_pool': 'b', 'largest_share_pct': 28.0})[0]
    assert 'points' not in other and 'b led with 28.0%' in other
