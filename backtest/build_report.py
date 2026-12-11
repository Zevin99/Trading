#!/usr/bin/env python3
"""Build backtest/out/strategies_tried.html: every config of the 100k search (searchable, sortable), the time-frame results,
the candidate strategies and everything else tried. One self-contained file (data embedded, gzip+base64).

    python backtest/run100k.py && python backtest/dense100k.py && python backtest/build_report.py
"""
import base64, gzip, json, os, sys
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import candidate100k as C

OUT = os.path.join(HERE, "out")
df = pd.read_parquet(os.path.join(OUT, "miner100k_stats.parquet")); nd = pd.read_parquet(os.path.join(OUT, "miner100k_stats_null.parquet"))
N = len(df)

def col(a, dt, scale=1.0, lo=None, hi=None):
    x = np.asarray(a, float) * scale
    if lo is not None: x = np.clip(x, lo, hi)
    return np.rint(x).astype(dt)

cols = [  # name, array
    ("kind", col(df.kind, np.uint8)), ("a1", col(df.a1, np.uint8)), ("W", col(df.W, np.uint8)), ("TF", col(df.TF, np.uint8)),
    ("dmode", col(df.dmode, np.uint8)), ("fade", col(df.fade, np.uint8)), ("kth", col(df.kth, np.uint8, 100)), ("filt", col(df.filt, np.uint8)),
    ("skind", col(df.skind, np.uint8)), ("stop", col(df.stop_k, np.uint8, 100)), ("tgt", col(df.target_r, np.uint8, 10)), ("hold", col(df.hold, np.uint8, 0.1)),
    ("t0", col(df.t0, np.uint16)), ("t1", col(df.t1, np.uint16)),
    ("n_tr", col(df.n_tr, np.uint16, 1, 0, 65535)), ("n_va", col(df.n_va, np.uint16, 1, 0, 65535)), ("n_ho", col(df.n_ho, np.uint16, 1, 0, 65535)),
    ("m_tr", col(df.mean_tr, np.int16, 1000, -32000, 32000)), ("m_va", col(df.mean_va, np.int16, 1000, -32000, 32000)), ("m_ho", col(df.mean_ho, np.int16, 1000, -32000, 32000)),
    ("pf_tr", col(df.pf_tr, np.uint16, 100, 0, 999)), ("pf_va", col(df.pf_va, np.uint16, 100, 0, 999)), ("pf_ho", col(df.pf_ho, np.uint16, 100, 0, 999)),
    ("t_tv", col(df.t_tv, np.int16, 100, -3200, 3200)), ("t_ho", col(df.t_ho, np.int16, 100, -3200, 3200)),
    ("flags", (df.gate.to_numpy().astype(np.uint8) | (nd.gate.to_numpy().astype(np.uint8) << 1)).astype(np.uint8)),
    ("nm_ho", col(nd.mean_ho, np.int16, 1000, -32000, 32000)), ("npf_ho", col(nd.pf_ho, np.uint16, 100, 0, 999)), ("nt_ho", col(nd.t_ho, np.int16, 100, -3200, 3200)),
]
meta, blob, off = [], bytearray(), 0
for name, a in cols:
    b = a.tobytes(); meta.append({"name": name, "type": {"uint8": "u8", "uint16": "u16", "int16": "i16"}[a.dtype.name], "off": off}); blob += b; off += len(b)
    if off % 2: blob += b"\0"; off += 1
payload = base64.b64encode(gzip.compress(bytes(blob), 9)).decode()

# --- candidates: per-trade $ series (1 MNQ, no cap), splits, yearly
days = C.D["days"]; yrs = C.yrs; cands = []
for name, p in C.CANDS.items():
    R = C.run(p); usd, risk = C.dollars(p, R); idx = np.where(~np.isnan(R))[0]
    sp = {}
    for lab, m in (("train", yrs <= 2020), ("validate", (yrs >= 2021) & (yrs <= 2023)), ("holdout", yrs >= 2024), ("all", yrs > 0)):
        s = C.stats(np.where(m, usd, np.nan)); sp[lab] = {k: round(float(v), 3) for k, v in s.items()}
    yearly = [{"y": int(y), "net": round(float(np.nansum(np.where(yrs == y, usd, 0))), 0), "n": int(((~np.isnan(R)) & (yrs == y)).sum())} for y in np.unique(yrs)]
    cands.append({"name": name, "dates": [days[i] for i in idx], "usd": [round(float(usd[i]), 1) for i in idx], "splits": sp, "yearly": yearly})
