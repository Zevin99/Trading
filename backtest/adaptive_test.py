#!/usr/bin/env python3
"""Does "learn from your losing trades" actually help? Six adaptive policies against the plain rule, on Candidate A's real sequence.

Each policy reacts only to information available BEFORE the next trade, so none of them peek. Split: 2016-2023 chooses
nothing (every policy is fixed in advance, so both eras are honest reads); 2024+ is the out-of-sample read.
    python backtest/adaptive_test.py
"""
import json, os, sys
import numpy as np

J = json.load(open(os.path.join(os.path.dirname(__file__), "..", "daybot", "trade_log.json")))
DAYS = J["days"]
V = J["variants"]["L|0.0015|125"]
NET = (np.array(V["g"]) / 4.0 - 0.5 - 0.62) * 2.0          # $ per trade at 1 MNQ, costs in
YEAR = np.array([int(DAYS[d][:4]) for d in V["day"]])


def simulate(net, policy):
    """returns the $ series actually earned, after the policy decides size (0 = sat out)"""
    out = np.zeros(len(net)); streak = 0; lastwin = True; cool = 0
    for i, r in enumerate(net):
        size = 1.0
        if policy == "plain":
            pass
        elif policy == "skip_after_loss":
            size = 0.0 if not lastwin else 1.0
        elif policy == "half_after_loss":
            size = 0.5 if not lastwin else 1.0
        elif policy == "double_after_loss":                 # the martingale instinct
            size = 2.0 if not lastwin else 1.0
        elif policy == "cool_2_losses":
            if cool > 0:
                size = 0.0; cool -= 1
            elif streak <= -2:
                size = 0.0; cool = 4
        elif policy == "press_winners":                     # size up while hot
            size = 2.0 if streak >= 2 else 1.0
        elif policy == "stop_after_drawdown":               # stop for 10 trades once 3 of the last 5 lost
            if cool > 0:
                size = 0.0; cool -= 1
            elif i >= 5 and (out[max(0, i - 5):i] < 0).sum() >= 3:
                size = 0.0; cool = 10
        out[i] = size * r
        if size > 0:
            lastwin = r > 0
            streak = streak + 1 if r > 0 else min(streak, 0) - 1 if r < 0 else streak
            if r > 0 and streak < 0: streak = 1
    return out


POLICIES = ["plain", "skip_after_loss", "half_after_loss", "double_after_loss", "cool_2_losses", "press_winners", "stop_after_drawdown"]
LABEL = {"plain": "the plain rule (no learning)", "skip_after_loss": "skip the trade after any loss",
         "half_after_loss": "half size after a loss", "double_after_loss": "double after a loss (martingale)",
         "cool_2_losses": "sit out 4 trades after 2 losses in a row", "press_winners": "double while on a 2+ win streak",
         "stop_after_drawdown": "stop 10 trades when 3 of the last 5 lost"}

if __name__ == "__main__":
    ins = YEAR <= 2023; hos = YEAR >= 2024
    print("Candidate A, %d trades (%d in 2016-2023, %d in 2024+). $ per trade at 1 MNQ, costs included.\n" % (len(NET), ins.sum(), hos.sum()))
    print("%-42s %12s %12s %12s" % ("policy", "2016-2023", "2024+", "total"))
    base = None
    for p in POLICIES:
        s = simulate(NET, p)
        a, b = s[ins].sum(), s[hos].sum()
        if p == "plain": base = (a, b)
        mark = "" if p == "plain" else ("   %+.0f / %+.0f vs plain" % (a - base[0], b - base[1]))
        print("%-42s %11.0f %12.0f %12.0f%s" % (LABEL[p], a, b, a + b, mark))
    print("\nPer-trade averages (the plain rule):  2016-2023 $%.1f   2024+ $%.1f" % (NET[ins].mean(), NET[hos].mean()))
    # how much of a loss is predictable at all? correlation of this trade's result with the last one
    r = np.corrcoef(NET[:-1], NET[1:])[0, 1]
    print("Correlation between one trade's result and the next: %+.3f" % r)
    print("(near zero means the last trade carries no information about the next, so nothing can be learned from it)")


def account_check(net, policy, mll=1000.0, lock=100.0, target=1500.0):
    """Run the policy's trade sequence through the MFFU 25K Builder floor: $1,000 EOD trailing, locking at +$100.
    Returns (breached?, trades survived, peak balance). A policy that makes money but breaches is worthless."""
    s = simulate(net, policy)
    bal = 0.0; peak = 0.0; floor = -mll
    for i, r in enumerate(s):
        bal += r
        if bal <= floor:
            return True, i + 1, peak
        if bal > peak:
            peak = bal; floor = min(peak - mll, lock)
        if bal >= target:
            return False, i + 1, peak
    return False, len(s), peak


if __name__ == "__main__" and "--account" in sys.argv:
    print("\nSame policies, now inside the MFFU 25K Builder evaluation ($1,000 trailing floor, locks at +$100, target $1,500):\n")
    print("%-42s %-24s %s" % ("policy", "outcome", "worst single trade"))
    for p in POLICIES:
        br, n, peak = account_check(NET, p)
        s = simulate(NET, p)
        worst = s.min()
        out = ("BREACHED after %d trades" % n) if br else ("passed after %d trades" % n if peak >= 1500 else "survived, never passed")
        print("%-42s %-24s $%.0f" % (LABEL[p], out, worst))
