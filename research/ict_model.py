#!/usr/bin/env python3
"""
Idealized NY-AM ICT model on real 1-minute NQ (traded as MNQ) + ES (SMT), 2016-2026.
ONE fully-mechanical, no-lookahead encoding (see README notes in chat). State machine per day:
signal -> PENDING limit (must trade 1 tick through within 15m, else cancel) -> OPEN (managed) -> closed.
  bias   : long only below 00:00 ET midnight open; short only above
  sweep  : take PDH/PDL, London H/L (02-05 ET) or 08:30-09:29 premarket extreme
  SMT    : (optional) ES must not confirm NQ's swept extreme
  trigger: 1m close breaks last-5-bar swing (MSS) AND leaves a 3-bar FVG
  entry  : LIMIT at FVG proximal edge (or 50%); fill needs 1-tick trade-through; cancel after 15m
  stop   : 2 pts beyond the sweep extreme; SKIP if risk > MAX_STOP
  mgmt   : 50% at 2R + stop->BE+1t; runner to 4R; flat 12:00 ET; no new entry after 11:00; max 2 fills/day
  costs  : $2.10 RT/ct; 1-tick adverse slip on stops & market exits; targets need 1-tick trade-through
"""
import os
import numpy as np, pandas as pd

# --- portable paths (ported from the original d:\prop-farm layout) ---
# Point PROPFARM_DATA at the folder holding NQ_1m.parquet / ES_1m.parquet
# (the Databento 1-minute pulls; NOT shipped in this repo). Defaults to ../data.
DATA_DIR = os.environ.get(
    "PROPFARM_DATA", os.path.join(os.path.dirname(__file__), "..", "data"))
OUT_DIR = os.environ.get("PROPFARM_RESEARCH_OUT", os.path.dirname(__file__))

TICK, PV, COMM_RT = 0.25, 2.0, 2.10

def load(sym):
    df = pd.read_parquet(os.path.join(DATA_DIR, f"{sym}_1m.parquet"))
    df = df[["open", "high", "low", "close", "volume"]].copy()
    df.index = df.index.tz_convert("America/New_York")
    return df.sort_index()

print("loading NQ/ES 1m ..."); nq = load("NQ"); es = load("ES")
ESL = es["low"].reindex(nq.index, method="ffill").values
ESH = es["high"].reindex(nq.index, method="ffill").values
nq["date"] = nq.index.tz_localize(None).normalize(); nq["t"] = nq.index.hour*100 + nq.index.minute
dayH = nq.groupby("date")["high"].max(); dayL = nq.groupby("date")["low"].min()
atr14 = (dayH-dayL).rolling(14).mean(); pdh = dayH.shift(1); pdl = dayL.shift(1)
O=nq["open"].values; H=nq["high"].values; L=nq["low"].values; C=nq["close"].values; TT=nq["t"].values
_idx = nq.groupby("date").indices          # date -> positional row indices (contiguous per day)
dates = sorted(_idx.keys())
first_row = {d:int(_idx[d][0]) for d in dates}
last_row  = {d:int(_idx[d][-1]) for d in dates}

