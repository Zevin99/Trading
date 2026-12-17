"""Volume spike breakout on NQ, 9 years of 1-minute bars (Databento), with realistic costs.

Rule family (every combination is tested, then judged out of sample):
  * Regular hours only (09:30-15:55 ET), flat by 15:55.
  * Spike: bar volume >= MULT x normal volume. "Normal" is either the average of the previous 20 bars, or the median
    volume of the same time of day over the previous 20 sessions (volume is always heavy at the open).
  * Breakout: the spike bar closes above the highest high (long) / below the lowest low (short) of the previous LB bars.
  * Mode: follow the breakout, or fade it.
  * Entry next bar open (market, slippage). Stop: the spike bar's far end, or 1 / 2 ATR(14). Target: R multiple, or
    none (exit at 15:55 / time stop of 60 bars). One position at a time, up to 3 trades a day.
  * Costs: 0.9 pt round-turn fees + 0.5 pt slippage on every market fill (entry, stop, time exit). Target = limit.
Evaluation: 60% train / 20% validate / 20% holdout by date. Pick on train, confirm on validate with a
Bonferroni-style chance bar, final check on holdout. A no-volume-filter control shows whether the spike adds anything.
"""
import itertools, math, sys, time
import numpy as np, pandas as pd
from numba import njit

FEE, SLIP = 0.9, 0.5
t0 = time.time()
df = pd.read_parquet(sys.argv[1] if len(sys.argv) > 1 else "/home/user/Trading/data/NQ_1m.parquet")
df = df[["open", "high", "low", "close", "volume"]]
df.index = df.index.tz_convert("America/New_York")
mins = df.index.hour * 60 + df.index.minute
df = df[(mins >= 570) & (mins < 955)]                    # 09:30 .. 15:54 bars
df["day"] = df.index.normalize()
print("bars", len(df), "days", df.day.nunique(), "%.0fs" % (time.time() - t0), flush=True)


