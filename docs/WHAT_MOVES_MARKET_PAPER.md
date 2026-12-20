# What Moves Market: Framework, System Design, and Engineering Paper

**Repository:** `https://github.com/aikeluargalee-tech/What-Moves-Market`  
**Live Snapshot:** `https://aikeluargalee-tech.github.io/What-Moves-Market/`  
**Date:** 20 December 2026  
**Target User:** Unleveraged BTC/USDT spot swing trader prioritizing capital protection  
**Status:** Read-only research & monitoring system (no trading edge demonstrated)

---

## Abstract

*What Moves Market* translates a two-part BTC 2027 Spot Market Research thesis — **"What Moves Bitcoin?"** (19 December 2026) and its companion critique on order flow and market liquidity — into a standalone, zero-dependency Python monitoring dashboard and GitHub Pages snapshot pipeline. The central claim is simple: **no market force holds a permanent ranking.** Macro liquidity, ETF flows, and on-chain metrics shape directional background conviction over days to months, technical structure defines testable price levels, **order flow reveals who is actually absorbing whom right now**, and the **Event-Anchored Clock (EAC)** tests whether a breakout can endure its first sixty completed one-minute candles.

This paper documents the conceptual thesis, the empirical case studies, the seven-layer intelligence architecture, the exact mathematical formulas and state-machine logic implemented in the codebase, the Human-AI interactive analysis workflow (versioned AI Data Packs), the dual-mode deployment architecture (local live server with optional token auth vs. GitHub Actions static snapshot), all data-source substitutions and limitations, and the research roadmap for the remaining unbuilt modules (**CCAM** and the frozen-rule three-variant backtester).

> **Research Disclaimer.** Every rule, threshold, colour indicator, and summary heuristic in *What Moves Market* is a descriptive monitoring aid, **not** a trading signal. Neither the source articles nor this implementation demonstrate a trading edge or guaranteed capital protection.

---

## 1. Foundational Thesis: No Permanent Ranking of Market Forces

For an unleveraged BTC/USDT spot trader, entering a breakout raises two distinct questions:

1. **What moved the price?** (Attribution and context)
2. **What would keep it there?** (Participation, absorption, and endurance)

A common mistake is attributing every price move to the most visible headline metric — typically US spot ETF flows or on-chain wallet activity — while ignoring timing, venue microstructure, and available order-book liquidity.

### 1.1 The Eight Market Forces

Synthesizing both source articles, price-moving forces fall across distinct horizons:

| Market Force | What It Tells Us | Most Useful Timeframe |
| :--- | :--- | :--- |
| **Spot order flow** | Who is aggressively buying or selling | Minutes–days |
| **Futures positioning, OI, and funding** | Speculative pressure and positioning vulnerability | Minutes–days |
| **Order book liquidity** | How easily price can move | Seconds–hours |
| **Liquidations** | Forced buying and selling pressure | Seconds–hours |
| **ETF flows** | Institutional and investment demand | Days–weeks |
| **On-chain metrics** | Accumulation, distribution, and holder profitability | Days–months |
| **Macro liquidity** | Overall environment for risk-taking | Weeks–months |
| **Technical structure** | Where market participants may react | All timeframes |

### 1.2 Three Critical Distinctions

