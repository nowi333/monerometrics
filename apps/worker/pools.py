import logging
import time
import httpx
log = logging.getLogger('monerometrics-worker')
LAST_STATUS: dict[str, dict] = {}
# Blocs revendiques par plusieurs pools lors de la derniere construction.
LAST_CONFLICTS: set[str] = set()

ALIASES = {'p2pool-mini': 'p2pool', 'p2pool-nano': 'p2pool', 'kryptex-solo': 'kryptex.com'}
# Materiel de preuve publie par les observateurs P2Pool, par hash de bloc :
# (cle privee de la transaction coinbase, racine de merge-mining). Il ne prouve
# rien seul : pool_proofs.p2pool_proven le confronte au bloc lu sur notre noeud.
P2POOL_PROOFS: dict[str, tuple[str, str]] = {}
# Derniere liste lue pour chaque source, telle quelle : l'audit compare
# l'empreinte Kryptex a la liste du mode PPS, qui couvre une plage continue.
SOURCE_BLOCKS: dict[str, list[tuple[int, str]]] = {}


def canonical(name: str) -> str:
    return ALIASES.get(name, name)
POOL_APIS = {
    'supportxmr.com': ('https://www.supportxmr.com/api/pool/blocks?limit={limit}', 'standard'),
    'p2pool': ('https://p2pool.observer/api/found_blocks?limit={limit}', 'p2pool_found'),
    'p2pool-mini': ('https://mini.p2pool.observer/api/found_blocks?limit={limit}', 'p2pool_found'),
    'p2pool-nano': ('https://nano.p2pool.observer/api/found_blocks?limit={limit}', 'p2pool_found'),
    'hashvault.pro': ('https://api.hashvault.pro/v3/monero/pool/blocks?limit={limit}&page=0', 'standard'),
    'moneroocean.stream': ('https://api.moneroocean.stream/pool/blocks?limit=100', 'standard'),
    'c3pool.com': ('https://api.c3pool.org/pool/blocks?limit={limit}', 'standard'),
    'nanopool.org': ('https://api.nanopool.org/v1/xmr/pool/blocks/0/{limit}', 'nanopool'),
    # pool/blocks ne liste que les blocs du mode solo de Kryptex ; ceux de son
    # mode PPS+, l'essentiel, ne sont publies que dans pool/stats (100 derniers).
    'kryptex.com': ('https://pool.kryptex.com/xmr/api/v1/pool/stats', 'kryptex_stats'),
    'kryptex-solo': ('https://pool.kryptex.com/xmr/api/v1/pool/blocks?limit={limit}', 'kryptex'),
    'skypool.org': ('https://api.skypool.xyz/pool/blocks?limit=1000&page={page}', 'nodejs_paged'),
    'herominers.com': ('https://monero.herominers.com/api/get_blocks?height={height}', 'cryptonote_paged'),
    'xmrpool.eu': ('https://web.xmrpool.eu:8119/get_blocks?height={height}', 'cryptonote_paged'),
    'monerohash.com': ('https://monerohash.com/api/get_blocks?height={height}', 'cryptonote_paged'),
}
CRYPTONOTE_MAX_PAGES = 6

def _parse_cryptonote_flat(raw: list) -> list[tuple[int, str]]:
    blocks: list[tuple[int, str]] = []
    i = 0
    while i < len(raw) - 1:
        try:
            hh = str(raw[i]).split(':')[0]
            h = int(raw[i + 1])
            if hh and len(hh) == 64:
                blocks.append((h, hh.lower()))
        except (ValueError, IndexError):
            pass
        i += 2
    return blocks

def parse_pool_response(parser_type: str, data) -> list[tuple[int, str]]:
    blocks: list[tuple[int, str]] = []
    if parser_type == 'herominers':
        return _parse_cryptonote_flat(data.get('pool', {}).get('blocks', []))
    if parser_type == 'cryptonote_paged':
        return _parse_cryptonote_flat(data if isinstance(data, list) else [])
    if parser_type == 'standard':
        rows = data if isinstance(data, list) else []
    elif parser_type == 'nanopool':
        rows = data.get('data', []) if isinstance(data, dict) else []
    elif parser_type == 'kryptex':
        rows = data.get('results', []) if isinstance(data, dict) else []
    elif parser_type == 'kryptex_stats':
        rows = data.get('last_blocks_found', []) if isinstance(data, dict) else []
    elif parser_type == 'nodejs_paged':
        rows = data if isinstance(data, list) else []
    elif parser_type == 'p2pool_found':
        rows = []
        for b in data if isinstance(data, list) else []:
            mb = b.get('main_block') if isinstance(b, dict) else None
            if not isinstance(mb, dict) or not mb.get('id'):
                continue
            hh = str(mb['id']).lower()
            if mb.get('coinbase_private_key') and mb.get('root_hash'):
                P2POOL_PROOFS[hh] = (str(mb['coinbase_private_key']), str(mb['root_hash']))
            rows.append({'height': mb.get('height'), 'hash': hh})
    else:
        rows = []
    for b in rows:
        if not isinstance(b, dict):
            continue
        h = b.get('height') or b.get('block_number')
        hh = b.get('hash')
        if h and hh:
            blocks.append((int(h), str(hh).lower()))
    return blocks
