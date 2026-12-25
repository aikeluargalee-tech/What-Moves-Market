"""Factor collectors. Each returns a card dict:
{tone: green|yellow|red|grey, headline, reading, metrics:[{label,value,tone?}], series?, source, notes?}
Tone meaning: green = supportive, yellow = mixed/unclear, red = adverse, grey = no/stale data.
These are transparent heuristics for monitoring, not trade signals.
"""
from __future__ import annotations

import csv
import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from . import analytics as A
from . import ccam as CCAM
from . import eac as EAC
from . import exhaustion_fsm as EXH
from . import news_radar as NEWS
from .http import get_json, get_json_mirrors

OKX = "https://www.okx.com/api/v5"
MIN = 60_000


def now_ms() -> int:
    return int(time.time() * 1000)


def m(label, value, tone=None):
    d = {"label": label, "value": value}
    if tone:
        d["tone"] = tone
    return d


class Ctx:
    """Shared state: config, caches, persisted EAC state."""

    def __init__(self, cfg: dict, root: Path):
        self.cfg = cfg
        self.root = root
        self.data_dir = root / "data"
        self.data_dir.mkdir(exist_ok=True)
        self.lock = threading.RLock()
        self.k1m: dict[int, dict] = {}
        self.h4_closed: list[dict] = []
        self.perp5: list[dict] = []
        self.book_hist: list[float] = []
        self.ctval = 0.01
        self.spot_4h_share: float | None = None
        self.liq_1h_long: float = 0.0
        self.macro_tone: str | None = None
        self._state_path = self.data_dir / "state.json"
        self.eac_state = {"resistance": None, "armed_ms": None, "anchor_ms": None,
                          "anchor_close": None, "journaled": False}
        if self._state_path.exists():
            try:
                self.eac_state.update(json.loads(self._state_path.read_text()))
            except Exception:  # noqa: BLE001
                pass
        self._ccam_path = self.data_dir / "ccam_state.json"
        self.ccam_state = CCAM.empty_state()
        if self._ccam_path.exists():
            try:
                self.ccam_state.update(json.loads(self._ccam_path.read_text()))
            except Exception:  # noqa: BLE001
                pass
        self._exh_path = self.data_dir / "exhaustion_state.json"
        self.exh_state = EXH.empty_state()
        if self._exh_path.exists():
            try:
                self.exh_state.update(json.loads(self._exh_path.read_text()))
            except Exception:  # noqa: BLE001
                pass

    # ---- persisted EAC state
    def save_state(self):
        with self.lock:
            self._state_path.write_text(json.dumps(self.eac_state, indent=2))

    def arm(self, resistance: float):
        with self.lock:
            self.eac_state = {"resistance": float(resistance), "armed_ms": now_ms(),
                              "anchor_ms": None, "anchor_close": None, "journaled": False}
            self.save_state()

    def disarm(self):
        with self.lock:
            self.eac_state = {"resistance": None, "armed_ms": None, "anchor_ms": None,
                              "anchor_close": None, "journaled": False}
            self.save_state()

    def save_ccam(self):
        with self.lock:
            self._ccam_path.write_text(json.dumps(self.ccam_state, indent=2))

    def clear_ccam(self):
        with self.lock:
            self.ccam_state = CCAM.empty_state()
            self.ccam_state["last_cleared_ms"] = now_ms()
            self.save_ccam()

    def save_exh(self):
        with self.lock:
            self._exh_path.write_text(json.dumps(self.exh_state, indent=2))

    # ---- spot 1m candle cache (Binance spot, public mirror)
    def spot_klines(self, interval: str, limit: int, end: int | None = None):
        p = {"symbol": self.cfg["spot_symbol"], "interval": interval, "limit": limit}
        if end:
            p["endTime"] = end
        return A.parse_spot_klines(get_json_mirrors(self.cfg["spot_bases"], "/api/v3/klines", p))

    def refresh_1m(self) -> list[dict]:
        with self.lock:
            if not self.k1m:
                recent = self.spot_klines("1m", 1000)
                older = self.spot_klines("1m", 500, end=recent[0]["t"] - 1)
                fresh = older + recent
            else:
                last_t = max(self.k1m)
                need = min(1000, int((now_ms() - last_t) / MIN) + 3)
                fresh = self.spot_klines("1m", max(need, 5))
            for c in fresh:
                self.k1m[c["t"]] = c
            for t in sorted(self.k1m)[:-2200]:
                del self.k1m[t]
            return A.completed([self.k1m[t] for t in sorted(self.k1m)], now_ms())


def _tone_val(v, good, bad, higher_is_good=True):
    if v is None:
        return None
    if higher_is_good:
        return "green" if v >= good else ("red" if v <= bad else "yellow")
    return "green" if v <= good else ("red" if v >= bad else "yellow")


# --------------------------------------------------------------------------- order flow
def _perp_taker(ctx: Ctx) -> list[dict]:
    d = get_json(f"{OKX}/rubik/stat/taker-volume-contract",
                 {"instId": ctx.cfg["okx_inst"], "period": "5m", "unit": 2})
    rows = [{"t": int(r[0]), "sell": float(r[1]), "buy": float(r[2])} for r in d["data"]]
    rows.sort(key=lambda r: r["t"])
    # keep only fully closed 5m buckets
    rows = [r for r in rows if r["t"] + 5 * MIN <= now_ms()]
    ctx.perp5 = rows
    return rows


