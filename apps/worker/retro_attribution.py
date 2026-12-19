"""Re-attribution de l'historique, a blanc par defaut.

Recalcule, pour chaque bloc d'une plage, l'attribution que l'indexeur actuel
lui donnerait (indexer.detect_pool_full), a partir du coinbase lu sur notre
noeud. Produit un rapport JSONL : un bloc par ligne, avec l'ancienne et la
nouvelle attribution et la preuve qui justifie le changement.

    python retro_attribution.py plan --rows rows.csv --since 3380000 --out plan/
    python retro_attribution.py apply plan/changes.jsonl

`plan` n'ecrit rien en base. `apply` relit chaque bloc sur le noeud, refait la
verification de chaque preuve, et n'ecrit que les lignes qui passent, dans une
seule transaction.

rows.csv : height|hash|timestamp_unix|miner_pool|pool_source, export de la
table blocks (canoniques). Sans --rows, la table est lue avec les acces de l'indexeur.

Regles :
- une attribution n'est remplacee que par une preuve au moins aussi forte ;
- une preuve par cle de vue n'est retiree que si la cle ne prouve plus le bloc
  (sortie de paiement dans un coinbase a plusieurs sorties) ;
- une attribution P2Pool deduite du nombre de sorties n'est retiree que si les
  trois observateurs P2Pool ont traite le bloc et n'en publient aucune cle.
"""
import argparse
import concurrent.futures as cf
import json
import logging
import os
import sys
import time

import httpx

import attribution_audit
import indexer
import pool_proofs
import pools

log = logging.getLogger('retro')

OBSERVERS = ('p2pool', 'mini.p2pool', 'nano.p2pool')
SIDECHAIN = {'p2pool': 'main', 'mini.p2pool': 'mini', 'nano.p2pool': 'nano'}
RANK = indexer._RANK


def read_rows(path, since):
    rows = []
    if path:
        with open(path) as f:
            for line in f:
                p = line.rstrip('\n').split('|')
                if len(p) < 5 or not p[0].isdigit():
                    continue
                h = int(p[0])
                if h >= since:
                    rows.append((h, p[1].lower(), int(p[2]), p[3] or 'unknown', p[4] or None))
        return rows
    import psycopg
    with psycopg.connect(indexer.DATABASE_URL) as conn, conn.cursor() as cur:
        cur.execute("""SELECT height, hash, timestamp_unix, COALESCE(miner_pool, 'unknown'), pool_source
                       FROM blocks WHERE is_canonical AND height >= %s ORDER BY height""", (since,))
        return [(h, hh.lower(), ts, p, s) for h, hh, ts, p, s in cur.fetchall()]


def is_candidate(pool, source):
    """Tous les blocs : une liste de pool peut etre contredite ou renforcee par une preuve."""
    return True


class Node:
    def __init__(self, url):
        self.url = url
        self.client = httpx.Client(timeout=60)

    def miner_tx(self, height):
        for attempt in range(4):
            try:
                r = self.client.post(self.url, json={'jsonrpc': '2.0', 'id': '0', 'method': 'get_block',
                                                      'params': {'height': height}})
                r.raise_for_status()
                res = r.json()['result']
                return res['block_header']['hash'].lower(), json.loads(res['json'])['miner_tx']
            except Exception:
                time.sleep(1 + attempt)
        return None, None


def fetch_coinbases(node_url, heights, cache_path, threads=8):
    """Coinbases lus sur notre noeud, mis en cache (reprise possible)."""
    done = {}
    if os.path.exists(cache_path):
        with open(cache_path) as f:
            for line in f:
                try:
                    h, hh, mt = json.loads(line)
                    done[h] = (hh, mt)
                except ValueError:
                    pass
    todo = [h for h in heights if h not in done]
    log.info(f'coinbases: {len(done)} cached, {len(todo)} to fetch')
    nodes = [Node(node_url) for _ in range(threads)]

    def get(i_h):
        i, h = i_h
        return h, nodes[i % threads].miner_tx(h)

    with open(cache_path, 'a') as out, cf.ThreadPoolExecutor(threads) as ex:
        for n, (h, (hh, mt)) in enumerate(ex.map(get, enumerate(todo)), 1):
            if mt is None:
                continue
            done[h] = (hh, mt)
            out.write(json.dumps([h, hh, mt]) + '\n')
            if n % 5000 == 0:
                out.flush()
                log.info(f'coinbases: {n}/{len(todo)}')
    return done


