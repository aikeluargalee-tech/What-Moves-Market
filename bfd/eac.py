"""Event-Anchored Clock (EAC) from the article.

Rules (all measured on COMPLETED one-minute spot candles):
  * The user marks resistance R *before* the move (armed_ms = arming time).
  * Trigger = first 1m candle that closes above R after a close at/below R, closing after arming.
  * Anchor = trigger candle close time. Observation k = the candle opening at anchor+(k-1) min,
    so observation 60 ends at anchor+60 min. Event CVD starts at zero at the anchor.
  * Event VWAP = sum(spot USDT traded) / sum(spot BTC traded) since anchor.
  * Reviews at 5/15/30/45/60 minutes.
  * Early warning (provisional): non-overlapping 5-min blocks from the anchor; a block with
    delta >= 0 followed by a block with delta < 0 that closes <= its open and below event VWAP.
  * Failed reclaim: a close below R, then a later candle that opens below R, reaches R and closes
    back below. Withdrawn if any later minute closes above R.
  * Hour report: minute counts above/at/below each reference (sum to 60 when complete), deepest dip,
    longest run above R, last retest, flags.
"""
from __future__ import annotations

MIN = 60_000
OBS_MINUTES = 60
REVIEWS = (5, 15, 30, 45, 60)


def find_trigger(candles: list[dict], resistance: float, armed_ms: int) -> dict | None:
    for prev, cur in zip(candles, candles[1:]):
        if cur["close_t"] + 1 <= armed_ms:
            continue
        if cur["c"] > resistance and prev["c"] <= resistance:
            return cur
    return None


def _perp_sum(perp5: list[dict] | None, start_ms: int, end_ms: int) -> dict | None:
    """Sum perp 5m taker buckets fully inside [start, end]."""
    if not perp5:
        return None
    bs = [b for b in perp5 if b["t"] >= start_ms and b["t"] + 5 * MIN <= end_ms]
    if not bs:
        return None
    buy = sum(b["buy"] for b in bs)
    sell = sum(b["sell"] for b in bs)
    return {"delta": buy - sell, "total": buy + sell, "minutes": 5 * len(bs)}


