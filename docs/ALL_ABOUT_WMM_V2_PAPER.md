# All About WMM (What Moves Market) — Complete System & Research Paper (V2)

**System Name:** WMM — *What Moves Market* (`BTC Factor Monitor`)  
**Repository:** `https://github.com/aikeluargalee-tech/What-Moves-Market`  
**Live GitHub Pages Snapshot:** `https://aikeluargalee-tech.github.io/What-Moves-Market/`  
**Companion News Repo:** `https://github.com/aikeluargalee-tech/btc-news-radar`  
**Edition:** V2.0 (supersedes V1 `WHAT_MOVES_MARKET_PAPER.md` as current reference; V1 retained for history)  
**Date:** `2026-12-25` (`UTC` / `SGT`, `UTC+8`)  
**Target Operator:** Solo, unleveraged BTC/USDT spot swing trader prioritizing capital protection  
**Status:** Read-only research & monitoring system (no trading edge demonstrated)

---

## Executive Summary

*What Moves Market* (**WMM**) is a zero-dependency, Python standard-library monitoring cockpit, research harness, and Human-AI analysis pipeline for unleveraged BTC/USDT spot swing trading. Grounded in two source research documents — *"What Moves Bitcoin?"* (19 December 2026) and its companion order-flow critique — and extended with selected modules from the operator's companion macro-shock & news-radar specifications, WMM rejects any permanent ranking of Bitcoin price drivers.

Instead, WMM organizes **12 live/scheduled cards** across **7 intelligence layers**, separating slow background conviction (Macro, On-chain, ETF, Technical) from immediate execution evidence (Order flow, Liquidity, Derivatives/Liquidations, **EAC**, **CCAM**, and **Exhaustion FSM**), paired with public headline discovery from **BTC News Radar**. It also ships a **frozen-rule 3-variant backtester**, a **Copy Data for AI** workflow (numbered Markdown packs with strict `UTC` / `SGT` timestamps), fail-closed self-hosting (`BFD_TOKEN`, Docker, systemd, Caddy), and a **24-test unit suite**.

> **Research Disclaimer.** Every threshold, colour, state machine, and headline heuristic in WMM is a descriptive monitoring aid — **not** a trading signal, price prediction, or allocation instruction. Neither the source articles nor the initial empirical replay demonstrate a trading edge or guaranteed capital protection.

---

## 1. Foundational Thesis & Empirical Context

### 1.1 Two Core Questions

For an unleveraged spot trader entering or evaluating a breakout:

1. **What moved the price?** (Attribution & backdrop)
2. **What would keep it there?** (Spot participation, absorption, and endurance)

### 1.2 The Eight Market Forces

| Market Force | Primary Signal | Most Useful Horizon |
| :--- | :--- | :--- |
| **Spot order flow** | Who is aggressively lifting offers or hitting bids | Minutes–days |
| **Futures positioning, OI & funding** | Speculative pressure & positioning vulnerability | Minutes–days |
| **Order-book liquidity** | How easily price can move | Seconds–hours |
| **Liquidations** | Forced buying (short squeeze) or forced selling (long flush) | Seconds–hours |
| **ETF flows** | Institutional & investment demand | Days–weeks |
| **On-chain metrics** | Accumulation, distribution & holder profitability | Days–months |
| **Macro liquidity** | Overall global environment for risk-taking | Weeks–months |
| **Technical structure** | Pre-registered levels where participants may react | All timeframes |

### 1.3 Three Methodological Distinctions

