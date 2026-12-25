"""Layer 4 Stage-1 Exhaustion & Re-Entry FSM — pure evaluator (no I/O).

Adapted from the operator's companion spec (`Exhaustion & Re-Entry State Machine`),
acting as the downside macro-shock mirror of the upside breakout EAC:
  * NORMAL_IDLE                  -> normal passive monitoring
  * PROVISIONAL_WEEKEND_SHOCK    -> sharp BTC drop on Sat/Sun UTC while TradFi is closed
  * S1_SHOCK_LOCK                -> confirmed Risk-Off shock (pause mean-reversion dip bids)
  * S2_EXHAUSTION_FORMING        -> cooldown elapsed + no new shock extreme (observe only)
  * S3_STABILIZATION_CONFIRMED   -> consecutive closed 4h bars hold with spot absorption

Evaluates strictly on closed 4h candle boundaries to reduce wick whipsaws.
Transparent research heuristic — not a trading signal.
"""
from __future__ import annotations

from datetime import datetime, timezone

HOUR = 3_600_000
H4 = 4 * HOUR

POSTURES = {
    "NORMAL_IDLE": "Normal passive monitoring / spot limit rotations",
    "PROVISIONAL_WEEKEND_SHOCK": "HARD PAUSE on dip bids (weekend shock; confirm at CME/TradFi reopen)",
    "S1_SHOCK_LOCK": "HARD PAUSE on all mean-reversion dip bids",
    "S2_EXHAUSTION_FORMING": "OBSERVE ONLY (anti-dead-cat-bounce buffer; no bids restored yet)",
    "S3_STABILIZATION_CONFIRMED": "Stabilization confirmed (staged review only; clears to idle after 24h calm)",
}


def empty_state() -> dict:
    return {
        "state": "NORMAL_IDLE",
        "entered_ms": None,
        "shock_low": None,
        "shock_bar_t": None,
        "last_eval_4h_t": None,
        "s2_confirm_bars": 0,
        "s3_calm_since_ms": None,
        "history": [],
    }


def _is_weekend_utc(ts_ms: int) -> bool:
    return datetime.fromtimestamp(ts_ms / 1000.0, timezone.utc).weekday() >= 5