def observer_lookup(client, block_hash):
    """Ce que les trois observateurs P2Pool disent d'un bloc.

    {'sidechain', 'coinbase_private_key', 'root_hash', 'side_template_id'} si
    une sidechain l'a produit ; {'none': True} si les trois l'ont traite sans
    en publier de cle ; None si l'un d'eux n'a pas pu repondre.
    """
    processed = 0
    for obs in OBSERVERS:
        d = None
        for attempt in range(3):
            try:
                r = client.get(f'https://{obs}.observer/api/main_block_by_id/{block_hash}',
                               headers={'User-Agent': 'monerometrics/1.0'})
                if r.status_code == 200:
                    d = r.json()
                    break
                if r.status_code == 404:
                    break
            except Exception:
                pass
            time.sleep(2 + 2 * attempt)
        if isinstance(d, dict) and d.get('coinbase_private_key') and d.get('root_hash'):
            return {'sidechain': SIDECHAIN[obs], 'coinbase_private_key': d['coinbase_private_key'],
                    'root_hash': d['root_hash'], 'side_template_id': d.get('side_template_id')}
        if isinstance(d, dict) and (d.get('metadata') or {}).get('processed') and d.get('id', '').lower() == block_hash:
            processed += 1
    return {'none': True} if processed == len(OBSERVERS) else None


def fetch_observer(hashes, cache_path, threads=4):
    done = {}
    if os.path.exists(cache_path):
        with open(cache_path) as f:
            for line in f:
                try:
                    hh, d = json.loads(line)
                    if d is not None:
                        done[hh] = d
                except ValueError:
                    pass
    todo = [h for h in hashes if h not in done]
    log.info(f'observers: {len(done)} cached, {len(todo)} to ask')
    client = httpx.Client(timeout=30)
    with open(cache_path, 'a') as out, cf.ThreadPoolExecutor(threads) as ex:
        for n, (hh, d) in enumerate(ex.map(lambda h: (h, observer_lookup(client, h)), todo), 1):
            out.write(json.dumps([hh, d]) + '\n')
            if d is not None:
                done[hh] = d
            if n % 500 == 0:
                out.flush()
                log.info(f'observers: {n}/{len(todo)}')
    return done


def fetch_skypool():
    """Liste complete des blocs publies par Skypool (nodejs-pool, paginee)."""
    out = {}
    client = httpx.Client(timeout=60)
    for page in range(200):
        r = client.get(f'https://api.skypool.xyz/pool/blocks?limit=1000&page={page}',
                       headers={'User-Agent': 'monerometrics/1.0'})
        r.raise_for_status()
        rows = pools.parse_pool_response('nodejs_paged', r.json())
        new = [(h, hh) for h, hh in rows if hh not in out]
        if not new:
            break
        out.update({hh: h for h, hh in new})
    return out


# --- Decision, executee en sous-processus (les preuves sont du Python pur) ---

def _init_worker():
    attribution_audit._enabled['kryptex.com'] = True
    pool_proofs._ensure_loaded()


