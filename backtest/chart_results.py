#!/usr/bin/env python3
"""Chart the SIMULATED results of the validated configuration. Nothing here is a real trade or a real payout.

Two panels, one measure each (no dual axis):
  top    - monthly profit and loss of the rule itself at 1 MNQ, 2016-2026
  bottom - what a simulated MFFU 25K Builder account returned, by the year the evaluation was bought
    python backtest/chart_results.py out.png
"""
import csv, json, os, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

BG, FG, MUTED, GRID = "#15181f", "#e6e8ec", "#8a90a0", "#272b35"
POS, NEG, ACC = "#3fb8a0", "#e2564d", "#6aa2e8"      # diverging pair + one accent, neutral background between


def monthly(path):
    m = []
    with open(path) as f:
        for r in csv.DictReader(f):
            m.append((r["month"], int(r["trades"]), float(r["net_usd_1_MNQ"])))
    return m


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "docs/img/results.png"
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    mo = monthly(os.path.join(root, "docs", "candidate_a_monthly.csv"))
    acc = json.load(open("/tmp/claude-0/s/429178244169/scratchpad/accounts.json"))
    byyear = {}
    for a in acc:
        y = a["start"][:4]
        d = byyear.setdefault(y, [0, 0.0, 0.0])
        d[0] += 1; d[1] += a["paid"]; d[2] += a["fees"]
    yrs = sorted(byyear)
    net = [(byyear[y][1] - byyear[y][2]) / byyear[y][0] for y in yrs]
    paid = [byyear[y][1] / byyear[y][0] for y in yrs]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(15.5, 10), dpi=110, gridspec_kw=dict(height_ratios=[1.35, 1], hspace=0.42))
    fig.patch.set_facecolor(BG)
    for a in (ax1, ax2):
        a.set_facecolor(BG)
        a.grid(color=GRID, lw=0.7, axis="y")
        a.set_axisbelow(True)
        a.tick_params(colors=MUTED, labelsize=9)
        for s in a.spines.values():
            s.set_color(GRID)

    # ---- panel 1: monthly P&L
    vals = [v for _, _, v in mo]
    x = np.arange(len(mo))
    ax1.bar(x, vals, width=0.76, color=[POS if v >= 0 else NEG for v in vals], linewidth=0)
    ax1.axhline(0, color=MUTED, lw=1)
    pad = max(abs(min(vals)), abs(max(vals))) * 0.28
    ax1.set_ylim(min(vals) - pad, max(vals) + pad)
    tick = [i for i, (m, _, _) in enumerate(mo) if m.endswith("-01")]
    ax1.set_xticks(tick)
    ax1.set_xticklabels([mo[i][0][:4] for i in tick], color=MUTED)
    ax1.set_xlim(-1, len(mo))
    ax1.set_ylabel("$ per month, 1 MNQ", color=MUTED, fontsize=10)
    tot = sum(vals)
    ax1.set_title("The rule itself, month by month   ·   %d months, %d winning, total $%s at 1 contract"
                  % (len(vals), sum(1 for v in vals if v > 0), format(int(tot), ",")),
                  color=FG, fontsize=12, loc="left", pad=12)
    worst = int(np.argmin(vals)); bestm = int(np.argmax(vals))
    for i, lab in ((bestm, "best %s  +$%d" % (mo[bestm][0], vals[bestm])), (worst, "worst %s  -$%d" % (mo[worst][0], abs(vals[worst])))):
        ax1.annotate(lab, xy=(i, vals[i]), xytext=(i, vals[i] + (pad * 0.55 if vals[i] > 0 else -pad * 0.55)),
                     color=MUTED, fontsize=8.5, ha="center")

    # ---- panel 2: simulated account outcome by purchase year
    xb = np.arange(len(yrs))
    ax2.bar(xb, paid, width=0.72, color=ACC, alpha=0.30, linewidth=0, label="gross payouts")
    ax2.bar(xb, net, width=0.72, color=[POS if n >= 0 else NEG for n in net], linewidth=0, label="net to you after fees")
    for i, (p_, n_) in enumerate(zip(paid, net)):
        ax2.text(i, p_ + max(paid) * 0.045, "$%s" % format(int(round(n_)), ","), color=FG, fontsize=9.5, ha="center", fontweight="bold")
    ax2.axhline(0, color=MUTED, lw=1)
    ax2.set_ylim(0, max(paid) * 1.22)
    lg = ax2.legend(loc="upper left", frameon=False, fontsize=9)
    for t in lg.get_texts(): t.set_color(MUTED)
    ax2.set_xticks(xb); ax2.set_xticklabels(yrs, color=MUTED)
    ax2.set_xlim(-0.7, len(yrs) - 0.3)
    ax2.set_ylabel("$ per evaluation bought", color=MUTED, fontsize=10)
    ax2.set_title("Simulated MFFU 25K Builder account   ·   solid = net to you after fees, pale = gross payouts before fees",
                  color=FG, fontsize=12, loc="left", pad=12)
    ax2.set_xlabel("year the evaluation was bought  (each account followed for two years)", color=MUTED, fontsize=9.5)

    fig.text(0.012, 0.975, "SIMULATED — no live trade has ever been placed", color=NEG, fontsize=11, fontweight="bold", va="top")
    fig.text(0.012, 0.012,
             "Candidate A: gap up >0.15%, buy a 5m close above the 09:30-10:15 high (10:20-14:00), stop 0.25 ATR capped 125 pts, flat 15:55. "
             "Costs: 0.25 pt slippage a side, $1.24 round turn.\nAccount: 1.3 cushion in the evaluation, 0.20 once funded, $150 per evaluation, "
             "re-bought after a breach. 756 simulated accounts. 2024+ holds only ~1.5 independent two-year windows.",
             color=MUTED, fontsize=8.2, va="bottom")
    fig.subplots_adjust(left=0.065, right=0.985, top=0.9, bottom=0.115)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, facecolor=BG)
    print(out)


if __name__ == "__main__":
    main()
