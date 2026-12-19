"""Chart: OTE Range + iFVG on MNQ, Nov 8 - Dec 18 2026 (running total and each trade on 1 MNQ)."""
import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg"); matplotlib.rcParams["text.parse_math"] = False
import matplotlib.pyplot as plt, matplotlib.dates as md
from matplotlib.patches import Patch
tr = pd.read_csv("/home/user/Trading/research/ote_ifvg_trades.csv")
ti = pd.to_datetime(tr.t_in).dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
to = pd.to_datetime(tr.t_out).dt.tz_localize("UTC").dt.tz_convert("America/New_York").dt.tz_localize(None)
m = ti >= "2026-11-08"; t = tr[m].copy(); t["out"] = to[m]; t["usd"] = t.pts * 2
x = [pd.Timestamp("2026-11-08")] + list(t.out) + [pd.Timestamp("2026-12-18 17:00")]
y = np.r_[0, t.usd.cumsum(), t.usd.sum()]
TXT, TXT2, GRID = "#191919", "#666666", "#e6e6e6"; BLUE = "#257de0"; GOOD = "#0aac23"; BAD = "#dc3c3d"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": GRID, "xtick.color": TXT2, "ytick.color": TXT2})
fig, (a1, a2) = plt.subplots(2, 1, figsize=(11, 8), gridspec_kw=dict(height_ratios=[1.6, 1], hspace=0.35))
fig.text(0.06, 0.975, "OTE Range + iFVG on MNQ, Nov 8 – Dec 18, 2026", fontsize=14, fontweight="bold", color=TXT)
fig.text(0.06, 0.945, "Default settings, after fees.  Bigger size, same shape:  3 MNQ +$3,684 (drawdown −$4,905)  ·  1 NQ +$12,281 (−$16,350)  ·  5 NQ +$61,405 (−$81,750)", fontsize=9.5, color=TXT2)
fmt = matplotlib.ticker.FuncFormatter(lambda v, _: ("−$" if v < 0 else "$") + format(int(abs(v)), ","))
a1.step(x, y, where="post", color=BLUE, lw=2); a1.fill_between(x, y, 0, step="post", color=BLUE, alpha=0.08); a1.axhline(0, color=TXT2, lw=0.8)
ip = int(np.argmax(y)); a1.plot(x[ip], y[ip], "o", ms=8, color=BLUE, mec="white", mew=2)
a1.annotate("Peak +$2,863 (Dec 1)", (x[ip], y[ip]), xytext=(0, 10), textcoords="offset points", ha="center", color=TXT)
a1.plot(x[-1], y[-1], "o", ms=8, color=BLUE, mec="white", mew=2)
a1.annotate("Dec 18: +$1,228", (x[-1], y[-1]), xytext=(-4, -22), textcoords="offset points", ha="right", color=TXT, fontweight="bold")
xa = x[-1] + pd.Timedelta(hours=14)
a1.annotate("", xy=(xa, y[-1]), xytext=(xa, y[ip]), arrowprops=dict(arrowstyle="<->", color=TXT2, lw=1), annotation_clip=False)
a1.text(xa + pd.Timedelta(hours=8), (y[ip] + y[-1]) / 2, "−$1,635\ndrawdown", ha="left", va="center", color=TXT2, fontsize=9)
a1.set_title("Running total on 1 MNQ", loc="left", color=TXT2, fontsize=10); a1.yaxis.set_major_formatter(fmt)
a2.bar(t.out, t.usd, width=pd.Timedelta(hours=14), color=[GOOD if v > 0 else BAD for v in t.usd]); a2.axhline(0, color=TXT2, lw=0.8)
a2.set_title("Each trade on 1 MNQ: 7 hit target, 16 hit stop", loc="left", color=TXT2, fontsize=10); a2.yaxis.set_major_formatter(fmt)
a2.legend(handles=[Patch(color=GOOD, label="Target hit (3.2R)"), Patch(color=BAD, label="Stop hit")], loc="upper right", frameon=False, fontsize=9)
for a in (a1, a2):
    a.grid(axis="y", color=GRID, lw=0.8); a.set_axisbelow(True)
    for s in ("top", "right", "left"): a.spines[s].set_visible(False)
    a.xaxis.set_major_locator(md.WeekdayLocator(byweekday=md.MO)); a.xaxis.set_major_formatter(md.DateFormatter("%b %d"))
    a.set_xlim(pd.Timestamp("2026-11-08"), pd.Timestamp("2026-12-19"))
fig.text(0.06, 0.015, "Dec 16–18: no signals. Backtest on NQ/MNQ 1-minute data, fees and slippage included; not live results.", color=TXT2, fontsize=8.5)
fig.savefig("/home/user/Trading/research/ote_ifvg_nov8_dec18.png", dpi=200, bbox_inches="tight", facecolor="white")
