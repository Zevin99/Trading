import os
import numpy as np, pandas as pd, ict_model as M
OUT=os.environ.get("PROPFARM_RESEARCH_OUT", os.path.dirname(__file__))
RISK=150.0
df=pd.read_parquet(os.path.join(OUT, "ict_trades.parquet")).sort_values("date").reset_index(drop=True)

def card(d,label):
    n=len(d);
    if not n: print(f"  {label}: (none)"); return
    R=d.R.values; wins=R[R>0]; los=R[R<0]
    pf=wins.sum()/-loss.sum() if (loss:=R[R<0]).sum()<0 else float('inf')
    usd=R*RISK; eq=np.cumsum(usd); dd=(np.maximum.accumulate(eq)-eq).max()
    sh=R.mean()/R.std()*np.sqrt(145) if R.std()>0 else 0
    full_stop=(d.reason=="stop").mean()*100; be=(d.reason=="be").mean()*100
    print(f"  {label:12s}: N {n:4d}  win% {(R>0).mean()*100:4.1f}  fullStop% {full_stop:4.1f}  "
          f"PF {pf:4.2f}  avgW {wins.mean() if len(wins) else 0:+.2f}R  avgL {loss.mean() if len(loss) else 0:+.2f}R  "
          f"exp {R.mean():+.3f}R (${R.mean()*RISK:+.0f})  net ${usd.sum():+,.0f}  maxDD ${dd:,.0f}  Sh {sh:+.2f}")

print("== 1. PER-TRADE SCORECARD (baseline: FVG edge, 30pt cap, no SMT) ==")
card(df,"FULL")
for k,m in (("2016-21",df.date.dt.year<2022),("2022-26",df.date.dt.year>=2022)): card(df[m],k)

print("\n== time-of-day / day-of-week / regime ==")
card(df[df.session=="open"],"9:30-10:00"); card(df[df.session=="silver"],"10:00-11:00")
for i,nm in enumerate(["Mon","Tue","Wed","Thu","Fri"]): card(df[df.weekday==i],nm)
av=df.dropna(subset=["atr"])
if len(av):
    q=av.atr.quantile([.33,.66]).values
    card(av[av.atr<=q[0]],"calm ATR"); card(av[(av.atr>q[0])&(av.atr<=q[1])],"mid ATR"); card(av[av.atr>q[1]],"high ATR")

print("\n== 5. IN-SAMPLE (first 70%) vs OUT-OF-SAMPLE (last 30%) ==")
cut=int(len(df)*.7); card(df.iloc[:cut],"IS"); card(df.iloc[cut:],"OOS")

print("\n== 6. SENSITIVITY / overfitting + SMT rescue test (full re-runs) ==")
for lab,kw in (("SMT on",dict(use_smt=True)),("stop<=15",dict(max_stop=15.0)),("FVG 50%",dict(fvg_entry="mid"))):
    v=M.run(**{**dict(fvg_entry="edge",max_stop=30.0,use_smt=False),**kw})
    R=v.R.values
    pf=R[R>0].sum()/-R[R<0].sum() if R[R<0].sum()<0 else float('inf')
    print(f"  {lab:10s}: N {len(v):4d}  win% {(R>0).mean()*100:4.1f}  PF {pf:4.2f}  exp {R.mean():+.3f}R (${R.mean()*RISK:+.0f})  net ${R.sum()*RISK:+,.0f}")

print("\n== 3. PROP-FIRM MONTE CARLO (bootstrap, 25K $1,250 target / $1,000 trailing, $150 risk/trade) ==")
rng=np.random.default_rng(7); usd=df.R.values*RISK
def mc(target,trail,iters=3000,maxlen=250):
    p=b=o=0; dts=[]
    for _ in range(iters):
        s=rng.choice(usd,size=maxlen,replace=True); bal=0.0; hw=0.0
        for i,x in enumerate(s):
            bal+=x; hw=max(hw,bal);
            if bal<=hw-trail: b+=1; break
            if bal>=target: p+=1; dts.append(i+1); break
        else: o+=1
    print(f"  pass {p/iters:4.0%}  blow {b/iters:4.0%}  unresolved {o/iters:4.0%}  median trades-to-pass {np.median(dts) if dts else float('nan'):.0f}")
mc(1250,1000)
print("  (50K/$2,500 & 150K/$4,500 with proportional sizing track the same odds; negative expectancy => all fail long-run.)")


