from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field

class HealthResponse(BaseModel):
    status: str = 'ok'
    db_connected: bool

class InfoResponse(BaseModel):
    api_version: str = '0.1.0'
    network: str = 'mainnet'
    latest_indexed_height: Optional[int] = None
    total_blocks_indexed: int = 0
    total_orphan_blocks: int = 0
    total_reorgs_detected: int = 0

class Block(BaseModel):
    height: int
    hash: str
    prev_hash: str
    timestamp_unix: int
    timestamp_human: datetime
    difficulty: str
    tx_count: int
    size_bytes: int
    miner_pool: Optional[str] = None
    pool_source: Optional[str] = None
    merge_mining: Optional[int] = None
    reward_xmr: Optional[str] = None
    is_canonical: bool = True

class ChainWindowResponse(BaseModel):
    from_height: int = Field(alias='from')
    to_height: int = Field(alias='to')
    count: int
    blocks: list[Block]
    model_config = {'populate_by_name': True}

class Reorg(BaseModel):
    id: int
    detected_at: datetime
    fork_point_height: int
    depth: int
    old_chain_tip_hash: str
    new_chain_tip_hash: str
    affected_tx_count: Optional[int] = None
    notes: Optional[str] = None

class ReorgsResponse(BaseModel):
    count: int
    reorgs: list[Reorg]

class ReorgStatsWindow(BaseModel):
    window: str
    count: int
    avg_depth: Optional[float] = None
    max_depth: Optional[int] = None
    total_affected_tx: int = 0

class ReorgStatsResponse(BaseModel):
    windows: list[ReorgStatsWindow]
    # Premiere reorganisation observee. Elle date du jour ou l'indexeur a
    # commence a surveiller la chaine, pas du jour ou le reseau en a connu une.
    since: Optional[datetime] = None

class SeriesStats(BaseModel):
    """Where the latest value sits inside the window being displayed.

    A number on its own cannot be read: 161 XMR of resting liquidity is neither
    good nor bad until you know that four fifths of the year sat higher. Every
    field here is computed over the same window the caller asked for, so a wider
    window means a longer baseline and never a hidden one.

    `z_robust` uses the median absolute deviation rather than the standard
    deviation. These series carry occasional spikes an order of magnitude above
    the median, and a classical standard deviation would be inflated by them to
    the point of calling everything normal.
    """
    samples: int
    span_days: Optional[float] = None
    current: Optional[float] = None
    percentile: Optional[int] = None
    median: Optional[float] = None
    z_robust: Optional[float] = None
    minimum: Optional[float] = None
    mean: Optional[float] = None
    maximum: Optional[float] = None
    # Premiere valeur de la fenetre, et ecart avec la derniere dans l'unite de la
    # serie : pour une serie deja en %, `change` est en points.
    first: Optional[float] = None
    change: Optional[float] = None
    change_pct: Optional[float] = None


class PoolShare(BaseModel):
    pool: str
    block_count: int
    percentage: float

class PoolDistributionResponse(BaseModel):
    window: str
    total_blocks: int
    top_pool: Optional[str] = None
    top_pool_share: float = 0.0
    nakamoto_coefficient: int = 0
    distribution: list[PoolShare]
    stats: Optional[SeriesStats] = None

class PoolSource(BaseModel):
    pool: str
    url: str
    ok: bool
    blocks: int
    checked_at: Optional[str] = None

class PoolSourcesResponse(BaseModel):
    sources: list[PoolSource]

class MempoolPoint(BaseModel):
    bucket: datetime
    # Moyenne de la tranche, puis son plus bas et son plus haut : la moyenne
    # seule effacait les pics d'attente.
    tx_count: int
    tx_min: Optional[int] = None
    tx_max: Optional[int] = None

class MempoolResponse(BaseModel):
    window: str
    bucket_size: str
    current: int
    points: list[MempoolPoint]
    stats: Optional[SeriesStats] = None

class EmissionPoint(BaseModel):
    bucket: datetime
    avg_reward_xmr: str
    blocks: int