1. **ETF flows can lag price.** Oefele (2025) and Fabus et al. (2026) document that BTC returns help explain subsequent ETF flows, and the chosen clock matters sharply (+5.03 pp per \$1B inflow on the UTC day containing the US session vs. +1.67 pp over the 24h *after* US close). Since the SEC authorised in-kind ETP creations/redemptions (29 July 2025), share creations cannot pinpoint an exchange spot purchase in time.
2. **On-chain transfers are not executed sales.** Raw SOPR mixes self-transfers; exchange reserve shifts can reflect custody relabelling; long-term holder (LTH) supply (~155-day boundary) grows passively as coins age.
3. **Order flow decides the immediate test.** Short-term price discovery is heavily shaped by taker imbalances and derivatives positioning (Silantyev, 2019; Alexander & Heck, 2020; Entrop et al., 2020). Candles alone only *suggest* absorption; resting liquidity and trade-level order-book sequences provide stronger evidence.

### 1.4 Historical Case Studies (from Source Articles)

- **First \$100,000 crossing (2–6 Dec 2024):** Five-session US spot ETF inflow totalled **+\$2,729.7M**. On 5 Dec 2024, BTC broke \$100K during the Asian morning (high \$103,649) and later slid to ~\$93K (~10% drawdown). That session printed a record **+\$766.7M** ETF inflow, yet BTC's daily snapshot closed **−1.71%**, and Farside figures were published only *after* the Asian breakout.
- **May 2025 rally toward \$104,000:** Glassnode (15 May 2025) showed Coinbase spot daily taker delta peaking near +\$45M while Binance spot delta stayed negative (rising from −\$71M to −\$9M) and futures OI fell from ~370K to ~336K BTC — showing plausible short covering alongside selective spot buying.

---

## 2. Ecosystem Map: WMM vs. BTC News Radar

WMM operates as one half of a clean, decoupled two-repository stack sharing the same free-first, keyless, read-only philosophy:

```mermaid
flowchart LR
    subgraph NewsRepo["btc-news-radar (Discovery Layer)"]
        RSS["30 Public RSS/Atom Feeds\n(T1 official, T2 publisher, T3 discovery)"]
        NR_CI["GitHub Actions (~15m)\nDeduplicate & classify"]
        NR_JSON["Pages JSON Contract\nlatest_news.json +\ncollector_status.json"]
        RSS --> NR_CI --> NR_JSON
    end

    subgraph WMM["What-Moves-Market / WMM (Quantitative Market Layer)"]
        MKT["Binance Spot Mirror +\nOKX Perp + Coin Metrics +\nmempool + Yahoo + CSV"]
        ENG["Python Stdlib Engine\n(12 Cards · 7 Layers · 24 Tests)"]
        LIVE["Local / VPS Server\n(15–60s live · EAC · CCAM clear\n· BFD_TOKEN auth)"]
        SNAP["GitHub Pages Snapshot\n(cron + push + manual dispatch)"]
        BT["Frozen-Rule Backtester\n(scripts/backtest_eac.py)"]
        AI["AI Data Pack\n(Pack #no · UTC & SGT · Prompt)"]
        MKT --> ENG
        NR_JSON -->|"read-only HTTP"| ENG
        ENG --> LIVE & SNAP
        LIVE & SNAP --> AI
        MKT --> BT
    end
```

- **`btc-news-radar`** answers: *"Did a new public headline or incident appear?"*
- **`What-Moves-Market` (WMM)** answers: *"How are macro, on-chain, ETF, derivatives, technicals, order flow, breakouts, close anomalies, and shock exhaustion behaving right now?"*

*(Note: A downloaded reference folder evaluated on `2026-12-20` confirmed that docs on free macro APIs, the Exhaustion & Re-Entry FSM, and keyless REST endpoints aligned directly with WMM — those capabilities are now integrated directly into WMM V2.)*

---

## 3. Seven Intelligence Layers & Twelve Monitoring Cards

Each card outputs a descriptive heuristic tone: `green` (supportive), `yellow` (mixed / unclear), `red` (adverse), or `grey` (missing / stale). Layers aggregate via **worst non-grey tone** (`red` > `yellow` > `green`). Cards older than `5 × interval + 30s` (excluding `etf`, which tracks session-date staleness internally) downgrade to `grey`.

