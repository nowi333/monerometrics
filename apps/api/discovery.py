import os
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse, PlainTextResponse, Response

BASE = 'https://api.monerometrics.net'
SITE = 'https://monerometrics.net'
ONION = 'http://6wbhchvavey26lbtscl6w6qg76balycixtsklcggrsslyk4xah6sbbad.onion'
REPO = 'https://github.com/nowi333/monerometrics'
XMR_DONATION = '492qrWLgcdd9vUQFeq2mZMUSa2KU7UT3fRpajqNPiQoHNpRUZX1CiGMQeCok2CusfLWXWsZ3KaNL6PkakAxgXyeMRhkM65s'
ANONPAY = (
    'https://trocador.app/anonpay/?ticker_to=xmr&network_to=Mainnet&donation=True'
    '&name=monerometrics&description=Support%20monerometrics&buttonbgcolor=ff6600'
    f'&address={XMR_DONATION}'
)
API_VERSION = '0.38.3'
MCP_VERSION = '0.6.0'
RATE_LIMIT = int(os.getenv('RATE_LIMIT_PER_MIN', '120'))
CONTACT_EMAIL = 'contact@monerometrics.net'
SUMMARY = 'Reorg-aware Monero (XMR) network observatory: chain reorganizations, orphan blocks, mining-pool centralization with cryptographically verified attribution.'

# Debut du releve en direct. Les reorganisations, les orphelins et la mempool ne
# se retrouvent pas apres coup : rien de tout cela n'existe avant ce bloc.
LIVE_HEIGHT = 3721140
LIVE_SINCE = datetime(2026, 7, 19, 6, 18, 58, tzinfo=timezone.utc)
COVERAGE = (
    f'Live recording started at height {LIVE_HEIGHT}, on 19 July 2026: reorganizations, orphans and mempool '
    'history do not exist before that. Orphans settled within seconds are only caught since 23 September 2026; '
    'before that date roughly one in four was seen. Pool attribution was re-verified block by block from height '
    '3300000; below it, only the canonical chain is known and pool attribution is mostly absent.'
)

router = APIRouter(include_in_schema=False)

# Les outils reels du serveur MCP (apps/mcp/server.py) : un test compare les deux.
SKILLS = [
    ('network_info', 'Network state', 'Current height, difficulty, estimated hashrate, mempool size and sync status.'),
    ('network_hashrate', 'Hashrate history', 'Network hashrate over a window from one hour to five years.'),
    ('network_blocktime', 'Block time history', 'Time between blocks, with the mean, median and extremes of the window.'),
    ('network_mempool', 'Mempool history', 'Transactions waiting to be mined, recorded since July 2026.'),
    ('network_emission', 'Block reward history', 'Average block reward, tail emission plus fees.'),
    ('price', 'XMR price', 'Centralized spot price alongside the Haveno peer-to-peer market.'),
    ('haveno_book', 'Haveno order book', 'Live XMR/USD offers, both sides, priced against spot.'),
    ('haveno_premium', 'Haveno premium history', 'Premium of the best and average offers over spot, over time.'),
    ('haveno_payment_methods', 'Haveno premium by payment method', 'Executed trades grouped by payment method.'),
    ('reorgs', 'Chain reorganizations', 'Detected reorganizations with depth, fork point and displaced transactions.'),
    ('reorg_stats', 'Reorganization statistics', 'Count and depth of reorganizations per period.'),
    ('recent_orphans', 'Orphan blocks', 'Blocks that lost a fork race, with the block that won the same height.'),
    ('pool_distribution', 'Mining pool centralization', 'Share of blocks per pool, largest share and Nakamoto coefficient.'),
    ('pool_sources', 'Pool sources', 'Reachability of the pool APIs the attribution relies on.'),
    ('chain_provenance', 'Attribution provenance', 'How blocks were attributed: proven, listed by the pool, inferred or unattributed.'),
    ('get_block', 'Block by hash', 'Full detail of one block, with the inputs to redo its attribution proof.'),
    ('search_block', 'Block by height or hash', 'Any block down to the genesis block, with the orphans at its height.'),
    ('lookup_transaction', 'Transaction lookup', 'Confirmations of a transaction and whether its height was ever contested.'),
    ('chain_fork_window', 'Range of blocks', 'Consecutive heights with every orphan and fork point.'),
]