def collect_orderflow(ctx: Ctx) -> dict:
    thr = ctx.cfg["thresholds"]["flow_share_pct"]
    cs = ctx.refresh_1m()
    perp_err = None
    try:
        perp = _perp_taker(ctx)
    except Exception as e:  # noqa: BLE001
        perp, perp_err = ctx.perp5, str(e)

    wins = [("15m", 15, 3), ("1h", 60, 12), ("4h", 240, 48), ("24h", 1440, 288)]
    rows, spot1h, perp1h, px1h = [], None, None, None
    for name, mins, nb in wins:
        s = A.window_flow(cs, mins)
        pw = perp[-nb:] if perp else []
        pt = sum(b["buy"] + b["sell"] for b in pw)
        pd = sum(b["buy"] - b["sell"] for b in pw)
        pshare = (pd / pt * 100.0) if pt > 0 else None
        rows.append({"win": name, "spot_delta": s["delta"], "spot_share": s["share"],
                     "perp_delta": pd if pw else None, "perp_share": pshare,
                     "price_chg": s["price_chg"], "spot_complete": s["n"] >= mins})
        if name == "1h":
            spot1h, perp1h, px1h = s["share"], pshare, s["price_chg"]
        if name == "4h":
            ctx.spot_4h_share = s["share"]

    if spot1h is None:
        tone, head, read = "grey", "No spot data", "Spot candles unavailable."
    else:
        up = (px1h or 0) > 0
        if spot1h >= thr and up:
            tone, head = "green", "Spot buyers lifting offers, price agrees"
            read = "Buyer-initiated spot value exceeds seller-initiated and price is higher over the hour."
        elif spot1h <= -thr and not up:
            tone, head = "red", "Spot sellers hitting bids, price agrees"
            read = "Seller-initiated spot value dominates and price is lower over the hour."
        elif spot1h >= thr and not up:
            tone, head = "yellow", "Buyers paying up, price not advancing"
            read = "Taker buying is not being rewarded. Look for sellers replenishing offers (candle evidence only suggests absorption)."
        elif spot1h <= -thr and up:
            tone, head = "yellow", "Sellers hitting bids, price holding"
            read = "Aggressive selling is not pushing price down. Possible absorption by resting bids; confirm with trades/book, not candles alone."
        else:
            tone, head = "yellow", "Spot flow balanced"
            read = "No clear aggressor on spot over the last hour."
        if perp1h is not None and perp1h >= thr and spot1h < thr:
            read += " Perp buying leads while spot does not: leverage-led move (the article's cautionary case)."
            if spot1h <= -thr:
                tone = "red"
        elif perp1h is not None and perp1h <= -thr and spot1h >= thr:
            read += " Spot buying while perp sellers press: possible spot-led squeeze setup."

    spot_series = A.cumulative([c["delta"] for c in cs[-240:]])
    t_series = [c["t"] + MIN for c in cs[-240:]]
    perp_series = A.cumulative([b["buy"] - b["sell"] for b in perp[-48:]])
    return {
        "tone": tone, "headline": head, "reading": read,
        "table": {"cols": ["Window", "Spot delta", "Spot share", "Perp delta*", "Perp share*", "Price"],
                  "rows": [[r["win"] + ("" if r["spot_complete"] else " (partial)"),
                            A.fmt_usd(r["spot_delta"], True), A.fmt_pct(r["spot_share"]),
                            A.fmt_usd(r["perp_delta"], True), A.fmt_pct(r["perp_share"]),
                            A.fmt_pct(r["price_chg"])] for r in rows]},
        "series": {"spot_cvd": [[t, v] for t, v in zip(t_series, spot_series)],
                   "perp_cvd": [[b["t"] + 5 * MIN, v] for b, v in zip(perp[-48:], perp_series)]},
        "notes": ["Delta = buyer-initiated minus seller-initiated value (USDT); share = delta / total value.",
                  "Spot = Binance BTC/USDT 1m. *Perp = OKX BTC-USDT-SWAP 5m taker volume (Binance/Bybit futures are unreachable from this network).",
                  "Delta shows aggression, not who is buying or whether they will hold."]
                 + ([f"Perp feed error: {perp_err}"] if perp_err else []),
        "source": "Binance spot (data-api.binance.vision) + OKX rubik",
        "price": cs[-1]["c"] if cs else None,
    }


