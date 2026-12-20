"""Pure analytics helpers (no I/O) so they can be unit-tested."""
from __future__ import annotations

import math
from typing import Iterable, Sequence


def parse_spot_klines(raw: Iterable[Sequence]) -> list[dict]:
    """Binance spot kline rows -> dicts. delta = taker-buy value - taker-sell value (USDT)."""
    out = []
    for k in raw:
        qv = float(k[7])
        tbq = float(k[10])
        out.append({
            "t": int(k[0]), "close_t": int(k[6]),
            "o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4]),
            "bv": float(k[5]), "qv": qv, "tbq": tbq,
            "delta": 2.0 * tbq - qv,
        })
    return out


def completed(candles: list[dict], now_ms: int) -> list[dict]:
    return [c for c in candles if c["close_t"] < now_ms]


def pct(a: float | None, b: float | None) -> float | None:
    """Percent change from a to b."""
    if a is None or b is None or a == 0:
        return None
    return (b / a - 1.0) * 100.0


def window_flow(candles: list[dict], n: int) -> dict:
    w = candles[-n:]
    if not w:
        return {"n": 0, "total": 0.0, "delta": 0.0, "share": None, "price_chg": None}
    total = sum(c["qv"] for c in w)
    delta = sum(c["delta"] for c in w)
    return {
        "n": len(w), "total": total, "delta": delta,
        "share": (delta / total * 100.0) if total > 0 else None,  # undefined if no volume
        "price_chg": pct(w[0]["o"], w[-1]["c"]),
    }


def cumulative(values: list[float]) -> list[float]:
    s, out = 0.0, []
    for v in values:
        s += v
        out.append(s)
    return out


def ema(values: list[float], n: int) -> float | None:
    if len(values) < n:
        return None
    k = 2.0 / (n + 1)
    e = sum(values[:n]) / n
    for v in values[n:]:
        e = v * k + e * (1 - k)
    return e


def rsi(values: list[float], n: int = 14) -> float | None:
    if len(values) <= n:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = values[i] - values[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(values)):
        d = values[i] - values[i - 1]
        ag = (ag * (n - 1) + max(d, 0.0)) / n
        al = (al * (n - 1) + max(-d, 0.0)) / n
    if al == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + ag / al)


def atr(candles: list[dict], n: int = 14) -> float | None:
    if len(candles) <= n:
        return None
    trs = []
    for i in range(1, len(candles)):
        c, p = candles[i], candles[i - 1]
        trs.append(max(c["h"] - c["l"], abs(c["h"] - p["c"]), abs(c["l"] - p["c"])))
    a = sum(trs[:n]) / n
    for tr in trs[n:]:
        a = (a * (n - 1) + tr) / n
    return a


def swing_highs(candles: list[dict], k: int = 2) -> list[tuple[int, float]]:
    """Completed fractal highs: higher than k candles each side."""
    out = []
    for i in range(k, len(candles) - k):
        h = candles[i]["h"]
        if all(h > candles[j]["h"] for j in range(i - k, i)) and \
           all(h > candles[j]["h"] for j in range(i + 1, i + k + 1)):
            out.append((candles[i]["t"], h))
    return out


def swing_lows(candles: list[dict], k: int = 2) -> list[tuple[int, float]]:
    out = []
    for i in range(k, len(candles) - k):
        l = candles[i]["l"]
        if all(l < candles[j]["l"] for j in range(i - k, i)) and \
           all(l < candles[j]["l"] for j in range(i + 1, i + k + 1)):
            out.append((candles[i]["t"], l))
    return out


def pearson(xs: list[float], ys: list[float]) -> float | None:
    n = min(len(xs), len(ys))
    if n < 5:
        return None
    xs, ys = xs[-n:], ys[-n:]
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    return sxy / math.sqrt(sxx * syy)


def depth_stats(bids: list, asks: list, bands_pct: Sequence[float]) -> dict:
    """bids/asks: [[price, qty], ...] best first. Returns spread and depth (BTC and USDT) within bands of mid."""
    bb, ba = float(bids[0][0]), float(asks[0][0])
    mid = (bb + ba) / 2.0
    out = {"mid": mid, "spread_bps": (ba - bb) / mid * 1e4, "bands": []}
    for p in bands_pct:
        lo, hi = mid * (1 - p / 100.0), mid * (1 + p / 100.0)
        bid_btc = sum(float(q) for px, q in bids if float(px) >= lo)
        ask_btc = sum(float(q) for px, q in asks if float(px) <= hi)
        # coverage: did the fetched book reach the edge of the band?
        covered = float(bids[-1][0]) <= lo and float(asks[-1][0]) >= hi
        tot = bid_btc + ask_btc
        out["bands"].append({
            "pct": p, "bid_btc": bid_btc, "ask_btc": ask_btc,
            "bid_usd": bid_btc * mid, "ask_usd": ask_btc * mid,
            "imbalance": ((bid_btc - ask_btc) / tot * 100.0) if tot > 0 else None,
            "covered": covered,
        })
    return out


def fmt_usd(x: float | None, signed: bool = False) -> str:
    if x is None:
        return "n/a"
    sign = "+" if signed and x > 0 else ("-" if x < 0 else "")
    a = abs(x)
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            return f"{sign}${a / div:.2f}{suf}"
    return f"{sign}${a:.0f}"


def fmt_pct(x: float | None, d: int = 2, signed: bool = True) -> str:
    if x is None:
        return "n/a"
    return f"{x:+.{d}f}%" if signed else f"{x:.{d}f}%"