class EmissionResponse(BaseModel):
    window: str
    bucket_size: str
    points: list[EmissionPoint]

class OrphanBlock(BaseModel):
    height: int
    orphan_hash: str
    canonical_hash: Optional[str] = None
    timestamp_human: datetime
    miner_pool: Optional[str] = None
    pool_source: Optional[str] = None
    merge_mining: Optional[int] = None
    tx_count: int

class OrphansResponse(BaseModel):
    count: int
    window: str = '30d'
    orphans: list[OrphanBlock]

class NetworkInfoResponse(BaseModel):
    block_height: int
    block_hash: str
    target_height: int
    sync_pct: float
    synced: bool
    difficulty: str
    mempool_tx_count: int
    network_hashrate_h_s: Optional[int] = None
    last_block_age_seconds: Optional[int] = None

class HashratePoint(BaseModel):
    bucket: datetime
    hashrate_h_s: int

class HashrateResponse(BaseModel):
    window: str
    bucket_size: str
    points: list[HashratePoint]
    stats: Optional[SeriesStats] = None

class BlocktimePoint(BaseModel):
    # Hauteur du bloc sur les fenetres courtes ; absente quand le point est la
    # moyenne d'une tranche (90 jours et plus).
    height: Optional[int] = None
    timestamp_unix: int
    delta_seconds: int

class BlocktimeResponse(BaseModel):
    window: str
    avg_delta: float
    median_delta: int
    # Extremes de tous les intervalles de la fenetre, avant echantillonnage.
    min_delta: Optional[int] = None
    max_delta: Optional[int] = None
    bucket_size: str = 'block'
    points: list[BlocktimePoint]

class ForkBlock(BaseModel):
    height: int
    hash: str
    prev_hash: str
    is_canonical: bool
    miner_pool: Optional[str] = None
    pool_source: Optional[str] = None
    merge_mining: Optional[int] = None
    timestamp_unix: int
    tx_count: int
    is_fork_point: bool = False

class ForkWindowResponse(BaseModel):
    tip_height: int
    blocks_count: int
    reorgs_count: int
    blocks: list[ForkBlock]


class MergeMinedChain(BaseModel):
    """An auxiliary chain merge-mined into this Monero block."""
    name: Optional[str] = None
    height: Optional[int] = None
    id: Optional[str] = None


class BlockDetailResponse(BaseModel):
    """Full on-chain detail for one block, read live from the node."""
    height: int
    hash: str
    prev_hash: Optional[str] = None
    timestamp_unix: Optional[int] = None
    difficulty: Optional[str] = None
    reward_xmr: Optional[str] = None
    size_bytes: Optional[int] = None
    weight: Optional[int] = None
    long_term_weight: Optional[int] = None
    coinbase_hash: Optional[str] = None
    coinbase_outputs: Optional[int] = None
    tx_count: int = 0
    tx_hashes: list[str] = []
    merge_mining: list[MergeMinedChain] = []
    miner_pool: Optional[str] = None
    pool_source: Optional[str] = None
    proof_address: Optional[str] = None
    proof_viewkey: Optional[str] = None
    # Preuve de sidechain P2Pool : cle privee r de la transaction coinbase et
    # racine de merge-mining ; r*G doit egaler la cle publique du coinbase.
    proof_tx_key: Optional[str] = None
    proof_root_hash: Optional[str] = None


class ProvenanceBucket(BaseModel):
    """How many blocks were attributed by a given method."""
    source: str
    block_count: int
    percentage: float


class ProvenanceResponse(BaseModel):
    """Evidence quality of our own attribution over a window."""
    window: str
    total_blocks: int
    attributed: int
    proven: int
    proven_share: float
    unproven_claims: int
    merge_mined: int
    merge_mined_share: float
    breakdown: list[ProvenanceBucket]