def resample(d, tf):
    if tf == 1: return d
    d = d.assign(ts=d.index)
    g = d.groupby([d.day, (d.index.hour * 60 + d.index.minute - 570) // tf])
    o = g.agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"), volume=("volume", "sum"), ts=("ts", "first"))
    o = o.reset_index(drop=True).set_index("ts"); o["day"] = o.index.normalize()
    assert str(o.index.tz) == "America/New_York" and o.index[0].hour == 9
    return o[["open", "high", "low", "close", "volume", "day"]]


def prep(d):
    d = d.copy()
    v = d.volume.astype(float)
    d["vavg20"] = v.groupby(d.day).transform(lambda s: s.shift(1).rolling(20, min_periods=10).mean())
    slot = d.index.hour * 60 + d.index.minute
    d["slot"] = slot
    piv = d.pivot_table(index="day", columns="slot", values="volume", aggfunc="first")
    med = piv.shift(1).rolling(20, min_periods=10).median()
    d["vtod"] = med.stack().reindex(pd.MultiIndex.from_arrays([d.day, slot])).values
    tr = np.maximum(d.high, d.close.shift(1)) - np.minimum(d.low, d.close.shift(1))
    d["atr"] = tr.groupby(d.day).transform(lambda s: s.rolling(14, min_periods=5).mean())
    d["first"] = (d.day != d.day.shift(1)).astype(np.int8)
    d["last"] = (d.day != d.day.shift(-1)).astype(np.int8)
    return d


@njit(cache=True)
def sim(O, H, L, C, V, VN, ATR, SLOT, FIRST, LAST, mult, lb, mode, stopk, tgt, w0, w1, fee, slip, out_pnl, out_day, DAYI):
    n = len(O); k = 0
    pos = 0; entry = 0.0; stop = 0.0; target = 0.0; held = 0; tday = 0; sincefirst = 0
    for i in range(n):
        if FIRST[i]:
            tday = 0; sincefirst = 0
        else:
            sincefirst += 1
        if pos != 0:
            held += 1
            # stop first (conservative), then target
            if pos == 1:
                if L[i] <= stop:
                    px = min(O[i], stop) - slip; out_pnl[k] = px - entry - fee; out_day[k] = DAYI[i]; k += 1; pos = 0
                elif tgt > 0 and H[i] >= target:
                    out_pnl[k] = target - entry - fee; out_day[k] = DAYI[i]; k += 1; pos = 0
            else:
                if H[i] >= stop:
                    px = max(O[i], stop) + slip; out_pnl[k] = entry - px - fee; out_day[k] = DAYI[i]; k += 1; pos = 0
                elif tgt > 0 and L[i] <= target:
                    out_pnl[k] = entry - target - fee; out_day[k] = DAYI[i]; k += 1; pos = 0
            if pos != 0 and (LAST[i] or held >= 60):
                px = C[i] - slip * pos; out_pnl[k] = (px - entry) * pos - fee; out_day[k] = DAYI[i]; k += 1; pos = 0
            continue
        # signal on bar i, enter at bar i+1 open
        lbe = lb if sincefirst >= lb else sincefirst       # early in the session: the bars since the open
        if LAST[i] or tday >= 3 or lbe < 3 or SLOT[i] < w0 or SLOT[i] >= w1: continue
        vn = VN[i]
        if mult > 0:
            if not (vn > 0) or V[i] < mult * vn: continue
        hh = -1e18; ll = 1e18
        for j in range(i - lbe, i):
            if H[j] > hh: hh = H[j]
            if L[j] < ll: ll = L[j]
        side = 0
        if C[i] > hh: side = 1
        elif C[i] < ll: side = -1
        if side == 0: continue
        if mode == 1: side = -side
        if not (ATR[i] > 0): continue
        e = O[i + 1] + slip * side
        if stopk == 0:                                   # beyond the spike bar's far end
            st = L[i] - 0.25 if side == 1 else H[i] + 0.25
        else:
            st = e - side * stopk * ATR[i]
        risk = (e - st) * side
        if risk <= 0.5: continue
        pos = side; entry = e; stop = st; held = -1; tday += 1
        target = e + side * tgt * risk if tgt > 0 else 0.0
    return k


def run(d, p):
    mult, lb, mode, stopk, tgt, win, norm = p
    w0, w1 = {"all": (570, 950), "open": (570, 630), "late": (630, 950)}[win]
    VN = d["vtod" if norm == "tod" else "vavg20"].values.astype(np.float64)
    n = len(d); out = np.zeros(n // 2 + 10); od = np.zeros(n // 2 + 10, np.int64)
    k = sim(d.open.values, d.high.values, d.low.values, d.close.values, d.volume.values.astype(np.float64), VN,
            d.atr.values, d.slot.values.astype(np.int64), d["first"].values, d["last"].values,
            float(mult), int(lb), int(mode), float(stopk), float(tgt), w0, w1, FEE, SLIP, out, od, d.dayi.values)
    return out[:k], od[:k]


def stats(x):
    n = len(x)
    if n < 2: return n, 0.0, 0.0, 0.0
    sd = x.std(ddof=1)
    return n, float(x.mean()), float(x.mean() / (sd / math.sqrt(n))) if sd > 0 else 0.0, float((x > 0).mean())


GRID = dict(mult=[0, 1.5, 2, 3, 4], lb=[10, 20, 30, 60], mode=[0, 1], stopk=[0, 1, 2], tgt=[1, 1.5, 2, 3, 0],
            win=["all", "open", "late"], norm=["avg20", "tod"])
results = []
for tf in (1, 5):
    d = prep(resample(df, tf))
    codes, days = pd.factorize(d.day, sort=True); d["dayi"] = codes.astype(np.int64)
    nd = len(days); c1, c2 = int(nd * 0.6), int(nd * 0.8)
    print("tf", tf, "bars", len(d), "split", days[0].date(), days[c1].date(), days[c2].date(), days[-1].date(), flush=True)
    run(d, (2, 20, 0, 1, 2, "all", "avg20"))  # compile
    for p in itertools.product(*GRID.values()):
        if p[0] == 0 and p[6] == "tod": continue            # control has no volume filter: one norm is enough
        pnl, di = run(d, p)
        seg = [pnl[di < c1], pnl[(di >= c1) & (di < c2)], pnl[di >= c2]]
        r = dict(tf=tf, mult=p[0], lb=p[1], mode=["follow", "fade"][p[2]], stop=["bar", "1ATR", "2ATR"][p[3]], tgt=p[4], win=p[5], norm=p[6])
        for nm, x in zip(("tr", "va", "ho"), seg):
            n, m, t, w = stats(x); r.update({nm + "_n": n, nm + "_avg": m, nm + "_t": t, nm + "_win": w, nm + "_usd": m * 2 * n})
        n, m, t, w = stats(pnl); r.update(all_n=n, all_avg=m, all_t=t)
        results.append(r)
    print("tf", tf, "done", len(results), "%.0fs" % (time.time() - t0), flush=True)

R = pd.DataFrame(results)
R.to_csv("/home/user/Trading/research/volume_spike_results.csv", index=False)
K = len(R); bar = math.sqrt(2 * math.log(K))
print("\nvariants tested:", K, " chance bar t >=", round(bar, 2))
print("positive on all 9 years:", (R.all_avg > 0).sum(), " | positive on train:", (R.tr_avg > 0).sum())
cols = ["tf", "mult", "lb", "mode", "stop", "tgt", "win", "norm", "tr_n", "tr_avg", "tr_t", "va_n", "va_avg", "va_t", "ho_n", "ho_avg", "ho_t"]
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
ok = R[R.tr_n >= 100]
print("\nTop 15 on TRAIN (2017-2022), with how they did later:")
print(ok.sort_values("tr_t", ascending=False)[cols].head(15).round(2).to_string(index=False))
fin = ok[ok.tr_t >= bar]
print("\nPassed the chance bar on train:", len(fin))
va_bar = math.sqrt(2 * math.log(max(2, len(fin)))) if len(fin) else 2
conf = fin[(fin.va_t >= max(2, va_bar))]
print("...and confirmed on validate (t >= %.2f):" % max(2, va_bar), len(conf))
if len(conf):
    print(conf.sort_values("va_t", ascending=False)[cols].head(10).round(2).to_string(index=False))
    print("Holdout (2025-2026, never looked at):")
    print(conf[cols].round(2).to_string(index=False))
ctrl = R[R.mult == 0]
spk = R[R.mult > 0]
print("\nDoes the volume spike add anything? avg pts/trade, all years:")
print("  no volume filter (control): median %.2f, best %.2f" % (ctrl.all_avg.median(), ctrl.all_avg.max()))
for m in (1.5, 2, 3, 4):
    s = R[R.mult == m]; print("  spike >= %gx: median %.2f, best %.2f, trades median %d" % (m, s.all_avg.median(), s.all_avg.max(), s.all_n.median()))
print("follow vs fade median avg:", R.groupby("mode").all_avg.median().round(2).to_dict())
# year by year for the most consistent spike variants (positive in all three periods, ranked by the weakest t)
R["min_t"] = R[["tr_t", "va_t", "ho_t"]].min(axis=1)
best = R[(R.mult > 0) & (R.tr_n >= 100)].sort_values("min_t", ascending=False).head(8)
print("\nMost consistent spike variants (weakest of train/validate/holdout t):")
print(best[cols + ["min_t", "all_t"]].round(2).to_string(index=False))
print("total %.0fs" % (time.time() - t0))
