"""Veille des publications sur la cryptographie de Monero.

Le worker releve les sources toutes les dix minutes et met en attente ce qui
parle de logarithme discret, de courbes elliptiques, de factorisation ou de
post-quantique. Chaque article est ensuite lu par Claude : son effet sur
Monero est note de 0 (aucun) a 4 (critique) et explique en une phrase. Une note
de 3 ou plus attend une relecture humaine avant d'etre affichee. Cette route rend les articles lus, ceux encore en attente, et
l'etat des sources.
"""
import json
import re
import time

import asyncpg
from fastapi import APIRouter

import paperpages
from db import get_pool

router = APIRouter()

TTL = 60
SITE = 'https://monerometrics.net'
INTERVAL = 600
LEVELS = ['none', 'low', 'moderate', 'high', 'critical']
_cache: dict = {'at': 0.0, 'data': None}


def _ts(v):
    return int(v.timestamp()) if v else None


def build(items: list, sources: list) -> dict:
    papers, pending = [], []
    for r in items:
        # Une note elevee attend une relecture humaine : on n'en montre que le titre.
        if r['status'] in ('pending', 'held'):
            pending.append({'id': r['id'], 'title': r['title'], 'url': r['url'], 'source': r['source'],
                            'published': _ts(r['published']), 'found_at': _ts(r['found_at']),
                            'abstract': (r['abstract'] or '')[:1500]})
            continue
        rv = r['review'] if isinstance(r['review'], dict) else json.loads(r['review'] or '{}')
        level = max(0, min(4, int(rv.get('level', 0))))
        papers.append({
            'id': r['id'], 'title': rv.get('title') or r['title'], 'url': r['url'],
            'source': rv.get('source') or r['source'], 'ref': rv.get('ref'),
            'date': rv.get('date') or (r['published'].date().isoformat() if r['published'] else None),
            'family': rv.get('family') or {},
            'monero': {'level': level, 'label': LEVELS[level], 'text': rv.get('text') or {}},
            'flag': rv.get('flag'),
            'practical_break': bool(rv.get('practical_break')),
            'page': f"{SITE}{paperpages.path(paperpages.slug(r['id']))}" if paperpages.has_page(rv) else None,
            'reviewed_at': _ts(r['reviewed_at']),
        })
    papers.sort(key=lambda p: (p['monero']['level'], p['date'] or ''), reverse=True)
    # Un meme article peut arriver par deux sources (arXiv et ECCC) : on garde le premier.
    seen, unique = set(), []
    for p in papers:
        key = re.sub(r'\W+', '', (p['title'] or '').lower())
        if key not in seen:
            seen.add(key)
            unique.append(p)
    papers = unique
    checked = [s['checked_at'] for s in sources if s['checked_at']]
    return {
        'checked_at': _ts(max(checked)) if checked else None,
        'interval_s': INTERVAL,
        'sources': [{'name': s['name'], 'ok': s['ok']} for s in sources],
        'summary': {
            'papers': len(papers),
            'pending': len(pending),
            'touch_ed25519': sum(1 for p in papers if p['monero']['level'] >= 2),
            'highest': max((p['monero']['label'] for p in papers), key=LEVELS.index, default='none'),
            'practical_break': any(p['practical_break'] for p in papers),
        },
        'papers': papers,
        'pending': pending,
    }


@router.get('/research/papers')
async def research_papers():
    """Published research that could weaken Monero's cryptography: papers on
    discrete logarithms, elliptic curves, factoring and post-quantum schemes
    from IACR ePrint, arXiv, HAL, the Monero Research Lab and research labs,
    checked every 10 minutes. Each paper is read by Claude (Anthropic API) and
    carries its effect on Monero (`none` to `critical`) with a one-sentence
    explanation in English, French and Spanish. `pending` lists papers not yet
    read, and those rated high or critical until a human has checked them.
    `page` links to a plain-language page for papers rated moderate or above."""
    now = time.time()
    if _cache['data'] and now - _cache['at'] < TTL:
        return _cache['data']
    async with get_pool().acquire() as conn:
        try:
            items = await conn.fetch("""
                SELECT id, source, url, title, published, abstract, found_at, status, review, reviewed_at
                FROM research_items WHERE status IN ('reviewed', 'pending', 'held')
                ORDER BY found_at DESC LIMIT 200
            """)
            sources = await conn.fetch('SELECT name, ok, checked_at FROM research_sources ORDER BY name')
        except asyncpg.exceptions.UndefinedTableError:
            items, sources = [], []
    data = build(items, sources)
    _cache.update(at=now, data=data)
    return data
