# Changelog

Changes visible to users of the public API, newest first. The running version
is reported by `GET /info`.

## 0.38.3 - 2026-12-29

- `GET /haveno/book`: when haveno.markets does not answer, the book from our own
  Haveno node is served after 4 seconds instead of 12.

## 0.38.2 - 2026-12-29

- Dependency updates (FastAPI 0.165.0, Pydantic 2.14.4, email-validator 2.4.0). No change to any response.

## 0.38.1 - 2026-12-28

- `GET /network/mempool`: `minimum` and `maximum` in `stats` are the extremes of
  the readings, no longer those of the averages.
- `GET /network/blocktime`: documented what `min_delta` and `max_delta` cover.
  Miners set block timestamps, so some intervals are negative; these are left
  out. Past `30d`, intervals are measured between blocks sorted by timestamp.

## 0.38.0 - 2026-12-28

Every published figure was recomputed from another source. These were wrong or
misleading:

- **Changed value.** `GET /price`: `premium_pct` is now the volume-weighted
  median premium of the last 7 days of Haveno trades, the same figure as
  `current_7d.index_pct` in `/haveno/index`, and `haveno_usd` the spot price with
  that premium applied. They came from the last trade reported by haveno.markets,
  which jumped by up to a hundred dollars between two calls. New field
  `haveno_trades_7d`.
- **Changed value.** `GET /network/blocktime` for `90d`, `1y` and `5y`:
  `median_delta` is the median of the intervals (75 to 80 seconds), no longer the
  median of daily averages (about 120). New fields `min_delta` and `max_delta`,
  over every interval of the window.
- `GET /network/blocktime`, `/price/spread` and `/haveno/liquidity`: past 1500
  points, the lowest and highest value of each slice are kept. Regular sampling
  dropped the peaks.
- `GET /network/mempool`: `tx_min` and `tx_max` on each point, and the percentile
  in `stats` describes `current`. Two readings taken while the node was starting
  are gone.
- `GET /price/spread`: `haveno_vol_24h` is always `null`, its source returned 0
  every other day. Use `haveno_vol_7d_xmr`, summed from the trades.
- `GET /pools/distribution`: `stats` compares the largest share with the past
  year over the same duration (`24h`, `48h`, `7d`), complete days only. It is
  `null` for `1h` and `6h`.
- `stats` objects gain `mean`, `first` and `change`, the difference in the unit
  of the series.
- `GET /reorgs/stats` and `/confirmations/recommended`: the start date is 19 July
  2026, when this node started watching. They gave the date of the first reorg.
- `GET /haveno/trades` and `/haveno/liquidity` no longer accept `currency=BTC`:
  it was always empty.
- Long windows and monthly reports are computed ahead of time. Some requests
  timed out.
- Pool share and Nakamoto alerts wait for the new level to hold for 3 hours (30
  minutes for a single pool above 50%), and a return to normal is always
  announced.

## 0.37.0 - 2026-12-28

- **Changed value.** `GET /network/info`: `block_height` and `target_height` are
  one lower. They gave the node's block count; `block_height` is now the height
  of the latest block, the one `block_hash` identifies. If you subtracted one
  yourself, stop doing so.
- CORS: every `GET` endpoint can be read from a page on any domain. `POST` and
  `DELETE` stay limited to monerometrics.net.
- `GET /orphans/recent`: `pool_source` and `merge_mining` are filled in. They
  were always `null`.
- `GET /reports/{yyyy-mm}`: a month without a report gets a 404 that says so and
  lists the months available, instead of "No such endpoint".

Reported by @chenyiheng162-byte.

## 0.36.0 - 2026-12-22

- `GET /research/papers`: each paper has a `page` field, the address of a
  plain-language page (en, fr, es) for papers rated moderate or above, else
  `null`.

## 0.35.3 - 2026-12-07

- `GET /price` and `GET /haveno/book` no longer depend on haveno.markets alone:
  when it is down, the order book is read from our own Haveno node on the
  peer-to-peer network (at most 20 minutes old).

## 0.35.0 - 2026-12-04

- `GET /research/papers`: research watch on Monero's cryptography. Papers on
  discrete logarithms, elliptic curves, factoring and post-quantum schemes
  from IACR ePrint, arXiv, HAL, the Monero Research Lab and research labs,
  checked every 10 minutes. Each paper is read by Claude (Anthropic API) and
  carries its effect on Monero, from `none` to `critical`, explained in one
  sentence (en, fr, es). Papers not yet read, and those rated high or critical
  until a human has checked them, are listed under `pending`. A paper that
  arrives through two feeds (arXiv and ECCC) is listed once.

