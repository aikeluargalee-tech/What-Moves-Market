import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bfd import analytics as A  # noqa: E402
from bfd import eac as E  # noqa: E402

MIN = 60_000
T0 = 1_700_000_000_000 - (1_700_000_000_000 % MIN)


def candle(i, o, h, l, c, qv=1000.0, buy_frac=0.5):
    px = (o + c) / 2
    return {"t": T0 + i * MIN, "close_t": T0 + i * MIN + MIN - 1, "o": o, "h": h, "l": l, "c": c,
            "bv": qv / px, "qv": qv, "tbq": qv * buy_frac, "delta": 2 * qv * buy_frac - qv}


class TestAnalytics(unittest.TestCase):
    def test_parse_delta(self):
        raw = [[T0, "1", "2", "0.5", "1.5", "10", T0 + 59999, "100", 5, "5", "70", "0"]]
        c = A.parse_spot_klines(raw)[0]
        self.assertAlmostEqual(c["delta"], 40.0)  # 2*70-100

    def test_window_share_zero_volume(self):
        c = candle(0, 10, 10, 10, 10, qv=0.0)
        self.assertIsNone(A.window_flow([c], 1)["share"])

    def test_window_share(self):
        cs = [candle(i, 10, 11, 9, 10, qv=100, buy_frac=0.6) for i in range(10)]
        w = A.window_flow(cs, 10)
        self.assertAlmostEqual(w["share"], 20.0)

    def test_ema_rsi(self):
        up = [float(i) for i in range(1, 60)]
        self.assertEqual(A.rsi(up), 100.0)
        self.assertGreater(A.ema(up, 20), A.ema(up, 50))

    def test_depth(self):
        bids = [["99.9", "1"], ["99.0", "5"], ["90", "9"]]
        asks = [["100.1", "2"], ["101", "1"], ["110", "9"]]
        s = A.depth_stats(bids, asks, [1.0])
        b = s["bands"][0]
        self.assertAlmostEqual(b["bid_btc"], 6.0)
        self.assertAlmostEqual(b["ask_btc"], 3.0)

    def test_swing_high(self):
        hs = [1, 2, 3, 9, 3, 2, 1]
        cs = [candle(i, h, h, h - 0.5, h) for i, h in enumerate(hs)]
        self.assertEqual([h for _, h in A.swing_highs(cs, 2)], [9])


def path_candles(closes, start_prev=99.0):
    cs, prev = [], start_prev
    for i, c in enumerate(closes):
        hi, lo = max(prev, c) + 0.2, min(prev, c) - 0.2
        cs.append(candle(i, prev, hi, lo, c))
        prev = c
    return cs


class TestEAC(unittest.TestCase):
    def test_no_trigger_before_arming(self):
        cs = path_candles([99, 100.5, 101, 101])
        r = E.evaluate(cs, 100.0, armed_ms=T0 + 10 * MIN, now_ms=T0 + 10 * MIN)
        self.assertEqual(r["phase"], "waiting")

    def test_trigger_and_anchor(self):
        cs = path_candles([99, 99.5, 100.5, 101, 101.2])
        r = E.evaluate(cs, 100.0, armed_ms=T0 - 1, now_ms=T0 + 5 * MIN)
        self.assertEqual(r["phase"], "observing")
        self.assertEqual(r["anchor_ms"], T0 + 3 * MIN)  # trigger candle index 2 closes at T0+3min
        self.assertEqual(r["minutes_observed"], 2)

    def test_counts_sum_to_60_when_complete(self):
        closes = [99.5, 100.5] + [101 if i % 3 else 99.8 for i in range(62)]
        cs = path_candles(closes)
        r = E.evaluate(cs, 100.0, armed_ms=T0 - 1, now_ms=T0 + 70 * MIN)
        self.assertEqual(r["phase"], "complete")
        for key in ("counts_resistance", "counts_anchor"):
            self.assertEqual(sum(r[key].values()), 60)
        self.assertFalse(r["data_gaps"])

    def test_failed_reclaim_and_withdrawal(self):
        # trigger, then close below, then candle opening below that spikes to R and closes below
        closes = [99.5, 100.5, 101, 99.0, 99.0]
        cs = path_candles(closes)
        cs[4]["o"], cs[4]["h"] = 99.0, 100.3  # reaches R from underneath, closes back below
        r = E.evaluate(cs, 100.0, armed_ms=T0 - 1, now_ms=T0 + 6 * MIN)
        self.assertTrue(r["failed_reclaim"])
        cs2 = cs + path_candles([101.0], start_prev=99.0)[:1]
        cs2[-1]["t"] = T0 + 5 * MIN
        cs2[-1]["close_t"] = cs2[-1]["t"] + MIN - 1
        r2 = E.evaluate(cs2, 100.0, armed_ms=T0 - 1, now_ms=T0 + 7 * MIN)
        self.assertFalse(r2["failed_reclaim"])

    def test_gap_detection(self):
        cs = path_candles([99.5, 100.5, 101, 101, 101, 101])
        del cs[4]
        r = E.evaluate(cs, 100.0, armed_ms=T0 - 1, now_ms=T0 + 7 * MIN)
        self.assertTrue(r["data_gaps"])

    def test_early_warning(self):
        # 5 buy-heavy minutes then 5 sell-heavy falling minutes below event VWAP
        cs = path_candles([99.5, 100.5], 99.0)
        i = 2
        for k in range(5):
            cs.append(candle(i, 101, 101.5, 100.9, 101.2, qv=1000, buy_frac=0.7)); i += 1
        for k in range(5):
            cs.append(candle(i, 101.0, 101.0, 99.9, 100.2, qv=1000, buy_frac=0.2)); i += 1
        r = E.evaluate(cs, 100.0, armed_ms=T0 - 1, now_ms=T0 + 20 * MIN)
        self.assertEqual(len(r["early_warnings"]), 1)


if __name__ == "__main__":
    unittest.main()