KRYPTEX_MAX_PAGES = 15
NODEJS_MAX_PAGES = 10

def fetch_pool_blocks(client: httpx.Client, name: str, url_template: str, parser_type: str, limit: int, max_pages: int | None = None) -> list[tuple[int, str]]:
    headers = {'User-Agent': 'monerometrics/1.0'}
    try:
        if parser_type == 'kryptex':
            blocks: list[tuple[int, str]] = []
            url = url_template.format(limit=100)
            base = url.split('?')[0]
            for page in range(max_pages or KRYPTEX_MAX_PAGES):
                try:
                    r = client.get(url, timeout=12, follow_redirects=True, headers=headers)
                    r.raise_for_status()
                    payload = r.json()
                except Exception:
                    # Une page suivante en echec ne doit pas effacer les pages
                    # deja lues ; la premiere en echec reste une panne de source.
                    if page == 0:
                        raise
                    log.warning(f'{name}: page {page + 1} failed, keeping {len(blocks)} blocks')
                    break
                blocks.extend(parse_pool_response(parser_type, payload))
                nxt = payload.get('next') if isinstance(payload, dict) else None
                if not nxt:
                    break
                # Kryptex renvoie un lien vers son hote interne, injoignable :
                # on garde sa requete sur l'adresse publique.
                url = base + '?' + nxt.split('?', 1)[1] if '?' in nxt else None
                if not url:
                    break
            return blocks
        if parser_type == 'nodejs_paged':
            acc: dict[str, int] = {}
            for page in range(max_pages or NODEJS_MAX_PAGES):
                r = client.get(url_template.format(page=page), timeout=12, follow_redirects=True, headers=headers)
                r.raise_for_status()
                rows = parse_pool_response(parser_type, r.json())
                new = [(h, hh) for h, hh in rows if hh not in acc]
                if not new:
                    break
                acc.update({hh: h for h, hh in new})
            return [(h, hh) for hh, h in acc.items()]
        if parser_type == 'cryptonote_paged':
            acc: dict[str, int] = {}
            low = 99999999
            for _ in range(max_pages or CRYPTONOTE_MAX_PAGES):
                r = client.get(url_template.format(height=low), timeout=12, follow_redirects=True, headers=headers)
                r.raise_for_status()
                page = parse_pool_response(parser_type, r.json())
                new = [(h, hh) for h, hh in page if hh not in acc]
                if not new:
                    break
                for h, hh in page:
                    acc[hh] = h
                low = min((h for h, _ in page))
            return [(h, hh) for hh, h in acc.items()]
        r = client.get(url_template.format(limit=limit), timeout=12, follow_redirects=True, headers=headers)
        r.raise_for_status()
        return parse_pool_response(parser_type, r.json())
    except Exception as e:
        log.warning(f'Pool API {name} failed: {e}')
        return []

def build_pool_index(client: httpx.Client, limit: int, per_pool_limits: dict[str, int] | None=None, max_pages: int | None=None) -> dict[str, str]:
    index: dict[str, str] = {}
    contested: set[str] = set()
    if max_pages is None:
        P2POOL_PROOFS.clear()
    total = 0
    for name, (url_template, parser_type) in POOL_APIS.items():
        pool_limit = (per_pool_limits or {}).get(name, limit)
        blocks = fetch_pool_blocks(client, name, url_template, parser_type, pool_limit, max_pages)
        if blocks:
            SOURCE_BLOCKS[name] = blocks
        count = len(blocks)
        if max_pages is not None and name in LAST_STATUS:
            # Relecture partielle : le nombre publie reste celui de la derniere
            # lecture complete, pas celui de la seule page relue.
            count = max(count, LAST_STATUS[name]['blocks'])
        LAST_STATUS[name] = {'url': url_template.split('?')[0], 'ok': len(blocks) > 0, 'blocks': count, 'checked_at': time.time()}
        for _height, block_hash in blocks:
            pool = canonical(name)
            other = index.get(block_hash)
            if other and other != pool:
                # Deux pools revendiquent le meme bloc : aucune des deux
                # declarations ne vaut plus que l'autre. Le bloc sort de l'index
                # et reste a la preuve par cle de vue, ou non attribue.
                if block_hash not in contested:
                    log.warning(f'conflicting claim for {block_hash[:12]}: {other} and {pool}')
                contested.add(block_hash)
            else:
                index[block_hash] = pool
            total += 1
    for block_hash in contested:
        index.pop(block_hash, None)
    LAST_CONFLICTS.clear()
    LAST_CONFLICTS.update(contested)
    log.info(f'Pool index built: {len(index)} unique block hashes from {total} entries across {len(POOL_APIS)} pools'
             + (f', {len(contested)} contested' if contested else ''))
    return index