def _agents_json() -> dict:
    return {
        'name': 'monerometrics',
        'description': SUMMARY,
        'documentation': f'{BASE}/docs',
        'openapi': f'{BASE}/openapi.json',
        'mcp': f'{BASE}/mcp',
        'authentication': {'type': 'none'},
        'pricing': {'model': 'free', 'rateLimit': f'{RATE_LIMIT} requests/minute per IP'},
    }

def _ai_catalog() -> dict:
    # Catalogue unique des interfaces : demande sous plusieurs noms
    # (ai-catalog.json, ard.json) par les robots qui cherchent l'API.
    return {
        'name': 'monerometrics',
        'description': SUMMARY,
        'url': BASE,
        'authentication': {'type': 'none'},
        'pricing': _pricing(),
        'interfaces': [
            {'type': 'openapi', 'url': f'{BASE}/openapi.json', 'docs': f'{BASE}/docs'},
            {'type': 'mcp', 'transport': 'streamable-http', 'url': f'{BASE}/mcp', 'manifest': f'{BASE}/.well-known/mcp.json'},
            {'type': 'llms.txt', 'url': f'{BASE}/llms.txt'},
        ],
        'changelog': f'{BASE}/changelog',
        'source': REPO,
        'contact': CONTACT_EMAIL,
    }


def _pricing() -> dict:
    return {
        'model': 'free',
        'price': 0,
        'currency': None,
        'authentication': 'none',
        'rateLimit': {'requests': RATE_LIMIT, 'window': '1 minute', 'scope': 'per IP',
                      'headers': ['RateLimit-Limit', 'RateLimit-Remaining', 'RateLimit-Reset', 'Retry-After']},
        'tracking': 'none',
        'donations': {'xmr': XMR_DONATION, 'anonpay': ANONPAY},
    }


def _mcp_manifest() -> dict:
    return {
        'schemaVersion': '2025-12-11',
        'servers': [
            {
                'name': 'io.github.nowi333/monerometrics',
                'description': SUMMARY,
                'version': MCP_VERSION,
                'transport': {'type': 'streamable-http', 'url': f'{BASE}/mcp'},
                'authentication': {'type': 'none'},
                'repository': REPO,
                'registry': 'https://registry.modelcontextprotocol.io',
            }
        ],
    }

def _openrpc() -> dict:
    return {
        'openrpc': '1.3.2',
        'info': {
            'title': 'monerometrics MCP',
            'version': MCP_VERSION,
            'description': f'JSON-RPC 2.0 endpoint implementing the Model Context Protocol. {SUMMARY}',
            'license': {'name': 'MIT'},
        },
        'servers': [{'name': 'streamable-http', 'url': f'{BASE}/mcp'}],
        'methods': [
            {'name': 'initialize', 'summary': 'MCP session initialization.', 'params': [], 'result': {'name': 'result', 'schema': {'type': 'object'}}},
            {'name': 'tools/list', 'summary': 'List the available tools.', 'params': [], 'result': {'name': 'tools', 'schema': {'type': 'object'}}},
            {'name': 'tools/call', 'summary': 'Invoke a tool by name.', 'params': [], 'result': {'name': 'content', 'schema': {'type': 'object'}}},
            {'name': 'resources/list', 'summary': 'List the available resources.', 'params': [], 'result': {'name': 'resources', 'schema': {'type': 'object'}}},
        ],
    }

def _oauth_protected() -> dict:
    return {
        'resource': BASE,
        'authorization_servers': [],
        'scopes_supported': [],
        'bearer_methods_supported': [],
        'resource_documentation': f'{BASE}/docs',
        'authentication_required': False,
        'note': 'This resource is public and read-only. No authorization server is involved and no token is accepted. Connect anonymously.',
    }

def _oauth_server() -> dict:
    return {
        'authentication_required': False,
        'note': 'No authorization server. This API and its MCP endpoint are public, read-only and unauthenticated.',
        'resource': BASE,
        'resource_documentation': f'{BASE}/docs',
    }

def _server_card() -> dict:
    card = _mcp_manifest()['servers'][0]
    card['websiteUrl'] = SITE
    card['documentationUrl'] = f'{BASE}/docs'
    card['tools'] = [{'name': skill_id, 'description': description} for skill_id, _, description in SKILLS]
    return card