def decide(job):
    """(row, coinbase, observer, skypool_claim) -> ligne du rapport, ou None."""
    (height, h, ts, cur_pool, cur_source), mt, obs, sky = job
    claimed = None
    if cur_source in ('pool_api', 'pool_api_unproven') and cur_pool != 'unknown':
        claimed = cur_pool
    elif sky:
        claimed = 'skypool.org'
    indexer._pool_index = {h: claimed} if claimed else {}
    pools.P2POOL_PROOFS = {}
    if obs and obs.get('coinbase_private_key'):
        pools.P2POOL_PROOFS[h] = (obs['coinbase_private_key'], obs['root_hash'])
    block = {'block_header': {'hash': h, 'timestamp': ts}, 'json': json.dumps({'miner_tx': mt})}
    pool, source, ref = indexer.detect_pool_full(block)

    if sky and cur_source in ('pool_api', 'pool_api_unproven') and cur_pool not in ('unknown', 'skypool.org'):
        return {'height': height, 'hash': h, 'ts': ts, 'from': [cur_pool, cur_source],
                'to': ['skypool.org', 'pool_api'], 'status': 'conflict',
                'why': f'listed by both {cur_pool} and Skypool',
                'instance_id': pool_proofs.nodejs_instance_id(mt)}
    if (pool, source) == (cur_pool, cur_source):
        return None
    n_out = len(mt.get('vout') or [])
    row = {'height': height, 'hash': h, 'ts': ts, 'outputs': n_out,
           'from': [cur_pool, cur_source], 'to': [pool, source], 'proof_ref': ref}

    if source == 'sidechain_proof':
        row['proof'] = {'kind': 'p2pool_sidechain', **obs,
                        'tx_pubkey': pool_proofs.tx_pubkey(mt.get('extra')).hex()}
    elif source == 'viewkey_proof':
        row['proof'] = {'kind': 'viewkey', 'address': ref}
    elif source == 'coinbase_heuristic':
        row['proof'] = {'kind': 'kryptex_fingerprint', 'nonce': pool_proofs.extra_nonce(mt).hex()}
    elif source == 'pool_api_unproven':
        row['proof'] = {'kind': 'unproven_claim', **{k: v for k, v in (obs or {}).items() if k != 'none'}}
    elif source == 'pool_api':
        row['proof'] = {'kind': 'pool_list', 'pool': pool,
                        'instance_id': pool_proofs.nodejs_instance_id(mt)}

    # Ce qui ne s'applique pas sans plus de preuve.
    if RANK.get(source, 0) < RANK.get(cur_source, 0) or (
            RANK.get(source, 0) == RANK.get(cur_source, 0) and pool != cur_pool):
        if cur_source == 'viewkey_proof':
            still = pool_proofs.identify_proof(mt, ts)
            if still and still[0] == cur_pool:
                row['status'] = 'held'
                row['why'] = 'old proof still holds'
                return row
            row['status'] = 'apply'
            row['why'] = (f'{cur_pool} view key matches a payout among {n_out} outputs, '
                          f'not the block reward')
            return row
        if cur_source == 'pool_api' and source == 'pool_api_unproven' and pool == cur_pool:
            row['status'] = 'apply'
            row['why'] = f'listed by {pool}, but its own published proof material does not prove it'
            return row
        if cur_source == 'coinbase_heuristic' and cur_pool == 'p2pool':
            if obs and obs.get('none'):
                row['status'] = 'apply'
                row['why'] = 'P2Pool shape but no public sidechain built it (3 observers, no coinbase key)'
            else:
                row['status'] = 'held'
                row['why'] = 'observers unreachable, cannot rule P2Pool out'
            return row
        row['status'] = 'held'
        row['why'] = 'weaker or conflicting evidence'
        return row
    row['status'] = 'apply'
    return row


def plan(args):
    os.makedirs(args.out, exist_ok=True)
    rows = read_rows(args.rows, args.since)
    log.info(f'{len(rows)} canonical blocks from {args.since}')

    log.info('Skypool list')
    sky = fetch_skypool()
    log.info(f'Skypool lists {len(sky)} blocks')

    cand = [r for r in rows if is_candidate(r[3], r[4]) or r[1] in sky]
    log.info(f'{len(cand)} candidate blocks')
    cbs = fetch_coinbases(args.node, [r[0] for r in cand], os.path.join(args.out, 'coinbases.jsonl'), args.threads)

    # Les observateurs P2Pool ne sont consultes que pour les coinbases a
    # plusieurs sorties : un coinbase P2Pool paie toujours plusieurs mineurs.
    multi = [r[1] for r in cand if r[0] in cbs and cbs[r[0]][0] == r[1]
             and len(cbs[r[0]][1].get('vout') or []) > 1]
    obs = fetch_observer(multi, os.path.join(args.out, 'observers.jsonl'))

    jobs, reorged = [], 0
    for r in cand:
        got = cbs.get(r[0])
        if not got:
            continue
        if got[0] != r[1]:
            reorged += 1
            continue
        jobs.append((r, got[1], obs.get(r[1]), r[1] in sky))
    log.info(f'deciding {len(jobs)} blocks ({reorged} no longer canonical on the node)')

    changes = []
    with cf.ProcessPoolExecutor(args.procs, initializer=_init_worker) as ex:
        for n, res in enumerate(ex.map(decide, jobs, chunksize=200), 1):
            if res:
                changes.append(res)
            if n % 20000 == 0:
                log.info(f'decided {n}/{len(jobs)}')
    changes.sort(key=lambda c: c['height'])
    with open(os.path.join(args.out, 'changes.jsonl'), 'w') as f:
        for c in changes:
            f.write(json.dumps(c) + '\n')

    summary = {}
    for c in changes:
        k = f"{c['status']}: {c['from'][0]}/{c['from'][1]} -> {c['to'][0]}/{c['to'][1]}"
        summary[k] = summary.get(k, 0) + 1
    with open(os.path.join(args.out, 'summary.json'), 'w') as f:
        json.dump({'since': args.since, 'blocks': len(rows), 'candidates': len(cand),
                   'decided': len(jobs), 'reorged': reorged, 'changes': summary}, f, indent=1)
    for k, v in sorted(summary.items(), key=lambda kv: -kv[1]):
        print(f'{v:7d}  {k}')


