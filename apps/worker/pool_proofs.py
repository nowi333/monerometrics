import json
import logging
import os

log = logging.getLogger("monerometrics-worker")

try:
    from Crypto.Hash import keccak as _keccak

    def keccak256(data: bytes) -> bytes:
        h = _keccak.new(digest_bits=256)
        h.update(data)
        return h.digest()
except ImportError:
    def keccak256(data: bytes) -> bytes:
        raise RuntimeError("pycryptodome required for keccak256")

Q = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, Q - 2, Q) % Q
I = pow(2, (Q - 1) // 4, Q)


def _xrecover(y):
    xx = (y * y - 1) * pow(D * y * y + 1, Q - 2, Q)
    x = pow(xx, (Q + 3) // 8, Q)
    if (x * x - xx) % Q != 0:
        x = (x * I) % Q
    if x % 2 != 0:
        x = Q - x
    return x


_By = 4 * pow(5, Q - 2, Q) % Q
G = (_xrecover(_By), _By, 1, _xrecover(_By) * _By % Q)


def _add(P, Q_):
    x1, y1, z1, t1 = P
    x2, y2, z2, t2 = Q_
    a = (y1 - x1) * (y2 - x2) % Q
    b = (y1 + x1) * (y2 + x2) % Q
    c = t1 * 2 * D * t2 % Q
    dd = z1 * 2 * z2 % Q
    e, f, g, h = b - a, dd - c, dd + c, b + a
    return (e * f % Q, g * h % Q, f * g % Q, e * h % Q)


def _double(P):
    return _add(P, P)


def _scalarmult(P, e):
    e %= L
    result = (0, 1, 1, 0)
    while e > 0:
        if e & 1:
            result = _add(result, P)
        P = _double(P)
        e >>= 1
    return result


def _compress(P):
    x, y, z, _ = P
    zi = pow(z, Q - 2, Q)
    x, y = x * zi % Q, y * zi % Q
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decompress(s: bytes):
    y = int.from_bytes(s, "little")
    sign = y >> 255
    y &= (1 << 255) - 1
    x = _xrecover(y)
    if x & 1 != sign:
        x = Q - x
    return (x, y, 1, x * y % Q)


_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_SIZES = {0: 0, 2: 1, 3: 2, 5: 3, 6: 4, 7: 5, 9: 6, 10: 7, 11: 8}


def _b58_decode(addr: str) -> bytes:
    out = b""
    for i in range(0, len(addr), 11):
        chunk = addr[i:i + 11]
        n = 0
        for c in chunk:
            n = n * 58 + _B58.index(c)
        out += n.to_bytes(_B58_SIZES[len(chunk)], "big")
    return out


def address_keys(address: str):
    """Monero address -> (public spend key, public view key) as 32-byte each."""
    raw = _b58_decode(address)
    return raw[1:33], raw[33:65]


def tx_pubkey(extra) -> bytes | None:
    """Extract the transaction public key (tag 0x01) from tx_extra bytes."""
    b = bytes(extra)
    i = 0
    while i < len(b):
        tag = b[i]
        if tag == 0x01:
            return b[i + 1:i + 33]
        if tag == 0x00:
            i += 1
            continue
        if tag in (0x02, 0x03):
            if i + 1 >= len(b):
                return None
            size = b[i + 1]
            i += 2 + size
            continue
        if tag == 0x04:
            if i + 1 >= len(b):
                return None
            count = b[i + 1]
            i += 2 + count * 32
            continue
        return None
    return None


def merge_mining_chains(extra) -> int:
    """Count merge-mining tags (0x03) in tx_extra.

    Merge mining lets one proof-of-work claim a Monero block and a block on an
    auxiliary chain at once. It is economically significant: an auxiliary chain
    can subsidise miners and pull hashrate toward a single pool, which is how
    the August 2025 Qubic episode built up.
    """
    b = bytes(extra or [])
    i = 0
    count = 0
    while i < len(b):
        tag = b[i]
        if tag == 0x00:
            i += 1
            continue
        if tag == 0x01:
            i += 33
            continue
        if tag == 0x03:
            if i + 1 >= len(b):
                break
            count += 1
            i += 2 + b[i + 1]
            continue
        if tag == 0x02:
            if i + 1 >= len(b):
                break
            i += 2 + b[i + 1]
            continue
        if tag == 0x04:
            if i + 1 >= len(b):
                break
            i += 2 + b[i + 1] * 32
            continue
        break
    return count


def _varint(n: int) -> bytes:
    out = b""
    while True:
        b = n & 0x7F
        n >>= 7
        out += bytes([b | 0x80]) if n else bytes([b])
        if not n:
            return out


def _hash_to_scalar(data: bytes) -> int:
    return int.from_bytes(keccak256(data), "little") % L


def output_belongs_to(out_key: bytes, tx_pub: bytes, secret_view: bytes,
                      spend_pub: bytes, index: int) -> bool:
    """True if a coinbase output pays to (spend_pub) under this view key.

    derivation = 8 * viewkey * R ; P = Hs(derivation || varint(i)) * G + B
    """
    a = int.from_bytes(secret_view, "little") % L
    deriv = _compress(_scalarmult(_scalarmult(_decompress(tx_pub), a), 8))
    return _output_matches(out_key, deriv, _decompress(spend_pub), index)


def _output_matches(out_key: bytes, deriv: bytes, B, index: int) -> bool:
    scalar = _hash_to_scalar(deriv + _varint(index))
    return _compress(_add(_scalarmult(G, scalar), B)) == out_key


def load_pools(path: str | None = None) -> dict:
    """Pools that publish a view key.

    {name: {address, viewkey}} for a pool with one wallet, or
    {name: {wallets: [{address, viewkey, from, until}, ...]}} for a pool that
    rotates wallets (Qubic changes its wallet every weekly epoch). `from` and
    `until` are unix times bounding when a wallet is tried, so retired wallets
    cost nothing on new blocks. `coinbase_payouts: true` marks a pool that pays
    its miners inside the coinbase, where its own output is one among many.
    """
    path = path or os.getenv("POOL_PROOFS_FILE", os.path.join(os.path.dirname(__file__), "pool_proofs.json"))
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        log.warning(f"pool proofs unavailable: {e}")
        return {}


class _Wallet:
    __slots__ = ("address", "viewkey", "spend", "start", "end")

    def __init__(self, address, viewkey, spend, start, end):
        self.address, self.viewkey, self.spend = address, viewkey, spend
        self.start, self.end = start, end

    def active(self, ts) -> bool:
        if ts is None:
            return True
        return (self.start is None or ts >= self.start) and (self.end is None or ts <= self.end)


_POOLS = None
# {pool: [wallet, ...]}
_KEYS = {}
# Pools qui paient leurs mineurs dans le coinbase : une sortie a eux parmi
# d'autres y prouve qu'ils ont construit le bloc.
_COINBASE_PAYOUTS = set()
# Point B de chaque cle de depense, decompresse une seule fois.
_SPEND_POINTS = {}
VERIFIED = set()


def viewkey_matches_address(viewkey: bytes, address: str) -> bool:
    """A secret view key must give the address's public view key: a = a*G."""
    _, view_pub = address_keys(address)
    return _compress(_scalarmult(G, int.from_bytes(viewkey, "little") % L)) == view_pub


def _ensure_loaded():
    global _POOLS
    if _POOLS is not None:
        return
    # Sans Keccak, chaque preuve echouerait en silence et tous les blocs
    # paraitraient non attribues : on refuse de demarrer plutot.
    keccak256(b"")
    _POOLS = load_pools()
    for name, p in _POOLS.items():
        entries = p.get("wallets") or [p]
        wallets = []
        for e in entries:
            try:
                vk = bytes.fromhex(e["viewkey"])
                if not viewkey_matches_address(vk, e["address"]):
                    log.error(f"proof entry {name} {e['address'][:8]}: view key does not belong to the address, ignored")
                    continue
                spend, _ = address_keys(e["address"])
                wallets.append(_Wallet(e["address"], vk, spend, e.get("from"), e.get("until")))
            except Exception as ex:
                log.warning(f"bad proof entry {name}: {ex}")
        if wallets:
            _KEYS[name] = wallets
            if p.get("coinbase_payouts"):
                _COINBASE_PAYOUTS.add(name)


def _match(miner_tx: dict, vk: bytes, spend: bytes) -> bool:
    R = tx_pubkey(miner_tx.get("extra") or [])
    if not R or len(R) != 32:
        return False
    for i, vo in enumerate(miner_tx.get("vout") or []):
        t = vo.get("target") or {}
        k = (t.get("tagged_key") or {}).get("key") or t.get("key")
        if not k:
            continue
        try:
            if output_belongs_to(bytes.fromhex(k), R, vk, spend, i):
                return True
        except Exception:
            continue
    return False


def self_check(samples: dict) -> dict:
    """Prove one known block per pool before trusting its key.

    samples: {pool: miner_tx} for blocks already known to be that pool's. A key
    that cannot prove one is stale or wrong, and gets dropped instead of being
    used to mislabel blocks.
    """
    _ensure_loaded()
    results = {}
    for name, mt in samples.items():
        if name not in _KEYS:
            continue
        ok = any(_match(mt, w.viewkey, w.spend) for w in _KEYS[name])
        results[name] = ok
        if ok:
            VERIFIED.add(name)
        else:
            log.warning(f"view key for {name} failed self-check, dropping it")
            _KEYS.pop(name, None)
    return results


def provable_pools() -> set:
    """Pools whose published view key we hold, and can therefore verify."""
    _ensure_loaded()
    return set(_KEYS)


def identify(miner_tx: dict, timestamp: int | None = None) -> str | None:
    """Identify the pool that mined a coinbase, by view-key proof. None if no match."""
    found = identify_proof(miner_tx, timestamp)
    return found[0] if found else None


def identify_proof(miner_tx: dict, timestamp: int | None = None) -> tuple[str, str] | None:
    """(pool, wallet address) proven by a view key, or None.

    A view key proves that an output pays the pool. It proves the pool built
    the block only when the pool takes the whole reward (a single output), or
    when the pool is one that pays its miners in the coinbase. Anywhere else, a
    pool output among many is a payout, not authorship: a pool mining on
    P2Pool is paid inside every P2Pool block of its window.
    """
    _ensure_loaded()
    if not _KEYS:
        return None

    R = tx_pubkey(miner_tx.get("extra") or [])
    if not R or len(R) != 32:
        return None

    outs = []
    for i, vo in enumerate(miner_tx.get("vout") or []):
        t = vo.get("target") or {}
        k = (t.get("tagged_key") or {}).get("key") or t.get("key")
        if k:
            outs.append((i, bytes.fromhex(k)))
    if not outs:
        return None
    single = len(miner_tx.get("vout") or []) == 1
    # Forme P2Pool : cle publique, nonce, puis engagement de merge-mining.
    # Une pool qui paie dans le coinbase et mine aussi sur P2Pool y touche une
    # part ; seule la preuve de la sidechain peut attribuer ces blocs.
    p2pool_shaped = not single and extra_tags(miner_tx) == [1, 2, 3]

    # La derivation 8*a*R ne depend que de la transaction et de la cle de vue :
    # une multiplication scalaire par cle, pas une par sortie.
    try:
        R_point = _decompress(R)
    except Exception:
        return None
    for name, wallets in _KEYS.items():
        if not single and (name not in _COINBASE_PAYOUTS or p2pool_shaped):
            continue
        for w in wallets:
            if not w.active(timestamp):
                continue
            try:
                a = int.from_bytes(w.viewkey, "little") % L
                deriv = _compress(_scalarmult(_scalarmult(R_point, a), 8))
                B = _SPEND_POINTS.get(w.spend)
                if B is None:
                    B = _SPEND_POINTS[w.spend] = _decompress(w.spend)
            except Exception:
                continue
            for i, out_key in outs:
                try:
                    if _output_matches(out_key, deriv, B, i):
                        return name, w.address
                except Exception:
                    continue
    return None


def merge_mining_root(extra) -> bytes | None:
    """The 32-byte commitment closing the first merge-mining tag (0x03), if any."""
    b = bytes(extra or [])
    i = 0
    while i < len(b):
        tag = b[i]
        if tag == 0x00:
            i += 1
        elif tag == 0x01:
            i += 33
        elif tag in (0x02, 0x03):
            if i + 1 >= len(b):
                return None
            size = b[i + 1]
            data = b[i + 2:i + 2 + size]
            if tag == 0x03:
                return data[-32:] if len(data) >= 32 else None
            i += 2 + size
        elif tag == 0x04:
            if i + 1 >= len(b):
                return None
            i += 2 + b[i + 1] * 32
        else:
            return None
    return None


def p2pool_proven(miner_tx: dict, coinbase_private_key: str | None, root_hash: str | None) -> bool:
    """True if a coinbase was built by a public P2Pool sidechain.

    P2Pool derives each coinbase's transaction key from public sidechain data,
    and its observers publish that private key r. r*G must equal the public key
    R written in the block on chain, which only the coinbase's builder could
    know, and the block's merge-mining tag must commit to the same sidechain
    state. Both checks run against our own node's copy of the block: the
    observer's word alone proves nothing.
    """
    if not coinbase_private_key or not root_hash:
        return False
    try:
        r = int.from_bytes(bytes.fromhex(coinbase_private_key), "little")
        R = tx_pubkey(miner_tx.get("extra") or [])
        if not R or len(R) != 32 or r == 0:
            return False
        if _compress(_scalarmult(G, r)) != R:
            return False
        root = merge_mining_root(miner_tx.get("extra"))
        return root is not None and root.hex() == root_hash.lower()
    except Exception:
        return False


def extra_nonce(miner_tx: dict) -> bytes | None:
    """The extra nonce (tx_extra tag 0x02) a pool writes into its coinbase."""
    b = bytes(miner_tx.get("extra") or [])
    i = 0
    while i < len(b):
        tag = b[i]
        if tag == 0x00:
            i += 1
        elif tag == 0x01:
            i += 33
        elif tag in (0x02, 0x03):
            if i + 1 >= len(b):
                return None
            size = b[i + 1]
            if tag == 0x02:
                return b[i + 2:i + 2 + size]
            i += 2 + size
        elif tag == 0x04:
            if i + 1 >= len(b):
                return None
            i += 2 + b[i + 1] * 32
        else:
            return None
    return None


def extra_tags(miner_tx: dict) -> list[int]:
    """The tag sequence of tx_extra, e.g. [1, 2] for pubkey then nonce."""
    b = bytes(miner_tx.get("extra") or [])
    out, i = [], 0
    while i < len(b):
        tag = b[i]
        if tag == 0x00:
            i += 1
            continue
        out.append(tag)
        if tag == 0x01:
            i += 33
        elif tag in (0x02, 0x03):
            if i + 1 >= len(b):
                break
            i += 2 + b[i + 1]
        elif tag == 0x04:
            if i + 1 >= len(b):
                break
            i += 2 + b[i + 1] * 32
        else:
            break
    return out


# Empreinte du coinbase de Kryptex depuis sa bascule logicielle du 20/08/2026 :
# une sortie, extra = cle publique puis nonce de 8 octets, nonce commencant par
# 0x32, deuxieme octet entre 0x64 et 0x8c, deux derniers octets a zero. Verifiee
# contre les 309 blocs que Kryptex revendique et sur deux ans de chaine :
# aucun bloc d'une autre pool ne la porte. Le format d'avant cette date avait
# une fin aleatoire, trop proche d'autres mineurs pour etre attribue sans la
# liste de Kryptex ; il n'est pas reconnu ici.
KRYPTEX_FINGERPRINT_SINCE = 1787234400  # 2026-08-20 14:00 UTC


def kryptex_fingerprint(miner_tx: dict, timestamp: int | None) -> bool:
    if timestamp is None or timestamp < KRYPTEX_FINGERPRINT_SINCE:
        return False
    if len(miner_tx.get("vout") or []) != 1 or extra_tags(miner_tx) != [1, 2]:
        return False
    n = extra_nonce(miner_tx)
    return (n is not None and len(n) == 8 and n[0] == 0x32 and 0x64 <= n[1] <= 0x8C
            and n[6] == 0 and n[7] == 0)


def nodejs_instance_id(miner_tx: dict) -> str | None:
    """Server instance id that nodejs-pool writes in bytes 4-8 of its 17-byte nonce."""
    n = extra_nonce(miner_tx)
    if n is None or len(n) < 16:
        return None
    return n[4:8].hex()