1. **ETF flows are not always leading indicators.** Research by Nico Oefele (2025) and Juraj Fabus et al. (2026) shows that Bitcoin price movements can themselves drive subsequent ETF flows, and the chosen measurement clock dramatically changes the estimated association. On the UTC day containing the US trading session, each extra \$1B in inflows corresponded to **+5.03 percentage points** in BTC return; shifting the window to the 24 hours *after* the US close cut that estimate to **+1.67 percentage points** (and in the earlier cash-only creation period, no positive relationship appeared after publication). Moreover, after the SEC permitted in-kind creations and redemptions for crypto ETPs (29 July 2025), authorised participants can deliver BTC directly to the fund, so reported share-creation flows cannot pinpoint an exchange spot purchase in time.
2. **On-chain metrics provide strategic context, not executed sell flow.** SOPR includes self-transfers between wallets controlled by the same entity. Exchange reserve drops can reflect custody changes or relabelling rather than outflows. Long-term holder (LTH) supply (Glassnode's ~155-day boundary) grows mechanically when coins age passively without any new purchase. What matters is whether *older coins actually move at a profit* and how spot price reacts when sellers hit bids.
3. **Order flow deserves primary weight during breakouts.** Perpetual derivatives and taker imbalances drive short-term price discovery (Silantyev, 2019; Alexander & Heck, 2020; Entrop et al., 2020). Candles alone can only *suggest* absorption; resting liquidity and trade-level order-book sequences provide stronger evidence.

### 1.3 Empirical Case Studies from the Source Articles

#### Case A: First \$100,000 Crossing (2–6 December 2024)

| Date (Dec 2024) | Net US Spot ETF Flow (\$m) | BTC Daily Snapshot (USD) | 24h Change |
| :--- | ---: | ---: | ---: |
| 2 Dec | +353.6 | \$95,865.30 | −1.45% |
| 3 Dec | +676.0 | \$96,002.16 | +0.14% |
| 4 Dec | +556.8 | \$98,768.53 | +2.88% |
| **5 Dec** | **+766.7** | **\$97,078.93** | **−1.71%** |
| 6 Dec | +376.6 | \$99,920.71 | +2.93% |

*Five-session total:* **\$2,729.7 million** net inflow. On **5 December 2024**, Bitcoin climbed through \$100,000 during the **Asian morning** (Reuters high: \$103,649) and later slid to roughly \$93,000 (~10% drawdown from peak). The session's record +\$766.7M US ETF inflow occurred on the same US trading date, yet Farside only published those numbers during the US evening and night — long after the Asian breakout happened.

#### Case B: May 2025 Rally Toward \$104,000

Glassnode's 15 May 2025 report illustrates why checking *multiple venues* and *spot vs. derivatives* matters:

| Market | Observation (Different Reference Periods) | Interpretation |
| :--- | :--- | :--- |
| **Coinbase spot** | Daily taker delta peaked near +\$45M after mid-April | Aggressive spot buyers participated |
| **Binance spot** | Daily delta rose from −\$71M (mid-March) to −\$9M (15 May) | Selling pressure eased, stayed negative |
| **Futures OI** | Fell from ~370,000 to ~336,000 BTC | Short covering plausible alongside spot buying |

When forced short-covering fades, the decisive question becomes: **do spot buyers still defend the level?**

---

## 2. The Seven Intelligence Layers & Divergence Model

The dashboard maps its 9 monitoring cards directly onto the seven intelligence layers recommended in the companion discussion note:

| # | Intelligence Layer | Principal Question | Feeding Card(s) | Cadence |
| :- | :--- | :--- | :--- | :--- |
| 1 | **Macro** | Is the environment favourable? | `macro` | Slow (10m poll, daily data) |
| 2 | **On-chain** | Are holders accumulating or distributing? | `onchain` | Slow (30m poll, daily data) |
| 3 | **ETF** | Is investment demand strengthening? | `etf` | Slow (manual CSV, checked 60s) |
| 4 | **Derivatives** | Is the market dangerously leveraged? | `derivs`, `liqs` | Fast (30s) |
| 5 | **Technical** | Where are the critical levels? | `technical` | Medium (60s, 1h/4h/1d bars) |
| 6 | **Order flow** | What are buyers and sellers doing right now? | `orderflow`, `book` | Fast (15s / 20s) |
| 7 | **EAC** | Can the move sustain itself? | `eac` | Fast (15s, 1m completed bars) |

### Layer Aggregation & The Divergence Banner

Each card emits a descriptive tone: `green` (supportive), `yellow` (mixed / unclear), `red` (adverse), or `grey` (missing / stale). When multiple cards feed one layer (e.g., `derivs` + `liqs`), the layer adopts the **most severe non-grey tone** (`red` > `yellow` > `green`). Any card whose data age exceeds `5 × interval + 30s` (except the manual ETF card, which tracks date-age internally) is treated as `grey`.

**Key Divergence Rule:** If **3 or more of the 4 slow layers** (`macro`, `onchain`, `etf`, `technical`) are `green`, while **either `orderflow` or `eac` is `red`**, the UI raises a prominent amber divergence banner:

> *"Divergence: slow layers (macro/on-chain/ETF/technical) are mostly supportive but [orderflow/eac] is adverse. The broader thesis may be intact while the immediate move is vulnerable."*

This operationalizes the exact scenario highlighted in the companion discussion article: macro favourable, ETF inflows positive, LTH accumulating, structure bullish, futures accelerating — yet spot sellers are absorbing the buying pressure.

---

## 3. System Architecture

The entire system uses **Python 3.10+ standard library only** (zero third-party `pip` dependencies, zero API keys). This guarantees minimal maintenance, trivial deployment on an old laptop or VPS, and deterministic CI builds on GitHub Actions.

```mermaid
flowchart LR
    subgraph Sources["Public Read-Only Data Sources"]
        BN["Binance Spot Mirror\n(data-api.binance.vision)"]
        OKX["OKX Public API\n(BTC-USDT-SWAP)"]
        CM["Coin Metrics Community\n& mempool.space"]
        YF["Yahoo Finance\n& alternative.me"]
        MAN["Manual Local Files\n(etf_flows.csv,\nonchain_manual.json)"]
    end

    subgraph Core["Python Stdlib Engine (bfd/)"]
        HTTP["http.py\n(mirror fallback)"]
        COL["collectors.py\n(9 collector threads)"]
        ANA["analytics.py\n(pure math)"]
        EAC["eac.py\n(60m state machine)"]
        STORE["Store & Ctx\n(in-memory + data/)"]
    end

    subgraph Modes["Dual Deployment Modes"]
        LIVE["Local / VPS Server\n(server.py + auth.py)\nLive 15–30s + EAC arming"]
        SNAP["GitHub Actions\n(build_snapshot.py)\n~10m static snapshot"]
    end

    subgraph UI["Single-File Browser UI (static/index.html)"]
        VIEW["7 Layer Chips + 9 Cards\n+ SVG Sparklines\n+ EAC One-Click Picker"]
        AI["AI Data Pack\n(Pack #no, Data-Time,\nPrompt + Markdown)"]
    end

    BN & OKX & CM & YF & MAN --> HTTP --> COL
    COL --> ANA & EAC --> STORE
    STORE --> LIVE
    STORE --> SNAP
    LIVE -->|"api/state (auto-detected)"| VIEW
    SNAP -->|"data/state.json"| VIEW
    VIEW --> AI
```

### Module Inventory

| File | Responsibility |
| :--- | :--- |
| `run.py` | CLI entry point; applies `BFD_HOST`, `BFD_PORT`, optional CLI port arg |
| `config.json` | Host, port (`8791`), exchange mirrors, symbol, and heuristic thresholds |
| `bfd/http.py` | Stdlib `urllib` JSON client with retries and ordered base-URL mirror fallback |
| `bfd/analytics.py` | Pure, testable functions (kline parsing, window flow, CVD, EMA, RSI, ATR, fractals, Pearson correlation, depth bands, formatters) |
| `bfd/eac.py` | Pure Event-Anchored Clock (EAC) evaluator with zero I/O |
| `bfd/collectors.py` | `Ctx` shared cache/persistence + 9 collector functions returning uniform card dicts |
| `bfd/server.py` | `ThreadingHTTPServer`, background daemon threads, layer rollup, divergence banner, `/healthz`, `/api/state`, `/api/eac/arm`, `/api/eac/disarm` |
| `bfd/auth.py` | Optional shared-token auth (`BFD_TOKEN`), loopback enforcement, cookie + Bearer support |
| `bfd/static/index.html` | Zero-dependency dark-mode SPA; auto-detects live vs. snapshot mode; EAC helper; AI Data Pack builder & preview modal |
| `scripts/build_snapshot.py` | Runs collectors once to emit `site/data/state.json` + `site/index.html` for GitHub Pages |
| `.github/workflows/pages.yml` | Runs unit tests, builds snapshot, deploys to GitHub Pages on push, manual dispatch, and `*/10 * * * *` cron |
| `Dockerfile`, `docker-compose.yml` | Containerized VPS deployment (non-root user, healthcheck, `./data` volume) |
| `deploy/btc-factor.service`, `deploy/Caddyfile` | Linux systemd service unit & automatic HTTPS reverse-proxy template |
| `tests/test_core.py`, `tests/test_auth.py` | 17 unit tests covering analytics, EAC edge cases, and auth logic |

---

## 4. Mathematical & Algorithmic Specifications

### 4.1 Spot & Perpetual Order Flow Analysis (OFA)

From completed one-minute Binance spot klines (using quote-volume fields):

- **Total traded value:** $V_t = \text{quote\_volume}_t$ (USDT)
- **Buyer-initiated value:** $B_t = \text{taker\_buy\_quote\_volume}_t$ (USDT)
- **Seller-initiated value:** $S_t = V_t - B_t$ (USDT)
- **Taker delta:** $\Delta_t = B_t - S_t = 2 B_t - V_t$ (USDT)
- **Delta share:** $\text{Share}_W = \frac{\sum_{t \in W} \Delta_t}{\sum_{t \in W} V_t} \times 100\%$, left **undefined (`None`)** if $\sum V_t = 0$.
- **Cumulative Volume Delta (CVD):** $\text{CVD}_k = \sum_{i=1}^{k} \Delta_i$ from a fixed starting timestamp.

For perpetual futures, because Binance futures (`fapi.binance.com`) and Bybit timed out from the development network, the system uses **OKX `BTC-USDT-SWAP` 5-minute contract taker volume** (`unit=2`, USDT). Only fully closed 5-minute buckets (`t + 300_000 <= now_ms`) are retained.

**Windows reported:** `15m`, `1h`, `4h`, `24h` (labelled `(partial)` if fewer spot minutes are available).

**Heuristic flow reading (1h window, threshold `flow_share_pct = 1.0%`):**

- `share >= +1%` & `price > 0` → `green`: *Spot buyers lifting offers, price agrees*
- `share <= -1%` & `price <= 0` → `red`: *Spot sellers hitting bids, price agrees*
- `share >= +1%` & `price <= 0` → `yellow`: *Buyers paying up, price not advancing* (possible offer absorption)
- `share <= -1%` & `price > 0` → `yellow`: *Sellers hitting bids, price holding* (possible bid absorption)
- Otherwise → `yellow`: *Spot flow balanced*
- Cross-check: If perp 1h share `>= +1%` while spot `< +1%`, flag as leverage-led (escalated to `red` if spot `<= -1%`). If perp `<= -1%` while spot `>= +1%`, note possible spot-led squeeze setup.

### 4.2 Derivatives Positioning & Liquidations (OKX)

- **Funding (8h):** warned at `±0.03%`, red at `±0.06%`; annualised as `funding * 3 * 365 * 100%`.
- **Perp premium (basis):** $(\text{markPx} / \text{idxPx} - 1) \times 10{,}000\text{ bps}$.
- **Open Interest (OI):** sampled at original 5-minute endpoints (BTC); 1h and 24h percentage changes paired with spot price change form a 4-quadrant interpretation:
  - Price ↑, OI ↑ → *new longs / leverage building*
  - Price ↑, OI ↓ → *short covering*
  - Price ↓, OI ↑ → *new shorts pressing*
  - Price ↓, OI ↓ → *long unwind*
- **OI build warning:** `OI 24h >= +8%` into rising/flat price escalates tone.
- **Liquidations:** forced order value summed as `sz * ctVal * bkPx` (USDT) for longs vs. shorts. Because OKX's public endpoint returns only a limited recent window (typically several hours, not a full 24h), the card explicitly labels the total with the exact hours of coverage (e.g., `Longs liq. (4.6h of records)`). Alert threshold: `\$5M` per hour with `> 2×` directional skew.

### 4.3 Order-Book Liquidity (Binance Spot Depth)

Fetches top 5,000 levels of Binance spot order book (`limit=5000`), computes mid price and spread in bps, and aggregates bid/ask BTC & USDT liquidity inside **±0.1%, ±0.25%, and ±0.5%** bands around mid, tracking whether the fetched depth fully covers each band.

- **Imbalance:** $(\text{bid} - \text{ask}) / (\text{bid} + \text{ask}) \times 100\%$
- **Baseline:** compares ±0.25% total USD depth against the rolling median of up to 720 recent local samples (~4h at 20s poll): `< 0.5×` → `red` (thin book), `< 0.8×` → `yellow`, `>= 0.8×` → `green`. Fewer than 12 samples shows *Calibrating depth baseline*.

### 4.4 Technical Structure & Plain-Language Resistance Candidates

Uses completed Binance spot candles: `1d` (120), `4h` (200), `1h` (200).

- **Indicators:** `EMA20` & `EMA50` (4h), `RSI14` (1h), `ATR14` (1d), 20-day range high/low & position percentage.
- **Completed fractal swings ($k=2$):** a candle whose high (low) strictly exceeds the 2 candles on each side.
- **Structure tone:** `px > EMA20 > EMA50` → `green`; `px < EMA20 < EMA50` → `red`; otherwise `yellow`.
- **One-click Resistance Candidates (UX enhancement):** Because asking users to guess a resistance price creates friction, `collect_technical` automatically produces up to 5 deduplicated candidate levels above the current 1h close (dropping levels within `0.15%` of a nearer one), each with a plain-English explanation:
  1. Nearest 3 completed 4h swing highs (*"4h swing high (price turned down here)"*)
  2. Yesterday's completed UTC daily high (*"yesterday's high"*)
  3. 20-day high (*"20-day high"*)
  4. Next \$500 and \$1,000 round numbers (*"round number"*)

Users can click any chip to populate the input box, or click **Auto: arm nearest level** (with confirmation dialog). *Note:* Candidate `%` distance is computed against the last completed **1h** close, while EAC waiting status compares against the latest completed **1m** close.

### 4.5 Macro, On-Chain, and ETF Context

- **Macro (Yahoo Finance daily + alternative.me Fear & Greed):** DXY (`DX-Y.NYB`), US 10Y yield (`^TNX`), S&P 500 (`^GSPC`), VIX (`^VIX`), Gold (`GC=F`). Computes 1d/5d change and 30-day Pearson correlation of daily returns on shared dates with `BTC-USD`. Four risk-appetite checks: `DXY 5d < 0`, `US10Y 5d <= 0`, `S&P 500 5d > 0`, `VIX < 20`. Score `>= 3/4` → `green`, `<= 1/4` → `red`, `2/4` → `yellow`.
- **On-chain (Coin Metrics community + mempool.space + manual):** Daily `CapMVRVCur` (`< 1.0` → `green` holders broadly underwater, `> 3.0` → `red` deep in profit, else `yellow`), 7d vs 30d active addresses (`AdrActCnt`), and recommended mempool fees (`fastestFee` / `hourFee` sat/vB). `SOPR`, `exchange_reserve_trend`, and `lth_supply_trend` are read from `data/onchain_manual.json`.
- **ETF Flows (manual CSV):** Reads `data/etf_flows.csv`, computes latest session, 5-session sum, consecutive inflow streak, and data age in days. Flags `STALE` (`grey`) when older than `etf_stale_days` (default `4`). Seeded with the article's December 2024 5-day example so it intentionally displays STALE until replaced.

### 4.6 Event-Anchored Clock (EAC) State Machine

The EAC implementation in `bfd/eac.py` enforces strict pre-registration and completed-candle hygiene:

```mermaid
stateDiagram-v2
    [*] --> disarmed
    disarmed --> waiting: User arms resistance R (records armed_ms)
    waiting --> observing: First 1m close > R after close <= R (after armed_ms)
    observing --> observing: Track completed 1m candles (1..59), CVD, VWAP, reviews
    observing --> complete: 60 completed 1m candles collected
    complete --> complete: Frozen report appended once to data/journal.jsonl
    waiting --> disarmed: User disarms / resets
    observing --> disarmed: User disarms / resets
    complete --> disarmed: User disarms / resets
```

- **No hindsight triggering:** Candles closing at or before `armed_ms` can never trigger the clock.
- **Anchor & clock reset:** Trigger candle `c` closes at `anchor_ms = c.t + 60_000`. Observation 1 is the candle opening at `anchor_ms`; Observation 60 ends at `anchor_ms + 60 min`. Event CVD resets to `0` at `anchor_ms`.
- **Event VWAP:** $\text{VWAP}_k = \frac{\sum_{i=1}^k V_i}{\sum_{i=1}^k \text{base\_vol}_i}$ (total spot USDT traded / total BTC traded since anchor).
- **Scheduled reviews:** Emitted at `k = 5, 15, 30, 45, 60` minutes with spot CVD, perp delta (only fully enclosed 5m OKX buckets), close, % vs event VWAP, and % vs resistance $R$.
- **Provisional early warning:** Partition observations into **non-overlapping 5-minute blocks** starting at `anchor_ms`. Flag a block if the preceding block had `delta >= 0` and the current block has `delta < 0`, `close <= open`, and `close < event_VWAP`.
- **Failed reclaim (with withdrawal):** Tracked from the anchor:
  - A close below $R$ arms `below_seen`.
  - A subsequent candle opening below $R$, reaching `high >= R`, and closing back below $R$ sets `failed_reclaim = True`.
  - Any later 1m close strictly above $R$ **withdraws** the label (`failed_reclaim = False`).
- **One-hour report integrity:** Counts minute closes `above / at / below` both $R$ and `anchor_close` (guaranteed to sum to **60** when complete with no gaps). Records deepest dip vs $R$ and vs anchor, best advance vs anchor, longest consecutive run above $R$, last retest timestamp, `data_gaps` flag if observed minutes `< elapsed_complete`, and `final_minute_recovery` flag when candle 60 closes above $R$ after candle 59 closed below.
- **Journaling:** On completion, writes one frozen JSON line to `data/journal.jsonl`.
- **Capital-protection note:** An EAC pause applies only to *new* exposure; existing spot holdings always follow a separate prewritten risk plan immediately without waiting for the hour.

---

## 5. Human-AI Interactive Analysis Workflow

To bridge quantitative monitoring with reflective Q&A, the dashboard includes **Copy Data for AI** and **Preview** buttons in the sticky header bar (working identically in both local live and GitHub Pages snapshot modes):

- **Sequential Pack Numbering:** Auto-incremented via `localStorage` (`Pack #001`, `#002`, …). Previewing inspects the *next* Pack number without consuming it until Copy is clicked.
- **Dual Timestamps:** Records both `Data-Time` (exact server time or GitHub Actions snapshot build time in UTC + local) and `Copied-At`, plus `Mode` (`Local live server` vs `GitHub Pages snapshot`) and every card's update age/error.
- **Built-In Prompt Header (`## Instructions for AI`):** Instructs the receiving AI to:
  1. Cite the Pack `#no` and `Data-Time` so packs can be compared across turns.
  2. Treat colours/thresholds as descriptive heuristics, not trade signals.
  3. Separate slow conviction layers from fast execution layers.
  4. Flag divergences, single-venue/timing limits, and stale/manual fields.
  5. Deliver a concise structured read (bottom line, supporting vs weakening factors, key levels & invalidation, data limits, 2–3 focused Q&A follow-ups).
- **Compact Markdown Payload:** Includes the 7 intelligence layers table, divergence banner (if active), suggested resistance levels, all 9 cards (tables, metrics, notes, EAC reviews), and start/end/min/max summaries of sparkline series rather than raw point arrays to keep pastes token-efficient.
- **Clipboard Resilience:** Uses `navigator.clipboard.writeText` on secure origins with an automatic hidden-`<textarea>` `execCommand('copy')` fallback for plain HTTP LAN access; if both fail, opens the modal pre-selected for manual copy.

---

## 6. Dual Deployment, Self-Hosting & Security

| Mode | Command / URL | Refresh Rate | EAC Arming | Order-Book Baseline |
| :--- | :--- | :--- | :--- | :--- |
| **Local Live** | `python run.py` → `http://127.0.0.1:8791` | 15–30s fast, 60s tech, 10m macro, 30m on-chain | Yes (persisted in `data/state.json`) | Yes (rolling 4h median) |
| **Self-Hosted VPS / Laptop** | systemd / Docker Compose / Tailscale / SSH tunnel | Same as Local Live | Yes | Yes |
| **GitHub Pages Snapshot** | `https://aikeluargalee-tech.github.io/What-Moves-Market/` | ~10 min cron (best-effort) + push + manual `workflow_dispatch` | No (shows current suggested levels read-only) | No (`Calibrating` notice) |

### Security Model (`bfd/auth.py`)

- **Loopback default:** Binds to `127.0.0.1:8791` with no auth friction for local use.
- **Fail-closed on non-loopback:** Refuses to start on `0.0.0.0` or any LAN/public IP unless `BFD_TOKEN` (or `config.json:auth_token`) is set, or `BFD_ALLOW_INSECURE=1` is explicitly declared (e.g., behind a VPN/reverse proxy).
- **Constant-time verification:** Uses `hmac.compare_digest` for `Authorization: Bearer <token>`, `HttpOnly; SameSite=Strict` cookie (30 days, adds `Secure` behind HTTPS proxy headers), or initial `?token=<token>` login link (which strips the token via `302` redirect).
- **Hardening:** `0.5s` delay on unauthorized requests (basic brute-force slowdown), `4096`-byte POST body cap, open `/healthz` for container probes, and non-root container user (`uid 10001`).

### Key Self-Hosting Caveats

- *Untested deployment artifacts:* `Dockerfile`, `docker-compose.yml`, `deploy/btc-factor.service`, and `deploy/Caddyfile` were authored cleanly but not executed on a live Docker/Linux/Caddy host during the build session.
- *GitHub Actions cron caveats:* Scheduled workflows are best-effort (may slip 5–20+ min) and GitHub automatically pauses cron triggers on public repos after 60 days without repository activity.
- *Regional/IP access:* A VPS in a jurisdiction blocked by Binance or OKX will report errors on those cards; Yahoo Finance may rate-limit datacentre IPs.

---

## 7. Data Sources, Substitutions & Honest Limitations

| Layer / Card | Intended (Article) | Actually Used | Key Limit / Gap |
| :--- | :--- | :--- | :--- |
| Spot OFA & Technical | Binance BTC/USDT 1m/1h/4h/1d | Binance public mirror `data-api.binance.vision` | Single spot venue (no Coinbase cross-check yet) |
| Perp Taker Delta, OI, Funding, Liqs | Binance USDT-perp 1m | **OKX `BTC-USDT-SWAP`** (5m taker/OI) | Binance futures & Bybit timed out on build network; 5m resolution ≠ 1m spot |
| Order Book Liquidity | Multi-venue / event sequence | Binance spot REST snapshot (`limit=5000`) | Snapshot only; spoofing / vanishing bids invisible |
| ETF Flows | Farside daily (with provisional vs revised timestamps) | Manual `data/etf_flows.csv` | Farside bot-gated; seeded with Dec 2024 example (`STALE`) |
| On-chain (SOPR, Reserves, LTH) | Glassnode-style metrics | Coin Metrics community (`MVRV`, active addresses) + mempool fees + `data/onchain_manual.json` | Paid provider required for SOPR/reserves/LTH |
| Macro | Policy, yields, USD, equities | Yahoo Finance daily + alternative.me Fear & Greed | Unofficial/delayed; equity vs crypto day boundaries differ |
| **CCAM** | Final-10% UTC candle anomaly monitor | **Not built yet** | Requires baseline turnover/range stats & manual-clear pause |
| **Backtester** | Frozen-rule 3-variant replay | **Not built yet** | Needed before claiming any edge |

---

## 8. Verification & Test Suite

The repository includes **17 automated unit tests** executed on every GitHub Pages deployment:

- **`tests/test_core.py` (12 tests):** kline taker-delta math (`2*tbq - qv`), zero-volume undefined share, window flow share, EMA/RSI correctness, depth-band aggregation, fractal swing-high detection, EAC no-trigger-before-arming, EAC trigger & anchor calculation, minute counts summing to 60, failed-reclaim flagging & withdrawal, gap detection, and 5-minute early-warning detection.
- **`tests/test_auth.py` (5 tests):** open-when-no-token, denied without credentials / wrong token, Bearer & cookie acceptance, `?token=` cookie-set + redirect strip, and loopback classification.
- **Integration & live browser checks:**
  - Auth smoke test on `0.0.0.0:8792` confirming startup refusal without token, `200` on `/healthz`, `401` on unauthenticated `/`, `/api/state`, and `POST /api/eac/arm`, `302` cookie login, and `200` with Bearer/cookie.
  - Visual browser verification of both `http://127.0.0.1:8791` (live mode) and `https://aikeluargalee-tech.github.io/What-Moves-Market/` (snapshot mode), confirming all 7 chips, 9 cards, SVG sparklines, EAC candidate chips, **Copy Data for AI** / **Preview** modal, Pack `#001` → `#002` increment, and zero console/JS errors.

---

## 9. Research Roadmap (What Comes Next)

1. **Candle Close Anomaly Monitor (CCAM):** Watch the final 10% of each UTC candle for unusual turnover or price range relative to comparable historical minutes:
   - `1h` candle → final **6 min** (`11:54–12:00` UTC+8; earliest review `13:00`)
   - `4h` candle → final **24 min** (`11:36–12:00` UTC+8; earliest review `13:00`)
   - `1D` candle → final **144 min** (`05:36–08:00` UTC+8; earliest review `09:00`)
   - Overlapping flags share one pause, extended by the latest affected close; only the trader clears it.
2. **Frozen-Rule 3-Variant Backtester:** Freeze the breakout rule and failure test (close below original level + failed reclaim within 4 hours of anchor) *before* replaying historical events, then compare with identical events, fees, and slippage on both design and untouched holdout periods:
   - Variant 1: Act immediately at the breakout signal.
   - Variant 2: Always wait 60 minutes.
   - Variant 3: Wait 60 minutes **plus** flow filter (skip if ended below resistance or final 5m triggered early warning).
   - *Decision rule:* If the flow filter adds nothing beyond simply waiting, keep the simpler rule.
3. **Second Spot Venue Cross-Check:** Add Coinbase `BTC-USD` spot taker delta (echoing the May 2025 Coinbase vs Binance divergence) and optional WebSocket streaming when self-hosted.
4. **Streamlined Manual Inputs:** Simple web form (protected by `BFD_TOKEN`) to append daily ETF flows (recording provisional vs. revised timestamps) and manual on-chain readings without SSH/CSV editing.

---

## 10. References (from Source Articles)

1. Reuters, *"Bitcoin Storms Above \$100,000,"* 5 Dec 2024; Danny Park, *"Crypto Liquidations Soar to Highest Since 2021 as Bitcoin Drops Below \$100,000,"* The Block, 5 Dec 2024.
2. Farside Investors, *Bitcoin ETF Flow, All Data* and publication times; CoinMarketCap historical BTC snapshots (2–6 Dec 2024).
3. Natasha X. Che et al., *"The Crypto Cycle and US Monetary Policy,"* IMF Working Paper 2023/163 (2023).
4. US Securities and Exchange Commission, *"SEC Permits In-Kind Creations and Redemptions for Crypto ETPs,"* Release 2025-101, 29 Jul 2025.
5. Nico Oefele, *"One Year of Bitcoin Spot ETPs,"* Economics Letters 250 (2025), 112304.
6. Juraj Fabus et al., *"Spot Bitcoin ETF Flows and Bitcoin Returns,"* Finance Research Letters (2026), 111142.
7. Glassnode, *"Bitcoin SOPR,"* *"Bitcoin On-Chain Exchange Metrics"* (22 Apr 2021), *"Short-Term Supply Dwindles"* (Week On-Chain 11, 2022).
8. CryptoVizArt, UkuriaOC & Glassnode, *"Spot Leads, Derivatives Lag,"* 15 May 2025.
9. Eduard Silantyev, *"Order Flow Analysis of Cryptocurrency Markets,"* Digital Finance 1 (2019), 191–218.
10. Carol Alexander & Daniel F. Heck, *"Price Discovery in Bitcoin,"* J. Financial Stability 50 (2020), 100776; Oliver Entrop et al., *"The Determinants of Price Discovery on Bitcoin Markets,"* J. Futures Markets 40 (2020), 816–837.
11. Peter R. Hansen, Chan Kim & Wade Kimbrough, *"Periodicity in Cryptocurrency Volatility and Liquidity,"* J. Financial Econometrics 22(1) (2024), 224–251.
12. BIS Innovation Hub & Bank of England, *Project Pyxtrial: Monitoring the Backing of Stablecoins* (2024), p. 14.
13. Private project specs cited in source article: *Candle Close Anomaly Monitor v1.1* (16 Dec 2026) and *BTC Order Flow Analysis v1.0* (19 Dec 2026).

---

## Appendix A: Commit History at Release

| Commit | Summary |
| :--- | :--- |
| `6bd6cb6` | Initial stdlib BTC Factor Monitor (OFA, EAC, derivatives, ETF, on-chain, macro) |
| `978fa6e` | GitHub Pages snapshot builder, Actions workflow, liquidations label fix |
| `45a26a4` | Self-hosting: token auth, Dockerfile, compose, systemd, Caddy, `DEPLOY.md`, live/snapshot auto-detect |
| `86fd545` | EAC plain-language help & one-click suggested resistance levels |
| `ef8fc53` | **Copy Data for AI** & **Preview** modal with Pack `#no`, `Data-Time`, and AI prompt |

## Appendix B: Quick Commands

```bash
# Run locally (http://127.0.0.1:8791)
python run.py

# Run unit tests
python -m unittest discover -s tests -v

# Build a static snapshot locally (writes site/)
python scripts/build_snapshot.py

# Trigger GitHub Pages snapshot refresh manually
gh workflow run pages.yml

# Check recent workflow runs
gh run list --limit 3
```
