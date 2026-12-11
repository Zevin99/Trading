#!/usr/bin/env python3
"""Tests for setups.py.

Unit tests are offline and synthetic. The equivalence test replays the full NQ history through
setups.evaluate()+replay() and requires the SAME trades and P&L as backtest/miner.py for every
selected setup (skipped if data/NQ_5m.csv is not present — it is gitignored).
"""
import importlib.util
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
DATA = os.path.join(REPO, "data", "NQ_5m.csv")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load("mnq_setups", os.path.join(HERE, "setups.py"))
DOC = S.load()


def bar(o, h, l, c):
    return {"o": o, "h": h, "l": l, "c": c}


def flat_day(price, rng=10.0):
    return {"open": price, "high": price + rng, "low": price - rng, "close": price}


class Features(unittest.TestCase):
    def test_atr_seed_and_wilder(self):
        # 16 sessions with a constant 20-pt range and no gaps: TR = 20 everywhere -> ATR = 20
        daily = [flat_day(1000.0, 10.0) for _ in range(16)]
        F = S.features(daily)
        self.assertAlmostEqual(F["atr"][14], 20.0)
        self.assertAlmostEqual(F["atr"][15], 20.0)
        self.assertTrue(math.isnan(F["atr"][13]))

    def test_sma_is_trailing_20(self):
        daily = [dict(flat_day(100.0 + i), close=100.0 + i) for i in range(25)]
        F = S.features(daily)
        self.assertTrue(math.isnan(F["sma20"][18]))
        self.assertAlmostEqual(F["sma20"][19], sum(100.0 + i for i in range(20)) / 20.0)

    def test_features_do_not_see_the_future(self):
        daily = [flat_day(1000.0 + i) for i in range(30)]
        a = S.features(daily[:25])
        b = S.features(daily)
        for i in range(25):
            for k in ("atr", "sma20"):
                x, y = a[k][i], b[k][i]
                self.assertTrue((math.isnan(x) and math.isnan(y)) or x == y)


def history(n=30, price=1000.0, rng=10.0):
    return [flat_day(price, rng) for _ in range(n)]


def session(prices):
    """prices: list of closes for slots 0..; o=h=l=c except a +/-0.5 wick."""
    return {i: bar(p, p + 0.5, p - 0.5, p) for i, p in enumerate(prices)}


class Evaluate(unittest.TestCase):
    def setUp(self):
        self.orb = DOC["by_id"]["nq_1100_orb15_long_biggap"]
        self.mom = DOC["by_id"]["nq_1100_momopen_long_trend"]
        self.thr = 0.0035

    def test_waiting_before_entry_bar_closes(self):
        r = S.evaluate(self.orb, history(), session([1000.0] * 10), self.thr)
        self.assertEqual(r["status"], "WAITING")
        self.assertEqual(r["entry_time"], "11:05")

    def test_needs_history(self):
        r = S.evaluate(self.orb, history(10), session([1000.0] * 19), self.thr)
        self.assertEqual(r["status"], "NO_DATA")

    def test_skipped_when_gap_too_small(self):
        day = session([1000.0] * 19)           # opens at the prior close: gap 0
        r = S.evaluate(self.orb, history(), day, self.thr)
        self.assertEqual(r["status"], "SKIPPED")
        self.assertIn("filter failed", r["why"])

    def test_triggered_on_gap_up_breakout(self):
        prices = [1020.0] * 18 + [1030.0]      # gap +2%, 15-min range high 1020.5, slot 18 closes 1030
        r = S.evaluate(self.orb, history(), session(prices), self.thr)
        self.assertEqual(r["status"], "TRIGGERED")
        self.assertEqual(r["direction"], 1)
        self.assertAlmostEqual(r["entry"], 1030.25)                  # close + one tick
        self.assertAlmostEqual(r["stop_dist"], 0.3 * 20.0)           # 0.3 x ATR(20)
        self.assertAlmostEqual(r["stop"], 1030.25 - 6.0)
        self.assertAlmostEqual(r["target"], 1030.25 + 2.0 * 6.0)     # 2R
        self.assertEqual(r["exit_bar"], "12:05")                     # 1h cap = 12 bars after 11:00

    def test_no_signal_when_not_above_range(self):
        prices = [1020.0] * 18 + [1019.0]
        r = S.evaluate(self.orb, history(), session(prices), self.thr)
        self.assertEqual(r["status"], "NO_SIGNAL")

    def test_trend_filter_blocks_long_below_the_mean(self):
        hist = [dict(flat_day(1000.0), close=1000.0) for _ in range(30)]
        prices = [990.0] * 18 + [995.0]        # opens below the 20d mean (1000), closes above the open
        r = S.evaluate(self.mom, hist, session(prices), self.thr)
        self.assertEqual(r["status"], "SKIPPED")

    def test_replay_target_stop_and_close(self):
        prices = [1020.0] * 18 + [1030.0]
        day = session(prices)
        ev = S.evaluate(self.orb, history(), day, self.thr)
        t = ev["target"]
        day[19] = bar(1030, t + 1, 1029, t)                          # next bar reaches the target
        win = S.replay(self.orb, ev, day)
        self.assertEqual(win["exit_px"], t)
        self.assertGreater(win["pnl"], 0)
        day[19] = bar(1030, 1031, ev["stop"] - 1, 1028)              # next bar breaks the stop
        loss = S.replay(self.orb, ev, day)
        self.assertEqual(loss["exit_px"], ev["stop"] - S.TICK)
        self.assertLess(loss["pnl"], 0)
        day[19] = bar(1030, t + 1, ev["stop"] - 1, 1030)             # touches both: STOP first
        both = S.replay(self.orb, ev, day)
        self.assertEqual(both["exit_px"], ev["stop"] - S.TICK)

    def test_plan_has_what_size_needs(self):
        prices = [1020.0] * 18 + [1030.0]
        ev = S.evaluate(self.orb, history(), session(prices), self.thr)
        p = S.plan_from(self.orb, ev, "2026-12-10")
        for k in ("symbol", "side", "date", "entry", "stop", "target", "entry_time", "setup_id", "exit_by"):
            self.assertIn(k, p)
        self.assertEqual(p["side"], "buy")
        self.assertEqual(p["symbol"], "MNQ=F")

    def test_plan_levels_are_the_ticket_levels(self):
        """The odds are computed on plan.json and the ticket on the sized order: they must be the same prices
        (a 2-cent difference once made the town card say the odds belonged to another plan)."""
        import mnq
        cfg = mnq.load_cfg(mnq.DEFAULT_CFG)
        for prices in ([1020.0] * 18 + [1030.0], [1020.0] * 18 + [1037.25]):
            ev = S.evaluate(self.orb, history(), session(prices), self.thr)
            p = S.plan_from(self.orb, ev, "2026-12-10")
            for k in ("entry", "stop", "target"):
                self.assertAlmostEqual(p[k] / S.TICK, round(p[k] / S.TICK), places=9, msg=k + " is off the tick")
            o = mnq.size_order(dict(p), cfg, {"floor_headroom": 2000.0, "day_pnl": 0.0})
            for k in ("entry", "stop", "target"):
                self.assertEqual(o[k], p[k], k + " changed between plan and ticket")