# --------------------------------------------------------------------------- derivatives
def collect_derivs(ctx: Ctx) -> dict:
    th = ctx.cfg["thresholds"]
    inst = ctx.cfg["okx_inst"]
    fr = get_json(f"{OKX}/public/funding-rate", {"instId": inst})["data"][0]
    funding = float(fr["fundingRate"])
    mark = float(get_json(f"{OKX}/public/mark-price", {"instType": "SWAP", "instId": inst})["data"][0]["markPx"])
    idx = float(get_json(f"{OKX}/market/index-tickers", {"instId": inst.replace("-SWAP", "")})["data"][0]["idxPx"])
    oi_hist = get_json(f"{OKX}/rubik/stat/contracts/open-interest-history", {"instId": inst, "period": "5m"})["data"]
    oi = sorted([(int(r[0]), float(r[2])) for r in oi_hist])  # (ts, OI in BTC)
    basis_bps = (mark / idx - 1) * 1e4

    def oi_chg(mins):
        k = mins // 5
        if len(oi) <= k:
            return None
        return A.pct(oi[-1 - k][1], oi[-1][1])

    oi1h, oi24h = oi_chg(60), oi_chg(1440)
    cs = list(ctx.k1m[t] for t in sorted(ctx.k1m))
    cs = A.completed(cs, now_ms())
    px1h = A.window_flow(cs, 60)["price_chg"] if cs else None
    px24h = A.window_flow(cs, 1440)["price_chg"] if cs else None

    def quad(px, oc):
        if px is None or oc is None:
            return "n/a"
        if abs(px) < 0.1 or abs(oc) < 0.2:
            return "flat / no clear change"
        if px > 0 and oc > 0:
            return "price up + OI up: new longs / leverage building"
        if px > 0 and oc < 0:
            return "price up + OI down: short covering"
        if px < 0 and oc > 0:
            return "price down + OI up: new shorts pressing"
        return "price down + OI down: long unwind"

    flags, tone = [], "green"
    if funding >= th["funding_red"] or funding <= -th["funding_red"]:
        tone = "red"
        flags.append("funding extreme")
    elif funding >= th["funding_warn"] or funding <= -th["funding_warn"]:
        tone = "yellow"
        flags.append("funding elevated" if funding > 0 else "funding negative (crowded shorts)")
    if oi24h is not None and oi24h >= th["oi_24h_warn_pct"] and (px24h or 0) >= 0:
        tone = "red" if tone == "red" else "yellow"
        flags.append("OI building into strength")
    head = "Positioning not stretched" if not flags else "; ".join(flags).capitalize()
    read = (f"1h: {quad(px1h, oi1h)}. 24h: {quad(px24h, oi24h)}. "
            "Rising OI alone cannot say which side is pressing harder; compare funding and premium.")
    return {
        "tone": tone, "headline": head, "reading": read,
        "metrics": [
            m("Funding (8h)", f"{funding * 100:+.4f}%", _tone_val(abs(funding), th["funding_warn"], th["funding_red"], False)),
            m("Annualised", f"{funding * 3 * 365 * 100:+.1f}%"),
            m("Perp premium", f"{basis_bps:+.1f} bps"),
            m("OI now", f"{oi[-1][1]:,.0f} BTC"),
            m("OI 1h", A.fmt_pct(oi1h)), m("OI 24h", A.fmt_pct(oi24h)),
            m("Price 1h / 24h", f"{A.fmt_pct(px1h)} / {A.fmt_pct(px24h)}"),
        ],
        "series": {"oi": [[t, v] for t, v in oi[-288:]]},
        "notes": ["OKX BTC-USDT-SWAP (single venue). Funding is paid every 8h; positive = longs pay shorts.",
                  "OI compared at its original 5-minute sampling endpoints."],
        "source": "OKX public",
    }


def collect_liqs(ctx: Ctx) -> dict:
    th = ctx.cfg["thresholds"]
    d = get_json(f"{OKX}/public/liquidation-orders",
                 {"instType": "SWAP", "uly": ctx.cfg["okx_inst"].replace("-SWAP", ""), "state": "filled"})["data"]
    ev = []
    for blk in d:
        for x in blk.get("details", []):
            ev.append((int(x["ts"]), x["posSide"], float(x["sz"]) * ctx.ctval * float(x["bkPx"])))
    now = now_ms()
    oldest = min((e[0] for e in ev), default=None)

    def tot(side, mins):
        return sum(v for t, s, v in ev if s == side and t >= now - mins * MIN)

    cov_min = (now - oldest) / MIN if oldest else 0
    l1, s1 = tot("long", 60), tot("short", 60)
    ctx.liq_1h_long = l1
    lall, sall = tot("long", 1440), tot("short", 1440)  # everything the endpoint returned (<= 24h)
    a = th["liq_alert_usd"]
    if not ev:
        tone, head = "grey", "No liquidation records returned"
    elif l1 >= a and l1 > 2 * s1:
        tone, head = "red", "Long liquidations: forced selling"
    elif s1 >= a and s1 > 2 * l1:
        tone, head = "yellow", "Short liquidations: forced buying (squeeze fuel)"
    elif l1 >= a or s1 >= a:
        tone, head = "yellow", "Two-sided liquidations"
    else:
        tone, head = "green", "No liquidation stress"
    read = ("Long liquidation = forced selling; short liquidation = forced buying. Voluntary exits also reduce OI, "
            "so check liquidation records before reading OI drops as squeezes.")
    return {
        "tone": tone, "headline": head, "reading": read,
        "metrics": [m("Longs liq. 1h", A.fmt_usd(l1)), m("Shorts liq. 1h", A.fmt_usd(s1)),
                    m(f"Longs liq. ({cov_min / 60:.1f}h of records)", A.fmt_usd(lall)),
                    m(f"Shorts liq. ({cov_min / 60:.1f}h of records)", A.fmt_usd(sall))],
        "notes": ["OKX only; the public endpoint returns a limited recent window (hours, not a full day), so totals are a floor."],
        "source": "OKX public",
    }