def evaluate(h4_closed: list[dict], macro_tone: str | None, spot_4h_share: float | None,
             liq_1h_long_usd: float, prev_state: dict | None, now_ms: int,
             shock_drop_pct: float = 3.0, liq_shock_usd: float = 10_000_000.0,
             cooldown_hours: int = 4, confirm_4h_bars: int = 2) -> tuple[dict, dict]:
    st = dict(empty_state())
    if prev_state:
        st.update(prev_state)
    st["history"] = list(st.get("history") or [])

    if not h4_closed:
        return st, {
            "state": st["state"], "posture": POSTURES[st["state"]],
            "pillar_a": {"label": "Pillar A (Macro)", "status": macro_tone or "grey", "ok": macro_tone != "red"},
            "pillar_b": {"label": "Pillar B (BTC 4h/flow)", "status": "grey", "ok": False, "detail": "no 4h bars"},
            "reason": "Insufficient closed 4h candles.",
        }

    bar = h4_closed[-1]
    bar_t = bar["t"]
    bar_chg_pct = (bar["c"] / bar["o"] - 1.0) * 100.0 if bar["o"] else 0.0
    weekend = _is_weekend_utc(bar_t)

    # Pillar A (Macro risk-off pressure)
    macro_adverse = (macro_tone == "red")
    pillar_a_ok = not macro_adverse
    pillar_a_detail = (
        "weekend (TradFi closed — unconfirmed)" if weekend
        else ("macro adverse (red)" if macro_adverse else f"macro {macro_tone or 'unknown'}")
    )

    # Pillar B (BTC spot / liquidation stress on the latest closed 4h bar)
    sharp_drop = bar_chg_pct <= -shock_drop_pct
    liq_burst = liq_1h_long_usd >= liq_shock_usd
    heavy_spot_sell = (spot_4h_share is not None and spot_4h_share <= -3.0)
    made_new_low = st["shock_low"] is not None and bar["l"] < st["shock_low"]
    btc_stress = sharp_drop or liq_burst or heavy_spot_sell
    pillar_b_ok = not btc_stress and not made_new_low
    b_parts = [f"4h {bar_chg_pct:+.2f}%"]
    if spot_4h_share is not None:
        b_parts.append(f"spot 4h share {spot_4h_share:+.2f}%")
    if liq_burst:
        b_parts.append(f"long liq burst ${liq_1h_long_usd/1e6:.1f}M")
    if made_new_low:
        b_parts.append("new shock low")
    pillar_b_detail = ", ".join(b_parts)

    def transition(new_state: str, reason: str):
        old = st["state"]
        if new_state != old:
            st["history"] = (st["history"] + [{
                "t": bar_t + H4, "from": old, "to": new_state, "reason": reason,
            }])[-15:]
            st["state"] = new_state
            st["entered_ms"] = bar_t + H4
        return reason

    cur = st["state"]
    reason = "Holding current state (no new closed 4h boundary)."

    if st["last_eval_4h_t"] != bar_t:
        st["last_eval_4h_t"] = bar_t
        bar_end_ms = bar_t + H4

        shock_red = (macro_adverse and (sharp_drop or liq_burst)) or (sharp_drop and liq_burst)
        weekend_shock = weekend and sharp_drop

        if cur == "NORMAL_IDLE":
            if shock_red:
                st["shock_low"] = bar["l"]
                st["shock_bar_t"] = bar_t
                st["s2_confirm_bars"] = 0
                st["s3_calm_since_ms"] = None
                reason = transition("S1_SHOCK_LOCK", f"Confirmed shock ({pillar_a_detail}; {pillar_b_detail})")
            elif weekend_shock:
                st["shock_low"] = bar["l"]
                st["shock_bar_t"] = bar_t
                st["s2_confirm_bars"] = 0
                st["s3_calm_since_ms"] = None
                reason = transition("PROVISIONAL_WEEKEND_SHOCK", f"Weekend sharp drop ({pillar_b_detail})")
            else:
                reason = f"No macro shock trigger ({pillar_a_detail}; {pillar_b_detail})."

        elif cur in ("S1_SHOCK_LOCK", "PROVISIONAL_WEEKEND_SHOCK"):
            if made_new_low:
                st["shock_low"] = bar["l"]
                st["shock_bar_t"] = bar_t
            if cur == "PROVISIONAL_WEEKEND_SHOCK" and not weekend and macro_adverse:
                reason = transition("S1_SHOCK_LOCK", "TradFi reopened with adverse macro — escalated to S1 shock lock.")
            else:
                elapsed_h = (bar_end_ms - (st["entered_ms"] or bar_end_ms)) / HOUR
                if elapsed_h >= cooldown_hours and pillar_a_ok and pillar_b_ok:
                    st["s2_confirm_bars"] = 0
                    reason = transition("S2_EXHAUSTION_FORMING",
                                        f"Cooldown ({cooldown_hours}h) met and Pillars A+B stopped making shock extremes.")
                elif cur == "PROVISIONAL_WEEKEND_SHOCK" and not weekend and pillar_a_ok and pillar_b_ok and elapsed_h >= cooldown_hours:
                    st["s2_confirm_bars"] = 0
                    reason = transition("S2_EXHAUSTION_FORMING", "Weekend shock stabilized on TradFi reopen.")
                else:
                    reason = f"Lock holds (cooldown {elapsed_h:.0f}/{cooldown_hours}h; {pillar_a_detail}; {pillar_b_detail})."

        elif cur == "S2_EXHAUSTION_FORMING":
            if made_new_low or shock_red:
                st["shock_low"] = min(st["shock_low"], bar["l"]) if st["shock_low"] is not None else bar["l"]
                st["s2_confirm_bars"] = 0
                reason = transition("S1_SHOCK_LOCK", f"Relapse detected ({pillar_b_detail}) — reset to S1 shock lock.")
            elif pillar_a_ok and not liq_burst and (spot_4h_share is None or spot_4h_share >= -1.0):
                st["s2_confirm_bars"] = st.get("s2_confirm_bars", 0) + 1
                if st["s2_confirm_bars"] >= confirm_4h_bars:
                    st["s3_calm_since_ms"] = bar_end_ms
                    reason = transition("S3_STABILIZATION_CONFIRMED",
                                        f"{st['s2_confirm_bars']} consecutive closed 4h bars held above shock low.")
                else:
                    reason = f"Confirm bar {st['s2_confirm_bars']}/{confirm_4h_bars} passed; still observing."
            else:
                st["s2_confirm_bars"] = 0
                reason = f"Observation counter reset ({pillar_a_detail}; {pillar_b_detail})."

        elif cur == "S3_STABILIZATION_CONFIRMED":
            if made_new_low or shock_red:
                st["shock_low"] = min(st["shock_low"], bar["l"]) if st["shock_low"] is not None else bar["l"]
                st["s2_confirm_bars"] = 0
                st["s3_calm_since_ms"] = None
                reason = transition("S1_SHOCK_LOCK", f"Relapse below shock anchor ({pillar_b_detail}) — back to S1.")
            elif macro_tone in ("red", "yellow") or btc_stress:
                st["s3_calm_since_ms"] = bar_end_ms
                reason = "Amber/red pressure present — 24h calm timer reset."
            else:
                calm_h = (bar_end_ms - (st["s3_calm_since_ms"] or bar_end_ms)) / HOUR
                if calm_h >= 24.0:
                    st["shock_low"] = None
                    st["shock_bar_t"] = None
                    st["s2_confirm_bars"] = 0
                    st["s3_calm_since_ms"] = None
                    reason = transition("NORMAL_IDLE", "24h in stabilization with zero amber/red alerts — back to idle.")
                else:
                    reason = f"Stabilization holding ({calm_h:.0f}/24h calm before returning to idle)."

    state_now = st["state"]
    return st, {
        "state": state_now,
        "posture": POSTURES[state_now],
        "shock_low": st["shock_low"],
        "s2_confirm_bars": st["s2_confirm_bars"],
        "confirm_4h_target": confirm_4h_bars,
        "entered_ms": st["entered_ms"],
        "pillar_a": {"label": "Pillar A (Macro)", "status": "green" if pillar_a_ok else "red",
                     "ok": pillar_a_ok, "detail": pillar_a_detail},
        "pillar_b": {"label": "Pillar B (BTC 4h/flow)", "status": "green" if pillar_b_ok else "red",
                     "ok": pillar_b_ok, "detail": pillar_b_detail},
        "last_4h_bar_end_ms": bar_t + H4,
        "reason": reason,
        "history": st["history"][-5:],
    }
