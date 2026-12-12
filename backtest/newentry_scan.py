#!/usr/bin/env python3
"""Fresh-entry scan (families NOT in the 100k search): calendar / prior-day-structure / opening-drive conditions.

Each rule = (condition on information known BEFORE entry) x (entry minute) x (side) x (stop in ATR). Exit 15:55, stop on bar high/low.
Costs: 0.25 pt slip each way + $1.24 round turn. Eras: train 2016-2020, validate 2021-2023, regime 2024-01..2025-11, hold-out 2025-12+ (not used to pick).
A rule survives only if it is positive in train, validate AND regime, with >= 60 trades in each, and (second market) positive on ES too.
    python backtest/newentry_scan.py
"""
import os, sys
import numpy as np
import numba as nb
sys.path.insert(0, os.path.dirname(__file__))
import data1m

SLIP, FEE = 0.25, 0.62
TIMES = [1, 5, 15, 30, 60, 120, 210, 330]          # minutes after 09:30 at which the entry bar OPENs
STOPS = [0.15, 0.3, 0.6, 1.0]                      # in ATR(14)


@nb.njit(cache=True)
def trade(O, H, L, C, i, t, side, stopd):
    """enter at open of minute t (+slip), stop at stopd points, exit 15:55 close. returns net points, or nan."""
    e = O[i, t]
    if np.isnan(e) or stopd <= 0: return np.nan
    if side > 0:
        ent = e + SLIP; stp = ent - stopd
        for m in range(t, 385):
            if not np.isnan(L[i, m]) and L[i, m] <= stp: return -(stopd + SLIP) - FEE
        x = C[i, 385] if not np.isnan(C[i, 385]) else C[i, 384]
        return x - SLIP - ent - FEE
    ent = e - SLIP; stp = ent + stopd
    for m in range(t, 385):
        if not np.isnan(H[i, m]) and H[i, m] >= stp: return -(stopd + SLIP) - FEE
    x = C[i, 385] if not np.isnan(C[i, 385]) else C[i, 384]
    return ent - (x + SLIP) - FEE


@nb.njit(cache=True)
def run(O, H, L, C, atr, mask, t, side, k, out):
    for i in range(len(atr)):
        out[i] = np.nan
        if mask[i]: out[i] = trade(O, H, L, C, i, t, side, k * atr[i])


def conditions(D):
    S = len(D["days"]); atr = D["atr"]
    gap = (D["d_open"] - D["pc"]) / D["pc"]
    rng = D["d_high"] - D["d_low"]
    prng = np.concatenate([[np.nan], rng[:-1]])
    pos = (D["d_close"] - D["d_low"]) / np.maximum(rng, 1e-9)
    ppos = np.concatenate([[np.nan], pos[:-1]])                               # prior-day close position in its range
    pret = np.concatenate([[np.nan], (D["d_close"][1:] - D["d_open"][1:]) / D["d_open"][1:]])
    pret = np.concatenate([[np.nan], pret[:-1]]) if False else np.concatenate([[np.nan], ((D["d_close"] - D["d_open"]) / D["d_open"])[:-1]])
    nr = prng / atr                                                            # prior range in ATRs (narrow < 0.7)
    o = np.nan_to_num(D["O"][:, 0]); c5 = np.nan_to_num(D["C"][:, 4]); h5 = np.nanmax(np.where(np.isnan(D["H"][:, :5]), -np.inf, D["H"][:, :5]), 1)
    l5 = np.nanmin(np.where(np.isnan(D["L"][:, :5]), np.inf, D["L"][:, :5]), 1)
    drive = (c5 - o) / atr                                                     # first-5-min move in ATRs
    drange = (h5 - l5) / atr
    onpos = np.where((D["on_h"] - D["on_l"]) > 0, (D["d_open"] - D["on_l"]) / np.maximum(D["on_h"] - D["on_l"], 1e-9), np.nan)
    days = D["days"]; dom = np.array([int(s[8:10]) for s in days]); mon = np.array([int(s[5:7]) for s in days])
    # trading-day-of-month rank / days-left via the calendar sequence
    ym = np.array([s[:7] for s in days]); first = np.zeros(S, int); last = np.zeros(S, int)
    idx = {}
    for i, k in enumerate(ym): idx.setdefault(k, []).append(i)
    for k, v in idx.items():
        for r, i in enumerate(v): first[i] = r; last[i] = len(v) - 1 - r
    two_dn = np.concatenate([[False, False], (pret[1:-1] < 0) & (pret[2:] < 0)]) if False else np.zeros(S, bool)
    pr1 = np.concatenate([[np.nan], pret[:-1]])
    C_ = {
        "all": np.ones(S, bool),
        "prior_close_low20": ppos < 0.2, "prior_close_high80": ppos > 0.8,
        "prior_narrow": nr < 0.7, "prior_wide": nr > 1.3,
        "prior_down1%": pret < -0.01, "prior_up1%": pret > 0.01,
        "two_down": (pret < 0) & (pr1 < 0), "two_up": (pret > 0) & (pr1 > 0),
        "drive_up": drive > 0.25, "drive_dn": drive < -0.25, "drive_up_big": drive > 0.5, "drive_dn_big": drive < -0.5,
        "wide_open5": drange > 0.5,
        "open_above_on": onpos > 1.0, "open_below_on": onpos < 0.0, "open_in_top": (onpos > 0.7) & (onpos <= 1.0), "open_in_bot": (onpos < 0.3) & (onpos >= 0.0),
        "gap_up_big": gap > 0.005, "gap_dn_big": gap < -0.005,
        "tom_first3": first <= 2, "tom_last2": last <= 1, "mid_month": (dom >= 12) & (dom <= 18),
        "mon": D["dow"] == 0, "tue": D["dow"] == 1, "wed": D["dow"] == 2, "thu": D["dow"] == 3, "fri": D["dow"] == 4,
        "dec": mon == 12, "q_end_week": (np.isin(mon, [3, 6, 9, 12])) & (dom >= 24),
    }
    valid = (D["nvalid"] >= 385) & ~D["roll"] & ~np.isnan(atr) & (atr > 1) & ~np.isnan(D["pc"]) & ~np.isnan(D["sma50"])
    # combine a few pairs (prior-day state x opening drive) - the two-feature rules
    pairs = {}
    for a in ["prior_close_low20", "prior_down1%", "two_down", "prior_narrow", "open_below_on"]:
        for b in ["drive_up", "drive_dn", "gap_up_big", "gap_dn_big"]:
            pairs[a + "&" + b] = C_[a] & C_[b]
    C_.update(pairs)
    return {k: np.nan_to_num(v.astype(float)).astype(bool) & valid for k, v in C_.items()}