# --------------------------------------------------------------------------- order book liquidity
def collect_book(ctx: Ctx) -> dict:
    d = get_json_mirrors(ctx.cfg["spot_bases"], "/api/v3/depth", {"symbol": ctx.cfg["spot_symbol"], "limit": 5000})
    bands = [0.1, 0.25, 0.5]
    s = A.depth_stats(d["bids"], d["asks"], bands)
    b25 = s["bands"][1]
    total_usd = b25["bid_usd"] + b25["ask_usd"]
    ctx.book_hist.append(total_usd)
    ctx.book_hist = ctx.book_hist[-720:]  # ~4h at 20s
    hist = sorted(ctx.book_hist)
    med = hist[len(hist) // 2]
    rel = total_usd / med if len(hist) >= 12 and med > 0 else None
    if rel is None:
        tone, head = "yellow", "Calibrating depth baseline"
    elif rel < 0.5:
        tone, head = "red", "Thin book: price moves easily"
    elif rel < 0.8:
        tone, head = "yellow", "Depth below its recent norm"
    else:
        tone, head = "green", "Depth normal"
    imb = b25["imbalance"]
    read = (f"Within ±0.25% the book shows {A.fmt_usd(b25['bid_usd'])} bids vs {A.fmt_usd(b25['ask_usd'])} asks "
            f"(imbalance {imb:+.0f}%). A snapshot can show a large bid that vanishes before anyone sells into it.")
    cov = all(b["covered"] for b in s["bands"])
    return {
        "tone": tone, "headline": head, "reading": read,
        "metrics": [m("Spread", f"{s['spread_bps']:.2f} bps")] +
                   [m(f"Depth ±{b['pct']}%", f"{A.fmt_usd(b['bid_usd'])} / {A.fmt_usd(b['ask_usd'])}") for b in s["bands"]] +
                   [m("Depth vs 4h median", f"{rel:.2f}x" if rel else "n/a")],
        "notes": ["bid / ask depth. Single-venue spot snapshot (Binance)." + ("" if cov else " Fetched book does not fully reach the widest band.")],
        "source": "Binance spot depth",
    }


# --------------------------------------------------------------------------- technical
def collect_technical(ctx: Ctx) -> dict:
    d1 = A.completed(ctx.spot_klines("1d", 120), now_ms())
    h4 = A.completed(ctx.spot_klines("4h", 200), now_ms())
    ctx.h4_closed = h4
    h1 = A.completed(ctx.spot_klines("1h", 200), now_ms())
    px = h1[-1]["c"]
    e20 = A.ema([c["c"] for c in h4], 20)
    e50 = A.ema([c["c"] for c in h4], 50)
    r1h = A.rsi([c["c"] for c in h1], 14)
    atr_d = A.atr(d1, 14)
    hi20, lo20 = max(c["h"] for c in d1[-20:]), min(c["l"] for c in d1[-20:])
    sh = A.swing_highs(h4, 2)
    sl = A.swing_lows(h4, 2)
    above = sorted([h for _, h in sh if h > px])
    below = sorted([l for _, l in sl if l < px], reverse=True)
    suggest = above[0] if above else hi20
    # candidate levels for one-click arming (plain-language labels)
    cands = [(h, "4h swing high (price turned down here)") for h in above[:3]]
    cands.append((d1[-1]["h"], "yesterday's high"))
    cands.append((hi20, "20-day high"))
    import math
    for step, lab in ((500, "round number"), (1000, "round number")):
        cands.append((math.ceil(px / step) * step if px % step else px + step, lab))
    cands = sorted({round(p, 1): lab for p, lab in cands if p > px * 1.0005}.items())
    merged = []
    for p, lab in cands:  # drop levels within 0.15% of a nearer one
        if not merged or p / merged[-1][0] - 1 > 0.0015:
            merged.append((p, lab))
    candidates = [{"price": p, "label": lab, "dist_pct": (p / px - 1) * 100} for p, lab in merged[:5]]
    if e20 and e50:
        if px > e20 > e50:
            tone, head = "green", "Uptrend structure (price > EMA20 > EMA50, 4h)"
        elif px < e20 < e50:
            tone, head = "red", "Downtrend structure (price < EMA20 < EMA50, 4h)"
        else:
            tone, head = "yellow", "Mixed structure (4h)"
    else:
        tone, head = "grey", "Insufficient history"
    pos = (px - lo20) / (hi20 - lo20) * 100 if hi20 > lo20 else None
    read = (f"Price is {A.fmt_pct(A.pct(suggest, px))} vs the nearest completed 4h swing high "
            f"(${suggest:,.0f}). Write the level down before price crosses it; redrawing resistance after the fact "
            "makes any breakout look good in hindsight.")
    return {
        "tone": tone, "headline": head, "reading": read,
        "metrics": [
            m("Price", f"${px:,.0f}"), m("EMA20 / EMA50 (4h)", f"${e20:,.0f} / ${e50:,.0f}" if e20 and e50 else "n/a"),
            m("RSI14 (1h)", f"{r1h:.0f}" if r1h else "n/a", "yellow" if r1h and (r1h > 70 or r1h < 30) else None),
            m("ATR14 (1d)", f"{atr_d / px * 100:.1f}%" if atr_d else "n/a"),
            m("20D range", f"${lo20:,.0f} – ${hi20:,.0f}"), m("Position in 20D range", f"{pos:.0f}%" if pos is not None else "n/a"),
            m("Resistance above (4h swings)", ", ".join(f"${v:,.0f}" for v in above[:3]) or "none (price at/above recent highs)"),
            m("Support below (4h swings)", ", ".join(f"${v:,.0f}" for v in below[:3]) or "none"),
        ],
        "suggested_resistance": round(suggest, 1),
        "candidates": candidates,
        "source": "Binance spot 1h/4h/1d",
    }


# --------------------------------------------------------------------------- macro
YF = "https://query1.finance.yahoo.com/v8/finance/chart/"
MACRO = [("DXY", "DX-Y.NYB"), ("US10Y", "^TNX"), ("S&P 500", "^GSPC"), ("VIX", "^VIX"), ("Gold", "GC=F")]


def _yahoo_daily(sym: str) -> dict[str, float]:
    d = get_json(YF + sym.replace("^", "%5E"), {"range": "3mo", "interval": "1d"}, timeout=10)
    r = d["chart"]["result"][0]
    out = {}
    for ts, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
        if c is not None:
            out[datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d")] = float(c)
    return out


def _rets(series: dict[str, float], dates: list[str]):
    return [series[b] / series[a] - 1 for a, b in zip(dates, dates[1:])]


def collect_macro(ctx: Ctx) -> dict:
    th = ctx.cfg["thresholds"]
    btc = _yahoo_daily("BTC-USD")
    rows, fav = [], 0
    for name, sym in MACRO:
        try:
            s = _yahoo_daily(sym)
        except Exception as e:  # noqa: BLE001
            rows.append([name, "n/a", "n/a", "n/a", "n/a"])
            continue
        ds = sorted(s)
        last = s[ds[-1]]
        d1 = A.pct(s[ds[-2]], last)
        d5 = A.pct(s[ds[-6]], last) if len(ds) > 6 else None
        common = sorted(set(s) & set(btc))[-31:]
        corr = A.pearson(_rets(s, common), _rets(btc, common)) if len(common) > 10 else None
        rows.append([name, f"{last:,.2f}", A.fmt_pct(d1), A.fmt_pct(d5), f"{corr:+.2f}" if corr is not None else "n/a"])
        if name == "DXY" and d5 is not None and d5 < 0: fav += 1
        if name == "US10Y" and d5 is not None and d5 <= 0: fav += 1
        if name == "S&P 500" and d5 is not None and d5 > 0: fav += 1
        if name == "VIX" and last < th["vix_calm"]: fav += 1
    fng = None
    try:
        f = get_json("https://api.alternative.me/fng/", {"limit": 1})["data"][0]
        fng = (int(f["value"]), f["value_classification"])
    except Exception:  # noqa: BLE001
        pass
    if fav >= 3:
        tone, head = "green", f"Risk backdrop supportive ({fav}/4 checks)"
    elif fav <= 1:
        tone, head = "red", f"Risk backdrop adverse ({fav}/4 checks)"
    else:
        tone, head = "yellow", f"Risk backdrop mixed ({fav}/4 checks)"
    ctx.macro_tone = tone
    read = ("Checks: DXY 5d down, 10Y yield 5d not up, S&P 500 5d up, VIX below "
            f"{th['vix_calm']}. Shows appetite for risk, not entry timing. If BTC and equities fall together, look for a common cause.")
    return {
        "tone": tone, "headline": head, "reading": read,
        "table": {"cols": ["Market", "Last", "1d", "5d", "30d corr. to BTC"], "rows": rows},
        "metrics": [m("Fear & Greed", f"{fng[0]} ({fng[1]})" if fng else "n/a")],
        "notes": ["Yahoo Finance daily closes (unofficial, delayed). Correlation uses daily returns on shared dates; "
                  "equity and crypto day boundaries differ, so treat it as rough."],
        "source": "Yahoo Finance, alternative.me",
    }


# --------------------------------------------------------------------------- on-chain
def collect_onchain(ctx: Ctx) -> dict:
    th = ctx.cfg["thresholds"]
    cm = get_json("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics",
                  {"assets": "btc", "metrics": "CapMVRVCur,AdrActCnt,TxCnt", "frequency": "1d",
                   "page_size": 35, "paging_from": "end"}, timeout=15)["data"]
    mv = float(cm[-1]["CapMVRVCur"])
    adr = [float(x["AdrActCnt"]) for x in cm]
    adr7, adr30 = sum(adr[-7:]) / 7, sum(adr[-30:]) / min(30, len(adr))
    fees = get_json("https://mempool.space/api/v1/fees/recommended")
    man = {}
    p = ctx.data_dir / "onchain_manual.json"
    if p.exists():
        try:
            man = json.loads(p.read_text())
        except Exception:  # noqa: BLE001
            pass
    if mv < th["mvrv_low"]:
        tone, head = "green", "Holders broadly underwater (MVRV below %.1f)" % th["mvrv_low"]
        read = "Historically a capitulation/accumulation zone, but it can persist for a long time. Strategic context only."
    elif mv > th["mvrv_high"]:
        tone, head = "red", "Holders deep in profit (MVRV above %.1f)" % th["mvrv_high"]
        read = "Higher distribution risk. Strategic context only."
    else:
        tone, head = "yellow", "Holder profitability mid-range"
        read = "No extreme in aggregate holder profit. Strategic context only."
    read += " Transfers are not executed sales; exchange labels and coin ageing can mislead."
    ms = [m("MVRV", f"{mv:.2f}"), m("Active addresses (7d avg vs 30d)", f"{adr7:,.0f} vs {adr30:,.0f} ({A.fmt_pct(A.pct(adr30, adr7))})"),
          m("Mempool fee (fast / hour)", f"{fees['fastestFee']} / {fees['hourFee']} sat/vB")]
    for key, lab in (("sopr", "SOPR"), ("exchange_reserve_trend", "Exchange reserves"), ("lth_supply_trend", "Long-term holder supply")):
        ms.append(m(lab + " (manual)", str(man.get(key)) if man.get(key) is not None else "not entered"))
    notes = ["MVRV/active addresses: Coin Metrics community API (daily, lags ~1 day). "
             "SOPR, exchange reserves and LTH supply need a paid provider: type values into data/onchain_manual.json."]
    if man.get("updated_at"):
        notes.append(f"Manual values updated {man['updated_at']}.")
    return {"tone": tone, "headline": head, "reading": read, "metrics": ms, "notes": notes,
            "source": "Coin Metrics community, mempool.space, manual file"}


# --------------------------------------------------------------------------- ETF flows (manual CSV)
def collect_etf(ctx: Ctx) -> dict:
    p = ctx.data_dir / "etf_flows.csv"
    rows = []
    if p.exists():
        with p.open(newline="") as f:
            lines = [ln for ln in f if ln.strip() and not ln.lstrip().startswith("#")]
        for r in csv.DictReader(lines):
            try:
                rows.append((r["date"].strip(), float(r["net_flow_usd_m"])))
            except Exception:  # noqa: BLE001
                continue
    rows.sort()
    if not rows:
        return {"tone": "grey", "headline": "No ETF data", "reading": "Add rows to data/etf_flows.csv.",
                "metrics": [], "source": "manual CSV"}
    last_date = datetime.strptime(rows[-1][0], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - last_date).days
    last5 = rows[-5:]
    s5 = sum(v for _, v in last5)
    streak = 0
    for _, v in reversed(rows):
        if v > 0:
            streak += 1
        else:
            break
    stale = age > ctx.cfg["thresholds"]["etf_stale_days"]
    if stale:
        tone, head = "grey", f"STALE: latest figure is {age} days old ({rows[-1][0]})"
    elif s5 > 0 and rows[-1][1] >= 0:
        tone, head = "green", f"Net inflows over the last {len(last5)} sessions"
    elif s5 < 0:
        tone, head = "red", f"Net outflows over the last {len(last5)} sessions"
    else:
        tone, head = "yellow", "Mixed fund flows"
    read = ("Fund flows are published after the US session, often after much of the price move. "
            "Research finds BTC price can itself drive subsequent flows, so inflows during a falling price mean the market is absorbing supply. "
            "Note when each figure first reached you; mark provisional totals.")
    return {
        "tone": tone, "headline": head, "reading": read,
        "metrics": [m("Latest session", f"{rows[-1][0]}: {A.fmt_usd(rows[-1][1] * 1e6, True)}"),
                    m(f"Last {len(last5)} sessions", A.fmt_usd(s5 * 1e6, True)),
                    m("Inflow streak", f"{streak} sessions"), m("Data age", f"{age} days", "red" if stale else None)],
        "series": {"flows": [[d, v] for d, v in rows[-20:]]},
        "notes": ["US spot BTC ETFs, net flow in USD millions. Free sources (e.g. Farside) block automated access, "
                  "so paste the latest rows into data/etf_flows.csv. The seeded rows are the article's Dec-2024 example."],
        "source": "manual CSV",
    }


# --------------------------------------------------------------------------- EAC
def collect_eac(ctx: Ctx) -> dict:
    cs = ctx.refresh_1m()
    st = ctx.eac_state
    ev = EAC.evaluate(cs, st["resistance"], st["armed_ms"], st["anchor_ms"], st["anchor_close"],
                      ctx.perp5, now_ms())
    if ev.get("anchor_ms") and st["anchor_ms"] is None:
        with ctx.lock:
            st["anchor_ms"], st["anchor_close"] = ev["anchor_ms"], ev["anchor_close"]
            ctx.save_state()
    if ev.get("phase") == "complete" and not st["journaled"]:
        rep = {k: ev[k] for k in ("resistance", "anchor_ms", "anchor_close", "spot_cvd", "perp_delta", "vwap",
                                  "counts_resistance", "counts_anchor", "deepest_dip_pct", "best_advance_pct",
                                  "longest_run_above", "failed_reclaim", "early_warnings", "final_minute_recovery",
                                  "data_gaps", "last_close")}
        rep["logged_at"] = datetime.now(timezone.utc).isoformat()
        with (ctx.data_dir / "journal.jsonl").open("a") as f:
            f.write(json.dumps(rep) + "\n")
        with ctx.lock:
            st["journaled"] = True
            ctx.save_state()

    ph = ev["phase"]
    if ph == "disarmed":
        return {"tone": "grey", "headline": "Disarmed", "phase": ph,
                "reading": "Enter the resistance level you marked BEFORE the move and arm the clock.", "source": "Binance spot 1m"}
    if ph == "waiting":
        return {"tone": "yellow", "headline": f"Armed at ${ev['resistance']:,.0f}: waiting for a 1m close above",
                "phase": ph, "resistance": ev["resistance"], "last_close": ev["last_close"],
                "reading": f"Price is {ev['dist_pct']:+.2f}% from the level. A trigger needs a 1m close above it after a close at or below.",
                "source": "Binance spot 1m"}
    # observing / complete
    if ev["failed_reclaim"] or ev["last_close"] < ev["resistance"]:
        tone, head = "red", "Breakout weakened"
    elif ev["early_warnings"] or (ev["vs_vwap_pct"] is not None and ev["vs_vwap_pct"] < 0):
        tone, head = "yellow", "Breakout under pressure"
    else:
        tone, head = "green", "Breakout holding"
    reasons = []
    if ev["failed_reclaim"]: reasons.append("failed reclaim of resistance")
    if ev["early_warnings"]: reasons.append(f"{len(ev['early_warnings'])} early-warning block(s) (provisional)")
    if ev["last_close"] < ev["resistance"]: reasons.append("price back below resistance")
    if ev["vs_vwap_pct"] is not None and ev["vs_vwap_pct"] < 0: reasons.append("price below event VWAP")
    if ev["data_gaps"]: reasons.append("missing minutes: comparisons invalid")
    if ev["final_minute_recovery"]: reasons.append("final-minute recovery above resistance (comment separately)")
    if ph == "observing":
        remain = max(0, (ev["review_ms"] - now_ms()) // MIN)
        head += f" • {ev['minutes_observed']}/60 min • review in {remain} min"
        read = "New-exposure pause stays in force until the hour completes and you clear it. " + ("; ".join(reasons) or "No warning flags so far.")
    else:
        head = "Hour complete: " + head
        read = "Report frozen and logged to data/journal.jsonl. Even a strong report leaves the decision with you. " + ("; ".join(reasons) or "")
    out = dict(ev)
    out.update({"tone": tone, "headline": head, "reading": read, "source": "Binance spot 1m + OKX 5m taker"})
    out.pop("price_series", None)
    return out


# --------------------------------------------------------------------------- CCAM (final 10% anomaly monitor)
def collect_ccam(ctx: Ctx) -> dict:
    cs = ctx.refresh_1m()
    th = ctx.cfg["thresholds"]
    ratio_th = float(th.get("ccam_ratio_threshold", 3.0))
    now = now_ms()
    with ctx.lock:
        new_st, info = CCAM.evaluate(cs, ctx.ccam_state, now, ratio_threshold=ratio_th)
        if new_st != ctx.ccam_state:
            ctx.ccam_state = new_st
            ctx.save_ccam()
        st = dict(ctx.ccam_state)

    active_tfs = [w["tf"] for w in info["windows"] if w["active"]]
    if st["paused"]:
        tone = "yellow" if info["ready_to_review"] else "red"
        head = ("CCAM pause ready for manual review" if info["ready_to_review"]
                else "CCAM PAUSE active — anomaly flagged near close")
        read = ("New-exposure pause stays in force until the earliest review time and you manually clear it. "
                "Existing BTC positions follow your separate risk plan immediately.")
    elif active_tfs:
        tone = "yellow"
        head = f"Watching final 10% of {', '.join(active_tfs)} UTC candle(s)"
        read = (f"Comparing completed 1m turnover and range against preceding baseline median "
                f"(flag threshold: >= {ratio_th:.1f}x). No anomaly flagged yet.")
    elif not info["baseline_ok"]:
        tone, head = "grey", "Calibrating CCAM baseline"
        read = "Waiting for enough completed 1m history to form turnover/range medians."
    else:
        tone, head = "green", "No close-window anomaly active"
        read = (f"Quiet outside/inside watch windows. Latest 1m bar vs median: "
                f"turnover {info['latest_ratio_qv'] or 0:.2f}x, range {info['latest_ratio_rng'] or 0:.2f}x "
                f"(threshold {ratio_th:.1f}x).")

    return {
        "tone": tone,
        "headline": head,
        "reading": read,
        "paused": st["paused"],
        "ready_to_review": info["ready_to_review"],
        "affected_close_ms": st["affected_close_ms"],
        "earliest_review_ms": st["earliest_review_ms"],
        "frozen_close": st["frozen_close"],
        "flags": st["flags"][-6:],
        "windows": info["windows"],
        "ratio_threshold": ratio_th,
        "baseline_n": info["baseline_n"],
        "latest_ratio_qv": info["latest_ratio_qv"],
        "latest_ratio_rng": info["latest_ratio_rng"],
        "notes": [
            "Final 10% UTC candle windows: 1h = 6m, 4h = 24m, 1d = 144m. Overlapping flags share one pause.",
            "Research documents recurring patterns near candle closes; it does NOT validate a 10% cutoff or prove manipulation.",
        ],
        "source": "Binance spot 1m",
    }


# --------------------------------------------------------------------------- Layer 4 Exhaustion & Re-Entry FSM
def collect_exhaustion(ctx: Ctx) -> dict:
    h4 = ctx.h4_closed
    if not h4:
        h4 = A.completed(ctx.spot_klines("4h", 60), now_ms())
        ctx.h4_closed = h4
    th = ctx.cfg["thresholds"]
    with ctx.lock:
        new_st, info = EXH.evaluate(
            h4, ctx.macro_tone, ctx.spot_4h_share, ctx.liq_1h_long, ctx.exh_state, now_ms(),
            shock_drop_pct=float(th.get("exhaustion_shock_drop_pct", 3.0)),
            liq_shock_usd=float(th.get("exhaustion_liq_shock_usd", 10_000_000.0)),
            cooldown_hours=int(th.get("exhaustion_cooldown_hours", 4)),
            confirm_4h_bars=int(th.get("exhaustion_confirm_4h_bars", 2)),
        )
        if new_st != ctx.exh_state:
            ctx.exh_state = new_st
            ctx.save_exh()

    s_name = info["state"]
    tone = {
        "NORMAL_IDLE": "green",
        "S3_STABILIZATION_CONFIRMED": "green",
        "S2_EXHAUSTION_FORMING": "yellow",
        "PROVISIONAL_WEEKEND_SHOCK": "yellow",
        "S1_SHOCK_LOCK": "red",
    }.get(s_name, "grey")
    return {
        "tone": tone,
        "headline": f"State: {s_name}",
        "reading": f"{info['posture']}. {info['reason']}",
        "metrics": [
            m("Pillar A (Macro)", info["pillar_a"]["detail"], info["pillar_a"]["status"]),
            m("Pillar B (BTC 4h/flow)", info["pillar_b"]["detail"], info["pillar_b"]["status"]),
            m("Shock anchor low", f"${info['shock_low']:,.1f}" if info["shock_low"] else "none"),
            m("S2 confirm bars", f"{info['s2_confirm_bars']}/{info['confirm_4h_target']}"),
        ],
        "state_name": s_name,
        "posture": info["posture"],
        "shock_low": info["shock_low"],
        "last_4h_bar_end_ms": info["last_4h_bar_end_ms"],
        "history": info["history"],
        "notes": [
            "Downside macro-shock counterpart to the upside breakout EAC (evaluated on closed 4h UTC bars).",
            "Adapted from your companion Exhaustion & Re-Entry FSM spec; thresholds are heuristics, not trade signals.",
        ],
        "source": "Binance 4h + Macro + OKX liqs",
    }


# --------------------------------------------------------------------------- BTC News Radar (public JSON)
def collect_news(ctx: Ctx) -> dict:
    base = ctx.cfg.get("news_radar_url", NEWS.DEFAULT_BASE)
    res = NEWS.fetch_news(base_url=base, now_ms=now_ms(), limit=8)
    st = res["overall_status"]
    if res["stale_warning"]:
        tone = "grey"
    elif st == "OK":
        tone = "green"
    elif st == "DEGRADED":
        tone = "yellow"
    else:
        tone = "red"
    src_txt = (f"{res['healthy_sources']}/{res['enabled_sources']} sources healthy"
               if res["healthy_sources"] is not None else f"status: {st}")
    head = f"BTC News Radar: {st} ({src_txt})"
    read = ("Public headlines collected by your separate btc-news-radar repo (read-only). "
            "Future-dated scheduled maintenance notices are filtered out here.")
    if res["future_skipped"]:
        read += f" ({res['future_skipped']} future-dated item(s) skipped.)"
    return {
        "tone": tone,
        "headline": head,
        "reading": read,
        "items": res["items"],
        "generated_ms": res["generated_ms"],
        "overall_status": st,
        "notes": [
            "Collection is not analysis. Always verify claims against the original source link.",
            "Source repo: aikeluargalee-tech/btc-news-radar (best-effort GitHub Actions refresh).",
        ],
        "source": "btc-news-radar Pages JSON",
    }


COLLECTORS = {
    # name: (function, interval seconds)
    "orderflow": (collect_orderflow, 15),
    "eac": (collect_eac, 15),
    "ccam": (collect_ccam, 15),
    "derivs": (collect_derivs, 30),
    "liqs": (collect_liqs, 30),
    "book": (collect_book, 20),
    "technical": (collect_technical, 60),
    "exhaustion": (collect_exhaustion, 60),
    "macro": (collect_macro, 600),
    "onchain": (collect_onchain, 1800),
    "etf": (collect_etf, 60),
    "news": (collect_news, 180),
}
