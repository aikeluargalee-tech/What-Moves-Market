import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bfd import ccam as CCAM  # noqa: E402
from bfd import exhaustion_fsm as EXH  # noqa: E402
from bfd import news_radar as NEWS  # noqa: E402
from scripts import backtest_eac as BT  # noqa: E402

MIN = 60_000
HOUR = 60 * MIN
H4 = 4 * HOUR


def mk_1m(t_ms, o=100.0, h=100.2, l=99.8, c=100.0, qv=1000.0, buy_frac=0.5):
    return {"t": t_ms, "close_t": t_ms + MIN - 1, "o": o, "h": h, "l": l, "c": c,
            "bv": qv / c, "qv": qv, "tbq": qv * buy_frac, "delta": 2 * qv * buy_frac - qv}


def mk_4h(t_ms, o=100.0, h=101.0, l=99.0, c=100.0):
    return {"t": t_ms, "close_t": t_ms + H4 - 1, "o": o, "h": h, "l": l, "c": c}


class TestCCAM(unittest.TestCase):
    def test_active_windows_1h_4h_1d(self):
        # 2026-12-20 03:55:00 UTC (11:55 SGT) -> inside 1h and 4h final 10%, NOT 1d
        ts = int(datetime(2026, 12, 20, 3, 55, tzinfo=timezone.utc).timestamp() * 1000)
        ws = {w["tf"]: w for w in CCAM.active_windows(ts)}
        self.assertTrue(ws["1h"]["active"])
        self.assertTrue(ws["4h"]["active"])
        self.assertFalse(ws["1d"]["active"])
        self.assertEqual(ws["1h"]["tail_min"], 6)
        self.assertEqual(ws["4h"]["tail_min"], 24)
        self.assertEqual(ws["1d"]["tail_min"], 144)

    def test_flag_in_final_10pct_and_freeze(self):
        base_start = int(datetime(2026, 12, 20, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
        # 234 normal minutes (00:00..03:53) then spike at 03:55, then close at 03:59
        cs = [mk_1m(base_start + i * MIN, qv=1000.0) for i in range(240)]
        cs[235] = mk_1m(base_start + 235 * MIN, qv=5000.0)  # 5x turnover in final 10% of 1h & 4h
        cs[239] = mk_1m(base_start + 239 * MIN, c=105.0, qv=1000.0)
        now = base_start + 240 * MIN
        st, info = CCAM.evaluate(cs, None, now, ratio_threshold=3.0)
        self.assertTrue(st["paused"])
        self.assertEqual(st["affected_close_ms"], base_start + 240 * MIN)
        self.assertEqual(st["earliest_review_ms"], base_start + 300 * MIN)
        self.assertEqual(st["frozen_close"], 105.0)
        self.assertFalse(info["ready_to_review"])
        # After 60 min review becomes ready
        st2, info2 = CCAM.evaluate(cs, st, now + HOUR, ratio_threshold=3.0)
        self.assertTrue(st2["paused"])
        self.assertTrue(info2["ready_to_review"])

    def test_no_flag_outside_tail(self):
        base_start = int(datetime(2026, 12, 20, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
        cs = [mk_1m(base_start + i * MIN, qv=1000.0) for i in range(180)]
        cs[130] = mk_1m(base_start + 130 * MIN, qv=9000.0)  # 02:10 UTC — NOT in any final 10%
        st, _ = CCAM.evaluate(cs, None, base_start + 180 * MIN, ratio_threshold=3.0)
        self.assertFalse(st["paused"])


class TestExhaustionFSM(unittest.TestCase):
    def test_full_cycle_shock_to_idle(self):
        # Monday 2026-12-21 00:00 UTC (weekday)
        t0 = int(datetime(2026, 12, 21, 0, 0, tzinfo=timezone.utc).timestamp() * 1000)
        st = None
        # Bar 0: -4% drop + red macro -> S1_SHOCK_LOCK
        b0 = mk_4h(t0, o=100.0, h=100.5, l=95.0, c=96.0)
        st, info = EXH.evaluate([b0], "red", -4.0, 0.0, st, t0 + H4)
        self.assertEqual(st["state"], "S1_SHOCK_LOCK")
        self.assertEqual(st["shock_low"], 95.0)
        # Bar 1: calm bar 4h later -> S2_EXHAUSTION_FORMING
        b1 = mk_4h(t0 + H4, o=96.0, h=97.0, l=95.5, c=96.8)
        st, _ = EXH.evaluate([b0, b1], "yellow", 0.5, 0.0, st, t0 + 2 * H4)
        self.assertEqual(st["state"], "S2_EXHAUSTION_FORMING")
        # Bar 2 & 3: 2 consecutive confirm bars -> S3_STABILIZATION_CONFIRMED
        b2 = mk_4h(t0 + 2 * H4, o=96.8, h=97.5, l=96.2, c=97.2)
        st, _ = EXH.evaluate([b0, b1, b2], "green", 1.0, 0.0, st, t0 + 3 * H4)
        self.assertEqual(st["state"], "S2_EXHAUSTION_FORMING")
        b3 = mk_4h(t0 + 3 * H4, o=97.2, h=98.0, l=96.9, c=97.8)
        st, _ = EXH.evaluate([b0, b1, b2, b3], "green", 1.0, 0.0, st, t0 + 4 * H4)
        self.assertEqual(st["state"], "S3_STABILIZATION_CONFIRMED")
        # Relapse below shock low resets to S1_SHOCK_LOCK
        b4 = mk_4h(t0 + 4 * H4, o=97.8, h=98.0, l=94.0, c=94.5)
        st, _ = EXH.evaluate([b0, b1, b2, b3, b4], "green", -1.0, 0.0, st, t0 + 5 * H4)
        self.assertEqual(st["state"], "S1_SHOCK_LOCK")

    def test_weekend_provisional_shock(self):
        # Saturday 2026-12-19 04:00 UTC
        t0 = int(datetime(2026, 12, 19, 4, 0, tzinfo=timezone.utc).timestamp() * 1000)
        b0 = mk_4h(t0, o=100.0, h=100.0, l=96.0, c=96.5)  # -3.5%
        st, _ = EXH.evaluate([b0], "yellow", -1.0, 0.0, None, t0 + H4)
        self.assertEqual(st["state"], "PROVISIONAL_WEEKEND_SHOCK")


class TestNewsHelpers(unittest.TestCase):
    def test_parse_iso(self):
        self.assertIsNotNone(NEWS._parse_iso("2026-12-25T01:26:51Z"))
        self.assertIsNone(NEWS._parse_iso("bad"))


class TestBacktester(unittest.TestCase):
    def test_detect_and_simulate_event(self):
        t0 = 1_700_000_000_000 - (1_700_000_000_000 % MIN)
        # 1440 flat bars at 100, then trigger break to 101, then 250 bars trending to 105
        cs = [mk_1m(t0 + i * MIN, o=100.0, h=100.2, l=99.8, c=100.0) for i in range(1441)]
        cs.append(mk_1m(t0 + 1441 * MIN, o=100.0, h=101.2, l=99.9, c=101.0, buy_frac=0.7))
        for j in range(1, 260):
            px = 101.0 + j * 0.02
            cs.append(mk_1m(t0 + (1441 + j) * MIN, o=px - 0.02, h=px + 0.05, l=px - 0.05, c=px, buy_frac=0.65))
        evs = BT.detect_events(cs, lookback_hours=24, cooldown_hours=4)
        self.assertEqual(len(evs), 1)
        res = BT.simulate_event(cs, evs[0], fee_bps=10.0, slip_bps=5.0)
        self.assertFalse(res["incomplete"])
        self.assertFalse(res["failed_4h"])
        self.assertFalse(res["skip_c"])
        self.assertGreater(res["ret_a"], res["ret_b"])  # steady rally: waiting 1h misses early advance


if __name__ == "__main__":
    unittest.main()