def evaluate(candles: list[dict], resistance: float | None, armed_ms: int | None,
             anchor_ms: int | None = None, anchor_close: float | None = None,
             perp5: list[dict] | None = None, now_ms: int = 0) -> dict:
    if resistance is None or armed_ms is None:
        return {"phase": "disarmed"}
    cs = sorted(candles, key=lambda c: c["t"])
    if not cs:
        return {"phase": "waiting", "resistance": resistance, "last_close": None}
    last_close = cs[-1]["c"]

    if anchor_ms is None:
        trig = find_trigger(cs, resistance, armed_ms)
        if trig is None:
            return {"phase": "waiting", "resistance": resistance, "last_close": last_close,
                    "dist_pct": (resistance / last_close - 1) * 100.0}
        anchor_ms = trig["t"] + MIN
        anchor_close = trig["c"]

    end_ms = anchor_ms + OBS_MINUTES * MIN
    obs = [c for c in cs if anchor_ms <= c["t"] < end_ms]
    n = len(obs)
    elapsed_complete = max(0, min(OBS_MINUTES, (now_ms - anchor_ms) // MIN)) if now_ms else n
    gaps = n < elapsed_complete
    R = resistance

    # running series
    cvd, qsum, bsum = 0.0, 0.0, 0.0
    cvd_series, vwap_series = [], []
    for c in obs:
        cvd += c["delta"]
        qsum += c["qv"]
        bsum += c["bv"]
        cvd_series.append([c["t"] + MIN, cvd])
        vwap_series.append(qsum / bsum if bsum else None)
    vwap = vwap_series[-1] if vwap_series else None

    def counts(ref: float | None) -> dict | None:
        if ref is None:
            return None
        return {"above": sum(1 for c in obs if c["c"] > ref),
                "at": sum(1 for c in obs if c["c"] == ref),
                "below": sum(1 for c in obs if c["c"] < ref)}

    low = min((c["l"] for c in obs), default=None)
    high = max((c["h"] for c in obs), default=None)

    run = best = 0
    for c in obs:
        run = run + 1 if c["c"] > R else 0
        best = max(best, run)

    last_retest = None
    seen_above = False
    for c in obs:
        if seen_above and c["l"] <= R:
            last_retest = c["t"]
        if c["c"] > R:
            seen_above = True

    failed, failed_t, below_seen = False, None, False
    for c in obs:
        if c["c"] > R:
            failed, failed_t, below_seen = False, None, False
        elif c["c"] < R:
            if below_seen and c["o"] < R and c["h"] >= R:
                failed, failed_t = True, c["t"] + MIN
            below_seen = True

    # early warning on non-overlapping 5-minute blocks
    blocks, warnings = [], []
    cq, cb = 0.0, 0.0
    for i in range(0, n - n % 5, 5):
        blk = obs[i:i + 5]
        cq += sum(c["qv"] for c in blk)
        cb += sum(c["bv"] for c in blk)
        blocks.append({
            "end": blk[-1]["t"] + MIN, "delta": sum(c["delta"] for c in blk),
            "open": blk[0]["o"], "close": blk[-1]["c"], "vwap": (cq / cb) if cb else None,
        })
    for i in range(1, len(blocks)):
        a, b = blocks[i - 1], blocks[i]
        if a["delta"] >= 0 and b["delta"] < 0 and b["close"] <= b["open"] and \
           b["vwap"] is not None and b["close"] < b["vwap"]:
            warnings.append(b["end"])

    reviews = []
    for k in REVIEWS:
        if n >= k:
            sl = obs[:k]
            q = sum(c["qv"] for c in sl)
            b = sum(c["bv"] for c in sl)
            v = q / b if b else None
            perp = _perp_sum(perp5, anchor_ms, anchor_ms + k * MIN)
            reviews.append({
                "k": k, "spot_cvd": sum(c["delta"] for c in sl), "close": sl[-1]["c"], "vwap": v,
                "vs_vwap_pct": ((sl[-1]["c"] / v - 1) * 100.0) if v else None,
                "vs_resistance_pct": (sl[-1]["c"] / R - 1) * 100.0,
                "perp_delta": perp["delta"] if perp else None,
            })

    complete = n >= OBS_MINUTES
    final_min_recovery = bool(complete and n >= 2 and obs[-1]["c"] > R and obs[-2]["c"] < R)
    perp_now = _perp_sum(perp5, anchor_ms, min(end_ms, now_ms or end_ms))

    return {
        "phase": "complete" if complete else "observing",
        "resistance": R, "armed_ms": armed_ms,
        "anchor_ms": anchor_ms, "anchor_close": anchor_close, "review_ms": end_ms,
        "minutes_observed": n, "data_gaps": gaps,
        "spot_cvd": cvd, "perp_delta": perp_now["delta"] if perp_now else None,
        "perp_minutes": perp_now["minutes"] if perp_now else 0,
        "vwap": vwap, "last_close": cs[-1]["c"],
        "vs_vwap_pct": ((cs[-1]["c"] / vwap - 1) * 100.0) if vwap else None,
        "counts_resistance": counts(R), "counts_anchor": counts(anchor_close),
        "deepest_dip_pct": ((low / R - 1) * 100.0) if low else None,
        "deepest_dip_vs_anchor_pct": ((low / anchor_close - 1) * 100.0) if (low and anchor_close) else None,
        "best_advance_pct": ((high / anchor_close - 1) * 100.0) if (high and anchor_close) else None,
        "longest_run_above": best, "last_retest_ms": last_retest,
        "failed_reclaim": failed, "failed_reclaim_ms": failed_t,
        "early_warnings": warnings, "reviews": reviews,
        "final_minute_recovery": final_min_recovery,
        "cvd_series": cvd_series,
        "price_series": [[c["t"] + MIN, c["c"]] for c in obs],
    }