def run(fvg_entry="edge", max_stop=30.0, use_smt=False):
    trades=[]
    for d in dates:
        r0=first_row[d]; r1=last_row[d]; n=r1-r0+1
        if n<120: continue
        PDH=pdh.get(d,np.nan); PDL=pdl.get(d,np.nan); a=atr14.get(d,np.nan)
        if not (np.isfinite(PDH) and np.isfinite(PDL)): continue
        # reference levels
        mo=O[r0]; LH=-1e18; LL=1e18; PMH=-1e18; PML=1e18; esPML=1e18; esPMH=-1e18
        for r in range(r0,r1+1):
            tt=TT[r]
            if 200<=tt<500: LH=max(LH,H[r]); LL=min(LL,L[r])
            if 830<=tt<930: PMH=max(PMH,H[r]); PML=min(PML,L[r]); esPML=min(esPML,ESL[r]); esPMH=max(esPMH,ESH[r])
        sells=[x for x in (PDL, LL if LL<1e17 else None, PML if PML<1e17 else None) if x is not None and np.isfinite(x)]
        buys=[x for x in (PDH, LH if LH>-1e17 else None, PMH if PMH>-1e17 else None) if x is not None and np.isfinite(x)]
        if not sells or not buys: continue
        sell_lvl=max(sells); buy_lvl=min(buys)
        swept_sell=swept_buy=False; sweep_low=1e18; sweep_high=-1e18
        smt_long=smt_short=(not use_smt)
        order=None; n_fill=0
        for r in range(r0,r1+1):
            k=r-r0; tt=TT[r]; o,h,l,c=O[r],H[r],L[r],C[r]
            # ---- PENDING limit: try to fill, else expire ----
            if order is not None and order["st"]=="pending":
                dr=order["dir"]
                if dr>0 and l<=order["entry"]-TICK: order["st"]="open"; order["fill_t"]=tt
                elif dr<0 and h>=order["entry"]+TICK: order["st"]="open"; order["fill_t"]=tt
                elif k>order["dead"]: order=None
                if order is not None and order["st"]=="open": n_fill+=1
                # (fall through: manage same bar below, stop-first)
            # ---- OPEN: manage, stop-first ----
            if order is not None and order["st"]=="open":
                tr=order; dr=tr["dir"]; done=False
                rem_pre = tr["half"]+tr["runner"]  # size live before T1
                if not tr["t1"]:
                    if dr>0 and l<=tr["stop"]:
                        tr["legs"].append(((tr["stop"]-TICK-tr["entry"])*dr*rem_pre,"stop")); done=True
                    elif dr<0 and h>=tr["stop"]:
                        tr["legs"].append(((tr["stop"]+TICK-tr["entry"])*dr*rem_pre,"stop")); done=True
                else:
                    if dr>0 and l<=tr["stop"]:
                        tr["legs"].append(((tr["stop"]-TICK-tr["entry"])*dr*tr["runner"],"be")); done=True
                    elif dr<0 and h>=tr["stop"]:
                        tr["legs"].append(((tr["stop"]+TICK-tr["entry"])*dr*tr["runner"],"be")); done=True
                if not done and not tr["t1"]:
                    if (dr>0 and h>=tr["t1px"]+TICK) or (dr<0 and l<=tr["t1px"]-TICK):
                        tr["legs"].append(((tr["t1px"]-tr["entry"])*dr*tr["half"],"t1")); tr["t1"]=True
                        tr["stop"]=tr["entry"]+dr*TICK
                if not done and tr["t1"]:
                    if (dr>0 and h>=tr["t2px"]+TICK) or (dr<0 and l<=tr["t2px"]-TICK):
                        tr["legs"].append(((tr["t2px"]-tr["entry"])*dr*tr["runner"],"t2")); done=True
                if not done and tt>=1200:
                    rem = tr["runner"] if tr["t1"] else rem_pre
                    px=c-dr*TICK
                    tr["legs"].append(((px-tr["entry"])*dr*rem,"flat")); done=True
                if done:
                    tr["exit_t"]=tt; trades.append(finalize(tr,d,a)); order=None
            # ---- sweeps 0830-1100 ----
            if 830<=tt<1100:
                if l<sell_lvl:
                    swept_sell=True; sweep_low=min(sweep_low,l)
                    if use_smt: smt_long = ESL[r] > esPML
                if h>buy_lvl:
                    swept_buy=True; sweep_high=max(sweep_high,h)
                    if use_smt: smt_short = ESH[r] < esPMH
            # ---- entry signal 0930-1100 ----
            if order is None and n_fill<2 and 930<=tt<1100 and k>=5:
                swing_hi=H[r-5:r].max(); swing_lo=L[r-5:r].min()
                if c<mo and swept_sell and smt_long and c>swing_hi and l>H[r-2]:
                    glo=H[r-2]; ghi=l
                    entry = ghi if fvg_entry=="edge" else (ghi+glo)/2.0
                    risk = entry-(sweep_low-2.0)
                    if 0<risk<=max_stop: order=mk(+1,entry,sweep_low-2.0,risk,tt,k)
                elif c>mo and swept_buy and smt_short and c<swing_lo and h<L[r-2]:
                    ghi=L[r-2]; glo=h
                    entry = glo if fvg_entry=="edge" else (ghi+glo)/2.0
                    risk=(sweep_high+2.0)-entry
                    if 0<risk<=max_stop: order=mk(-1,entry,sweep_high+2.0,risk,tt,k)
        # EOD: close anything still open
        if order is not None and order["st"]=="open":
            tr=order; dr=tr["dir"]; rem=tr["runner"] if tr["t1"] else (tr["half"]+tr["runner"])
            px=C[r1]-dr*TICK; tr["legs"].append(((px-tr["entry"])*dr*rem,"flat"))
            tr["exit_t"]=TT[r1]; trades.append(finalize(tr,d,a))
    return pd.DataFrame(trades)

def mk(dr,entry,stop,risk,tt,k):
    return {"st":"pending","dir":dr,"entry":entry,"stop":stop,"risk":risk,"sig_t":tt,"dead":k+15,
            "t1px":entry+dr*2*risk,"t2px":entry+dr*4*risk,"t1":False,"legs":[],"half":0.5,"runner":0.5}

def finalize(tr,d,a):
    R = sum(pm/tr["risk"] for pm,_ in tr["legs"])      # net price R (fractions already in legs)
    fees_R = COMM_RT/(tr["risk"]*PV)
    return {"date":d,"dir":tr["dir"],"fill_t":tr.get("fill_t"),"risk_pts":round(tr["risk"],2),
            "R":R-fees_R,"t1":tr["t1"],"reason":tr["legs"][-1][1],
            "weekday":d.weekday(),"session":"open" if tr.get("fill_t",0)<1000 else "silver","atr":a}

if __name__=="__main__":
    OUT=OUT_DIR
    df=run("edge",30.0,False)
    df.to_parquet(os.path.join(OUT, "ict_trades.parquet"))
    print("BASELINE trades:",len(df))
    if len(df):
        import numpy as np
        print("per-year counts:\n", df.assign(y=df.date.dt.year).groupby("y").size().to_string())
        print(df.head(8).to_string())
        print("mean R %.3f  median R %.3f  win%% %.1f  t1-hit%% %.1f" % (
            df.R.mean(), df.R.median(), (df.R>0).mean()*100, df.t1.mean()*100))
        print("reasons:", df.reason.value_counts().to_dict())