atr = C.P["atr"]; Rr = C.run(C.CANDS[[k for k in C.CANDS if k.startswith("A")][0]]); trd = ~np.isnan(Rr); risk = atr * 0.5
vol = [{"y": int(y), "atr": round(float(np.nanmedian(atr[yrs == y])), 0), "risk": round(float(np.nanmedian(risk[trd & (yrs == y)])), 0), "n": int((trd & (yrs == y)).sum()), "in250": round(float(100 * (risk[trd & (yrs == y)] <= 250).mean()), 0)} for y in np.unique(yrs)]
last = np.where(C.P["valid"])[0][-12:]; atr_last = [[days[i][5:], int(atr[i])] for i in last]

# --- time-of-day drift (ATR units)
O_, C_ = C.P["O"], C.P["C"]; v = C.P["valid"]; up = C.P["F"][1]; tod = []
for s in range(0, 390, 30):
    r = (C_[:, s + 29] - O_[:, s]) / np.where(atr > 0, atr, np.nan)
    def f(m):
        k = int(np.sum(m & ~np.isnan(r))); mu = float(np.nanmean(r[m])); return [round(mu, 4), round(mu / (float(np.nanstd(r[m])) / np.sqrt(k)), 2)]
    tod.append({"t": "%02d:%02d" % divmod(570 + s, 60), "all": f(v), "up": f(up & v)})

# --- dense-grid marginals (gap-up long ORB grid) and the short grid
dl = pd.read_parquet(os.path.join(OUT, "dense_long.parquet")); ds = pd.read_parquet(os.path.join(OUT, "dense_short.parquet"))
def marg(d, c, names=None):
    g = d.groupby(c).agg(n=("mean_ho", "size"), tr=("mean_tr", "mean"), va=("mean_va", "mean"), ho=("mean_ho", "mean"), all3=("allprof", "mean")).reset_index()
    return [{"k": (names[int(r[c])] if names else (float(r[c]))), "n": int(r.n), "tr": round(float(r.tr), 4), "va": round(float(r.va), 4), "ho": round(float(r.ho), 4), "all3": round(100 * float(r.all3), 1)} for _, r in g.iterrows()]
import miner100k as M
dense = {"long": {"filter": marg(dl, "filt", M.FILTERS), "W": marg(dl, "W"), "TF": marg(dl, "TF"), "t1": marg(dl, "t1"), "stop": marg(dl, "stop_k"), "target": marg(dl, "target_r"), "hold": marg(dl, "hold"),
                  "all": {"n": len(dl), "all3": round(100 * float(dl.allprof.mean()), 1), "tr": round(float(dl.mean_tr.mean()), 4), "va": round(float(dl.mean_va.mean()), 4), "ho": round(float(dl.mean_ho.mean()), 4)}},
         "short": {"filter": marg(ds, "filt", M.FILTERS), "all": {"n": len(ds), "all3": round(100 * float(ds.allprof.mean()), 1), "tr": round(float(ds.mean_tr.mean()), 4), "va": round(float(ds.mean_va.mean()), 4), "ho": round(float(ds.mean_ho.mean()), 4)}}}

data = {"meta": meta, "N": N, "filters": M.FILTERS, "cands": cands, "vol": vol, "atrLast": atr_last, "tod": tod, "dense": dense, "gen": pd.Timestamp.now().strftime("%Y-%m-%d")}
tpl = open(os.path.join(HERE, "report_template.html"), encoding="utf-8").read()
html = tpl.replace("/*__DATA__*/null", json.dumps(data, separators=(",", ":"))).replace("__B64__", payload)
dst = os.path.join(OUT, "strategies_tried.html"); open(dst, "w", encoding="utf-8").write(html)
print("wrote %s  (%.1f MB; payload %.1f MB gz+b64; %d configs)" % (dst, len(html) / 1e6, len(payload) / 1e6, N))