class PriceResponse(BaseModel):
    """XMR/USD from a centralised reference and from Haveno (RetoSwap).

    The official price is the spot rate exchanges quote; the Haveno street price
    is what XMR actually trades at peer-to-peer, usually at a premium.
    """
    official_usd: Optional[float] = None
    official_change_24h: Optional[float] = None
    official_source: Optional[str] = None
    haveno_usd: Optional[float] = None
    haveno_bid: Optional[float] = None
    haveno_ask: Optional[float] = None
    premium_pct: Optional[float] = None
    ask_premium_pct: Optional[float] = None
    haveno_ask_avg: Optional[float] = None
    ask_avg_premium_pct: Optional[float] = None
    haveno_ask_amount: Optional[float] = None
    haveno_ask_offers: Optional[int] = None
    haveno_bid_avg: Optional[float] = None
    bid_premium_pct: Optional[float] = None
    bid_avg_premium_pct: Optional[float] = None
    haveno_bid_amount: Optional[float] = None
    haveno_bid_offers: Optional[int] = None
    round_trip_cost_pct: Optional[float] = None
    # Echanges Haveno derriere `premium_pct`.
    haveno_trades_7d: Optional[int] = None
    premium_note: Optional[str] = None


class SpreadPoint(BaseModel):
    timestamp_unix: int
    official_usd: Optional[float] = None
    haveno_bid: Optional[float] = None
    haveno_ask: Optional[float] = None
    haveno_ask_avg: Optional[float] = None
    haveno_bid_avg: Optional[float] = None
    ask_premium_pct: Optional[float] = None
    ask_avg_premium_pct: Optional[float] = None
    bid_premium_pct: Optional[float] = None
    bid_avg_premium_pct: Optional[float] = None
    ask_amount: Optional[float] = None
    ask_offers: Optional[int] = None
    bid_amount: Optional[float] = None
    bid_offers: Optional[int] = None


class SpreadResponse(BaseModel):
    """Haveno peer-to-peer quotes against the centralised spot reference.

    ask_premium_pct is what it actually costs to buy without KYC right now:
    the lowest Haveno ask over the centralised spot. bid_premium_pct is the
    mirror image, what the best buyer pays you for XMR. The gap between the two
    amount-weighted averages is round_trip_cost_pct: buying and selling back.
    The last traded price is reported too, but it is a past fill in a thin book
    and is not a live level.
    """
    window: str
    points: List[SpreadPoint] = []
    current_ask_premium_pct: Optional[float] = None
    current_ask_avg_premium_pct: Optional[float] = None
    avg_ask_premium_pct: Optional[float] = None
    # Toujours vide depuis la 0.38 : haveno.markets rendait 0 un jour sur deux.
    haveno_vol_24h: Optional[float] = None
    haveno_vol_7d_xmr: Optional[float] = None
    current_ask_amount: Optional[float] = None
    current_ask_offers: Optional[int] = None
    current_bid_premium_pct: Optional[float] = None
    current_bid_avg_premium_pct: Optional[float] = None
    current_bid_amount: Optional[float] = None
    current_bid_offers: Optional[int] = None
    avg_bid_premium_pct: Optional[float] = None
    current_round_trip_pct: Optional[float] = None
    stats: Optional[SeriesStats] = None
    samples: int = 0

class ExternalUsageResponse(BaseModel):
    """Count of external API requests (excluding the dashboard and the MCP server)."""
    external_requests: int


class HavenoMethod(BaseModel):
    payment_method: str
    trades: int
    volume_xmr: Optional[float] = Field(None, description='Traded volume in XMR.')
    volume_fiat: Optional[float] = Field(None, description='Traded volume in the requested fiat currency.')
    avg_premium_pct: Optional[float] = None
    median_premium_pct: Optional[float] = None
    stddev_premium_pct: Optional[float] = None
    reversible: Optional[bool] = None


class HavenoMethodsResponse(BaseModel):
    """Executed Haveno trades grouped by payment method, priced against centralized spot.

    The premium is each trade's price over the centralized daily close for that day.
    `reversible` flags payment rails that allow the buyer to claw funds back after
    release; it is our own classification, not a Haveno field.
    """
    window: str
    currency: str
    methods: List[HavenoMethod] = []
    trades_total: int = 0
    spot_source: Optional[str] = None


