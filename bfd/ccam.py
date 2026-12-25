"""Candle Close Anomaly Monitor (CCAM) — pure evaluator (no I/O).

Watches the final 10% of each UTC candle (1h, 4h, 1d) for unusual quote turnover
or price range (high - low) relative to comparable earlier completed 1m candles:
  * 1h UTC candle (60m):   final 6m   (UTC minute 54..59)
  * 4h UTC candle (240m):  final 24m  (UTC 4h offset 216..239)
  * 1d UTC candle (1440m): final 144m (UTC day offset 1296..1439)

A flag pauses new exposure immediately; at the affected candle close the close
price is frozen and earliest_review = affected_close + 60m. Overlapping flags
share one pause extended by the latest affected close. Only manual clear resets it.

Heuristic caveat: research documents recurring intraday patterns near the close,
but does NOT validate a 10% cutoff or establish manipulation.
"""
from __future__ import annotations

import statistics

MIN = 60_000
HOUR = 60 * MIN
DAY = 24 * HOUR

FRAMES = (
    ("1h", HOUR, 6),
    ("4h", 4 * HOUR, 24),
    ("1d", DAY, 144),
)


def empty_state() -> dict:
    return {
        "paused": False,
        "flags": [],            # recent flag dicts (capped)
        "affected_close_ms": None,
        "earliest_review_ms": None,
        "frozen_close": None,
        "last_cleared_ms": None,
    }


def active_windows(now_ms: int) -> list[dict]:
    """Current watch windows for 1h, 4h, 1d UTC candles."""
    out = []
    for label, period, tail_min in FRAMES:
        start_period = (now_ms // period) * period
        close_ms = start_period + period
        watch_start = close_ms - tail_min * MIN
        out.append({
            "tf": label,
            "tail_min": tail_min,
            "watch_start_ms": watch_start,
            "close_ms": close_ms,
            "earliest_review_ms": close_ms + HOUR,
            "active": watch_start <= now_ms < close_ms,
        })
    return out


def _in_final_10(candle_open_ms: int, period_ms: int, tail_min: int) -> tuple[bool, int]:
    """Returns (is_in_final_10pct, affected_close_ms)."""
    close_ms = ((candle_open_ms // period_ms) + 1) * period_ms
    return candle_open_ms >= close_ms - tail_min * MIN, close_ms


def evaluate(candles: list[dict], prev_state: dict | None, now_ms: int,
             ratio_threshold: float = 3.0, min_baseline: int = 30) -> tuple[dict, dict]:
    """Evaluate completed 1m candles against rolling median turnover/range.

    Returns (new_state, summary_dict).
    """
    st = dict(empty_state())
    if prev_state:
        st.update(prev_state)
    st["flags"] = list(st.get("flags") or [])

    cs = sorted(candles, key=lambda c: c["t"])
    windows = active_windows(now_ms)
    if len(cs) <= min_baseline:
        return st, {
            "windows": windows,
            "baseline_ok": False,
            "baseline_n": len(cs),
            "median_qv": None,
            "median_rng": None,
            "latest_ratio_qv": None,
            "latest_ratio_rng": None,
            "ratio_threshold": ratio_threshold,
            "ready_to_review": False,
        }

    # Build baseline from candles BEFORE the last 24h? Use preceding 6h (<= 360 bars)
    # excluding the final 3h so anomalies don't inflate their own baseline.
    base_pool = cs[:-60] if len(cs) > min_baseline + 60 else cs[:-1]
    base_pool = base_pool[-360:]
    qvs = [c["qv"] for c in base_pool if c["qv"] > 0]
    rngs = [c["h"] - c["l"] for c in base_pool if c["h"] >= c["l"]]
    med_qv = statistics.median(qvs) if len(qvs) >= min_baseline else None
    med_rng = statistics.median(rngs) if len(rngs) >= min_baseline else None

    # Only scan recently completed candles (after last clear & within last 3h) for new flags
    cutoff = max(now_ms - 3 * HOUR, (st["last_cleared_ms"] or 0))
    known = {(f["t"], f["tf"]) for f in st["flags"]}
    new_flags = []
    if med_qv and med_qv > 0 and med_rng is not None:
        for c in cs:
            if c["t"] + MIN <= cutoff:
                continue
            r_qv = c["qv"] / med_qv if med_qv > 0 else 0.0
            r_rng = (c["h"] - c["l"]) / med_rng if med_rng > 0 else 0.0
            if r_qv < ratio_threshold and r_rng < ratio_threshold:
                continue
            for tf, period_ms, tail_min in FRAMES:
                in_tail, close_ms = _in_final_10(c["t"], period_ms, tail_min)
                if not in_tail or (c["t"], tf) in known:
                    continue
                reason = []
                if r_qv >= ratio_threshold:
                    reason.append(f"turnover {r_qv:.1f}x")
                if r_rng >= ratio_threshold:
                    reason.append(f"range {r_rng:.1f}x")
                flag = {
                    "t": c["t"],
                    "tf": tf,
                    "close_ms": close_ms,
                    "ratio_qv": round(r_qv, 2),
                    "ratio_rng": round(r_rng, 2),
                    "reason": ", ".join(reason),
                }
                new_flags.append(flag)
                known.add((c["t"], tf))

    if new_flags:
        st["flags"] = (st["flags"] + new_flags)[-40:]
        st["paused"] = True
        latest_close = max(f["close_ms"] for f in new_flags)
        if st["affected_close_ms"] is None or latest_close > st["affected_close_ms"]:
            st["affected_close_ms"] = latest_close
            st["earliest_review_ms"] = latest_close + HOUR
            st["frozen_close"] = None

    # Freeze affected candle closing price once that minute has closed
    if st["paused"] and st["affected_close_ms"] and st["frozen_close"] is None:
        target_open = st["affected_close_ms"] - MIN
        for c in reversed(cs):
            if c["t"] == target_open:
                st["frozen_close"] = c["c"]
                break

    last = cs[-1]
    latest_r_qv = (last["qv"] / med_qv) if med_qv and med_qv > 0 else None
    latest_r_rng = ((last["h"] - last["l"]) / med_rng) if med_rng and med_rng > 0 else None
    ready = bool(st["paused"] and st["earliest_review_ms"] and now_ms >= st["earliest_review_ms"])

    return st, {
        "windows": windows,
        "baseline_ok": bool(med_qv),
        "baseline_n": len(base_pool),
        "median_qv": med_qv,
        "median_rng": med_rng,
        "latest_ratio_qv": round(latest_r_qv, 2) if latest_r_qv is not None else None,
        "latest_ratio_rng": round(latest_r_rng, 2) if latest_r_rng is not None else None,
        "ratio_threshold": ratio_threshold,
        "ready_to_review": ready,
    }