def verify_change(c, mt) -> bool:
    """Refait la preuve d'un changement contre le coinbase relu sur le noeud."""
    pool, source = c['to']
    ts = c['ts']
    if source == 'sidechain_proof':
        p = c['proof']
        return pool == 'p2pool' and pool_proofs.p2pool_proven(mt, p['coinbase_private_key'], p['root_hash'])
    if source == 'viewkey_proof':
        got = pool_proofs.identify_proof(mt, ts)
        return got is not None and got[0] == pool and got[1] == c['proof_ref']
    if source == 'coinbase_heuristic':
        return pool == 'kryptex.com' and pool_proofs.kryptex_fingerprint(mt, ts)
    if source == 'pool_api':
        return pool == 'skypool.org' and not pool_proofs.identify_proof(mt, ts)
    if source == 'pool_api_unproven':
        if c['from'] != [pool, 'pool_api']:
            return False
        if pool == 'p2pool':
            p = c.get('proof') or {}
            return not pool_proofs.p2pool_proven(mt, p.get('coinbase_private_key'), p.get('root_hash'))
        return pool_proofs.identify_proof(mt, ts) is None
    if source is None and pool == 'unknown':
        old_pool, old_source = c['from']
        if old_source == 'viewkey_proof':
            got = pool_proofs.identify_proof(mt, ts)
            return got is None or got[0] != old_pool
        if old_source == 'coinbase_heuristic' and old_pool == 'p2pool':
            # Les observateurs sont interroges a nouveau : leur reponse du plan
            # ne suffit pas a retirer une attribution.
            with httpx.Client(timeout=30) as client:
                return (observer_lookup(client, c['hash']) or {}).get('none') is True
    return False


def apply(args):
    import psycopg
    changes = [json.loads(l) for l in open(args.changes) if l.strip()]
    changes = [c for c in changes if c.get('status') == 'apply']
    node = Node(args.node)
    ok, bad = [], []
    for c in changes:
        hh, mt = node.miner_tx(c['height'])
        if hh != c['hash'] or mt is None or not verify_change(c, mt):
            bad.append(c)
        else:
            ok.append(c)
    log.info(f'{len(ok)} changes verified, {len(bad)} rejected')
    for c in bad[:20]:
        log.warning(f"rejected {c['height']} {c['hash'][:12]} {c['from']} -> {c['to']}")
    if bad and not args.allow_rejects:
        sys.exit('rejected changes: nothing written (use --allow-rejects to write the verified ones)')
    with psycopg.connect(indexer.DATABASE_URL) as conn, conn.cursor() as cur:
        written = 0
        for c in ok:
            cur.execute("""UPDATE blocks SET miner_pool = %s, pool_source = %s, proof_ref = %s
                           WHERE hash = %s AND is_canonical
                             AND COALESCE(miner_pool, 'unknown') = %s AND pool_source IS NOT DISTINCT FROM %s""",
                        (c['to'][0], c['to'][1], c.get('proof_ref'), c['hash'], c['from'][0], c['from'][1]))
            written += cur.rowcount
        conn.commit()
    log.info(f'{written} blocks updated')


def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('plan')
    p.add_argument('--rows')
    p.add_argument('--since', type=int, required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--node', default=os.getenv('MONEROD_RPC_URL', 'http://monerod:18081') + '/json_rpc')
    p.add_argument('--threads', type=int, default=8)
    p.add_argument('--procs', type=int, default=os.cpu_count() or 2)
    a = sub.add_parser('apply')
    a.add_argument('changes')
    a.add_argument('--node', default=os.getenv('MONEROD_RPC_URL', 'http://monerod:18081') + '/json_rpc')
    a.add_argument('--allow-rejects', action='store_true')
    args = ap.parse_args()
    if args.cmd == 'plan':
        plan(args)
    else:
        apply(args)


if __name__ == '__main__':
    main()