class HavenoLiquidityPoint(BaseModel):
    timestamp_unix: int
    max_liquidity: Optional[float] = None
    max_offers: Optional[int] = None


class HavenoLiquidityResponse(BaseModel):
    window: str
    currency: str
    points: List[HavenoLiquidityPoint] = []
    current_liquidity: Optional[float] = None
    current_offers: Optional[int] = None
    stats: Optional[SeriesStats] = None
    samples: int = 0


class HavenoTrade(BaseModel):
    timestamp_unix: int
    price: float
    payment_method: Optional[str] = None
    base_vol: Optional[float] = Field(None, description='Deprecated: same as volume_fiat (amount in the quote currency, not XMR).')
    volume_xmr: Optional[float] = Field(None, description='Trade size in XMR.')
    volume_fiat: Optional[float] = Field(None, description='Trade size in the quote currency.')
    premium_pct: Optional[float] = None


class HavenoTradesResponse(BaseModel):
    currency: str
    count: int = 0
    trades: List[HavenoTrade] = []


class FeeTier(BaseModel):
    tier: str
    per_byte_pico: int
    typical_xmr: float
    typical_usd: Optional[float] = None
    blocks_target: int


class FeeEstimateResponse(BaseModel):
    """Current Monero fee tiers, priced for a reference transaction.

    Monero fees are per-byte, not per-transaction. The four tiers are the node's
    own priority levels. typical_* is the fee for a reference ~1500-byte transaction
    (roughly 2 inputs, 2 outputs); real fees scale with transaction size.
    """
    reference_bytes: int
    spot_usd: Optional[float] = None
    updated_unix: Optional[int] = None
    tiers: List[FeeTier] = []


class FeePoint(BaseModel):
    timestamp_unix: int
    normal_xmr: float


class FeeHistoryResponse(BaseModel):
    window: str
    reference_bytes: int
    points: List[FeePoint] = []
    stats: Optional[SeriesStats] = None
    samples: int = 0


class StatusSignal(BaseModel):
    """One reading behind the verdict, with the threshold that qualified it."""
    key: str
    label: str
    value: Optional[float] = None
    display: Optional[str] = None
    level: str = 'ok'
    threshold: Optional[str] = None
    # Les memes seuils en chiffres, pour que chaque client les formule dans sa
    # langue au lieu de reprendre `display` et `threshold`, rediges en anglais.
    watch: Optional[float] = None
    alert: Optional[float] = None
    max_depth: Optional[int] = None


class StatusResponse(BaseModel):
    """A one-line answer to the only question the dashboard exists to settle:
    is the chain healthy right now, and is it decentralised right now.

    `level` is the worst of the signals: ok, watch, or alert. Every threshold
    that produced it is returned alongside, because a verdict nobody can audit
    is an opinion. Thresholds are ours and stated, not inherited from anywhere.
    """
    level: str
    chain: str
    concentration: str
    signals: List[StatusSignal] = []
    generated_unix: int


class PoolLatency(BaseModel):
    """Retard entre l'arrivee d'un bloc sur la chaine et le moment ou son pool
    le revendique publiquement."""
    pool: str
    blocks: int
    median_seconds: float
    p90_seconds: float


class PoolLatencyResponse(BaseModel):
    """Delai de declaration des pools, mesure et non declare.

    Les parts de hashrate que publient les pools reposent sur leurs propres
    annonces. Celles-ci n'arrivent pas toutes a la meme vitesse : un pool lent
    parait plus petit qu'il n'est sur une fenetre courte. Cette mesure dit de
    combien, pool par pool.

    La resolution est bornee par notre propre cadence de releve, annoncee dans
    `resolution_seconds` : une valeur inferieure a ce pas ne veut rien dire.
    """
    window: str
    resolution_seconds: int
    pools: List[PoolLatency] = []


class NewsItem(BaseModel):
    id: str
    source: str = 'getmonero'
    title: str
    url: str
    published_unix: int
    categories: List[str] = []