def _payment() -> dict:
    return {
        'x402Version': 1,
        'paymentRequired': False,
        'pricing': 'free',
        'description': 'This API is free and unmetered within its rate limit. No payment is required and no credentials are accepted.',
        'rateLimit': {'requests': RATE_LIMIT, 'window': '1m', 'scope': 'ip'},
        'donation': {
            'optional': True,
            'note': 'Voluntary. Nothing is unlocked, rate-limited or degraded by donating.',
            'settlement': 'XMR',
            'methods': [
                {'type': 'direct', 'currency': 'XMR', 'address': XMR_DONATION},
                {
                    'type': 'swap',
                    'currency': 'any',
                    'url': ANONPAY,
                    'provider': 'trocador.app',
                    'note': 'Pay in any supported cryptocurrency, settled to the XMR address above. No account, no KYC.',
                },
            ],
        },
        'accepts': [],
    }


def _owners() -> dict:
    return {
        'schemaVersion': '1',
        'name': 'monerometrics',
        'description': SUMMARY,
        'url': SITE,
        'repository': REPO,
        'license': 'MIT',
        'operator': {
            'type': 'individual',
            'handle': 'nowi333',
            'contact': CONTACT_EMAIL,
            'issues': f'{REPO}/issues',
            'note': 'Pseudonymous operator. Everything put forward as credentials is public and running.',
        },
        'funding': [
            {'type': 'donation', 'currency': 'XMR', 'address': XMR_DONATION},
            {'type': 'donation', 'currency': 'any', 'url': ANONPAY},
        ],
        'policy': {
            'authentication': 'none',
            'pricing': 'free',
            'rateLimit': f'{RATE_LIMIT} requests/minute per IP',
            'dataRetention': 'No raw IP addresses stored. Usage is kept as daily counts.',
            'training': 'allowed',
        },
    }

@router.get('/')
async def api_root():
    return {
        'name': 'monerometrics API',
        'description': SUMMARY,
        'website': SITE,
        'onion': ONION,
        'documentation': f'{BASE}/docs',
        'openapi': f'{BASE}/openapi.json',
        'mcp': f'{BASE}/mcp',
        'repository': REPO,
        'license': 'MIT',
        'authentication': 'none',
        'pricing': 'free',
        'donation_xmr': XMR_DONATION,
        'donation_any_currency': ANONPAY,
    }

@router.get('/robots.txt', response_class=PlainTextResponse)
async def robots():
    return (
        'User-agent: *\n'
        'Allow: /\n'
        'Disallow: /usage/\n'
        f'Sitemap: {SITE}/sitemap.xml\n'
    )

@router.get('/agents.txt', response_class=PlainTextResponse)
async def agents_txt():
    return await llms()

@router.get('/sitemap.xml')
@router.get('/sitemap-index.xml')
@router.get('/sitemap_index.xml')
async def sitemap():
    urls = ['/', '/docs', '/openapi.json', '/mcp', '/llms.txt', '/changelog']
    body = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    body += [f'  <url><loc>{BASE}{u}</loc></url>' for u in urls]
    body.append('</urlset>')
    return Response('\n'.join(body) + '\n', media_type='application/xml')

_CHANGELOG = Path(__file__).with_name('CHANGELOG.md')

@router.get('/changelog')
@router.get('/CHANGELOG.md')
async def changelog():
    try:
        return Response(_CHANGELOG.read_text(), media_type='text/markdown; charset=utf-8')
    except OSError:
        return Response(f'See {REPO}/blob/main/apps/api/CHANGELOG.md\n', media_type='text/plain')

@router.get('/llms.txt', response_class=PlainTextResponse)
async def llms():
    lines = [
        '# monerometrics API',
        '',
        f'> {SUMMARY}',
        '',
        f'Free, no API key, no account, no tracking. Rate limit {RATE_LIMIT} requests/minute per IP.',
        '',
        '## Interfaces',
        f'- OpenAPI: {BASE}/openapi.json',
        f'- Interactive docs: {BASE}/docs',
        f'- Changelog: {BASE}/changelog',
        f'- Model Context Protocol (streamable HTTP): {BASE}/mcp',
        f'- Tor: {ONION}',
        '',
        '## What it answers',
    ]
    lines += [f'- {name}: {description}' for _, name, description in SKILLS]
    lines += [
        '',
        '## Notes for agents',
        '- Attribution of a block to a mining pool is labelled by evidence: viewkey_proof or sidechain_proof (cryptographic, verified against the block itself), pool_api (listed by the pool), pool_api_unproven, coinbase_heuristic or none. Do not present a claimed attribution as proven.',
        f'- {COVERAGE}',
        '- Reorg and orphan data only covers what this node observed live.',
        '',
        f'Source code: {REPO}',
        f'Contact: {CONTACT_EMAIL}',
        f'Optional donation in XMR: {XMR_DONATION}',
        f'Optional donation in any cryptocurrency (settled to XMR, no account): {ANONPAY}',
    ]
    return '\n'.join(lines) + '\n'

