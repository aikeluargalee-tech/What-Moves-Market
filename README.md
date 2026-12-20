# BTC Factor Monitor

A standalone, read-only dashboard that monitors the factors discussed in *"What Moves Bitcoin?"* and the follow-up
discussion note, for an unleveraged BTC/USDT spot swing trader. **Python standard library only**, no API keys.

```
python run.py            # then open http://127.0.0.1:8791
python -m unittest discover -s tests
```

## Two ways to view it

- **Live (local):** `python run.py`. Refreshes every few seconds and supports the EAC clock (arm a level, watch the hour).
- **Self-hosted (old laptop / VPS):** same app, with an optional access token, Dockerfile, systemd unit and Caddy example. See [DEPLOY.md](DEPLOY.md).
  Listening on anything but localhost requires `BFD_TOKEN`.
- **GitHub Pages snapshot:** a GitHub Actions workflow (`.github/workflows/pages.yml`) runs `scripts/build_snapshot.py`
  every ~10 minutes (GitHub cron is best-effort and can lag), runs all collectors once, and publishes a static page.
  The page shows how old the data is. GitHub Pages cannot run a Python server, so the snapshot has **no EAC** and no
  order-book depth baseline, and its minute-level order flow lags by the snapshot age. Edit `data/etf_flows.csv` and push to refresh ETF data.

## Factors (one card each)

| Card | What it shows | Source | Refresh |
|---|---|---|---|
| EAC (event-anchored hour) | Arm a resistance level; after a 1m close above it, tracks 60 completed minutes: event CVD, event VWAP, minute counts above/at/below, deepest dip, longest run, failed reclaim, 5-min early-warning blocks, 5/15/30/45/60 min reviews. Completed hours append to `data/journal.jsonl`. | Binance spot 1m + OKX perp | 15 s |
| Spot order flow (OFA) | Taker delta, delta share and CVD for spot, plus perp taker delta, across 15m/1h/4h/24h, with absorption and leverage-led readings | Binance spot, OKX | 15 s |
| Futures positioning | Funding, perp premium, OI change vs price (1h/24h) | OKX | 30 s |
| Liquidations | Long vs short forced closes | OKX | 30 s |
| Order-book liquidity | Spread, depth within 0.1/0.25/0.5%, imbalance, depth vs own 4h median | Binance spot | 20 s |
| Technical | EMA20/50 (4h), RSI, ATR, 20D range, completed 4h swing highs/lows, suggested resistance | Binance spot | 60 s |
| ETF flows | 5-session net flow, streak, staleness | **manual** `data/etf_flows.csv` | 60 s |
| On-chain | MVRV, active addresses, mempool fees; SOPR / exchange reserves / LTH supply via `data/onchain_manual.json` | Coin Metrics community, mempool.space | 30 min |
| Macro | DXY, 10Y, S&P 500, VIX, gold (1d/5d, 30d correlation to BTC), Fear & Greed | Yahoo Finance, alternative.me | 10 min |

The top row maps these onto the article's seven intelligence layers (macro, on-chain, ETF, derivatives, technical, order flow, EAC).
When most slow layers are supportive but order flow or EAC is adverse, a **divergence banner** appears (the note's "bullish thesis, vulnerable breakout" case).

## Documentation

- Full paper (thesis, math, architecture, AI Data Pack, limitations, roadmap): [docs/WHAT_MOVES_MARKET_PAPER.md](docs/WHAT_MOVES_MARKET_PAPER.md)
- Self-hosting guide (VPS, Docker, systemd, Caddy, Tailscale): [DEPLOY.md](DEPLOY.md)

## Design notes and honest limits

- Colours are transparent threshold heuristics (edit `config.json`), **not trade signals**. The articles state that no trading edge has been demonstrated.
- Binance futures and Bybit were unreachable from the build network, so perpetual data come from **OKX** (taker volume at 5-minute resolution). Perp figures are therefore not the article's per-minute Binance perp deltas. Spot uses Binance via the public `data-api.binance.vision` mirror.
- ETF flows and most on-chain metrics have no free, automatable source (Farside is bot-gated; SOPR/exchange reserves/LTH need Glassnode-type access), so they are manual-entry files and flagged **STALE** when old. The ETF CSV is seeded with the article's Dec-2024 sample rows.
- The CCAM (final-10%-of-candle anomaly monitor) and the replay/backtester from the article are **not** built yet.
- Missing minutes mark EAC comparisons invalid; EAC only triggers on closes after you arm, never on history.
- The server binds to `127.0.0.1` only. Change `port` in `config.json` if it clashes.