class NewsResponse(BaseModel):
    """Monero news from three sources, each item labelled with the one it came from.

    The project's own blog for releases and announcements, Monero Observer for
    the day-to-day of the ecosystem, and the GitHub releases, which often land
    before the site announces them. Each source only gets a few slots: the
    Observer publishes several times a day and would otherwise fill the banner
    on its own. Items carry their date — a banner that looks live while showing
    a month-old entry is worse than no banner.

    Fetched server-side and cached, so a visitor's browser never contacts any
    of these sites and no IP leaks to a third party.
    """
    sources: List[str] = ['getmonero.org', 'monero.observer', 'github.com']
    items: List[NewsItem] = []
    fetched_unix: Optional[int] = None
    stale: bool = False


class BookLevel(BaseModel):
    price: float
    premium_pct: Optional[float] = None
    amount: float
    cumulative: float
    offers: int = 1
    payment_methods: List[str] = []
    reversible: Optional[bool] = None


class OrderBookResponse(BaseModel):
    """The live Haveno order book for one pair, both sides, priced against spot.

    `asks` are makers selling XMR, so taking one means buying; `bids` are makers
    buying XMR, so taking one means selling. Levels are sorted outward from spot
    and carry a running total, which is what a depth chart plots. `reversible`
    flags a level whose payment rails let the buyer claw funds back after the
    XMR is released; when a level aggregates several methods it is true if any
    of them is reversible.

    `observed_at` is when this book was actually read from the upstream feed and
    `age_seconds` how old it is. They matter: in a book this thin a single offer
    leaving moves the floor by several points, so a snapshot a few minutes old can
    be badly wrong while looking exactly as clean as a fresh one. When the upstream
    feed fails we serve the last book we know rather than an empty panel, and
    `stale` is set so that is visible instead of silent. `halt_notice` carries the
    signed alert broadcast on the Haveno network when the book is empty because
    trading was halted by the developers, rather than because our feed failed.
    """
    pair: str
    observed_at: Optional[int] = None
    age_seconds: Optional[int] = None
    stale: bool = False
    halt_notice: Optional[str] = None
    official_usd: Optional[float] = None
    asks: List[BookLevel] = []
    bids: List[BookLevel] = []
    ask_amount: Optional[float] = None
    bid_amount: Optional[float] = None
    ask_offers: int = 0
    bid_offers: int = 0
    ask_avg_premium_pct: Optional[float] = None
    bid_avg_premium_pct: Optional[float] = None
    round_trip_cost_pct: Optional[float] = None


class SearchRequest(BaseModel):
    """A 64-character hash, sent in the body so it never appears in a URL."""
    query: str = Field(max_length=128)


class TxReorgExposure(BaseModel):
    """What monerometrics knows about the height a transaction was included at."""
    contested: bool = False
    reorgs_touching: int = 0
    max_reorg_depth: Optional[int] = None


class TxDetailResponse(BaseModel):
    """What a transaction makes public. No amount, sender or recipient: the
    protocol encrypts them."""
    tx_hash: str
    in_pool: bool
    block_height: Optional[int] = None
    block_hash: Optional[str] = None
    block_timestamp: Optional[int] = None
    confirmations: Optional[int] = None
    spendable: bool = False
    lock_blocks: int = 10
    double_spend_seen: bool = False
    version: Optional[int] = None
    unlock_time: Optional[int] = None
    coinbase: bool = False
    input_count: int = 0
    output_count: int = 0
    ring_size: Optional[int] = None
    rct_type: Optional[str] = None
    fee_xmr: Optional[str] = None
    fee_per_byte: Optional[int] = None
    size_bytes: Optional[int] = None
    miner_pool: Optional[str] = None
    pool_source: Optional[str] = None
    reorg: TxReorgExposure = TxReorgExposure()


class SearchResponse(BaseModel):
    """A hash resolved to a transaction or to a block."""
    kind: str
    tx: Optional[TxDetailResponse] = None
    height: Optional[int] = None
    hash: Optional[str] = None