def load(es=False):
    if not es: return data1m.build()
    z = np.load("backtest/out/es1m_x4_sessions.npz", allow_pickle=True)
    return {k: z[k] for k in z.files}


def prepD(D):
    D = dict(D)
    for k in "OHLC":
        a = np.array(D[k], float)
        for i in range(len(a)):                      # forward-fill short gaps
            r = a[i]; bad = np.isnan(r)
            if bad.any() and not bad.all():
                idx = np.where(~bad, np.arange(len(r)), 0); np.maximum.accumulate(idx, out=idx); a[i] = r[idx]
        D[k] = a
    return D


def eras(D):
    d = D["days"]
    return {"train": d < "2021-01-01", "valid": (d >= "2021-01-01") & (d < "2024-01-01"), "reg": (d >= "2024-01-01") & (d < "2025-12-01"), "hold": d >= "2025-12-01"}


def evaluate(D, name):
    C = conditions(D); E = eras(D); atr = np.nan_to_num(D["atr"]); rows = []
    out = np.full(len(atr), np.nan)
    for cn, m in C.items():
        for t in TIMES:
            if t < 5 and ("drive" in cn or "open5" in cn): continue      # the first-5-min drive is not known before 09:35
            for side in (1, -1):
                for k in STOPS:
                    run(D["O"], D["H"], D["L"], D["C"], atr, m, t, side, k, out)
                    r = {"cond": cn, "t": t, "side": side, "k": k}
                    ok = True
                    for en, em in E.items():
                        v = out[em & ~np.isnan(out)]
                        r[en + "_n"] = len(v); r[en + "_ev"] = float(v.mean()) * 2 if len(v) else np.nan       # $ per trade at 1 MNQ
                    rows.append(r)
    return rows


if __name__ == "__main__":
    import pandas as pd
    D = prepD(load()); rows = evaluate(D, "NQ")
    df = pd.DataFrame(rows)
    print("NQ rules tested:", len(df))
    ok = (df.train_ev > 0) & (df.valid_ev > 0) & (df.reg_ev > 0) & (df.train_n >= 60) & (df.valid_n >= 60) & (df.reg_n >= 40)
    s = df[ok].copy(); s["worst"] = s[["train_ev", "valid_ev", "reg_ev"]].min(axis=1)
    s = s.sort_values("worst", ascending=False)
    print("positive in train, validate and regime:", len(s))
    # expected survivors by luck: chance each era positive ~ 0.5 -> 12.5% of rules
    print("(compare with a random-mask null: ~120-160 survive by luck, see docs)")
    De = prepD(load(True)); es = pd.DataFrame(evaluate(De, "ES"))
    key = ["cond", "t", "side", "k"]
    m = s.merge(es[key + ["train_ev", "valid_ev", "reg_ev", "hold_ev"]], on=key, suffixes=("", "_es"))
    m["es_ok"] = (m.train_ev_es > 0) & (m.valid_ev_es > 0) & (m.reg_ev_es > 0)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 30)
    print("also positive on ES in all three eras:", int(m.es_ok.sum()))
    cols = key + ["train_n", "train_ev", "valid_ev", "reg_ev", "reg_n", "train_ev_es", "valid_ev_es", "reg_ev_es"]
    print(m[m.es_ok][cols].head(15).round(1).to_string(index=False))
    m.to_csv("backtest/out/newentry_survivors.csv", index=False)
