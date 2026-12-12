"""Etat de l'integration de XMR sur THORChain, lu sur un thornode public.

Tant que la chaine n'est pas active, le tableau de bord affiche une liste de
verification : pool cree, adresse de depot publiee, echanges ouverts. Le serveur
interroge le noeud lui-meme pour que le navigateur du visiteur ne contacte
aucun tiers.
"""
import time

import httpx
from fastapi import APIRouter

router = APIRouter()

THORNODE = 'https://gateway.liquify.com/chain/thorchain_api/thorchain'
TTL = 300
_cache: dict = {'at': 0.0, 'data': None}


BLOCK_SECONDS = 6  # cadence cible des blocs THORChain


def _ver(v: str) -> tuple:
    try:
        return tuple(int(x) for x in str(v).split('.')[:3])
    except ValueError:
        return (0,)


def upgrade(proposals: list, version: dict, height: int | None, now: float) -> dict | None:
    """La prochaine mise a jour du reseau votee par les noeuds, avec son compte a rebours.

    XMR arrive avec la 3.22 : tant qu'elle n'est pas active, c'est la premiere
    etape de la liste.
    """
    current = version.get('current')
    ahead = [p for p in proposals if _ver(p.get('name')) > _ver(current)]
    if not ahead:
        return {'name': current, 'active': True, 'current': current} if current else None
    p = max(ahead, key=lambda x: (bool(x.get('approved')), _ver(x.get('name'))))
    at = int(p.get('height') or 0)
    left = max(0, at - height) if height and at else None
    return {
        'name': p.get('name'),
        'current': current,
        'active': False,
        'approved': bool(p.get('approved')),
        'approved_percent': float(p.get('approved_percent') or 0),
        'height': at or None,
        'blocks_left': left,
        'eta': int(now + left * BLOCK_SECONDS) if left is not None else None,
    }


KEYGEN_KEY = 'ENABLEMONOVAULTKEYGEN'
QUORUM = 2 / 3  # part des noeuds actifs qu'il faut pour un vote mimir


def readiness(nodes: list, votes: list) -> dict:
    """Ce qui se passe cote noeuds avant l'ouverture : combien observent deja
    Monero (ils font tourner monerod) et les votes mimir qui parlent de XMR."""
    active = [n for n in nodes if n.get('status') == 'Active']
    total = len(active)
    versions: dict = {}
    for n in active:
        versions[n.get('version')] = versions.get(n.get('version'), 0) + 1
    observing = sum(1 for n in active if any(
        (c.get('chain') if isinstance(c, dict) else c) == 'XMR' for c in (n.get('observe_chains') or [])))
    tally: dict = {}
    for v in votes:
        key = str(v.get('key', ''))
        if any(w in key.upper() for w in ('XMR', 'MONERO', 'MONOVAULT')):
            k = (key.upper(), str(v.get('value')))
            tally[k] = tally.get(k, 0) + 1
    top = sorted(tally.items(), key=lambda x: -x[1])[:3]
    # Le vote qui lance la creation du vault XMR (thornode 3.22,
    # constants.MimirKeyEnableMonovaultKeygen) : une valeur > 0 vaut oui.
    # Comme thornode (NodeMimirs.HasSuperMajority), seuls les noeuds qui votent
    # la meme valeur s'additionnent : on garde la valeur positive la plus votee.
    keygen_yes = max([c for (k, v), c in tally.items() if k == KEYGEN_KEY and _on(v)], default=0)
    return {
        'active': total,
        'versions': versions,
        'xmr_observing': observing,
        'quorum': int(-(-total * QUORUM // 1)) if total else None,
        'xmr_votes': [{'key': k, 'value': v, 'nodes': c} for (k, v), c in top],
        'keygen_votes': keygen_yes,
    }


def _on(v) -> bool:
    try:
        return int(v) > 0
    except (TypeError, ValueError):
        return False


def summarize(pools: list, inbound: list, mimir: dict) -> dict:
    pool = next((p for p in pools if p.get('asset') == 'XMR.XMR'), None)
    vault = next((v for v in inbound if v.get('chain') == 'XMR'), None)
    halts = {k: v for k, v in mimir.items() if 'XMR' in k.upper() or 'MONOVAULT' in k.upper()}
    halted = bool(vault and vault.get('halted')) or any(
        k.upper().startswith('HALT') and 'MONOVAULT' not in k.upper() and v not in (0, '0') for k, v in halts.items())
    live = bool(pool and pool.get('status') == 'Available' and vault and not halted)
    return {
        'live': live,
        'pool': None if not pool else {
            'status': pool.get('status'),
            'xmr_depth': int(pool.get('balance_asset', 0)) / 1e8,
            'rune_depth': int(pool.get('balance_rune', 0)) / 1e8,
        },
        'inbound_address': bool(vault),
        'halted': halted,
        'keygen_enabled': _on(mimir.get('ENABLEMONOVAULTKEYGEN')),
        'mimir': halts,
        'chains_live': sorted({v.get('chain') for v in inbound if v.get('chain')}),
    }


@router.get('/thorchain/status')
async def thorchain_status():
    """Whether native XMR is live on THORChain: pool, inbound vault, halts."""
    now = time.time()
    if _cache['data'] and now - _cache['at'] < TTL:
        return _cache['data']
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            pools = (await client.get(f'{THORNODE}/pools')).json()
            inbound = (await client.get(f'{THORNODE}/inbound_addresses')).json()
            mimir = (await client.get(f'{THORNODE}/mimir')).json()
            try:
                proposals = (await client.get(f'{THORNODE}/upgrade_proposals')).json()
                version = (await client.get(f'{THORNODE}/version')).json()
                last = (await client.get(f'{THORNODE}/lastblock')).json()
                height = int(last[0]['thorchain']) if last else None
                up = upgrade(proposals if isinstance(proposals, list) else [], version, height, now)
            except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
                up, height = None, None
            try:
                nodes = (await client.get(f'{THORNODE}/nodes')).json()
                votes = (await client.get(f'{THORNODE}/mimir/nodes_all')).json()
                votes = votes.get('mimirs', []) if isinstance(votes, dict) else votes
                ready = readiness(nodes if isinstance(nodes, list) else [], votes or [])
            except (httpx.HTTPError, ValueError, TypeError, AttributeError):
                ready = None
        data = {**summarize(pools, inbound, mimir), 'upgrade': up, 'height': height, 'nodes': ready,
                'checked_at': int(now), 'source': 'thornode'}
    except (httpx.HTTPError, ValueError):
        if _cache['data']:
            return _cache['data']
        data = {'live': False, 'pool': None, 'inbound_address': False, 'halted': False,
                'mimir': {}, 'keygen_enabled': False, 'chains_live': [], 'upgrade': None, 'height': None, 'nodes': None, 'checked_at': int(now), 'source': 'unavailable'}
        return data
    _cache.update(at=now, data=data)
    return data
