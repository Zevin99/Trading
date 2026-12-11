#!/usr/bin/env python3
"""Offline tests for the MNQ day-trade sizing / risk layer (no network)."""
import importlib.util
import json
import os
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("mnq", os.path.join(HERE, "mnq.py"))
mnq = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mnq)

CFG = json.load(open(os.path.join(HERE, "mnq.config.json"), encoding="utf-8"))
STATE = {"source": "test", "balance": 50000, "high_water": 50000,
         "trailing_floor": 48000, "day_pnl": 0.0, "floor_headroom": 2000}


def plan(entry, stop, target, side="buy", date="2026-12-10"):
    return {"symbol": "MNQ=F", "side": side, "date": date, "entry": entry,
            "stop": stop, "target": target, "entry_time": "10:15 AM"}


class TickRounding(unittest.TestCase):
    def test_down_up_nearest(self):
        self.assertEqual(mnq.round_to_tick(25885.13, 0.25, -1), 25885.00)
        self.assertEqual(mnq.round_to_tick(25885.13, 0.25, +1), 25885.25)
        self.assertEqual(mnq.round_to_tick(25885.10, 0.25, 0), 25885.00)

    def test_stop_rounds_away_from_entry_long(self):
        o = mnq.size_order(plan(25930, 25885.1, 26020.1), CFG, STATE)
        self.assertEqual(o["stop"], 25885.00)   # down, away from a long entry
        self.assertEqual(o["target"], 26020.25)  # up, toward a long target


class Sizing(unittest.TestCase):
    def test_contracts_by_max_loss(self):
        # 45 pt stop * $2 = $90/contract; $200 cap -> floor(200/90) = 2.
        # Uses a loose contract cap so this tests the max-loss rule, not the cap.
        o = mnq.size_order(plan(25930, 25885, 26020), dict(CFG, max_contracts=5), STATE)
        self.assertEqual(o["contracts"], 2)
        self.assertEqual(o["risk_per_contract_usd"], 90.0)
        self.assertEqual(o["total_risk_usd"], 180.0)
        self.assertEqual(o["status"], "READY")
        self.assertIn("max loss / trade", o["decided_by"])

    def test_wide_stop_blocks(self):
        # 223 pt stop * $2 = $446/contract > $200 cap -> 0 contracts, BLOCK
        o = mnq.size_order(plan(27028.5, 26805.25, 27475.0), CFG, STATE)
        self.assertEqual(o["contracts"], 0)
        self.assertEqual(o["status"], "BLOCK")

    def test_max_contracts_cap(self):
        # tiny 5 pt stop = $10/contract, so the max-loss rule would allow 20:
        # whatever max_contracts is set to, it is what decides the size.
        o = mnq.size_order(plan(25930, 25925, 25940), CFG, STATE)
        self.assertEqual(o["contracts"], CFG["max_contracts"])
        self.assertIn("max contracts", o["decided_by"])

    def test_config_is_one_micro(self):
        # Standing decision (Dec 2026): trade exactly 1 MNQ. A mini is 10 micros,
        # and one mini's stop is several times a 25K account's whole drawdown.
        self.assertEqual(CFG["max_contracts"], 1)
        self.assertEqual(CFG["symbol"], "MNQ=F")
        o = mnq.size_order(plan(25930, 25925, 25940), CFG, STATE)
        self.assertEqual(o["contracts"], 1)

    def test_trailing_floor_caps(self):
        # only $90 of floor room left: 90/90 = 1 contract
        st = dict(STATE, balance=48090, floor_headroom=90)
        o = mnq.size_order(plan(25930, 25885, 26020), CFG, st)
        self.assertEqual(o["contracts"], 1)
        self.assertIn("trailing floor", o["decided_by"])

    def test_reward_risk_floor_blocks(self):
        cfg = dict(CFG, min_reward_risk=2.0)
        o = mnq.size_order(plan(25930, 25885, 25975), cfg, STATE)  # 1R target
        self.assertTrue(any("reward:risk" in b for b in o["blocks"]))
        self.assertEqual(o["status"], "BLOCK")

    def test_bad_stop_raises(self):
        with self.assertRaises(mnq.MNQError):
            mnq.size_order(plan(25930, 25930, 26020), CFG, STATE)


class Dollars(unittest.TestCase):
    def test_point_value_two_dollars(self):
        o = mnq.size_order(plan(25930, 25880, 26030), CFG, STATE)  # 50pt risk, 100pt reward
        self.assertEqual(o["risk_per_contract_usd"], 100.0)   # 50 * $2
        self.assertEqual(o["reward_per_contract_usd"], 200.0)  # 100 * $2
        self.assertEqual(o["reward_risk"], 2.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
