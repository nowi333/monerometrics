import asyncio
import functools
import logging
import math
import sys
from contextlib import asynccontextmanager
import time
from xml.etree import ElementTree
from collections import defaultdict, deque
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from db import init_pool, close_pool, get_pool, get_database_url
import apidocs
import discovery
from cors import PublicReadCORS
import seo
import cards
import thorchain
import paperpages
import research
import insights
import txinfo
import newsfeed
import httpcache
from series import decimate, histogram_median, series_stats, top_share_history
import asyncpg
import httpx
import json
import os
import re
from pricing import round_trip_cost
from models import HealthResponse, InfoResponse, Block, ChainWindowResponse, Reorg, ReorgsResponse, ReorgStatsWindow, ReorgStatsResponse, PoolShare, PoolDistributionResponse, PoolSource, PoolSourcesResponse, OrphanBlock, OrphansResponse, NetworkInfoResponse, HashratePoint, HashrateResponse, BlocktimePoint, BlocktimeResponse, ForkBlock, ForkWindowResponse, MempoolPoint, MempoolResponse, EmissionPoint, EmissionResponse, MergeMinedChain, BlockDetailResponse, ProvenanceBucket, ProvenanceResponse, PriceResponse, SpreadPoint, SpreadResponse, HavenoMethod, HavenoMethodsResponse, HavenoLiquidityPoint, HavenoLiquidityResponse, HavenoTrade, HavenoTradesResponse, FeeTier, FeeEstimateResponse, FeePoint, FeeHistoryResponse, ExternalUsageResponse, BookLevel, OrderBookResponse, StatusSignal, StatusResponse, NewsItem, NewsResponse, PoolLatency, PoolLatencyResponse, TxReorgExposure, TxDetailResponse, SearchRequest, SearchResponse
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s', stream=sys.stdout)
log = logging.getLogger('monerometrics-api')

_network_info_cache = {'data': None, 'timestamp': 0}
_agg_cache: dict[str, tuple] = {}

def _agg_cache_get(key: str, ttl: int):
    import time
    entry = _agg_cache.get(key)
    if entry and time.time() - entry[1] < ttl:
        return entry[0]
    return None

_compute_locks: dict[str, asyncio.Lock] = {}
# Taches de fond gardees en reference : sans elle, le ramasse-miettes peut
# les interrompre en cours de route.
_background: set = set()


def _compute_lock(key: str) -> asyncio.Lock:
    """Un seul calcul a la fois par cle : a l'expiration du cache, les
    requetes simultanees attendent le premier resultat au lieu de relancer
    chacune la meme requete lourde."""
    lock = _compute_locks.get(key)
    if lock is None:
        lock = _compute_locks[key] = asyncio.Lock()
    return lock


def _single_flight(prefix: str):
    """Serialise un endpoint par cle de cache : la requete qui attend trouve
    ensuite le resultat du premier calcul dans le cache."""
    def deco(fn):
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            key = ':'.join([prefix] + [str(a) for a in args] + [str(v) for v in kwargs.values()])
            async with _compute_lock(key):
                return await fn(*args, **kwargs)
        return wrapper
    return deco


def _agg_cache_set(key: str, value) -> None:
    import time
    _agg_cache[key] = (value, time.time())

def _in_background(coro) -> None:
    task = asyncio.create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)


# Delai SQL des calculs longs : ils tournent en arriere-plan, personne n'attend
# derriere, et les dix secondes du reste de l'API les coupaient a froid.
LONG_QUERY = 60


async def _fresh(key: str, ttl: int, compute):
    """La valeur en cache si elle est encore valable, sinon recalculee."""
    async with _compute_lock(key):
        hit = _agg_cache_get(key, ttl)
        if hit is None:
            hit = await compute()
            _agg_cache_set(key, hit)
        return hit


async def _serve(key: str, ttl: int, compute):
    """Rend la valeur en cache, meme un peu perimee, et la recalcule derriere.

    Les fenetres longues demandent plusieurs secondes de calcul : sans cela, le
    premier visiteur apres l'expiration du cache attendait, ou recevait une
    erreur. Un calcul qui echoue laisse la valeur precedente en place.
    """
    hit = _agg_cache_get(key, ttl)
    if hit is not None:
        return hit
    # Un an de donnees peut dater d'un jour, l'heure ecoulee non.
    stale = _agg_cache_get(key, 86400 if ttl >= 1200 else ttl * 5)
    if stale is None:
        return await _fresh(key, ttl, compute)

    async def quietly():
        try:
            await _fresh(key, ttl, compute)
        except Exception as e:
            log.warning(f'background refresh of {key} failed: {e}')

    if not _compute_lock(key).locked():
        _in_background(quietly())
    return stale


# Fenetres trop longues a calculer pour faire attendre un visiteur : gardees
# pretes, une par une pour menager la base.
WARM_WINDOWS = ('90d', '1y', '5y')
WARM_EVERY = 300


async def _keep_warm():
    while True:
        jobs = [(f'{name}:{window}', _series_ttl(window), functools.partial(compute, window))
                for name, compute in (('hashrate', _hashrate), ('blocktime', _blocktime),
                                      ('emission', _emission), ('mempool', _mempool))
                for window in WARM_WINDOWS]
        jobs.append(('pools:daily', 3600, _pools_daily))
        for key, ttl, compute in jobs:
            if _agg_cache_get(key, ttl) is None:
                try:
                    await _fresh(key, ttl, compute)
                except Exception as e:
                    log.warning(f'warming {key} failed: {e}')
                await asyncio.sleep(1)
        try:
            await insights.warm_reports()
        except Exception as e:
            log.warning(f'warming reports failed: {e}')
        await asyncio.sleep(WARM_EVERY)


# Une seule table pour le cache serveur et l'en-tete HTTP : deux copies
# finissent toujours par diverger.
_SERIES_TTL = httpcache.SERIES_TTL