## 0.33.3 - 2026-11-30

- The A2A agent card (`/.well-known/agent-card.json` and its aliases) is
  removed: no A2A endpoint answered behind it. Agents should use the MCP
  server (`/mcp`) or the REST API.

## 0.33.2 - 2026-11-25

- Dependency updates (FastAPI 0.162.2, Pydantic 2.14.3). No API change.

## 0.33.1 - 2026-11-25

- Text pages carry the same logo as the dashboard.

## 0.33.0 - 2026-11-25

- `GET /confirmations/recommended?amount_usd=`: how many confirmations to
  wait for a payment, from the largest pool's share and the deepest reorg
  observed. Updates on its own as mining concentrates or spreads.
- `GET /haveno/index`: the monerometrics Haveno Premium Index, volume-weighted
  median premium of executed Haveno trades over spot, current and weekly, with
  reversible and final sub-indices.
- `GET /reports/{yyyy-mm}`: monthly State of Monero mining report (pool
  shares, Nakamoto coefficient, attribution, reorgs, orphans, hashrate, Haveno
  premium), with the previous month for comparison.

## 0.32.1 - 2026-11-25

- Discovery for agents: `/.well-known/ai-catalog.json` (also `ard.json`)
  lists every interface, `/pricing` states the free tier and the rate limit,
  and `/.well-known/security.txt` gives a security contact.
- `/v1/message:send` and `/graphql` answer `501` with pointers to the REST,
  MCP and A2A interfaces instead of a bare `404`.

## 0.32.0 - 2026-11-24

- `GET /thorchain/status`: whether native XMR is live on THORChain (pool,
  inbound vault, halts), refreshed every 10 minutes. Swap flows will follow
  once the chain is live.

## 0.31.8 - 2026-11-10

- Every response carries `RateLimit-Limit`, `RateLimit-Remaining` and
  `RateLimit-Reset`. `Retry-After` on a `429` is now the real wait, not a
  fixed 60 seconds.
- OpenAPI: every endpoint has a title, a description, a runnable `curl`
  example and a documented `429`. Endpoints are grouped by topic.
- This changelog, served at `/changelog`.
- `/info` reports the running version again.

## 0.31.7 - 2026-11-10

- Fixed a memory leak that restarted the API about once a day.

## 2026-11-09

- Plain HTML pages for blocks, pools, hashrate, fees and Haveno, with a
  sitemap.
- SVG badges: `/badge/{status,nakamoto,top-pool,hashrate,last-reorg}.svg`.

## 2026-11-04

- `/status` serves the last verdict while it recomputes instead of blocking.

## 2026-09-23

- Alternative blocks are recorded as the node sees them.
- A route that reports a missing block or hash keeps its own `404` message.
- `/price` serves the last known price while it refreshes.

## 2026-09-22

- `/reorgs/stats`: windows up to everything recorded, with the date watching
  began.
- Series endpoints: finer buckets on short windows, daily buckets up to five
  years.

## 2026-09-21

- `/orphans/recent` takes a time `window` instead of a fixed count.
- `/pools/latency`: how long each pool takes to claim a block it mined.
- `/news`: three sources, last seven days, each item tagged with its origin.
- Responses carry `Cache-Control` and `ETag`, and answer `304` to
  `If-None-Match`.

## 2026-09-10

- `POST /chain/search`: resolve a hash to a transaction or a block.

## 2026-09-07

- `/status`: one-line verdict with every threshold that produced it.
- `/news`.

## 2026-08-27

- `/haveno/book`: live order book, served from the last snapshot when the
  upstream feed is down, with the snapshot age.

## 2026-08-24

- `/network/fees` and `/network/fees/history`.
- `/price/spread`, `/haveno/methods`, `/haveno/liquidity`, `/haveno/trades`.
- Unknown paths answer with the list of interfaces that exist.

## 2026-08-17

- Agent discovery: `/llms.txt`, agent card, MCP server card.

## 2026-08-12

- `/usage/external`: count of external requests served.

## 2026-07-23

- First public release: `/health`, `/info`, `/chain/window`,
  `/chain/block/{hash}`, `/chain/provenance`, `/chain/fork-window`, `/reorgs`,
  `/reorgs/stats`, `/orphans/recent`, `/pools/distribution`, `/pools/sources`,
  `/price` and the `/network/*` series.