| Layer | Principal Question | Feeding Card(s) | Poll Interval |
| :--- | :--- | :--- | :--- |
| **Macro** | Is the environment favourable? | `macro`, `exhaustion` | 10 min / 60 s |
| **On-chain** | Are holders accumulating or distributing? | `onchain` | 30 min |
| **ETF** | Is investment demand strengthening? | `etf` | 60 s (manual CSV) |
| **Derivatives** | Is the market dangerously leveraged? | `derivs`, `liqs` | 30 s |
| **Technical** | Where are the critical levels? | `technical` | 60 s |
| **Order flow** | What are buyers and sellers doing right now? | `orderflow`, `book` | 15 s / 20 s |
| **EAC** | Can the move sustain itself? | `eac`, `ccam` | 15 s / 15 s |
| *(Standalone context)* | What public headlines appeared? | `news` | 3 min |

**Divergence Banner Rule:** Whenever **≥ 3 of the 4 slow layers** (`macro`, `onchain`, `etf`, `technical`) are `green` while **`orderflow` or `eac` is `red`**, WMM raises an amber banner warning that the broader thesis may remain intact while the immediate move is vulnerable.

---

## 4. Module-by-Module Technical Specification

All production code uses **Python 3.10+ standard library only** (`requirements.txt` has zero third-party packages). All timestamps across the UI, logs shown to operators, and AI Data Packs strictly obey **`AGENTS.md`**: **`UTC` and `SGT` (`UTC+8`; `MYT` also allowed) only** — never ambiguous `"local"` time or other timezones.

### 4.1 Spot & Perpetual Order Flow Analysis (`orderflow`, `bfd/analytics.py`)
- **Spot:** completed 1m Binance spot klines via `data-api.binance.vision`:
  - $\Delta_t = 2 B_t - V_t$ (USDT buyer-initiated minus seller-initiated value)
  - $\text{Share}_W = \sum \Delta_t / \sum V_t \times 100\%$ (`None` if $\sum V_t = 0$)
  - $\text{CVD}_k = \sum_{i=1}^k \Delta_i$
- **Perp:** closed 5m **OKX `BTC-USDT-SWAP`** contract taker volume (`unit=2`, USDT). Binance futures and Bybit timed out on the development network, so perp data uses OKX 5m buckets (explicitly caveated in the UI).
- **Windows:** `15m`, `1h`, `4h`, `24h`. Evaluates 1h `flow_share_pct` (`1.0%`) vs. price direction to classify agreement, possible offer/bid absorption, or leverage-led moves.

### 4.2 Derivatives Positioning & Liquidations (`derivs`, `liqs`)
- **Funding (8h):** warned at `±0.03%`, red at `±0.06%`; annualised as `funding × 3 × 365 × 100%`.
- **Perp premium (basis):** $(\text{markPx} / \text{idxPx} - 1) \times 10{,}000\text{ bps}$.
- **OI vs. Price 4-quadrant (1h & 24h, original 5m OI endpoints):** new longs (`+px,+OI`), short covering (`+px,−OI`), new shorts (`−px,+OI`), long unwind (`−px,−OI`).
- **Liquidations:** OKX public filled liquidation orders (`sz × ctVal × bkPx` USDT). Explicitly labels actual hours of record coverage (since OKX returns only a limited recent window, not a full 24h).

### 4.3 Order-Book Liquidity (`book`)
- Binance spot REST depth (`limit=5000`); spread (bps) and bid/ask BTC & USDT liquidity inside **±0.1%, ±0.25%, ±0.5%** bands, with coverage flag.
- Compares ±0.25% total USD depth against rolling median of up to 720 local samples (~4h): `<0.5×` thin (`red`), `<0.8×` below norm (`yellow`), `>=0.8×` normal (`green`).