def _series_ttl(window: str) -> int:
    return _SERIES_TTL.get(window, 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url, source = get_database_url()
    log.info(f'Postgres credentials source: {source}')
    log.info('Initializing asyncpg connection pool...')
    await init_pool(database_url)
    log.info('Pool initialized. API ready.')
    global _external_total
    try:
        async with get_pool().acquire() as conn:
            await conn.execute('CREATE TABLE IF NOT EXISTS api_usage (metric TEXT PRIMARY KEY, count BIGINT NOT NULL DEFAULT 0)')
            await conn.execute("INSERT INTO api_usage(metric, count) VALUES ('external_requests', 0) ON CONFLICT (metric) DO NOTHING")
            _external_total = await conn.fetchval("SELECT count FROM api_usage WHERE metric = 'external_requests'") or 0
        log.info(f'External usage counter loaded: {_external_total}')
    except Exception as e:
        log.warning(f'External usage counter init failed: {e}')
    warm = asyncio.create_task(_keep_warm())
    yield
    log.info('Shutting down...')
    warm.cancel()
    await _flush_external()
    await close_pool()
RATE_LIMIT_PER_MIN = int(os.getenv('RATE_LIMIT_PER_MIN', '120'))
app = FastAPI(title='monerometrics API', description=apidocs.description(RATE_LIMIT_PER_MIN),
              version=discovery.API_VERSION, lifespan=lifespan, docs_url=None,
              openapi_tags=apidocs.TAGS, servers=[{'url': discovery.BASE}],
              license_info={'name': 'MIT', 'url': f'{discovery.REPO}/blob/main/LICENSE'},
              contact={'name': 'monerometrics', 'url': discovery.SITE, 'email': discovery.CONTACT_EMAIL})

_generate_openapi = app.openapi


def _documented_openapi():
    # Le schema est genere une fois puis garde par FastAPI : on l'enrichit a ce
    # moment-la, les routes n'ont pas a porter leur documentation une a une.
    if app.openapi_schema is None:
        apidocs.enrich(_generate_openapi())
    return app.openapi_schema


app.openapi = _documented_openapi

# Swagger fige a une version precise : « @5 » chargeait la derniere 5.x publiee,
# quelle qu'elle soit, sur notre domaine.
SWAGGER_UI_VERSION = '5.33.0'


@app.get('/docs', include_in_schema=False)
async def swagger_ui():
    from fastapi.openapi.docs import get_swagger_ui_html
    base = f'https://cdn.jsdelivr.net/npm/swagger-ui-dist@{SWAGGER_UI_VERSION}'
    return get_swagger_ui_html(openapi_url=app.openapi_url, title=f'{app.title} - Swagger UI',
                               swagger_js_url=f'{base}/swagger-ui-bundle.js',
                               swagger_css_url=f'{base}/swagger-ui.css')
# Cadence de reconstruction de l'index des pools cote worker : elle borne la
# resolution du delai de declaration qu'on peut mesurer.
POOL_INDEX_REFRESH_SECONDS = int(os.getenv('POOL_INDEX_REFRESH_INTERVAL', '300'))
ONION_HEADER = 'x-mm-onion'
ONION_BUCKET_KEY = '__onion__'
RATE_LIMIT_ONION_PER_MIN = int(os.getenv('RATE_LIMIT_ONION_PER_MIN', '1200'))
_rate_buckets: dict[str, deque] = defaultdict(deque)
_rate_last_sweep = 0.0

DASHBOARD_ORIGINS = {'https://monerometrics.net', 'https://www.monerometrics.net', 'http://localhost:5173', 'http://localhost:4173'}
_USAGE_SKIP_EXACT = {'/', '/health', '/openapi.json', '/docs', '/redoc', '/favicon.ico'}
_USAGE_SKIP_PREFIXES = ('/usage', '/mcp', '/metrics')
_external_total = 0
_external_dirty = 0
_external_last_flush = 0.0

def _is_external_request(request: Request) -> bool:
    if request.method != 'GET':
        return False
    path = request.url.path
    if path in _USAGE_SKIP_EXACT or path.startswith(_USAGE_SKIP_PREFIXES):
        return False
    if _is_onion(request):
        return False
    if request.headers.get('origin', '') in DASHBOARD_ORIGINS:
        return False
    if request.headers.get('user-agent', '').lower().startswith('monerometrics-mcp'):
        return False
    return True

async def _flush_external():
    global _external_dirty
    if _external_dirty <= 0:
        return
    try:
        pool = get_pool()
        async with pool.acquire() as conn:
            await conn.execute("UPDATE api_usage SET count = $1 WHERE metric = 'external_requests'", _external_total)
        _external_dirty = 0
    except Exception:
        pass

def _is_onion(request: Request) -> bool:
    return request.headers.get(ONION_HEADER, '').strip() == '1'

def _client_ip(request: Request) -> str:
    if _is_onion(request):
        return ONION_BUCKET_KEY
    for header in ('cf-connecting-ip', 'x-real-ip'):
        value = request.headers.get(header, '').strip()
        if value:
            return value
    return request.client.host if request.client else 'unknown'

def _rate_reset(bucket: deque, now: float) -> int:
    """Secondes avant que la plus ancienne requete sorte de la fenetre."""
    return max(1, math.ceil(60 - (now - bucket[0]))) if bucket else 0

def _rate_headers(limit: int, remaining: int, reset: int) -> dict[str, str]:
    return {'RateLimit-Limit': str(limit), 'RateLimit-Remaining': str(max(0, remaining)),
            'RateLimit-Reset': str(reset)}

@app.middleware('http')
async def rate_limit(request: Request, call_next):
    global _rate_last_sweep, _external_total, _external_dirty, _external_last_flush
    now = time.time()
    client_ip = _client_ip(request)
    limit = RATE_LIMIT_ONION_PER_MIN if client_ip == ONION_BUCKET_KEY else RATE_LIMIT_PER_MIN
    bucket = _rate_buckets[client_ip]
    while bucket and now - bucket[0] > 60:
        bucket.popleft()
    if len(bucket) >= limit:
        wait = _rate_reset(bucket, now)
        return JSONResponse(status_code=429, content={'detail': 'Too many requests'},
                            headers={'Retry-After': str(wait), **_rate_headers(limit, 0, wait)})
    bucket.append(now)
    quota = _rate_headers(limit, limit - len(bucket), _rate_reset(bucket, now))
    if now - _rate_last_sweep > 300:
        _rate_last_sweep = now
        for ip in list(_rate_buckets.keys()):
            b = _rate_buckets[ip]
            while b and now - b[0] > 60:
                b.popleft()
            if not b:
                del _rate_buckets[ip]
    if _is_external_request(request):
        _external_total += 1
        _external_dirty += 1
        if _external_dirty >= 25 or now - _external_last_flush > 60:
            _external_last_flush = now
            await _flush_external()
    response = await call_next(request)
    response.headers.update(quota)
    return response


@app.middleware('http')
async def cache_headers(request: Request, call_next):
    """Annonce au client la duree de validite de la reponse, et lui evite de la
    retelecharger si elle n'a pas change.

    L'API recalcule chaque agregat une fois par periode ; sans cet en-tete, un
    navigateur qui sonde toutes les minutes refait un aller-retour complet pour
    une donnee identique. Avec, il la ressert depuis sa memoire, et une
    revalidation qui tombe sur la meme empreinte ne coute qu'un 304 vide.
    """
    response = await call_next(request)
    # Permet au navigateur de mesurer nos propres temps de reponse, que le
    # cloisonnement entre origines masque sinon entierement.
    response.headers['Timing-Allow-Origin'] = '*'
    ttl = httpcache.ttl_for(request.url.path, request.query_params.get('window'))
    if request.method != 'GET' or response.status_code != 200 or ttl is None:
        if ttl is None and request.url.path in httpcache.NO_STORE:
            response.headers['Cache-Control'] = 'no-store'
        return response

    body = b''.join([chunk async for chunk in response.body_iterator])
    etag = httpcache.etag_for(body)
    headers = dict(response.headers)
    headers.pop('content-length', None)
    headers['Cache-Control'] = httpcache.cache_control(ttl)
    headers['ETag'] = etag
    # Dit explicitement de quoi la reponse depend, pour tout intermediaire qui
    # en tiendrait compte. Ce n'est pas suffisant seul, d'ou le `private`.
    headers['Vary'] = 'Origin, Accept-Encoding'
    if httpcache.matches(request.headers.get('if-none-match'), etag):
        return Response(status_code=304, headers=headers)
    return Response(content=body, status_code=200, headers=headers,
                    media_type=response.media_type)


app.include_router(discovery.router)
app.include_router(seo.router)
app.include_router(cards.router)
app.include_router(thorchain.router)
app.include_router(research.router)
app.include_router(paperpages.router)
app.include_router(insights.router)
app.include_router(insights.pages)
app.add_middleware(PublicReadCORS, own_origins=['https://monerometrics.net', 'https://www.monerometrics.net', 'http://localhost:5173', 'http://localhost:4173'],
                   expose_headers=['RateLimit-Limit', 'RateLimit-Remaining', 'RateLimit-Reset', 'Retry-After'])

@app.exception_handler(404)
async def not_found(request: Request, exc):
    """Answer a wrong guess with the list of interfaces that do exist.

    Only for a path that matches no route. A route that exists and reports a
    missing resource, an unknown block or transaction, keeps its own message:
    answering it with "no such endpoint" would tell the client the API is
    wrong when it is the hash that was not found.
    """
    if request.url.path.startswith('/seo/'):
        return seo.not_found_page()
    detail = getattr(exc, 'detail', None)
    if detail and detail != 'Not Found':
        return JSONResponse(status_code=404, content={'detail': detail})
    return JSONResponse(status_code=404, content={
        'error': 'not_found',
        'path': request.url.path,
        'message': 'No such endpoint. This is a Monero network observatory, not a model or inference API.',
        'interfaces': {
            'openapi': 'https://api.monerometrics.net/openapi.json',
            'documentation': 'https://api.monerometrics.net/docs',
            'mcp': 'https://api.monerometrics.net/mcp',
            'llms': 'https://api.monerometrics.net/llms.txt',
        },
    })

@app.get('/health', response_model=HealthResponse)
async def health():
    try:
        pool = get_pool()
        async with pool.acquire() as conn:
            await conn.fetchval('SELECT 1')
        return HealthResponse(status='ok', db_connected=True)
    except Exception as e:
        log.error(f'Health check failed: {e}')
        return HealthResponse(status='degraded', db_connected=False)

@app.get('/info', response_model=InfoResponse)
@_single_flight('info')
async def info():
    # Compter 3,7 millions de blocs canoniques prend deux secondes : sans ce
    # cache, chaque client distinct les payait, et la base avec lui.
    cached = _agg_cache_get('info', 60)
    if cached is not None:
        return cached
    pool = get_pool()
    async with pool.acquire() as conn:
        latest = await conn.fetchval('SELECT MAX(height) FROM blocks WHERE is_canonical = true')
        # La chaine canonique est indexee sans trou depuis le bloc 0 (un index
        # unique impose un seul bloc canonique par hauteur) : son nombre de
        # blocs est donc la hauteur maximale plus un. Le COUNT(*) equivalent
        # parcourait 3,7 millions de lignes en plus de dix secondes.
        total_blocks = latest + 1 if latest is not None else 0
        total_orphans = await conn.fetchval('SELECT COUNT(*) FROM blocks WHERE is_canonical = false')
        total_reorgs = await conn.fetchval('SELECT COUNT(*) FROM reorgs_detected')
    result = InfoResponse(api_version=app.version, latest_indexed_height=latest, total_blocks_indexed=total_blocks or 0, total_orphan_blocks=total_orphans or 0, total_reorgs_detected=total_reorgs or 0)
    _agg_cache_set('info', result)
    return result

@app.get('/usage/external', response_model=ExternalUsageResponse)
async def usage_external():
    return ExternalUsageResponse(external_requests=_external_total)

@app.get('/chain/window', response_model=ChainWindowResponse)
async def chain_window(from_height: int=Query(..., alias='from', ge=0), to_height: int=Query(..., alias='to', ge=0)):
    if to_height < from_height:
        raise HTTPException(400, 'to must be >= from')
    if to_height - from_height > 1000:
        raise HTTPException(400, 'max 1000 blocks per request')
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch('\n            SELECT height, hash, prev_hash, timestamp_unix, timestamp_human,\n                   difficulty::text AS difficulty, tx_count, size_bytes,\n                   miner_pool, pool_source, merge_mining, reward_xmr::text AS reward_xmr, is_canonical\n            FROM blocks\n            WHERE height BETWEEN $1 AND $2\n            ORDER BY height\n            ', from_height, to_height)
    blocks = [Block(**dict(r)) for r in rows]
    return ChainWindowResponse(from_height=from_height, to_height=to_height, count=len(blocks), blocks=blocks)

@app.get('/reorgs', response_model=ReorgsResponse)
async def reorgs(limit: int=Query(100, ge=1, le=1000)):
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch('\n            SELECT id, detected_at, fork_point_height, depth,\n                   old_chain_tip_hash, new_chain_tip_hash,\n                   affected_tx_count, notes\n            FROM reorgs_detected\n            ORDER BY detected_at DESC\n            LIMIT $1\n            ', limit)
    reorgs_list = [Reorg(**dict(r)) for r in rows]
    return ReorgsResponse(count=len(reorgs_list), reorgs=reorgs_list)

@app.get('/reorgs/stats', response_model=ReorgStatsResponse)
async def reorgs_stats():
    pool = get_pool()
    # `all` ne filtre pas : une reorganisation ne se retrouve pas apres coup, la
    # serie commence donc le jour ou l'indexeur a commence a surveiller, et
    # cette plage montre tout ce qu'on a vu.
    # Pas de fenetre d'un an : la surveillance date du 19 juillet 2026, elle
    # rendrait exactement le meme chiffre que `all` pendant encore des mois.
    windows_config = [('24h', '24 hours'), ('7d', '7 days'), ('30d', '30 days'),
                      ('90d', '90 days'), ('all', None)]
    windows = []
    async with pool.acquire() as conn:
        for label, interval in windows_config:
            where = f"WHERE detected_at >= NOW() - INTERVAL '{interval}'" if interval else ''
            row = await conn.fetchrow(f"""
                SELECT COUNT(*) AS count,
                       AVG(depth)::float AS avg_depth,
                       MAX(depth) AS max_depth,
                       COALESCE(SUM(affected_tx_count), 0) AS total_affected_tx
                FROM reorgs_detected
                {where}
                """)
            windows.append(ReorgStatsWindow(window=label, count=row['count'] or 0, avg_depth=row['avg_depth'], max_depth=row['max_depth'], total_affected_tx=row['total_affected_tx'] or 0))
    return ReorgStatsResponse(windows=windows, since=discovery.LIVE_SINCE)

async def _pools_daily() -> list[tuple[int, str, int]]:
    """Blocs par jour et par pool sur un an, jours complets seulement."""
    async with get_pool().acquire() as conn:
        rows = await conn.fetch("""
            SELECT extract(epoch FROM date_trunc('day', timestamp_human))::bigint AS day,
                   COALESCE(miner_pool, 'unknown') AS pool, COUNT(*) AS n
            FROM blocks
            WHERE is_canonical = true
              AND timestamp_human >= date_trunc('day', NOW()) - INTERVAL '372 days'
              AND timestamp_human < date_trunc('day', NOW())
            GROUP BY 1, 2""", timeout=LONG_QUERY)
    return [(r['day'], r['pool'], r['n']) for r in rows]


@app.get('/pools/distribution', response_model=PoolDistributionResponse)
@_single_flight('pools')
async def pools_distribution(window: str=Query('24h', pattern='^(1h|6h|24h|48h|7d)$')):
    cached = _agg_cache_get(f'pools:{window}', 60)
    if cached is not None:
        return cached
    interval_map = {'1h': '1 hour', '6h': '6 hours', '24h': '24 hours', '48h': '48 hours', '7d': '7 days'}
    interval = interval_map[window]
    pool_obj = get_pool()
    async with pool_obj.acquire() as conn:
        rows = await conn.fetch(f"\n            SELECT COALESCE(miner_pool, 'unknown') AS pool,\n                   COUNT(*) AS block_count\n            FROM blocks\n            WHERE is_canonical = true\n              AND timestamp_human >= NOW() - INTERVAL '{interval}'\n            GROUP BY miner_pool\n            ORDER BY block_count DESC\n            ")
    total = sum((r['block_count'] for r in rows))
    distribution = [PoolShare(pool=r['pool'], block_count=r['block_count'], percentage=round(r['block_count'] * 100.0 / total, 2) if total else 0.0) for r in rows]
    named = sorted([(r['pool'], r['block_count']) for r in rows if r['pool'] != 'unknown'], key=lambda x: x[1], reverse=True)
    top_pool = named[0][0] if named else None
    top_pool_share = round(named[0][1] * 100.0 / total, 2) if named and total else 0.0
    nakamoto = 0
    if total and named:
        cumulative = 0
        for _name, count in named:
            cumulative += count
            nakamoto += 1
            if cumulative * 100.0 / total > 50:
                break
    # Le percentile a besoin d'une serie, pas d'un instantane : la part du plus
    # gros pool est recalculee pour chaque jour de l'annee ecoulee, sur la meme
    # duree que la fenetre demandee. Une heure ou six ne se comparent pas a des
    # journees entieres : pas de contexte dans ce cas.
    stats = None
    days = {'24h': 1, '48h': 2, '7d': 7}.get(window)
    if days:
        try:
            history = top_share_history(await _serve('pools:daily', 3600, _pools_daily), days)[-365:]
        except Exception as e:
            log.warning(f'pool daily series failed: {e}')
            history = []
        if history:
            now = int(time.time())
            stats = series_stats([v for _t, v in history] + [top_pool_share],
                                 [t for t, _v in history] + [now])

    response = PoolDistributionResponse(window=window, total_blocks=total, top_pool=top_pool, top_pool_share=top_pool_share, nakamoto_coefficient=nakamoto, distribution=distribution, stats=stats)
    _agg_cache_set(f'pools:{window}', response)
    return response


def _parse_tx_extra(extra) -> dict:
    """Walk tx_extra and report what it carries: tx public key, merge-mining tags."""
    b = bytes(extra or [])
    out = {'merge_mining': []}
    i = 0
    while i < len(b):
        tag = b[i]
        if tag == 0x00:
            i += 1
            continue
        if tag == 0x01:
            i += 33
            continue
        if tag == 0x02:
            if i + 1 >= len(b):
                break
            i += 2 + b[i + 1]
            continue
        if tag == 0x03:
            if i + 1 >= len(b):
                break
            size = b[i + 1]
            payload = b[i + 2:i + 2 + size]
            root = payload[-32:].hex() if len(payload) >= 32 else None
            out['merge_mining'].append({'id': root})
            i += 2 + size
            continue
        if tag == 0x04:
            if i + 1 >= len(b):
                break
            i += 2 + b[i + 1] * 32
            continue
        break
    return out


@app.get('/chain/block/{block_hash}', response_model=BlockDetailResponse)
async def block_detail(block_hash: str):
    """Full detail for one block: coinbase, weights, transactions, merge mining.

    Read live from the node so nothing extra has to be stored, and enriched with
    the pool attribution and, when the block was proven, the public inputs that
    let anyone re-verify the proof themselves.
    """
    if not re.fullmatch(r'[0-9a-fA-F]{64}', block_hash):
        raise HTTPException(400, 'block_hash must be 64 hex characters')
    block_hash = block_hash.lower()

    payload = {'jsonrpc': '2.0', 'id': '0', 'method': 'get_block',
               'params': {'hash': block_hash}}
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(f'{MONEROD_RPC_URL}/json_rpc', json=payload)
            r.raise_for_status()
            data = r.json()
    except Exception as e:
        log.warning(f'monerod get_block failed: {e}')
        raise HTTPException(503, 'monerod unreachable') from None
    if 'error' in data:
        raise HTTPException(404, 'block not found')

    result = data.get('result') or {}
    header = result.get('block_header') or {}
    try:
        bj = json.loads(result.get('json') or '{}')
    except ValueError:
        bj = {}
    miner_tx = bj.get('miner_tx') or {}
    extra = _parse_tx_extra(miner_tx.get('extra'))

    pool_obj = get_pool()
    async with pool_obj.acquire() as conn:
        row = await conn.fetchrow(
            'SELECT miner_pool, pool_source, proof_ref FROM blocks WHERE hash = $1', block_hash)

    miner_pool = row['miner_pool'] if row else None
    pool_source = row['pool_source'] if row else None

    proof_address = proof_viewkey = None
    if pool_source == 'viewkey_proof' and miner_pool:
        entry = _POOL_PROOFS.get(miner_pool) or {}
        wallets = entry.get('wallets') or ([entry] if entry.get('address') else [])
        # Un pool qui change de wallet (Qubic, a chaque epoque) : le worker a
        # enregistre lequel prouve ce bloc. Sans cette trace, pas de preuve
        # affichee plutot qu'une cle qui ne verifierait rien.
        ref = row['proof_ref']
        match = [w for w in wallets if w.get('address') == ref] if ref else (wallets if len(wallets) == 1 else [])
        if match:
            proof_address = match[0].get('address')
            proof_viewkey = match[0].get('viewkey')
    proof_tx_key = proof_root_hash = None
    if pool_source == 'sidechain_proof' and row and row['proof_ref'] and ':' in row['proof_ref']:
        proof_tx_key, proof_root_hash = row['proof_ref'].split(':', 1)

    reward = header.get('reward')
    return BlockDetailResponse(
        height=header.get('height', 0),
        hash=block_hash,
        prev_hash=header.get('prev_hash'),
        timestamp_unix=header.get('timestamp'),
        difficulty=str(header.get('difficulty')) if header.get('difficulty') is not None else None,
        reward_xmr=f"{reward / 1e12:.12f}" if isinstance(reward, int) else None,
        size_bytes=header.get('block_size'),
        weight=header.get('block_weight'),
        long_term_weight=header.get('long_term_weight'),
        coinbase_hash=result.get('miner_tx_hash'),
        coinbase_outputs=len(miner_tx.get('vout') or []) or None,
        tx_count=header.get('num_txes', 0) or 0,
        tx_hashes=result.get('tx_hashes') or [],
        merge_mining=[MergeMinedChain(**m) for m in extra['merge_mining']],
        miner_pool=miner_pool,
        pool_source=pool_source,
        proof_address=proof_address,
        proof_viewkey=proof_viewkey,
        proof_tx_key=proof_tx_key,
        proof_root_hash=proof_root_hash,
    )


@app.post('/chain/search', response_model=SearchResponse)
async def chain_search(body: SearchRequest):
    """Resolve a 64-character hash to a transaction or a block.

    POST rather than GET so the hash never lands in a URL, an access log or the
    per-path usage counters: looking up your own transaction should not tie it
    to you. A transaction is read live from the node and placed on the chain
    monerometrics has indexed, with the pool that mined its block and whether
    that height was ever contested. No amount, sender or recipient: the protocol
    encrypts them.
    """
    q = (body.query or '').strip().lower()
    if not re.fullmatch(r'[0-9a-f]{64}', q):
        raise HTTPException(400, 'query must be 64 hex characters')

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(f'{MONEROD_RPC_URL}/get_transactions',
                                  json={'txs_hashes': [q], 'decode_as_json': True, 'prune': False})
            r.raise_for_status()
            data = r.json()
            current_height = None
            if data.get('txs'):
                h = await client.get(f'{MONEROD_RPC_URL}/get_height')
                if h.status_code == 200:
                    current_height = h.json().get('height')
    except Exception:
        # Pas de detail dans le journal : le message pourrait porter la requete.
        log.warning('monerod get_transactions failed')
        raise HTTPException(503, 'monerod unreachable') from None

    txs = data.get('txs') or []
    if txs:
        return SearchResponse(kind='tx', tx=await _tx_detail(txs[0], current_height))

    height = await _block_height_for_hash(q)
    if height is not None:
        return SearchResponse(kind='block', height=height, hash=q)
    raise HTTPException(404, 'nothing found for this hash')


async def _tx_detail(entry: dict, current_height) -> TxDetailResponse:
    t = txinfo.parse_transaction(entry)
    height = t['block_height']
    conf = t['confirmations']
    if conf is None and height is not None and current_height is not None:
        # get_height renvoie la prochaine hauteur : le sommet est current_height - 1.
        conf = max(current_height - height, 0)

    block_hash = miner_pool = pool_source = None
    reorg = TxReorgExposure()
    if height is not None:
        try:
            async with get_pool().acquire() as conn:
                row = await conn.fetchrow(
                    'SELECT hash, miner_pool, pool_source FROM blocks '
                    'WHERE height = $1 AND is_canonical = true', height)
                contested = await conn.fetchval(
                    'SELECT COUNT(*) FROM blocks WHERE height = $1 AND is_canonical = false', height)
                rg = await conn.fetchrow(
                    'SELECT COUNT(*) AS n, MAX(depth) AS d FROM reorgs_detected '
                    'WHERE $1 >= fork_point_height AND $1 < fork_point_height + depth', height)
            if row:
                block_hash, miner_pool, pool_source = row['hash'], row['miner_pool'], row['pool_source']
            reorg = TxReorgExposure(contested=bool(contested), reorgs_touching=rg['n'] or 0,
                                    max_reorg_depth=rg['d'])
        except Exception as e:
            log.warning(f'tx enrichment failed: {e}')

    fields = {k: v for k, v in t.items() if k != 'confirmations'}
    return TxDetailResponse(
        **fields,
        confirmations=conf,
        spendable=txinfo.spendable(conf, t['unlock_time'], current_height),
        lock_blocks=txinfo.LOCK_BLOCKS,
        block_hash=block_hash,
        miner_pool=miner_pool,
        pool_source=pool_source,
        reorg=reorg,
    )


async def _block_height_for_hash(h: str):
    try:
        async with get_pool().acquire() as conn:
            height = await conn.fetchval('SELECT height FROM blocks WHERE hash = $1 LIMIT 1', h)
        if height is not None:
            return height
    except Exception:
        pass
    # Un bloc trop recent pour avoir ete indexe : on demande au noeud.
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.post(f'{MONEROD_RPC_URL}/json_rpc', json={
                'jsonrpc': '2.0', 'id': '0', 'method': 'get_block_header_by_hash',
                'params': {'hash': h}})
            d = r.json()
        if 'error' in d:
            return None
        return ((d.get('result') or {}).get('block_header') or {}).get('height')
    except Exception:
        return None


@app.get('/chain/provenance', response_model=ProvenanceResponse)
@_single_flight('prov')
async def chain_provenance(window: str=Query('24h', pattern='^(1h|6h|24h|48h|7d)$')):
    """How our attribution was established over a window.

    Most trackers publish pool shares without saying where the number comes
    from. This reports the evidence behind ours: cryptographically proven,
    claimed by a pool API, structurally inferred, or unattributed -- including
    claims a pool could not prove with its own published key.
    """
    cached = _agg_cache_get(f'prov:{window}', 60)
    if cached is not None:
        return cached

    interval_map = {'1h': '1 hour', '6h': '6 hours', '24h': '24 hours',
                    '48h': '48 hours', '7d': '7 days'}
    interval = interval_map[window]
    pool_obj = get_pool()
    async with pool_obj.acquire() as conn:
        rows = await conn.fetch(f"""
            SELECT COALESCE(pool_source, 'none') AS source, COUNT(*) AS block_count
            FROM blocks
            WHERE is_canonical = true
              AND timestamp_human >= NOW() - INTERVAL '{interval}'
            GROUP BY pool_source
            ORDER BY block_count DESC
        """)

    async with pool_obj.acquire() as conn:
        mm_row = await conn.fetchrow(f"""
            SELECT COUNT(*) FILTER (WHERE merge_mining > 0) AS merge_mined,
                   COUNT(*) AS total
            FROM blocks
            WHERE is_canonical = true
              AND timestamp_human >= NOW() - INTERVAL '{interval}'
        """)

    total = sum(r['block_count'] for r in rows) or 0
    counts = {r['source']: r['block_count'] for r in rows}
    # Prouve = verifie cryptographiquement sur notre noeud : cle de vue du
    # pool, ou cle de coinbase publiee par la sidechain P2Pool.
    proven = counts.get('viewkey_proof', 0) + counts.get('sidechain_proof', 0)
    unproven = counts.get('pool_api_unproven', 0)
    unattributed = counts.get('none', 0)

    result = ProvenanceResponse(
        window=window,
        total_blocks=total,
        attributed=total - unattributed,
        proven=proven,
        proven_share=round(proven / total * 100, 2) if total else 0.0,
        unproven_claims=unproven,
        merge_mined=mm_row['merge_mined'] or 0,
        merge_mined_share=round((mm_row['merge_mined'] or 0) / mm_row['total'] * 100, 2) if mm_row['total'] else 0.0,
        breakdown=[
            ProvenanceBucket(
                source=r['source'],
                block_count=r['block_count'],
                percentage=round(r['block_count'] / total * 100, 2) if total else 0.0,
            ) for r in rows
        ],
    )
    _agg_cache_set(f'prov:{window}', result)
    return result


async def _official_price():
    """Spot XMR/USD, garde une minute.

    L'offre gratuite de CoinGecko refuse au-dela de quelques appels par
    minute : sans ce cache, /price, le carnet et les frais l'interrogeaient
    chacun de leur cote et recoltaient des 429.
    """
    cached = _agg_cache_get('official', 60)
    if cached is not None:
        return cached
    async with _compute_lock('official'):
        cached = _agg_cache_get('official', 60)
        if cached is not None:
            return cached
        result = await _fetch_official_price()
        if result[0] is not None:
            _agg_cache_set('official', result)
        return result


async def _fetch_official_price():
    """Spot XMR/USD from CoinGecko, falling back to Kraken."""
    async with httpx.AsyncClient(timeout=8) as client:
        try:
            r = await client.get('https://api.coingecko.com/api/v3/simple/price',
                                  params={'ids': 'monero', 'vs_currencies': 'usd',
                                          'include_24hr_change': 'true'})
            r.raise_for_status()
            m = r.json()['monero']
            return float(m['usd']), m.get('usd_24h_change'), 'coingecko'
        except Exception as e:
            log.warning(f'coingecko price failed: {e}')
        try:
            r = await client.get('https://api.kraken.com/0/public/Ticker',
                                  params={'pair': 'XMRUSD'})
            r.raise_for_status()
            res = r.json()['result']
            k = next(iter(res))
            return float(res[k]['c'][0]), None, 'kraken'
        except Exception as e:
            log.warning(f'kraken price failed: {e}')
    return None, None, None


# haveno.markets se tait parfois : au-dela, on passe au carnet de notre noeud.
HAVENO_TIMEOUT = 4


async def _haveno_best():
    """Best bid and ask of the Haveno XMR/USD market, when the book cannot be read.

    The `last_price` of the same ticker is left out on purpose: haveno.markets
    alternates between two halves of its trades, and Haveno itself blurs each
    published trade (price by up to 1%, date by up to 48 hours). That figure
    jumped by a hundred dollars from one minute to the next.
    """
    async with httpx.AsyncClient(timeout=HAVENO_TIMEOUT) as client:
        try:
            r = await client.get('https://haveno.markets/api/v1/tickers',
                                  params={'network': 'reto', 'time_period': '24h'})
            r.raise_for_status()
            usd = r.json().get('USD') or {}
            def _f(v):
                try:
                    return float(v)
                except (TypeError, ValueError):
                    return None
            return _f(usd.get('highest_bid')), _f(usd.get('lowest_ask'))
        except Exception as e:
            log.warning(f'haveno price failed: {e!r}')
    return None, None


async def _haveno_premium():
    """Median premium of the last seven days of Haveno trades, the index itself."""
    try:
        return (await insights.haveno_index(weeks=12))['current_7d']
    except Exception as e:
        log.warning(f'haveno premium failed: {e}')
        return {}


FEE_REFERENCE_BYTES = 1500
FEE_TIERS = [('slow', 'fee_slow', 20), ('normal', 'fee_normal', 4), ('fast', 'fee_fast', 2), ('fastest', 'fee_fastest', 1)]


async def _spot_usd():
    official, _, _ = await _official_price()
    return official


@app.get('/network/fees', response_model=FeeEstimateResponse)
async def network_fees():
    """Current Monero fee tiers, priced for a reference 1500-byte transaction (one input, two outputs).

    `blocks_target` is the order of magnitude each tier is meant for. It is not
    measured here: a free block takes every tier, a full one the dearest first.
    """
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            row = await conn.fetchrow("""
                SELECT EXTRACT(EPOCH FROM observed_at)::bigint AS ts,
                       fee_slow, fee_normal, fee_fast, fee_fastest
                FROM fee_snapshots ORDER BY observed_at DESC LIMIT 1
            """)
    except asyncpg.exceptions.UndefinedTableError:
        return FeeEstimateResponse(reference_bytes=FEE_REFERENCE_BYTES)
    if row is None:
        return FeeEstimateResponse(reference_bytes=FEE_REFERENCE_BYTES)
    spot = await _spot_usd()
    tiers = []
    for name, col, blocks in FEE_TIERS:
        per_byte = int(row[col]) if row[col] is not None else 0
        xmr = per_byte * FEE_REFERENCE_BYTES / 1e12
        tiers.append(FeeTier(
            tier=name, per_byte_pico=per_byte,
            typical_xmr=round(xmr, 8),
            typical_usd=round(xmr * spot, 4) if spot else None,
            blocks_target=blocks,
        ))
    return FeeEstimateResponse(reference_bytes=FEE_REFERENCE_BYTES, spot_usd=spot,
                               updated_unix=row['ts'], tiers=tiers)


@app.get('/network/fees/history', response_model=FeeHistoryResponse)
async def network_fees_history(window: str=Query('30d', pattern='^(24h|7d|30d|90d|1y)$')):
    """Normal-tier fee for the reference transaction, in XMR, over time."""
    cached = _agg_cache_get(f'fees:{window}', _series_ttl(window))
    if cached is not None:
        return cached
    interval = {'24h': '24 hours', '7d': '7 days', '30d': '30 days', '90d': '90 days', '1y': '365 days'}[window]
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(f"""
                SELECT EXTRACT(EPOCH FROM observed_at)::bigint AS ts, fee_normal
                FROM fee_snapshots
                WHERE observed_at >= NOW() - INTERVAL '{interval}' AND fee_normal IS NOT NULL
                ORDER BY observed_at
            """)
    except asyncpg.exceptions.UndefinedTableError:
        return FeeHistoryResponse(window=window, reference_bytes=FEE_REFERENCE_BYTES)
    points = [FeePoint(timestamp_unix=r['ts'], normal_xmr=round(int(r['fee_normal']) * FEE_REFERENCE_BYTES / 1e12, 8)) for r in rows]
    total = len(points)
    # Les frais evoluent par paliers : on garde chaque changement de valeur et
    # le dernier point, avant d'echantillonner s'il en reste trop.
    points = [p for i, p in enumerate(points)
              if i == 0 or i == len(points) - 1 or p.normal_xmr != points[i - 1].normal_xmr]
    points = decimate(points, 1500, lambda p: p.normal_xmr)
    response = FeeHistoryResponse(
        window=window, reference_bytes=FEE_REFERENCE_BYTES, points=points, samples=total,
        stats=series_stats([p.normal_xmr for p in points],
                            [p.timestamp_unix for p in points]))
    _agg_cache_set(f'fees:{window}', response)
    return response


def _book_side(rows):
    """Aggregate one side of a depth response.

    The level-1 endpoint groups offers by price and carries the real count in
    `offer_count`; counting rows would count price levels instead of offers.
    """
    rows = [x for x in (rows or []) if x.get('price') and x.get('amount')]
    if not rows:
        return None, None, None, None
    total = sum(float(x['amount']) for x in rows)
    wavg = sum(float(x['price']) * float(x['amount']) for x in rows) / total
    offers = sum(int(x.get('offer_count') or 1) for x in rows)
    prices = [float(x['price']) for x in rows]
    return prices, round(wavg, 2), round(total, 4), offers


async def _haveno_depth():
    """Both sides of the order book: best, amount-weighted average, depth, count."""
    async with httpx.AsyncClient(timeout=HAVENO_TIMEOUT) as client:
        try:
            r = await client.get('https://haveno.markets/api/v1/depth/XMR_USD',
                                 params={'network': 'reto'})
            r.raise_for_status()
            d = r.json()
        except Exception as e:
            log.warning(f'haveno depth failed: {e!r}')
            d = await _book_from_worker()
        if not d:
            return {}
        try:
            ask_prices, ask_avg, ask_amount, ask_offers = _book_side(d.get('asks'))
            bid_prices, bid_avg, bid_amount, bid_offers = _book_side(d.get('bids'))
            return {
                'best_ask': min(ask_prices) if ask_prices else None,
                'best_bid': max(bid_prices) if bid_prices else None,
                'ask_avg': ask_avg,
                'ask_amount': ask_amount,
                'ask_offers': ask_offers,
                'bid_avg': bid_avg,
                'bid_amount': bid_amount,
                'bid_offers': bid_offers,
            }
        except Exception as e:
            log.warning(f'haveno depth parse failed: {e}')
    return {}


PREMIUM_NOTE = ('premium_pct is the volume-weighted median premium of the Haveno trades of the last 7 days, and '
                'haveno_usd is the spot price with that premium applied: an estimate, not a quote. '
                'Use ask_premium_pct for what the cheapest offer costs right now.')


@app.get('/price', response_model=PriceResponse)
async def price():
    """XMR/USD: centralised reference plus the Haveno peer-to-peer street price.

    `premium_pct` is the volume-weighted median premium of the Haveno trades of
    the last seven days, the same figure as `current_7d.index_pct` in
    `/haveno/index`. `haveno_usd` is the spot price with that premium applied: an
    estimate, not a quote. `ask_premium_pct` is what the cheapest offer costs now.
    """
    cached = _agg_cache_get('price', 15)
    if cached is not None:
        return cached
    # Trois services tiers a interroger : le visiteur qui tombait sur
    # l'expiration du cache attendait parfois cinq secondes. Une valeur recente
    # est servie tout de suite et rafraichie en arriere-plan.
    stale = _agg_cache_get('price', 300)
    if stale is not None:
        if not _compute_lock('price').locked():
            _in_background(_refresh_price())
        return stale
    return await _refresh_price()


@_single_flight('price')
async def _refresh_price():
    cached = _agg_cache_get('price', 15)
    if cached is not None:
        return cached
    (official, change, source), (bid, ask), book, week = await asyncio.gather(
        _official_price(), _haveno_best(), _haveno_depth(), _haveno_premium())
    premium = week.get('index_pct')
    haveno = official * (1 + premium / 100) if official and premium is not None else None
    if book.get('best_ask') is not None:
        ask = book['best_ask']
    if book.get('best_bid') is not None:
        bid = book['best_bid']
    ask_avg = book.get('ask_avg')
    bid_avg = book.get('bid_avg')
    ask_premium = None
    ask_avg_premium = None
    bid_premium = None
    bid_avg_premium = None
    round_trip = None
    if official and ask:
        ask_premium = round((ask / official - 1) * 100, 2)
    if official and ask_avg:
        ask_avg_premium = round((ask_avg / official - 1) * 100, 2)
    if official and bid:
        bid_premium = round((bid / official - 1) * 100, 2)
    if official and bid_avg:
        bid_avg_premium = round((bid_avg / official - 1) * 100, 2)
    if ask_avg and bid_avg:
        round_trip = round_trip_cost(ask_avg, bid_avg)

    result = PriceResponse(
        official_usd=round(official, 2) if official else None,
        official_change_24h=round(change, 2) if change is not None else None,
        official_source=source,
        haveno_usd=round(haveno, 2) if haveno else None,
        haveno_bid=round(bid, 2) if bid else None,
        haveno_ask=round(ask, 2) if ask else None,
        premium_pct=premium,
        ask_premium_pct=ask_premium,
        haveno_ask_avg=ask_avg,
        ask_avg_premium_pct=ask_avg_premium,
        haveno_ask_amount=book.get('ask_amount'),
        haveno_ask_offers=book.get('ask_offers'),
        haveno_bid_avg=bid_avg,
        bid_premium_pct=bid_premium,
        bid_avg_premium_pct=bid_avg_premium,
        haveno_bid_amount=book.get('bid_amount'),
        haveno_bid_offers=book.get('bid_offers'),
        round_trip_cost_pct=round_trip,
        haveno_trades_7d=week.get('trades'),
        premium_note=PREMIUM_NOTE,
    )
    _agg_cache_set('price', result)
    return result


@app.get('/price/spread', response_model=SpreadResponse)
async def price_spread(window: str=Query('7d', pattern='^(24h|7d|30d|90d|1y)$')):
    """Haveno peer-to-peer quotes against centralised spot, over time."""
    cached = _agg_cache_get(f'spread:{window}', _series_ttl(window))
    if cached is not None:
        return cached
    interval = {'24h': '24 hours', '7d': '7 days', '30d': '30 days',
                '90d': '90 days', '1y': '365 days'}[window]
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(f"""
                SELECT EXTRACT(EPOCH FROM observed_at)::bigint AS timestamp_unix,
                       official_usd, haveno_bid, haveno_ask,
                       haveno_ask_avg, haveno_ask_amount, haveno_ask_offers,
                       haveno_bid_avg, haveno_bid_amount, haveno_bid_offers
                FROM price_snapshots
                WHERE observed_at >= NOW() - INTERVAL '{interval}'
                ORDER BY observed_at
            """)
            vol = await conn.fetchval("""
                SELECT sum(rel_vol) FROM haveno_trades
                WHERE currency = 'USD' AND traded_at >= NOW() - INTERVAL '7 days'""")
    except asyncpg.exceptions.UndefinedTableError:
        return SpreadResponse(window=window, points=[], samples=0)
    points = []
    for r in rows:
        official = float(r['official_usd']) if r['official_usd'] is not None else None
        ask = float(r['haveno_ask']) if r['haveno_ask'] is not None else None
        ask_avg = float(r['haveno_ask_avg']) if r['haveno_ask_avg'] is not None else None
        bid = float(r['haveno_bid']) if r['haveno_bid'] is not None else None
        bid_avg = float(r['haveno_bid_avg']) if r['haveno_bid_avg'] is not None else None
        points.append(SpreadPoint(
            timestamp_unix=r['timestamp_unix'],
            official_usd=official,
            haveno_bid=bid,
            haveno_ask=ask,
            haveno_ask_avg=ask_avg,
            haveno_bid_avg=bid_avg,
            ask_premium_pct=round((ask / official - 1) * 100, 2) if official and ask else None,
            ask_avg_premium_pct=round((ask_avg / official - 1) * 100, 2) if official and ask_avg else None,
            bid_premium_pct=round((bid / official - 1) * 100, 2) if official and bid else None,
            bid_avg_premium_pct=round((bid_avg / official - 1) * 100, 2) if official and bid_avg else None,
            ask_amount=float(r['haveno_ask_amount']) if r['haveno_ask_amount'] is not None else None,
            ask_offers=r['haveno_ask_offers'],
            bid_amount=float(r['haveno_bid_amount']) if r['haveno_bid_amount'] is not None else None,
            bid_offers=r['haveno_bid_offers'],
        ))
    prem = [p.ask_premium_pct for p in points if p.ask_premium_pct is not None]
    bprem = [p.bid_premium_pct for p in points if p.bid_premium_pct is not None]
    last_ask_avg = next((p.ask_avg_premium_pct for p in reversed(points) if p.ask_avg_premium_pct is not None), None)
    last_bid_avg = next((p.bid_avg_premium_pct for p in reversed(points) if p.bid_avg_premium_pct is not None), None)
    round_trip = None
    if last_ask_avg is not None and last_bid_avg is not None:
        round_trip = round_trip_cost(100 + last_ask_avg, 100 + last_bid_avg)
    # Valeurs et horodatages construits ensemble : deux comprehensions filtrees
    # separement se desalignent des qu'un des deux filtres laisse passer autre chose.
    rt_series = []
    for p in points:
        if p.ask_avg_premium_pct is None or p.bid_avg_premium_pct is None:
            continue
        v = round_trip_cost(100 + p.ask_avg_premium_pct, 100 + p.bid_avg_premium_pct)
        if v is not None:
            rt_series.append((p.timestamp_unix, v))

    response = SpreadResponse(
        window=window,
        points=decimate(points, 1500, lambda p: p.ask_premium_pct, lambda p: p.ask_avg_premium_pct,
                        lambda p: p.bid_premium_pct, lambda p: p.bid_avg_premium_pct),
        current_ask_premium_pct=prem[-1] if prem else None,
        current_ask_avg_premium_pct=last_ask_avg,
        current_ask_amount=next((p.ask_amount for p in reversed(points) if p.ask_amount is not None), None),
        current_ask_offers=next((p.ask_offers for p in reversed(points) if p.ask_offers is not None), None),
        current_bid_premium_pct=bprem[-1] if bprem else None,
        current_bid_avg_premium_pct=last_bid_avg,
        current_bid_amount=next((p.bid_amount for p in reversed(points) if p.bid_amount is not None), None),
        current_bid_offers=next((p.bid_offers for p in reversed(points) if p.bid_offers is not None), None),
        avg_bid_premium_pct=round(sum(bprem) / len(bprem), 2) if bprem else None,
        current_round_trip_pct=round_trip,
        avg_ask_premium_pct=round(sum(prem) / len(prem), 2) if prem else None,
        stats=series_stats([v for _t, v in rt_series], [t for t, _v in rt_series]),
        haveno_vol_7d_xmr=round(float(vol), 2) if vol is not None else None,
        samples=len(points),
    )
    _agg_cache_set(f'spread:{window}', response)
    return response


HAVENO_WINDOWS = {'30d': '30 days', '90d': '90 days', '180d': '180 days', '1y': '365 days', 'all': '3650 days'}
# Notre classification, pas un champ de Haveno. Reversible = l'acheteur peut
# recuperer ses fonds apres la liberation du Monero, ce que le vendeur facture.
# ACH_TRANSFER est reversible : NACHA laisse jusqu'a 60 jours pour contester un
# debit non autorise. SWIFT est definitif : un rappel exige l'accord du
# beneficiaire, la banque emettrice ne peut pas l'imposer.
# REVOLUT n'est classe ni d'un cote ni de l'autre : un virement entre comptes
# Revolut est definitif en principe, mais la banque accepte des contestations
# pour fraude. Plutot que d'affirmer l'un ou l'autre, on le laisse non classe.
REVERSIBLE_METHODS = {'PAYPAL', 'VENMO', 'CASH_APP', 'TRANSFERWISE_USD', 'TRANSFERWISE', 'WISE', 'ZELLE_REVERSIBLE', 'ACH_TRANSFER'}
IRREVERSIBLE_METHODS = {'PAY_BY_MAIL', 'US_POSTAL_MONEY_ORDER', 'CASH_DEPOSIT', 'ZELLE', 'F2F', 'MONEY_GRAM', 'WESTERN_UNION', 'SWIFT'}


def _reversible(method: str):
    if not method:
        return None
    if method in REVERSIBLE_METHODS:
        return True
    if method in IRREVERSIBLE_METHODS:
        return False
    return None


_last_book = None


def _with_age(book, stale=False):
    """Re-date a book before serving it.

    The age is recomputed on every request rather than stored, so a book held in
    cache or reserved after an upstream failure reports how old it really is.
    """
    if book is None or book.observed_at is None:
        return book
    return book.model_copy(update={
        'age_seconds': max(0, int(time.time()) - book.observed_at),
        'stale': stale,
    })


# Seuils du verdict. Ils sont ici, en clair, parce qu'un verdict dont personne ne
# peut auditer les seuils n'est pas une mesure mais une opinion. Ce sont les
# notres : rien dans le protocole Monero ne definit une part de pool « elevee ».
STATUS_THRESHOLDS = {
    'top_pool_watch': 33.0,   # un tiers des blocs : au-dela, un pool pese sur le consensus
    'top_pool_alert': 50.0,   # majorite : c'est la definition du risque des 51 %
    # La part cumulee des deux premiers pools, plutot que le coefficient de
    # Nakamoto : le coefficient est un entier qui ne dit ni 51 % ni 57 %, et
    # reste fige sur 2 pendant des mois alors que la part, elle, bouge.
    'top2_watch': 45.0,
    'top2_alert': 50.0,
    'reorg_depth_watch': 2,   # au-dela d'un bloc, les confirmations rapides deviennent fragiles
    'reorg_depth_alert': 5,
    'stale_tip_seconds': 1800,  # aucun bloc depuis 30 min : le noeud ou le reseau decroche
}
_LEVEL_RANK = {'ok': 0, 'watch': 1, 'alert': 2}


@app.get('/status', response_model=StatusResponse)
async def status():
    """One-line health verdict, with every threshold that produced it."""
    cached = _agg_cache_get('status', 30)
    if cached is not None:
        return cached
    # Le recalcul prend plus d'une seconde et le bandeau est en haut de page :
    # un verdict de moins de cinq minutes est servi tout de suite et rafraichi
    # en arriere-plan, comme pour /price.
    stale = _agg_cache_get('status', 300)
    if stale is not None:
        if not _compute_lock('status').locked():
            _in_background(_refresh_status())
        return stale
    return await _refresh_status()


async def _network_info_or_none():
    # Un noeud injoignable est precisement ce que le verdict doit signaler :
    # il ne doit pas faire tomber le verdict lui-meme.
    try:
        return await network_info()
    except HTTPException:
        return None


@_single_flight('status')
async def _refresh_status():
    cached = _agg_cache_get('status', 30)
    if cached is not None:
        return cached

    pools, stats, net = await asyncio.gather(
        pools_distribution('24h'), reorgs_stats(), _network_info_or_none())
    T = STATUS_THRESHOLDS
    signals = []

    def add(key, label, value, display, level, threshold, **extra):
        signals.append(StatusSignal(key=key, label=label, value=value,
                                    display=display, level=level, threshold=threshold, **extra))

    share = pools.top_pool_share or 0.0
    lvl = 'alert' if share >= T['top_pool_alert'] else 'watch' if share >= T['top_pool_watch'] else 'ok'
    add('top_pool', 'largest pool', round(share, 2), f'{share:.1f}%', lvl,
        f">= {T['top_pool_watch']}% watch, >= {T['top_pool_alert']}% alert",
        watch=T['top_pool_watch'], alert=T['top_pool_alert'])

    named = sorted((d.percentage for d in pools.distribution if d.pool != 'unknown'), reverse=True)
    top2 = round(sum(named[:2]), 2)
    lvl = 'alert' if top2 >= T['top2_alert'] else 'watch' if top2 >= T['top2_watch'] else 'ok'
    add('top2', 'two largest pools', top2, f'{top2:.1f}%', lvl,
        f">= {T['top2_watch']}% watch, >= {T['top2_alert']}% alert",
        watch=T['top2_watch'], alert=T['top2_alert'])

    w24 = next((w for w in stats.windows if w.window == '24h'), None)
    depth = (w24.max_depth or 0) if w24 else 0
    count = (w24.count or 0) if w24 else 0
    lvl = 'alert' if depth >= T['reorg_depth_alert'] else 'watch' if depth >= T['reorg_depth_watch'] else 'ok'
    add('reorgs', 'reorganisations, 24h', count,
        f'{count} · max depth {depth}' if count else 'none', lvl,
        f"depth >= {T['reorg_depth_watch']} watch, >= {T['reorg_depth_alert']} alert",
        watch=T['reorg_depth_watch'], alert=T['reorg_depth_alert'], max_depth=depth)

    age = net.last_block_age_seconds if net else None
    lvl = 'alert' if age is None or age >= T['stale_tip_seconds'] else 'ok'
    add('tip', 'last block', age, f'{age}s ago' if age is not None else 'node unreachable', lvl,
        f">= {T['stale_tip_seconds']}s alert", alert=T['stale_tip_seconds'])

    chain_sigs = [x for x in signals if x.key in ('reorgs', 'tip')]
    conc_sigs = [x for x in signals if x.key in ('top_pool', 'top2')]
    worst = lambda xs: max((x.level for x in xs), key=lambda l: _LEVEL_RANK[l])

    result = StatusResponse(
        level=worst(signals),
        chain=worst(chain_sigs),
        concentration=worst(conc_sigs),
        signals=signals,
        generated_unix=int(time.time()),
    )
    _agg_cache_set('status', result)
    return result


# Trois sources, par ordre de confiance : le projet lui-meme, l'Observer qui
# suit l'ecosysteme au jour le jour, et les publications GitHub qui sortent
# souvent avant l'annonce du site. Chaque source n'accepte que ses propres
# liens : un flux detourne ne doit pas pouvoir rediriger nos visiteurs.
#
# `cap` reserve des places a chacune. Sans quota, l'Observer prendrait tout.
# `max_bytes` borne le telechargement : son flux depasse vingt megaoctets,
# on n'en lit que le debut, ou se trouvent les articles les plus recents.
NEWS_SOURCES = [
    {'id': 'getmonero', 'kind': 'atom', 'cap': 4, 'max_bytes': 2_000_000,
     'url': 'https://www.getmonero.org/feed.xml',
     'prefix': 'https://www.getmonero.org/',
     'categories': {'releases', 'announcements'}},
    {'id': 'observer', 'kind': 'rss', 'cap': 5, 'max_bytes': 200_000,
     'url': 'https://monero.observer/feed.xml',
     'prefix': 'https://monero.observer/'},
    {'id': 'github', 'kind': 'atom', 'cap': 3, 'max_bytes': 1_000_000,
     'url': 'https://github.com/monero-project/monero/releases.atom',
     'prefix': 'https://github.com/monero-project/'},
]
NEWS_LIMIT = 10
# Le bandeau ne montre que la semaine ecoulee : un ruban qui defile donne
# l'impression du direct, une annonce d'il y a deux mois y ment.
NEWS_MAX_AGE = 7 * 86400
_last_news = None


async def _fetch_source(client, src):
    """Lit une source. Une panne chez l'une ne doit pas vider le bandeau."""
    try:
        headers = {'User-Agent': 'monerometrics/1.0', 'Range': f"bytes=0-{src['max_bytes']}"}
        # Certains serveurs ignorent Range : on coupe la lecture nous-memes.
        buf = bytearray()
        async with client.stream('GET', src['url'], headers=headers) as r:
            if r.status_code not in (200, 206):
                raise ValueError(f'status {r.status_code}')
            async for chunk in r.aiter_bytes():
                buf += chunk
                if len(buf) >= src['max_bytes']:
                    break
        raw = bytes(buf[:src['max_bytes']])
        if src['kind'] == 'rss':
            return newsfeed.parse_rss(raw.decode('utf-8', 'ignore'), src['prefix'])
        return newsfeed.parse_atom(ElementTree.fromstring(raw), src['prefix'], src.get('categories'))
    except Exception as e:
        log.warning(f"news source {src['id']} failed: {e}")
        return []


@app.get('/news', response_model=NewsResponse)
async def news():
    """Monero news: the project's own announcements, Monero Observer, GitHub releases."""
    global _last_news
    cached = _agg_cache_get('news', 1800)
    if cached is not None:
        return cached

    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as client:
        fetched = await asyncio.gather(*(_fetch_source(client, src) for src in NEWS_SOURCES))
    groups = [(src['id'], items) for src, items in zip(NEWS_SOURCES, fetched, strict=True)]

    if not any(items for _id, items in groups):
        # Une coupure passagere ne doit pas faire disparaitre le bandeau.
        if _last_news is not None:
            return _last_news.model_copy(update={'stale': True})
        return NewsResponse()

    now = int(time.time())
    groups = [(source, newsfeed.within(items, now, NEWS_MAX_AGE)) for source, items in groups]
    merged = newsfeed.merge(groups, NEWS_LIMIT, {src['id']: src['cap'] for src in NEWS_SOURCES})
    result = NewsResponse(items=[NewsItem(**m) for m in merged], fetched_unix=now)
    # Le resultat est mis en cache meme vide : une semaine sans publication est
    # une reponse valable, et sans cela on reinterrogerait les trois flux a
    # chaque visite.
    _agg_cache_set('news', result)
    if result.items:
        _last_news = result
    return result


async def _book_from_worker():
    """Dernier carnet releve par le worker, qui lit notre propre noeud Haveno
    quand haveno.markets est en panne. Ignore s'il a plus de 20 minutes."""
    try:
        async with get_pool().acquire() as conn:
            row = await conn.fetchval("""
                SELECT haveno_book FROM price_snapshots
                WHERE haveno_book IS NOT NULL AND observed_at > NOW() - INTERVAL '20 minutes'
                ORDER BY observed_at DESC LIMIT 1""")
        return json.loads(row) if isinstance(row, str) else row
    except Exception as e:
        log.warning(f'haveno book from worker failed: {e}')
    return None


async def _haveno_alert():
    """Alerte reseau Haveno relevee par le worker dans les 30 dernieres minutes."""
    try:
        async with get_pool().acquire() as conn:
            return await conn.fetchval("""
                SELECT haveno_alert FROM price_snapshots
                WHERE observed_at > NOW() - INTERVAL '30 minutes'
                ORDER BY observed_at DESC LIMIT 1""")
    except Exception as e:
        log.warning(f'haveno alert from worker failed: {e}')
    return None


@app.get('/haveno/book', response_model=OrderBookResponse)
async def haveno_book():
    """The live Haveno order book for XMR/USD, both sides, priced against spot."""
    global _last_book
    cached = _agg_cache_get('book', 30)
    if cached is not None:
        return _with_age(cached)

    official = await _spot_usd()
    rows_by_side = {'asks': [], 'bids': []}
    async with httpx.AsyncClient(timeout=HAVENO_TIMEOUT) as client:
        try:
            r = await client.get('https://haveno.markets/api/v1/depth/XMR_USD',
                                 params={'network': 'reto', 'level': 2})
            r.raise_for_status()
            d = r.json()
            for k in rows_by_side:
                rows_by_side[k] = [x for x in (d.get(k) or []) if x.get('price') and x.get('amount')]
        except Exception as e:
            log.warning(f'haveno book failed: {e!r}')
            d = await _book_from_worker()
            if d is not None:
                for k in rows_by_side:
                    rows_by_side[k] = [x for x in (d.get(k) or []) if x.get('price') and x.get('amount')]
        if not rows_by_side['asks'] and not rows_by_side['bids']:
            # Une coupure passagere en amont ne doit pas vider le panneau : on ressert
            # le dernier carnet connu plutot qu'un carnet vide.
            halt = await _haveno_alert()
            if _last_book is not None:
                return _with_age(_last_book, stale=True).model_copy(update={'halt_notice': halt})
            return OrderBookResponse(halt_notice=halt, pair='XMR_USD', official_usd=round(official, 2) if official else None)
    if not rows_by_side['asks'] and not rows_by_side['bids'] and _last_book is not None:
        return _with_age(_last_book, stale=True)

    def build(rows, ascending):
        grouped = {}
        for x in rows:
            price = round(float(x['price']), 2)
            g = grouped.setdefault(price, {'amount': 0.0, 'offers': 0, 'methods': set()})
            g['amount'] += float(x['amount'])
            g['offers'] += 1
            if x.get('payment_method'):
                g['methods'].add(x['payment_method'])
        levels = []
        running = 0.0
        for price in sorted(grouped, reverse=not ascending):
            g = grouped[price]
            running += g['amount']
            methods = sorted(g['methods'])
            flags = [_reversible(m) for m in methods]
            levels.append(BookLevel(
                price=price,
                premium_pct=round((price / official - 1) * 100, 2) if official else None,
                amount=round(g['amount'], 4),
                cumulative=round(running, 4),
                offers=g['offers'],
                payment_methods=methods,
                reversible=True if any(f is True for f in flags) else (False if flags and all(f is False for f in flags) else None),
            ))
        return levels

    asks = build(rows_by_side['asks'], True)
    bids = build(rows_by_side['bids'], False)

    def wavg(levels):
        total = sum(l.amount for l in levels)
        if not total:
            return None, None
        return round(sum(l.price * l.amount for l in levels) / total, 2), round(total, 4)

    ask_avg, ask_amount = wavg(asks)
    bid_avg, bid_amount = wavg(bids)
    result = OrderBookResponse(
        pair='XMR_USD',
        observed_at=int(time.time()),
        age_seconds=0,
        official_usd=round(official, 2) if official else None,
        asks=asks,
        bids=bids,
        ask_amount=ask_amount,
        bid_amount=bid_amount,
        ask_offers=sum(l.offers for l in asks),
        bid_offers=sum(l.offers for l in bids),
        ask_avg_premium_pct=round((ask_avg / official - 1) * 100, 2) if official and ask_avg else None,
        bid_avg_premium_pct=round((bid_avg / official - 1) * 100, 2) if official and bid_avg else None,
        round_trip_cost_pct=round_trip_cost(ask_avg, bid_avg),
    )
    _agg_cache_set('book', result)
    _last_book = result
    return result


@app.get('/haveno/methods', response_model=HavenoMethodsResponse)
async def haveno_methods(window: str=Query('180d', pattern='^(30d|90d|180d|1y|all)$'),
                         currency: str=Query('USD', pattern='^(USD|EUR)$')):
    """Executed Haveno trades grouped by payment method, priced against centralized spot."""
    cached = _agg_cache_get(f'hvmethods:{window}:{currency}', 900)
    if cached is not None:
        return cached
    interval = HAVENO_WINDOWS[window]
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(f"""
                SELECT t.payment_method,
                       count(*)::int AS trades,
                       sum(t.rel_vol) AS volume_xmr,
                       sum(t.base_vol) AS volume_fiat,
                       avg(t.price / s.price - 1) * 100 AS avg_premium,
                       percentile_cont(0.5) WITHIN GROUP (ORDER BY t.price / s.price - 1) * 100 AS median_premium,
                       stddev(t.price / s.price - 1) * 100 AS stddev_premium
                FROM haveno_trades t
                JOIN spot_daily s ON s.day = t.traded_at::date AND s.currency = t.currency
                WHERE t.currency = $1
                  AND t.traded_at >= NOW() - INTERVAL '{interval}'
                GROUP BY t.payment_method
                HAVING count(*) >= 3
                ORDER BY avg(t.price / s.price - 1) DESC
            """, currency)
            src = await conn.fetchval('SELECT source FROM spot_daily WHERE currency = $1 ORDER BY day DESC LIMIT 1', currency)
    except asyncpg.exceptions.UndefinedTableError:
        return HavenoMethodsResponse(window=window, currency=currency)
    methods = [HavenoMethod(
        payment_method=r['payment_method'] or 'UNKNOWN',
        trades=r['trades'],
        volume_xmr=round(float(r['volume_xmr']), 2) if r['volume_xmr'] is not None else None,
        volume_fiat=round(float(r['volume_fiat']), 2) if r['volume_fiat'] is not None else None,
        avg_premium_pct=round(float(r['avg_premium']), 2) if r['avg_premium'] is not None else None,
        median_premium_pct=round(float(r['median_premium']), 2) if r['median_premium'] is not None else None,
        stddev_premium_pct=round(float(r['stddev_premium']), 2) if r['stddev_premium'] is not None else None,
        reversible=_reversible(r['payment_method']),
    ) for r in rows]
    response = HavenoMethodsResponse(window=window, currency=currency, methods=methods,
                                     trades_total=sum(m.trades for m in methods), spot_source=src)
    _agg_cache_set(f'hvmethods:{window}:{currency}', response)
    return response


@app.get('/haveno/liquidity', response_model=HavenoLiquidityResponse)
async def haveno_liquidity(window: str=Query('90d', pattern='^(24h|7d|30d|90d|1y|all)$'),
                           currency: str=Query('USD', pattern='^(USD|EUR|AUD|GBP)$')):
    """Resting liquidity and open offer count on Haveno over time."""
    cached = _agg_cache_get(f'hvliq:{window}:{currency}', 600)
    if cached is not None:
        return cached
    interval = {'24h': '24 hours', '7d': '7 days', '30d': '30 days',
                '90d': '90 days', '1y': '365 days', 'all': '3650 days'}[window]
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch(f"""
                SELECT EXTRACT(EPOCH FROM period_start)::bigint AS timestamp_unix,
                       max_liquidity, max_offers
                FROM haveno_liquidity
                WHERE currency = $1 AND period_start >= NOW() - INTERVAL '{interval}'
                ORDER BY period_start
            """, currency)
    except asyncpg.exceptions.UndefinedTableError:
        return HavenoLiquidityResponse(window=window, currency=currency)
    points = [HavenoLiquidityPoint(
        timestamp_unix=r['timestamp_unix'],
        max_liquidity=float(r['max_liquidity']) if r['max_liquidity'] is not None else None,
        max_offers=r['max_offers'],
    ) for r in rows]
    total = len(points)
    response = HavenoLiquidityResponse(
        window=window, currency=currency, points=decimate(points, 1500, lambda p: p.max_liquidity),
        current_liquidity=points[-1].max_liquidity if points else None,
        current_offers=points[-1].max_offers if points else None,
        stats=series_stats([p.max_liquidity for p in points],
                            [p.timestamp_unix for p in points]),
        samples=total)
    _agg_cache_set(f'hvliq:{window}:{currency}', response)
    return response


@app.get('/haveno/trades', response_model=HavenoTradesResponse)
async def haveno_trades(limit: int=Query(100, ge=1, le=1000),
                        currency: str=Query('USD', pattern='^(USD|EUR|AUD|GBP)$')):
    """Recent executed Haveno trades with their payment method."""
    pool = get_pool()
    try:
        async with pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT EXTRACT(EPOCH FROM t.traded_at)::bigint AS timestamp_unix,
                       t.price, t.payment_method, t.base_vol, t.rel_vol,
                       CASE WHEN s.price IS NOT NULL THEN (t.price / s.price - 1) * 100 END AS premium
                FROM haveno_trades t
                LEFT JOIN spot_daily s ON s.day = t.traded_at::date AND s.currency = t.currency
                WHERE t.currency = $1
                ORDER BY t.traded_at DESC
                LIMIT $2
            """, currency, limit)
    except asyncpg.exceptions.UndefinedTableError:
        return HavenoTradesResponse(currency=currency)
    trades = [HavenoTrade(
        timestamp_unix=r['timestamp_unix'], price=float(r['price']),
        payment_method=r['payment_method'],
        base_vol=float(r['base_vol']) if r['base_vol'] is not None else None,
        volume_fiat=float(r['base_vol']) if r['base_vol'] is not None else None,
        volume_xmr=float(r['rel_vol']) if r['rel_vol'] is not None else None,
        premium_pct=round(float(r['premium']), 2) if r['premium'] is not None else None,
    ) for r in rows]
    return HavenoTradesResponse(currency=currency, count=len(trades), trades=trades)

@app.get('/pools/latency', response_model=PoolLatencyResponse)
async def pools_latency(window: str=Query('7d', pattern='^(24h|48h|7d|30d)$')):
    """How long each pool takes to publicly claim a block it mined.

    Pools report their own hashrate share from these announcements. A pool that
    announces late looks smaller than it is over a short window; this says by
    how much. Resolution is bounded by our own polling interval.
    """
    cached = _agg_cache_get(f'poollat:{window}', 300)
    if cached is not None:
        return cached
    interval_map = {'24h': '24 hours', '48h': '48 hours', '7d': '7 days', '30d': '30 days'}
    interval = interval_map[window]
    pool_obj = get_pool()
    async with pool_obj.acquire() as conn:
        rows = await conn.fetch(f"""
            -- L'horodatage d'un bloc est choisi par le mineur et peut devancer
            -- l'horloge reelle : on borne a zero plutot que d'afficher une
            -- latence negative.
            SELECT miner_pool AS pool,
                   COUNT(*) AS blocks,
                   percentile_cont(0.5) WITHIN GROUP (
                       ORDER BY GREATEST(0, EXTRACT(EPOCH FROM (pool_attributed_at - timestamp_human)))) AS median_s,
                   percentile_cont(0.9) WITHIN GROUP (
                       ORDER BY GREATEST(0, EXTRACT(EPOCH FROM (pool_attributed_at - timestamp_human)))) AS p90_s
            FROM blocks
            WHERE is_canonical = true
              AND pool_source = 'pool_api'
              AND pool_attributed_at IS NOT NULL
              AND miner_pool IS NOT NULL
              AND miner_pool <> 'unknown'
              AND timestamp_human >= NOW() - INTERVAL '{interval}'
            GROUP BY miner_pool
            HAVING COUNT(*) >= 5
            ORDER BY median_s
            """)
    result = PoolLatencyResponse(
        window=window,
        resolution_seconds=POOL_INDEX_REFRESH_SECONDS,
        pools=[PoolLatency(pool=r['pool'], blocks=r['blocks'],
                           median_seconds=round(float(r['median_s'] or 0), 1),
                           p90_seconds=round(float(r['p90_s'] or 0), 1)) for r in rows],
    )
    _agg_cache_set(f'poollat:{window}', result)
    return result


@app.get('/pools/sources', response_model=PoolSourcesResponse)
async def pools_sources():
    cached = _agg_cache_get('pools:sources', 60)
    if cached is not None:
        return cached
    pool_obj = get_pool()
    async with pool_obj.acquire() as conn:
        try:
            rows = await conn.fetch('SELECT pool, url, ok, blocks, checked_at FROM pool_sources ORDER BY blocks DESC, pool')
        except asyncpg.exceptions.UndefinedTableError:
            rows = []
    result = PoolSourcesResponse(sources=[PoolSource(pool=r['pool'], url=r['url'], ok=r['ok'], blocks=r['blocks'], checked_at=r['checked_at'].isoformat() if r['checked_at'] else None) for r in rows])
    _agg_cache_set('pools:sources', result)
    return result

# `all` ne filtre pas : les orphelins ne se retrouvent pas apres coup, un bloc
# ecarte disparait des explorateurs. Notre releve commence donc le jour ou
# l'indexeur a commence a tourner, et cette option montre tout ce qu'on a.
ORPHAN_WINDOWS = {'24h': '24 hours', '48h': '48 hours', '7d': '7 days', '30d': '30 days',
                  '90d': '90 days', '180d': '180 days', '1y': '365 days', 'all': None}


@app.get('/orphans/recent', response_model=OrphansResponse)
async def orphans_recent(window: str=Query('30d', pattern='^(24h|48h|7d|30d|90d|180d|1y|all)$'),
                         limit: int=Query(500, ge=1, le=500)):
    """Orphan blocks over a time window, newest first.

    A window rather than a fixed count: how many orphans appeared in a week is
    a fact about the network, while the last twenty of them covers a period
    that changes with the network's own behaviour.
    """
    interval = ORPHAN_WINDOWS[window]
    since = f"AND o.timestamp_human >= NOW() - INTERVAL '{interval}'" if interval else ''
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(f"""
            SELECT o.height, o.hash AS orphan_hash, c.hash AS canonical_hash,
                   o.timestamp_human, o.miner_pool, o.pool_source, o.merge_mining, o.tx_count
            FROM blocks o
            LEFT JOIN blocks c ON c.height = o.height AND c.is_canonical = true
            WHERE o.is_canonical = false
              {since}
            ORDER BY o.height DESC
            LIMIT $1
            """, limit)
    orphans = [OrphanBlock(**dict(r)) for r in rows]
    return OrphansResponse(count=len(orphans), orphans=orphans, window=window)
MONEROD_RPC_URL = os.getenv('MONEROD_RPC_URL', 'http://monerod:18081')

def _load_pool_proofs() -> dict:
    """Public proof inputs (address + view key) per pool, so a reader can
    re-verify a proven block without trusting us. Optional: absent file is fine."""
    path = os.getenv('POOL_PROOFS_FILE', os.path.join(os.path.dirname(__file__), 'pool_proofs.json'))
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}

_POOL_PROOFS = _load_pool_proofs()

async def monerod_get_info():
    async with httpx.AsyncClient(timeout=5.0) as client:
        response = await client.get(f'{MONEROD_RPC_URL}/get_info')
        response.raise_for_status()
        return response.json()
# Duree de la fenetre, et taille d'une tranche en secondes. Les tranches visent
# 250 a 370 points par fenetre : assez pour qu'un zoom revele quelque chose,
# assez peu pour qu'une reponse reste sous la dizaine de kilo-octets compressee.
# Une tranche plus fine que l'intervalle entre deux blocs, deux minutes, ne
# produirait que du bruit et des trous.
WINDOW_CONFIG = {
    '1h': ('1 hour', 60),            # 60 points
    '24h': ('24 hours', 300),        # 288
    '7d': ('7 days', 1800),          # 336
    '30d': ('30 days', 7200),        # 360
    '90d': ('90 days', 21600),       # 360
    '1y': ('365 days', 'day'),       # 365
    '5y': ('1825 days', 'day'),      # 1826
}


# Tranches possibles, de la minute a la semaine.
BUCKET_LADDER = [60, 300, 900, 1800, 3600, 7200, 21600, 43200, 86400, 172800, 259200, 604800]


def _adaptive_step(span_seconds: float, target: int = 320) -> int:
    """Tranche qui rend environ `target` points pour la duree reellement
    couverte par les donnees.

    Une serie jeune ne remplit pas une fenetre de cinq ans : decouper par
    semaine ne lui laisse alors qu'une dizaine de points, quelle que soit la
    finesse des mesures sous-jacentes. En partant de l'etendue disponible
    plutot que de la fenetre demandee, la courbe garde sa densite et s'affine
    d'elle-meme a mesure que l'historique s'allonge.
    """
    if span_seconds <= 0:
        return BUCKET_LADDER[0]
    # La tranche retenue est celle qui approche le mieux la cible, et non la
    # premiere au-dessus : arrondir systematiquement vers le haut ferait perdre
    # la moitie des points des que l'etendue tombe entre deux echelons.
    return min(BUCKET_LADDER, key=lambda step: abs(span_seconds / step - target))


def _bucket(column: str, step) -> str:
    """Tranche alignee sur une duree fixe, ou sur une unite du calendrier.

    Passer par l'epoch autorise des pas que `date_trunc` ne connait pas, cinq
    minutes ou deux heures, et c'est ce dont les fenetres courtes ont besoin.
    Mais cette expression se calcule ligne a ligne : sur un an ou cinq ans, ou
    la requete balaie des centaines de milliers de blocs, elle coute assez pour
    depasser le delai d'execution. Ces fenetres-la reprennent donc `date_trunc`,
    qui donne de toute facon la bonne densite a l'echelle du jour ou de la
    semaine."""
    if isinstance(step, str):
        return f"date_trunc('{step}', {column})"
    return f"to_timestamp(floor(extract(epoch from {column}) / {step}) * {step})"
WINDOW_REGEX = '^(1h|24h|7d|30d|90d|1y|5y)$'

@app.get('/network/info', response_model=NetworkInfoResponse)
async def network_info():
    import time
    now = time.time()
    if _network_info_cache['data'] and now - _network_info_cache['timestamp'] < 60:
        return _network_info_cache['data']
    try:
        info = await monerod_get_info()
    except Exception as e:
        log.warning(f'monerod /get_info failed: {e}, returning cached if any')
        if _network_info_cache['data']:
            return _network_info_cache['data']
        raise HTTPException(503, 'monerod unreachable') from None
    mempool_count = int(info.get('tx_pool_size', 0) or 0)
    wide = info.get('wide_difficulty')
    try:
        difficulty = int(str(wide), 16) if wide else int(info.get('difficulty', 0) or 0)
    except (ValueError, TypeError):
        difficulty = int(info.get('difficulty', 0) or 0)
    hashrate = difficulty // 120 if difficulty else None
    height = info.get('height', 0)
    target = info.get('target_height', 0) or height
    sync_pct = height / target * 100 if target else 0.0
    # L'age du dernier bloc vient du noeud : lu dans notre base, il mesurait
    # aussi le retard de notre indexeur, et un worker arrete faisait annoncer
    # un reseau decroche. La base ne sert que de secours.
    last_block_age = None
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.post(f'{MONEROD_RPC_URL}/json_rpc', json={
                'jsonrpc': '2.0', 'id': '0', 'method': 'get_last_block_header'})
            ts = ((r.json().get('result') or {}).get('block_header') or {}).get('timestamp')
        if ts:
            last_block_age = int(time.time()) - int(ts)
    except Exception as e:
        log.warning(f'monerod get_last_block_header failed: {e}')
    if last_block_age is None:
        async with get_pool().acquire() as conn:
            ts = await conn.fetchval('SELECT timestamp_unix FROM blocks WHERE is_canonical = true ORDER BY height DESC LIMIT 1')
        if ts:
            last_block_age = int(time.time()) - ts
    # Le noeud compte les blocs, genese comprise : le dernier est a `height` - 1.
    response = NetworkInfoResponse(block_height=max(height - 1, 0), block_hash=info.get('top_block_hash', ''), target_height=max(target - 1, 0), sync_pct=round(sync_pct, 2), synced=info.get('synchronized', False), difficulty=str(difficulty), mempool_tx_count=mempool_count, network_hashrate_h_s=hashrate, last_block_age_seconds=last_block_age)
    _network_info_cache['data'] = response
    _network_info_cache['timestamp'] = now
    return response

HASHRATE_PER_BLOCK = {'1h', '24h'}

@app.get('/network/hashrate', response_model=HashrateResponse)
async def network_hashrate(window: str=Query('30d', pattern=WINDOW_REGEX)):
    return await _serve(f'hashrate:{window}', _series_ttl(window), lambda: _hashrate(window))


async def _hashrate(window: str) -> HashrateResponse:
    interval, step = WINDOW_CONFIG[window]
    bucket_size = step if isinstance(step, str) else f'{step} seconds'
    # Sur une heure ou un jour, une tranche fixe laisse des trous (un bloc toutes
    # les deux minutes en moyenne) : chaque bloc devient son propre point.
    per_block = window in HASHRATE_PER_BLOCK
    if per_block:
        bucket_size = 'block'
    async with get_pool().acquire() as conn:
        rows = await conn.fetch(f"""
            SELECT {'timestamp_human' if per_block else _bucket('timestamp_human', step)} AS bucket,
                   (AVG(difficulty) / 120)::bigint AS hashrate_h_s
            FROM blocks
            WHERE is_canonical = true
              AND timestamp_unix > 0
              AND timestamp_human >= NOW() - INTERVAL '{interval}'
            GROUP BY bucket
            """, timeout=LONG_QUERY)
    # Sans ORDER BY, Postgres agrege par hachage au lieu de trier 1,3 million de
    # lignes pour en rendre 262 : deux fois plus rapide sur cinq ans. Le tri se
    # fait ici, sur les points rendus.
    rows = sorted(rows, key=lambda r: r['bucket'])
    points = [HashratePoint(bucket=r['bucket'], hashrate_h_s=r['hashrate_h_s'] or 0) for r in rows]
    return HashrateResponse(
        window=window, bucket_size=bucket_size, points=points,
        stats=series_stats([p.hashrate_h_s for p in points],
                           [int(p.bucket.timestamp()) for p in points]))

# Au-dela de trente jours, un point par bloc ferait remonter des centaines de
# milliers de lignes pour un graphique qui n'en affiche que quelques centaines :
# on agrege en SQL, par tranche.
BLOCKTIME_PER_BLOCK = {'1h', '24h', '7d', '30d'}


@app.get('/network/blocktime', response_model=BlocktimeResponse)
async def network_blocktime(window: str=Query('24h', pattern=WINDOW_REGEX)):
    return await _serve(f'blocktime:{window}', _series_ttl(window), lambda: _blocktime(window))


async def _blocktime(window: str) -> BlocktimeResponse:
    interval, step = WINDOW_CONFIG[window]
    pool = get_pool()
    async with pool.acquire() as conn:
        # Moyenne tiree de l'etendue, pas des ecarts filtres : les horodatages
        # sont choisis par les mineurs, et ecarter les ecarts negatifs en gardant
        # les grands gonflait la moyenne. L'etendue divisee par le nombre
        # d'intervalles, elle, ne depend pas de l'ordre des horodatages.
        span = await conn.fetchrow(f"""
            SELECT COUNT(*) AS n, MIN(timestamp_unix) AS t0, MAX(timestamp_unix) AS t1
            FROM blocks
            WHERE is_canonical = true AND timestamp_human >= NOW() - INTERVAL '{interval}'
            """, timeout=LONG_QUERY)
        n = span['n'] or 0
        avg = (span['t1'] - span['t0']) / (n - 1) if n > 1 else 0.0
        if window in BLOCKTIME_PER_BLOCK:
            rows = await conn.fetch(f"""
                WITH ordered AS (
                    SELECT height, timestamp_unix,
                           timestamp_unix - LAG(timestamp_unix) OVER (ORDER BY height) AS delta
                    FROM blocks
                    WHERE is_canonical = true AND timestamp_human >= NOW() - INTERVAL '{interval}'
                )
                SELECT height, timestamp_unix, delta AS delta_seconds
                FROM ordered WHERE delta IS NOT NULL ORDER BY height
                """)
            deltas = sorted(r['delta_seconds'] for r in rows)
            median = deltas[len(deltas) // 2] if deltas else 0
            # Le graphique ne montre que les ecarts plausibles ; la moyenne et la
            # mediane, elles, portent sur tous.
            points = [BlocktimePoint(**dict(r)) for r in rows if 0 <= r['delta_seconds'] <= 3600]
            low = min((p.delta_seconds for p in points), default=None)
            high = max((p.delta_seconds for p in points), default=None)
            points = decimate(points, 1500, lambda p: p.delta_seconds)
            bucket_size = 'block'
        else:
            rows = await conn.fetch(f"""
                SELECT {_bucket('timestamp_human', step)} AS bucket,
                       MIN(timestamp_unix) AS t0, MAX(timestamp_unix) AS t1, COUNT(*) AS n
                FROM blocks
                WHERE is_canonical = true AND timestamp_human >= NOW() - INTERVAL '{interval}'
                GROUP BY bucket
                """, timeout=LONG_QUERY)
            rows = sorted((r for r in rows if r['n'] > 1), key=lambda r: r['bucket'])
            points = [BlocktimePoint(timestamp_unix=int(r['bucket'].timestamp()),
                                     delta_seconds=round((r['t1'] - r['t0']) / (r['n'] - 1)))
                      for r in rows]
            # La mediane porte sur les intervalles, pas sur les moyennes par jour,
            # qui rendaient 120 s la ou un bloc sur deux arrive en moins de 80.
            # On compte les intervalles par duree : les trier un a un demandait
            # dix-sept secondes sur cinq ans. L'ordre des horodatages remplace
            # celui des hauteurs, qui obligerait a relire toute la table ; l'ecart
            # mesure est d'une seconde au plus.
            histogram = await conn.fetch(f"""
                SELECT delta, COUNT(*) AS n FROM (
                    SELECT timestamp_unix - LAG(timestamp_unix) OVER (ORDER BY timestamp_human) AS delta
                    FROM blocks
                    WHERE is_canonical = true AND timestamp_human >= NOW() - INTERVAL '{interval}'
                ) d WHERE delta IS NOT NULL GROUP BY delta
                """, timeout=LONG_QUERY)
            median = histogram_median((r['delta'], r['n']) for r in histogram)
            low = min((r['delta'] for r in histogram), default=None)
            high = max((r['delta'] for r in histogram), default=None)
            bucket_size = step if isinstance(step, str) else f'{step} seconds'
    return BlocktimeResponse(window=window, avg_delta=round(avg, 2), median_delta=median,
                             min_delta=low, max_delta=high, bucket_size=bucket_size, points=points)

# Le noeud venait de demarrer : ses premiers releves disent zero transaction,
# ce qui n'est pas une mesure du reseau.
MEMPOOL_SINCE = "TIMESTAMPTZ '2026-07-19 01:06:00+00'"


@app.get('/network/mempool', response_model=MempoolResponse)
async def network_mempool(window: str=Query('24h', pattern=WINDOW_REGEX)):
    return await _serve(f'mempool:{window}', _series_ttl(window), lambda: _mempool(window))


async def _mempool(window: str) -> MempoolResponse:
    interval, step = WINDOW_CONFIG[window]
    since = f"observed_at >= GREATEST(NOW() - INTERVAL '{interval}', {MEMPOOL_SINCE})"
    async with get_pool().acquire() as conn:
        # Les instantanes de mempool ne remontent qu'a juillet 2026 : sur les
        # longues fenetres, c'est l'etendue des donnees qui doit decider de la
        # tranche, pas la fenetre demandee.
        span = await conn.fetchval(
            f"SELECT extract(epoch from (MAX(observed_at) - MIN(observed_at)))"
            f" FROM mempool_snapshots WHERE {since}", timeout=LONG_QUERY)
        step = _adaptive_step(float(span or 0))
        rows = await conn.fetch(f"""
            SELECT {_bucket('observed_at', step)} AS bucket, AVG(tx_count)::int AS tx_count,
                   MIN(tx_count) AS tx_min, MAX(tx_count) AS tx_max
            FROM mempool_snapshots WHERE {since}
            GROUP BY bucket
            """, timeout=LONG_QUERY)
        current = await conn.fetchval('SELECT tx_count FROM mempool_snapshots ORDER BY observed_at DESC LIMIT 1')
    rows = sorted(rows, key=lambda r: r['bucket'])
    points = [MempoolPoint(bucket=r['bucket'], tx_count=r['tx_count'] or 0, tx_min=r['tx_min'], tx_max=r['tx_max'])
              for r in rows]
    stats = series_stats([p.tx_count for p in points], [int(p.bucket.timestamp()) for p in points], current=current)
    if stats:
        # Les extremes sont ceux des releves : ceux des moyennes contredisaient
        # les points (287 contre 323 sur la meme journee).
        stats = stats.model_copy(update={'minimum': min(r['tx_min'] for r in rows), 'maximum': max(r['tx_max'] for r in rows)})
    return MempoolResponse(
        window=window, bucket_size=(step if isinstance(step, str) else f'{step} seconds'), current=current or 0, points=points, stats=stats)

@app.get('/network/emission', response_model=EmissionResponse)
async def network_emission(window: str=Query('30d', pattern=WINDOW_REGEX)):
    return await _serve(f'emission:{window}', _series_ttl(window), lambda: _emission(window))


async def _emission(window: str) -> EmissionResponse:
    interval, step = WINDOW_CONFIG[window]
    async with get_pool().acquire() as conn:
        rows = await conn.fetch(f"""
            SELECT {_bucket('timestamp_human', step)} AS bucket,
                   AVG(reward_xmr)::numeric(20,12)::text AS avg_reward_xmr,
                   COUNT(*) AS blocks
            FROM blocks
            WHERE is_canonical = true
              AND timestamp_human >= NOW() - INTERVAL '{interval}'
            GROUP BY bucket
            """, timeout=LONG_QUERY)
    rows = sorted(rows, key=lambda r: r['bucket'])
    points = [EmissionPoint(bucket=r['bucket'], avg_reward_xmr=r['avg_reward_xmr'] or '0', blocks=r['blocks']) for r in rows]
    return EmissionResponse(window=window, bucket_size=(step if isinstance(step, str) else f'{step} seconds'), points=points)

@app.get('/chain/fork-window', response_model=ForkWindowResponse)
async def chain_fork_window(limit: int=Query(250, ge=10, le=1000), to: int | None=Query(None, ge=0)):
    pool = get_pool()
    async with pool.acquire() as conn:
        tip = await conn.fetchval('SELECT MAX(height) FROM blocks WHERE is_canonical = true')
        if not tip:
            return ForkWindowResponse(tip_height=0, blocks_count=0, reorgs_count=0, blocks=[])
        top = tip if to is None else min(to, tip)
        bottom = max(0, top - limit)
        reorg_rows = await conn.fetch('\n            SELECT fork_point_height FROM reorgs_detected\n            WHERE fork_point_height BETWEEN $1 AND $2\n            ', bottom, top)
        fork_heights = {r['fork_point_height'] for r in reorg_rows}
        rows = await conn.fetch('\n            SELECT height, hash, prev_hash, is_canonical,\n                   miner_pool, pool_source, merge_mining, timestamp_unix, tx_count\n            FROM blocks\n            WHERE height BETWEEN $1 AND $2\n            ORDER BY height DESC, is_canonical DESC\n            ', bottom, top)
    blocks = []
    for r in rows:
        d = dict(r)
        d['is_fork_point'] = d['height'] in fork_heights
        blocks.append(ForkBlock(**d))
    return ForkWindowResponse(tip_height=tip, blocks_count=len(blocks), reorgs_count=len(fork_heights), blocks=blocks)


# --- Alertes : lecture, RSS, webhooks -----------------------------------------
# Les alertes sont ecrites par le worker (apps/worker/alerts.py). Une inscription
# rend un secret (pour verifier la signature HMAC des envois) et un jeton de
# suppression ; seul le hachage du jeton est garde.

import alertsfeed
import hashlib
import secrets as _secrets
import socket
import uuid
from datetime import datetime
from pydantic import BaseModel as _BaseModel, Field as _Field

ALERT_WEBHOOK_CAP = int(os.getenv('ALERT_WEBHOOK_CAP', '500'))


class WebhookCreate(_BaseModel):
    url: str = _Field(..., max_length=512, description='https URL, port 443, public address')
    kinds: list[str] = _Field(default_factory=lambda: list(alertsfeed.KINDS),
                              description='Subset of reorg, orphans, pool_share, nakamoto, research')


async def _alerts_rows(kind, limit):
    async with get_pool().acquire() as conn:
        try:
            return await conn.fetch(
                'SELECT id, created_at, kind, severity, title, body, data FROM alerts '
                'WHERE ($1::text IS NULL OR kind = $1) ORDER BY id DESC LIMIT $2', kind, limit)
        except asyncpg.UndefinedTableError:
            return []


class AlertItem(_BaseModel):
    id: int
    created_at: datetime
    kind: str
    severity: str
    title: str
    body: str
    data: dict


class AlertsResponse(_BaseModel):
    count: int
    kinds: list[str]
    alerts: list[AlertItem]


class WebhookCreated(_BaseModel):
    id: str
    kinds: list[str]
    secret: str
    delete_token: str
    signature: str


@app.get('/alerts', response_model=AlertsResponse)
async def alerts_list(kind: str | None = Query(None, pattern='^(reorg|orphans|pool_share|nakamoto|research)$'),
                      limit: int = Query(50, ge=1, le=200)):
    """Latest reorg, orphan-rate, pool-share, Nakamoto and research-watch alerts."""
    rows = await _alerts_rows(kind, limit)
    return {'count': len(rows), 'kinds': list(alertsfeed.KINDS), 'alerts': [
        {'id': r['id'], 'created_at': r['created_at'], 'kind': r['kind'], 'severity': r['severity'],
         'title': r['title'], 'body': r['body'],
         'data': json.loads(r['data']) if isinstance(r['data'], str) else r['data']} for r in rows]}


@app.get('/alerts/rss', response_model=None)
async def alerts_rss(kind: str | None = Query(None, pattern='^(reorg|orphans|pool_share|nakamoto|research)$')):
    """The same alerts as an RSS 2.0 feed."""
    rows = await _alerts_rows(kind, 50)
    self_url = 'https://api.monerometrics.net/alerts/rss' + (f'?kind={kind}' if kind else '')
    return Response(content=alertsfeed.rss([dict(r) for r in rows], self_url),
                    media_type='application/rss+xml; charset=utf-8')


@app.post('/alerts/webhooks', response_model=WebhookCreated, status_code=201)
async def alerts_webhook_create(body: WebhookCreate):
    """Register a webhook. Keep the returned secret and token: they are shown once."""
    kinds = sorted(set(body.kinds))
    if not kinds or any(k not in alertsfeed.KINDS for k in kinds):
        raise HTTPException(422, f'kinds must be a subset of {list(alertsfeed.KINDS)}')
    if not alertsfeed.valid_url(body.url):
        raise HTTPException(422, 'url must be https on port 443, without credentials, on a public host')
    host = body.url.split('://', 1)[1].split('/', 1)[0].split('?', 1)[0].split(':')[0].strip('[]')
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except OSError:
        raise HTTPException(422, 'host does not resolve')
    if not alertsfeed.all_public([i[4][0] for i in infos]):
        raise HTTPException(422, 'host resolves to a non-public address')
    hook_id, secret, token = uuid.uuid4(), _secrets.token_hex(32), _secrets.token_urlsafe(32)
    async with get_pool().acquire() as conn:
        n = await conn.fetchval('SELECT COUNT(*) FROM alert_webhooks WHERE disabled_at IS NULL')
        if n >= ALERT_WEBHOOK_CAP:
            raise HTTPException(503, 'webhook capacity reached, use the RSS feed')
        await conn.execute('INSERT INTO alert_webhooks (id, url, kinds, secret, token_hash) VALUES ($1, $2, $3, $4, $5)',
                           hook_id, body.url, kinds, secret, hashlib.sha256(token.encode()).hexdigest())
    return {'id': str(hook_id), 'kinds': kinds, 'secret': secret, 'delete_token': token,
            'signature': 'X-Monerometrics-Signature: sha256=HMAC_SHA256(secret, raw body)'}


@app.delete('/alerts/webhooks/{hook_id}', response_model=None, status_code=204)
async def alerts_webhook_delete(hook_id: uuid.UUID, request: Request):
    """Remove a webhook, with `Authorization: Bearer <delete_token>`."""
    auth = request.headers.get('authorization', '')
    token = auth[7:] if auth.lower().startswith('bearer ') else ''
    async with get_pool().acquire() as conn:
        stored = await conn.fetchval('SELECT token_hash FROM alert_webhooks WHERE id = $1', hook_id)
        if not stored or not token or not _secrets.compare_digest(stored, hashlib.sha256(token.encode()).hexdigest()):
            raise HTTPException(404, 'unknown webhook or wrong token')
        await conn.execute('DELETE FROM alert_webhooks WHERE id = $1', hook_id)
    return Response(status_code=204)
