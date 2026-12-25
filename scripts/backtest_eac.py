"""Frozen-rule 3-variant EAC backtester (from 'What Moves Bitcoin?', p. 8).

Compares on identical upside breakout events and a 4-hour post-anchor horizon:
  * Variant A: Act immediately at the breakout signal (trigger candle close)
  * Variant B: Always wait 60 completed minutes (enter at observation 60 close)
  * Variant C: Wait 60 minutes + flow filter (skip if min-60 close < resistance
               OR if the final 5-minute block triggered the EAC early-warning rule)

Design discipline:
  * Breakout rule (rolling prior N-hour high, strict no-lookahead) and failure
    test (close < R followed by failed reclaim within 4h) are frozen before replay.
  * Chronological split: first 50% Design period, second 50% untouched Holdout.
  * Charges configurable fee + slippage on BOTH entry and exit.

Usage:
  python scripts/backtest_eac.py                 # fetches last 14 days of Binance 1m spot
  python scripts/backtest_eac.py --days 21 --lookback-hours 24 --fee-bps 10 --slip-bps 5
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bfd import analytics as A  # noqa: E402
from bfd import eac as EAC  # noqa: E402
from bfd.http import get_json_mirrors  # noqa: E402

MIN = 60_000
HOUR = 60 * MIN
HORIZON_MIN = 240  # 4 hours from anchor


def fmt_utc_sgt(ms: int) -> str:
    u = datetime.fromtimestamp(ms / 1000.0, timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    s = datetime.fromtimestamp((ms + 8 * HOUR) / 1000.0, timezone.utc).strftime("%H:%M SGT")
    return f"{u} / {s}"


def fetch_history(bases: list[str], symbol: str, days: int, cache_dir: Path) -> list[dict]:
    cache_dir.mkdir(parents=True, exist_ok=True)
    end_ms = int(time.time() * 1000)
    end_ms -= end_ms % MIN
    start_ms = end_ms - days * 24 * HOUR
    cache_file = cache_dir / f"{symbol}_1m_{days}d_{end_ms // HOUR}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text())

    all_rows: dict[int, dict] = {}
    cursor = start_ms
    while cursor < end_ms:
        raw = get_json_mirrors(
            bases, "/api/v3/klines",
            {"symbol": symbol, "interval": "1m", "startTime": cursor, "limit": 1000},
            timeout=10,
        )
        if not raw:
            break
        batch = A.parse_spot_klines(raw)
        for c in batch:
            if c["close_t"] < end_ms:
                all_rows[c["t"]] = c
        next_cursor = batch[-1]["t"] + MIN
        if next_cursor <= cursor:
            break
        cursor = next_cursor
        time.sleep(0.08)

    out = [all_rows[t] for t in sorted(all_rows)]
    cache_file.write_text(json.dumps(out))
    return out


def detect_events(candles: list[dict], lookback_hours: int = 24,
                  cooldown_hours: int = 4) -> list[dict]:
    """Strict no-lookahead upside breakout detection against rolling prior high."""
    lb = lookback_hours * 60
    cd_ms = cooldown_hours * HOUR
    events = []
    last_trig_t = -10**18
    for i in range(lb + 1, len(candles) - HORIZON_MIN - 1):
        cur = candles[i]
        prev = candles[i - 1]
        if cur["t"] - last_trig_t < cd_ms:
            continue
        # Rolling prior high strictly before the trigger candle (excludes cur)
        R = max(c["h"] for c in candles[i - lb:i])
        if prev["c"] <= R and cur["c"] > R:
            events.append({"idx": i, "resistance": R, "anchor_ms": cur["t"] + MIN, "anchor_close": cur["c"]})
            last_trig_t = cur["t"]
    return events


def failed_reclaim_in_window(obs: list[dict], resistance: float) -> bool:
    """True if a 1m close < R is followed by a failed reclaim within obs."""
    failed = False
    below_seen = False
    for c in obs:
        if c["c"] > resistance:
            failed = False
            below_seen = False
        elif c["c"] < resistance:
            if below_seen and c["o"] < resistance and c["h"] >= resistance:
                failed = True
            below_seen = True
    return failed


def simulate_event(candles: list[dict], ev: dict, fee_bps: float, slip_bps: float) -> dict:
    """Evaluate Variants A, B, and C on one event with identical 4h end time."""
    i = ev["idx"]
    R = ev["resistance"]
    anchor_ms = ev["anchor_ms"]
    anchor_close = ev["anchor_close"]
    end_ms = anchor_ms + HORIZON_MIN * MIN

    # 4h observation window strictly after trigger close
    obs4 = [c for c in candles[i + 1:i + 1 + HORIZON_MIN + 10] if anchor_ms <= c["t"] < end_ms]
    incomplete = len(obs4) < HORIZON_MIN
    if len(obs4) < 65:
        return {"incomplete": True}

    obs1 = obs4[:60]
    exit_px = obs4[-1]["c"]
    cost_rt = 2.0 * (fee_bps + slip_bps) / 10_000.0  # entry + exit

    eac_1h = EAC.evaluate(
        [candles[i]] + obs1, R, armed_ms=candles[i]["t"] - 1,
        anchor_ms=anchor_ms, anchor_close=anchor_close, now_ms=anchor_ms + 60 * MIN,
    )
    failed_4h = failed_reclaim_in_window(obs4, R)
    best_adv_pct = (max(c["h"] for c in obs4) / anchor_close - 1.0) * 100.0
    deepest_dip_pct = (min(c["l"] for c in obs4) / anchor_close - 1.0) * 100.0

    # Variant A: act at signal (trigger close)
    ret_a = (exit_px / anchor_close - 1.0 - cost_rt) * 100.0

    # Variant B: always wait 1h (enter at obs1[-1] close)
    entry_b = obs1[-1]["c"]
    ret_b = (exit_px / entry_b - 1.0 - cost_rt) * 100.0

    # Variant C: wait 1h + flow filter (skip if min-60 close < R or final 5m early warning)
    final_5m_end = anchor_ms + 60 * MIN
    final_5m_warn = final_5m_end in (eac_1h.get("early_warnings") or [])
    skip_c = (entry_b < R) or final_5m_warn or eac_1h.get("data_gaps", False)
    ret_c = None if skip_c else ret_b
    missed_adv_c = (entry_b / anchor_close - 1.0) * 100.0

    return {
        "anchor_ms": anchor_ms,
        "resistance": R,
        "incomplete": incomplete,
        "failed_4h": failed_4h,
        "best_adv_pct": best_adv_pct,
        "deepest_dip_pct": deepest_dip_pct,
        "ret_a": ret_a,
        "ret_b": ret_b,
        "ret_c": ret_c,
        "skip_c": skip_c,
        "skip_reason": ("data_gap" if eac_1h.get("data_gaps") else
                        ("below_R" if entry_b < R else ("final_5m_warn" if final_5m_warn else None))),
        "missed_adv_1h_pct": missed_adv_c,
        "avoided_failure_c": bool(skip_c and failed_4h),
        "missed_good_c": bool(skip_c and not failed_4h and ret_a > 0),
        "minutes_paused_b": 60,
        "minutes_paused_c": HORIZON_MIN if skip_c else 60,
    }


def summarize_period(name: str, rows: list[dict]) -> dict:
    valid = [r for r in rows if not r.get("incomplete")]
    incomplete = len(rows) - len(valid)
    if not valid:
        return {"period": name, "events": 0, "incomplete": incomplete}

    def stats(vals: list[float]) -> dict:
        if not vals:
            return {"n": 0, "mean": None, "median": None, "win_pct": None}
        return {
            "n": len(vals),
            "mean": round(sum(vals) / len(vals), 3),
            "median": round(statistics.median(vals), 3),
            "win_pct": round(sum(1 for v in vals if v > 0) / len(vals) * 100.0, 1),
        }

    return {
        "period": name,
        "events": len(valid),
        "incomplete": incomplete,
        "failed_4h_count": sum(1 for r in valid if r["failed_4h"]),
        "variant_a_immediate": stats([r["ret_a"] for r in valid]),
        "variant_b_wait_1h": stats([r["ret_b"] for r in valid]),
        "variant_c_wait_1h_filter": stats([r["ret_c"] for r in valid if r["ret_c"] is not None]),
        "c_skipped": sum(1 for r in valid if r["skip_c"]),
        "c_avoided_failures": sum(1 for r in valid if r["avoided_failure_c"]),
        "c_missed_positive_a": sum(1 for r in valid if r["missed_good_c"]),
        "avg_missed_adv_1h_pct": round(sum(r["missed_adv_1h_pct"] for r in valid) / len(valid), 3),
        "total_min_paused_b": sum(r["minutes_paused_b"] for r in valid),
        "total_min_paused_c": sum(r["minutes_paused_c"] for r in valid),
    }


def print_summary(s: dict):
    print(f"\n=== {s['period']} (events={s['events']}, incomplete={s['incomplete']}) ===")
    if s["events"] == 0:
        print("  No complete breakout events found in this window.")
        return
    print(f"  4h failed reclaims: {s['failed_4h_count']}/{s['events']}")
    for k, label in (
        ("variant_a_immediate", "A: Act at signal     "),
        ("variant_b_wait_1h", "B: Always wait 1h    "),
        ("variant_c_wait_1h_filter", "C: Wait 1h + filter  "),
    ):
        st = s[k]
        if st["n"] == 0:
            print(f"  {label}: n=0 (all skipped)")
        else:
            print(f"  {label}: n={st['n']:2d} | mean={st['mean']:+.3f}% | median={st['median']:+.3f}% | win={st['win_pct']:.1f}%")
    print(f"  Filter C skipped: {s['c_skipped']} | avoided failures: {s['c_avoided_failures']} | missed positive A: {s['c_missed_positive_a']}")
    print(f"  Avg 1h wait price delta vs anchor: {s['avg_missed_adv_1h_pct']:+.3f}% | min paused B/C: {s['total_min_paused_b']}/{s['total_min_paused_c']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--lookback-hours", type=int, default=24)
    ap.add_argument("--cooldown-hours", type=int, default=4)
    ap.add_argument("--fee-bps", type=float, default=10.0)
    ap.add_argument("--slip-bps", type=float, default=5.0)
    ap.add_argument("--json-out", type=str, default=str(ROOT / "data" / "backtest_latest.json"))
    args = ap.parse_args()

    cfg = json.loads((ROOT / "config.json").read_text())
    print(f"Fetching {args.days}d of {cfg['spot_symbol']} 1m completed candles...")
    candles = fetch_history(cfg["spot_bases"], cfg["spot_symbol"], args.days, ROOT / "data" / "bt_cache")
    print(f"Loaded {len(candles):,} candles ({fmt_utc_sgt(candles[0]['t'])} -> {fmt_utc_sgt(candles[-1]['t'])})")

    events = detect_events(candles, args.lookback_hours, args.cooldown_hours)
    results = [simulate_event(candles, ev, args.fee_bps, args.slip_bps) for ev in events]
    mid = len(results) // 2
    design_s = summarize_period("Design period (first 50%)", results[:mid])
    holdout_s = summarize_period("Holdout period (last 50%)", results[mid:])

    print_summary(design_s)
    print_summary(holdout_s)
    print("\nNote: Research replay only. Fees+slippage charged on both entry and exit "
          f"({2*(args.fee_bps+args.slip_bps):.1f} bps round-trip). No trading edge claimed.")

    out = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "params": vars(args),
        "candle_count": len(candles),
        "range_start_ms": candles[0]["t"],
        "range_end_ms": candles[-1]["t"],
        "design": design_s,
        "holdout": holdout_s,
    }
    Path(args.json_out).write_text(json.dumps(out, indent=2))
    print(f"Saved report -> {args.json_out}")


if __name__ == "__main__":
    main()