### 4.4 Technical Structure & Plain-Language Resistance Candidates (`technical`)
- Completed Binance spot `1d` (120), `4h` (200), `1h` (200) bars: `EMA20`/`EMA50` (4h), `RSI14` (1h), `ATR14` (1d), 20D range, and strict fractal swings ($k=2$).
- **One-click Resistance Candidates:** surfaces up to 5 deduplicated levels (>0.15% spacing) above the current 1h close with plain-English labels (4h swing highs, yesterday's UTC high, 20-day high, next \$500/\$1,000 round numbers) plus **Auto: arm nearest level** with confirmation.

### 4.5 Event-Anchored Clock — EAC (`eac`, `bfd/eac.py`)
```mermaid
stateDiagram-v2
    [*] --> disarmed
    disarmed --> waiting: Arm resistance R (records armed_ms)
    waiting --> observing: First 1m close > R after close <= R (after armed_ms)
    observing --> observing: Track completed 1m bars (1..60), CVD, VWAP, 5/15/30/45/60m reviews
    observing --> complete: 60 completed 1m bars collected
    complete --> complete: Freeze & append JSONL row to data/journal.jsonl
    waiting --> disarmed: Manual disarm / reset
    observing --> disarmed: Manual disarm / reset
    complete --> disarmed: Manual disarm / reset
```
- No hindsight triggering (candles closing at/before `armed_ms` ignored).
- Event CVD resets to `0` at anchor close; Event VWAP $= \sum V_i / \sum \text{base\_vol}_i$.
- Non-overlapping 5-minute **early warning** blocks (preceding block `delta >= 0`, current block `delta < 0`, `close <= open`, `close < event_VWAP`).
- **Failed reclaim** (close `< R`, then later open `< R`, `high >= R`, close `< R`); withdrawn on any subsequent close `> R`.
- Minute counts (`above / at / below`) sum to **60** when complete with no gaps. Persists in `data/state.json`; completed hours append to `data/journal.jsonl`.

### 4.6 Candle Close Anomaly Monitor — CCAM (`ccam`, `bfd/ccam.py`)
- Watches the **final 10%** of each UTC candle boundary:
  - `1h` (`60m`): final **6m** (UTC min `54..59`; e.g., `11:54–12:00 SGT`, earliest review `13:00 SGT`)
  - `4h` (`240m`): final **24m** (e.g., `11:36–12:00 SGT`, earliest review `13:00 SGT`)
  - `1d` (`1440m`): final **144m** (`21:36–00:00 UTC` / `05:36–08:00 SGT`, earliest review `09:00 SGT`)
- Flags any completed 1m bar in the tail window with quote turnover **or** price range (`h - l`) `>= 3.0×` the preceding baseline median (up to 360 earlier bars, excluding the most recent 60m so anomalies do not inflate their own baseline).
- Overlapping flags share **one pause** extended by the latest affected close (`earliest_review = affected_close + 60m`). Freezes affected closing price once complete. **Manual clear only** via `POST /api/ccam/clear`.
- Caveat: research documents recurring patterns near candle closes (Hansen, Kim & Kimbrough, 2024); it does *not* validate a 10% cutoff or prove manipulation.

### 4.7 Layer 4 Exhaustion & Re-Entry FSM (`exhaustion`, `bfd/exhaustion_fsm.py`)
Downside macro-shock mirror of EAC, evaluated strictly on closed **4h UTC** candle boundaries:
- **`NORMAL_IDLE`** → default calm monitoring
- **`PROVISIONAL_WEEKEND_SHOCK`** → sharp 4h drop (`<= −3.0%`) on Sat/Sun UTC while TradFi is closed
- **`S1_SHOCK_LOCK`** → confirmed macro-risk-off (`macro == red` + drop/liq burst) or drop + `>= \$10M` 1h long-liq burst; hard pause on dip bids, anchors `shock_low`
- **`S2_EXHAUSTION_FORMING`** → cooldown (`4h`) passed + Pillars A & B stop printing fresh extremes (observe only)
- **`S3_STABILIZATION_CONFIRMED`** → `2` consecutive closed 4h bars holding above `shock_low` with non-collapsing spot share (`>= −1.0%`) and de-escalated macro/liqs; returns to idle after `24h` with zero amber/red alerts. Any relapse below `shock_low` resets immediately to `S1_SHOCK_LOCK`.

### 4.8 Macro, ETF, On-Chain & BTC News Radar
- **Macro (`macro`):** Yahoo Finance daily closes (`DX-Y.NYB`, `^TNX`, `^GSPC`, `^VIX`, `GC=F`) with 1d/5d deltas, 30d Pearson correlation to `BTC-USD`, 4 risk-appetite checks (`DXY 5d < 0`, `US10Y 5d <= 0`, `S&P 500 5d > 0`, `VIX < 20`), plus alternative.me Fear & Greed.
- **ETF Flows (`etf`):** reads manual `data/etf_flows.csv`, dynamically labels `"last N sessions"` (currently seeded with verified Farside Dec 2026 totals: `2026-12-21 −\$216.6M`, `2026-12-22 −\$77.3M`, `2026-12-23 +\$19.8M`), tracks inflow streak and staleness (`> 4 days` → `STALE`).
- **On-chain (`onchain`):** Coin Metrics community API (`CapMVRVCur`, `AdrActCnt`), mempool.space recommended fees (`sat/vB`), plus `data/onchain_manual.json` (`sopr`, `exchange_reserve_trend`, `lth_supply_trend` — honestly kept `null` without a paid provider).
- **BTC News Radar (`news`, `bfd/news_radar.py`):** fetches `latest_news.json` and `collector_status.json` read-only from `https://aikeluargalee-tech.github.io/btc-news-radar/data`, filters out future-dated scheduled maintenance notices (`published_at_utc > now + 5m`), cleans upstream em-dash mojibake (`â€”` → `—`), and displays newest 8 items with source tier, categories, clickable original URLs, `SGT (UTC)` timestamps, and source health.

### 4.9 Human-AI Interactive Analysis (`Copy Data for AI` / `Preview`)
Generates a token-efficient Markdown **Data Pack** containing:
- Sequential **`Pack #no`** persisted in browser `localStorage` (Preview inspects next `#no` without incrementing).
- Exact **`Data-Time`** and **`Copied-At`** in both **`UTC`** and **`SGT`**, plus Mode (`Local live server` vs. `GitHub Pages snapshot`).
- **`## Instructions for AI`** prompt enforcing pack citation, **`UTC`/`SGT` (`MYT` allowed) only**, heuristic humility, slow-vs-fast separation, divergence checks, caveat flagging, and structured Q&A reply format.
- All 7 intelligence layers, divergence banner, resistance candidates, all 12 cards (including EAC reviews, CCAM flags, News headlines, and compact series min/max summaries). Includes `execCommand('copy')` fallback for plain HTTP LAN access.

---

## 5. First Real-World Empirical Records (Dec 2026)

### 5.1 Live EAC Breakout Record (`data/journal.jsonl`)
The first real armed resistance test (`\$47,314.3`, 4h swing high) triggered, completed all 60 minutes with **zero data gaps**, and logged automatically:

| Metric | Recorded Value |
| :--- | :--- |
| **Anchor Trigger** | `2026-12-20 13:10:00 UTC` (`21:10:00 SGT`) @ `\$47,357.1` |
| **Completed / Logged** | `2026-12-20 14:10:14 UTC` (`22:10:14 SGT`) |
| **Spot CVD / Perp Delta** | **`−\$12.22M`** / **`−\$24.89M`** |
| **Event VWAP / End Close** | `\$46,773.2` / `\$46,517.52` |
| **Closes vs. R (`\$47,314.3`)** | **`1 above / 0 at / 59 below`** (longest run above: `1 min`) |
| **Closes vs. Anchor (`\$47,357.1`)** | **`0 above / 0 at / 60 below`** |
| **Best Advance / Deepest Dip** | `+0.07%` / **`−2.99%`** |
| **Failed Reclaim / Early Warnings** | **`true`** / `[]` (broke below immediately before a 5m warning block) |

### 5.2 First 14-Day Frozen-Rule 3-Variant Backtest (`scripts/backtest_eac.py`)
Run across **`20,160` completed Binance spot 1m candles** (`2026-12-11 03:21 UTC / 11:21 SGT` → `2026-12-25 03:20 UTC / 11:20 SGT`), rolling `24h` prior high resistance, `4h` cooldown, `4h` evaluation horizon, **`30 bps` round-trip** fees + slippage (`10 bps` fee + `5 bps` slippage each way):

| Period | Events | 4h Failed Reclaims | A: Act at Signal | B: Always Wait 1h | C: Wait 1h + Flow Filter | C Skipped / Avoided / Missed +A |
| :--- | :-: | :-: | :---: | :---: | :---: | :---: |
| **Design (first 50%)** | 6 | 0/6 | `−0.523%` (win 16.7%) | `−0.313%` (win 33.3%) | `−0.920%` (win 0.0%, `n=3`) | 3 / 0 / 1 |
| **Holdout (last 50%)** | 6 | 0/6 | **`+0.883%`** (win 66.7%) | `+0.246%` (win 66.7%) | `−0.238%` (win 50.0%, `n=4`) | 2 / 0 / 1 |

**Interpretation (strictly modest):** Over this very small 14-day window (`n=12` events), the flow filter (`C`) did **not** outperform simply waiting (`B`) or acting immediately (`A`), and it skipped positive moves while encountering zero 4h failed reclaims. Following the article's own falsification rule, far larger samples (`--days 60` / `--days 90`) across varied volatility regimes are required before adopting or discarding any filter.

---

## 6. Deployment, Security & Operational Observations

| Mode | Address / Trigger | Refresh | Stateful Features |
| :--- | :--- | :--- | :--- |
| **Local Live Server** | `python run.py` → `http://127.0.0.1:8791` | 15s–60s fast, 3m news, 10m macro, 30m on-chain | EAC arm/disarm, CCAM manual clear, Exhaustion FSM, rolling book baseline, `journal.jsonl` |
| **Self-Hosted VPS / Laptop** | `DEPLOY.md` (Docker, systemd, Caddy, Tailscale, SSH) | Same as Local Live | Same + fail-closed `BFD_TOKEN` auth |
| **GitHub Pages Snapshot** | `https://aikeluargalee-tech.github.io/What-Moves-Market/` | Push + manual dispatch + `*/10 * * * *` cron | Read-only (no EAC arm/CCAM clear; shows suggested resistance levels) |

- **Observed GitHub Actions Cron Throttling (`2026-12-24`–`25`):** Although `.github/workflows/pages.yml` requests `*/10 * * * *`, GitHub's free-tier scheduler actually triggered it roughly every **4–7.5 hours** (`02:17`, `09:00`, `16:25`, `21:23 UTC` on 24 Dec; `01:35 UTC` on 25 Dec). Every run succeeded in 25–45s. For real-time breakout work, run locally or on a VPS; trigger `gh workflow run pages.yml` whenever you want an immediate snapshot refresh.
- **Security (`bfd/auth.py`):** Loopback default (`127.0.0.1`, no login needed); **refuses to start** on non-loopback addresses without `BFD_TOKEN` (unless `BFD_ALLOW_INSECURE=1`). Constant-time `hmac.compare_digest` checks `Bearer` header, `HttpOnly; SameSite=Strict` cookie (30d), or `?token=` one-shot login (`302` redirect strips query). `0.5s` delay on `401`, `4096`-byte POST cap, open `/healthz`.

---

## 7. Verification Suite & Known Limitations

- **24/24 automated unit tests passing** (`tests/test_core.py`, `tests/test_auth.py`, `tests/test_extensions.py`) covering analytics, EAC state machine, auth gates, CCAM tail windows & freeze/review, Exhaustion FSM shock→exhaustion→stabilization→relapse & weekend provisional shock, News ISO parser, and backtester detection/simulation.
- **Live & browser audits:** Zero card errors, zero JS/console errors, symmetrical `3×3` grid between wide `EAC`, `Macro`, and `BTC News Radar` at `1440px`, unclipped `Resistance (USDT)` input (`158px`), clean `U+2014` em-dash in News Radar, and confirmed strict `UTC`/`SGT` timestamps only.
- **Honest limitations:**
  1. Single spot venue (Binance `data-api.binance.vision`; no Coinbase cross-check yet).
  2. OKX 5m perp taker/OI proxy (Binance futures & Bybit unreachable from build network).
  3. Order book is a REST snapshot (vanishing/spoofed bids invisible).
  4. Manual ETF CSV (`data/etf_flows.csv`) and manual on-chain JSON (`data/onchain_manual.json` — currently `null`).
  5. Yahoo Finance macro feed is unofficial/delayed and may rate-limit datacentre IPs.
  6. Docker, systemd, and Caddy templates have not yet been executed on a live Linux/Docker host.
  7. Backtester sample (`n=12`) is exploratory only; larger multi-regime runs are next.

---

## 8. Repository Commit History (V2 Release)

| Commit | Summary |
| :--- | :--- |
| `6bd6cb6` | Initial stdlib BTC Factor Monitor (OFA, EAC, derivs, liqs, book, tech, ETF, on-chain, macro) |
| `978fa6e` | GitHub Pages snapshot builder, Actions workflow, liquidations coverage label fix |
| `45a26a4` | Self-hosting: `BFD_TOKEN` auth, Dockerfile, compose, systemd, Caddy, `DEPLOY.md`, live/snapshot auto-detect |
| `86fd545` | EAC plain-language help & one-click suggested resistance levels |
| `ef8fc53` | **Copy Data for AI** & **Preview** modal (`Pack #no`, `Data-Time`, prompt, Markdown payload) |
| `24875c9` | V1 paper (`docs/WHAT_MOVES_MARKET_PAPER.md`) |
| `b7e9650` | Strict **`UTC` / `SGT` (`MYT` allowed)** timestamps everywhere + `AGENTS.md` |
| `4ade53a` | **CCAM**, **Exhaustion & Re-Entry FSM**, **BTC News Radar** card, **3-variant backtester**, Dec 2026 ETF flows |
| `0afa11c` | Symmetrical `3×3` layout with wide `Macro`, wider EAC input, Dec 2026 ETF note, clean em-dash |

---

## 9. Next Practical Milestones

1. Run larger multi-regime replays (`python scripts/backtest_eac.py --days 60` / `--days 90`) and log results alongside future live `data/journal.jsonl` events.
2. Add a second spot venue (`Coinbase BTC-USD`) for spot cross-checking.
3. Add a simple token-protected web form to update `data/etf_flows.csv` and `data/onchain_manual.json` without SSH/CSV editing.
4. Optionally add `NQ=F`, `USD/JPY`, and `WTI` plus Twelve Data/Finnhub fallback notes (from downloaded doc 4) to harden the Macro layer against Yahoo `429` throttling.
5. Deploy 24/7 on a dedicated laptop or VPS (Tailscale/Caddy) for reliable 15–60s polling without GitHub cron delays.

---

## 10. Quick Commands

```bash
python run.py                                                       # Live local server (http://127.0.0.1:8791)
python -m unittest discover -s tests -v                             # Run all 24 unit tests
python scripts/backtest_eac.py --days 60 --lookback-hours 24        # Run 3-variant frozen-rule replay
python scripts/build_snapshot.py                                    # Build static Pages snapshot (site/)
gh workflow run pages.yml                                           # Manually refresh GitHub Pages snapshot
```