_JSON_ROUTES = {
    '/.well-known/ai-catalog.json': _ai_catalog,
    '/.well-known/ard.json': _ai_catalog,
    '/ai-catalog.json': _ai_catalog,
    '/pricing': _pricing,
    '/pricing.json': _pricing,
    '/.well-known/agents.json': _agents_json,
    '/agents.json': _agents_json,
    '/.well-known/mcp.json': _mcp_manifest,
    '/.well-known/mcp': _mcp_manifest,
    '/.well-known/openrpc.json': _openrpc,
    '/openrpc.json': _openrpc,
    '/.well-known/x402': _payment,
    '/.well-known/x402.json': _payment,
    '/.well-known/payment-manifest': _payment,
    '/.well-known/oauth-protected-resource': _oauth_protected,
    '/.well-known/oauth-protected-resource/mcp': _oauth_protected,
    '/.well-known/oauth-authorization-server/mcp': _oauth_server,
    '/.well-known/owners.json': _owners,
    '/.well-known/owner.json': _owners,
    '/owners.json': _owners,
    '/.well-known/oauth-authorization-server': _oauth_server,
    '/.well-known/mcp/server-card.json': _server_card,
    '/.well-known/glama.json': _server_card,
    '/.well-known/mpp': _mcp_manifest,
    '/agent-directory.json': _agents_json,
    '/.well-known/agent-directory.json': _agents_json,
    '/.well-known/ai-plugin.json': lambda: {
        'schema_version': 'v1',
        'name_for_human': 'monerometrics',
        'name_for_model': 'monerometrics',
        'description_for_human': 'Live Monero network metrics: reorgs, orphan blocks and mining-pool centralization.',
        'description_for_model': SUMMARY + ' Use it to answer questions about Monero chain reorganizations, orphan blocks, mining pool shares, the Nakamoto coefficient, hashrate, block time, mempool, emission and XMR price.',
        'auth': {'type': 'none'},
        'api': {'type': 'openapi', 'url': f'{BASE}/openapi.json'},
        'logo_url': f'{SITE}/favicon.svg',
        'legal_info_url': f'{SITE}/',
        'contact_email': CONTACT_EMAIL,
    },
}

def _register(path: str, builder):
    async def handler():
        return JSONResponse(builder())
    router.add_api_route(path, handler, methods=['GET'], include_in_schema=False)

for _path, _builder in _JSON_ROUTES.items():
    _register(_path, _builder)


SECURITY_TXT = (
    f'Contact: mailto:{CONTACT_EMAIL}\n'
    'Expires: 2027-11-25T00:00:00.000Z\n'
    'Preferred-Languages: en, fr\n'
    f'Canonical: {BASE}/.well-known/security.txt\n'
    f'Policy: {REPO}/security/policy\n'
)


@router.get('/.well-known/security.txt', response_class=PlainTextResponse)
async def security_txt():
    return SECURITY_TXT


def _pointer(protocol: str) -> dict:
    return {
        'error': f'{protocol} is not served here',
        'use_instead': {
            'rest': f'{BASE}/openapi.json',
            'mcp': f'{BASE}/mcp',
        },
        'catalog': f'{BASE}/.well-known/ai-catalog.json',
    }


@router.api_route('/v1/message:send', methods=['GET', 'POST'])
async def a2a_send():
    # Pas d'agent A2A ici (la carte a ete retiree : rien ne repondait derriere).
    # Les clients A2A envoient ici par defaut : on les renvoie vers ce qui existe.
    return JSONResponse(_pointer('A2A message:send'), status_code=501)


@router.api_route('/graphql', methods=['GET', 'POST'])
async def graphql():
    return JSONResponse(_pointer('GraphQL'), status_code=501)