@unittest.skipUnless(os.path.exists(DATA), "data/NQ_5m.csv not present (gitignored)")
class MatchesMiner(unittest.TestCase):
    def test_every_setup_every_day(self):
        import numpy as np
        import pandas as pd
        sys.path.insert(0, os.path.join(REPO, "backtest"))
        import miner

        D = miner.build(DATA)
        D["gapx"] = D["gap"] / (D["d_open"] - D["gap"])
        thr = DOC["gap_thr_pct"]
        # the stored threshold must be exactly what the miner derives from the train years
        self.assertAlmostEqual(thr, float(np.nanmedian(np.abs(D["gapx"][D["years"] < 2022]))), places=12)

        # independent session build straight from the CSV (not the miner's matrices)
        df = pd.read_csv(DATA)
        idx = pd.to_datetime(df["ts"], unit="s", utc=True).dt.tz_convert("America/New_York")
        df.index = idx
        mins = df.index.hour * 60 + df.index.minute
        df = df[(mins >= S.OPEN_MIN) & (mins < 16 * 60)]
        slot = ((df.index.hour * 60 + df.index.minute) - S.OPEN_MIN) // 5
        days = {}
        for ts, o, h, l, c, sl in zip(df.index, df["o"], df["h"], df["l"], df["c"], slot):
            days.setdefault(ts.normalize(), {})[int(sl)] = {"o": o, "h": h, "l": l, "c": c}
        order = sorted(days)
        self.assertEqual(len(order), len(D["days"]))
        daily = [S.daily_of(days[d]) for d in order]
        self.assertTrue(all(d is not None for d in daily), "a session without a 09:30 bar needs handling")
        F = S.features(daily)

        for setup in DOC["setups"]:
            ke = S.slot_of(setup["entry_bar_start"])
            direction = 1 if setup["side"] == "long" else -1
            took_m, pnl_m, _ = miner.simulate(D, "NQ", setup["entry_bar_start"], setup["signal"], setup["filter"],
                                              setup["stop_atr"], setup["target_r"], setup["exit"], 100.0, thr)
            mism, n_trades = [], 0
            for i, d in enumerate(order):
                ev = S.evaluate(setup, daily[:i], days[d], thr, feats=F)
                mine = False
                pnl = 0.0
                if ev["status"] == "TRIGGERED":
                    rp = S.replay(setup, ev, days[d], 100.0)
                    mine, pnl = rp["took"], rp.get("pnl", 0.0)
                if bool(took_m[i]) != mine or (mine and abs(pnl_m[i] - pnl) > 1e-6):
                    mism.append((str(d.date()), bool(took_m[i]), mine, float(pnl_m[i]) if took_m[i] else None, pnl if mine else None))
                n_trades += mine
            self.assertEqual(mism[:5], [], "%s: %d of %d days differ from the miner" % (setup["id"], len(mism), len(order)))
            self.assertGreater(n_trades, 100, setup["id"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
