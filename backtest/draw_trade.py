#!/usr/bin/env python3
"""Draw one Candidate A session on 5-minute MNQ bars: entry in green, stop/exit in red. Input: pickle of TradingView bars (ts,o,h,l,c,hm,day)."""
import sys
import pandas as pd, numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

pkl, day, out = sys.argv[1], sys.argv[2], sys.argv[3]
df = pd.read_pickle(pkl); df["min"] = df.ts.dt.hour * 60 + df.ts.dt.minute
r = df[(df["min"] >= 570) & (df["min"] < 960)]
days = sorted(r.day.unique()); k = days.index(pd.Timestamp(day).date())
t = r[r.day == days[k]].reset_index(drop=True); pc = r[r.day == days[k - 1]].c.iloc[-1]
orh = t[t["min"] < 615].h.max(); orl = t[t["min"] < 615].l.min()
prior = [(r[r.day == d].h.max(), r[r.day == d].l.min(), r[r.day == d].c.iloc[-1]) for d in days]
atr = np.mean([max(prior[j][0] - prior[j][1], abs(prior[j][0] - prior[j - 1][2]), abs(prior[j][1] - prior[j - 1][2])) for j in range(k - 14, k)])
stop_pts = min(0.25 * atr, 125)
trig = t[(t["min"] >= 615) & (t["min"] + 5 >= 620) & (t["min"] + 5 <= 840) & (t.c > orh)].iloc[0]
ei = int(trig.name); entry = trig.c; stop = entry - stop_pts
aft = t[t.index > ei]; hit = aft[aft.l <= stop]
xi = int(hit.index[0]) if len(hit) else len(t) - 1
exitp = stop if len(hit) else t.c.iloc[-1]
pts = exitp - entry; net = pts - 0.5 - 0.62
mae = entry - aft.l.min(); mfe = aft.h.max() - entry
BG, FG, GR, RD, BL = "#131722", "#d1d4dc", "#26a69a", "#ef5350", "#5b9cf6"
fig, ax = plt.subplots(figsize=(15, 8.2), dpi=110); fig.patch.set_facecolor(BG); ax.set_facecolor(BG)
for i, b in t.iterrows():
    c = GR if b.c >= b.o else RD
    ax.plot([i, i], [b.l, b.h], color=c, lw=1); ax.add_patch(Rectangle((i - 0.32, min(b.o, b.c)), 0.64, max(abs(b.c - b.o), 0.5), color=c))
n = len(t); xr = n + 14
ax.axhline(pc, color="#8a8f9c", ls=":", lw=1); ax.text(n - 1, pc - 6, "prior close %.2f  (gap +%.2f%%: rule allows trading)" % (pc, 100 * (t.o[0] - pc) / pc), color="#8a8f9c", fontsize=9, va="top", ha="right")
ax.add_patch(Rectangle((-0.5, orl), 9.0 + 0.0, orh - orl, fc=BL, alpha=0.12, ec=BL, lw=1)); ax.text(0.2, orl - 22, "opening range 09:30-10:15", color=BL, fontsize=9, va="top")
ax.plot([-0.5, xr], [orh, orh], color=BL, ls="--", lw=1.2); ax.text(xr, orh, " range high %.2f" % orh, color=BL, fontsize=9, va="center")
# risk and reward zones
ax.add_patch(Rectangle((ei, stop), xi - ei, entry - stop, fc=RD, alpha=0.10, lw=0)); ax.add_patch(Rectangle((ei, entry), xi - ei, exitp - entry if exitp > entry else 0, fc=GR, alpha=0.13, lw=0))
ax.plot([ei, xr], [entry, entry], color=GR, lw=1.8); ax.text(xr, entry, " ENTRY %.2f" % entry, color=GR, fontsize=10, fontweight="bold", va="center")
ax.plot([ei, xr], [stop, stop], color=RD, lw=1.8, ls="--"); ax.text(xr, stop, " STOP %.2f  (-%d pts, 0.25 ATR cap 125)" % (stop, stop_pts), color=RD, fontsize=10, fontweight="bold", va="center")
ax.plot([xi, xr], [exitp, exitp], color=RD, lw=1.8); ax.text(xr, exitp, " EXIT %.2f  15:55" % exitp, color=RD, fontsize=10, fontweight="bold", va="center")
ax.axvline(ei, color=GR, lw=1, ls=":"); ax.axvline(xi, color=RD, lw=1, ls=":")
ax.annotate("BUY at 10:25\nthe 10:20-10:25 bar closed above\nthe range high", xy=(ei, trig.l - 2), xytext=(ei + 14, stop - 115), color=GR, fontsize=10, fontweight="bold", ha="center", arrowprops=dict(arrowstyle="-|>", color=GR, lw=2.2))
ax.annotate("EXIT (flat by 15:55)\n%+.0f pts" % pts, xy=(xi, exitp), xytext=(xi - 9, exitp + 95), color=RD, fontsize=10, fontweight="bold", ha="center", arrowprops=dict(arrowstyle="-|>", color=RD, lw=2.2))
ax.annotate("", xy=(xi + 1.5, exitp), xytext=(xi + 1.5, entry), arrowprops=dict(arrowstyle="<->", color=FG, lw=1.2)); ax.text(xi + 2, (entry + exitp) / 2, "%+.0f pts\n= %s$%.0f at 1 MNQ\nafter costs" % (pts, "+" if net > 0 else "-", abs(net * 2)), color=FG, fontsize=9, va="center")
tk = list(range(0, n, 6)); ax.set_xticks(tk); ax.set_xticklabels([t.hm[i] for i in tk], color=FG, fontsize=9)
ax.set_xlim(-1, xr + 26); lo = min(t.l.min(), stop) - 140; hi = t.h.max() + 140; ax.set_ylim(lo, hi)
ax.tick_params(colors=FG); ax.yaxis.tick_left(); [s.set_color("#2a2e39") for s in ax.spines.values()]; ax.grid(color="#2a2e39", lw=0.6)
ax.set_title("MNQ 5-min, %s (New York time)  |  Gap-up opening-range long: entry green, stop and exit red" % days[k], color=FG, fontsize=13, loc="left")
fig.text(0.01, 0.01, "Worst dip after entry %.0f pts (stop not touched), best %.0f pts. One day, a rule readout, not advice." % (mae, mfe), color="#8a8f9c", fontsize=9)
fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(out, facecolor=BG); print(out, dict(entry=entry, stop=stop, exit=exitp, pts=pts, net_usd=net * 2, mae=mae, mfe=mfe, atr=atr))
