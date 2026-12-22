"""The locked strategies on June 2010 - Nov 2017: data bought after their rules were fixed, so nothing was tuned on it.
NQ was at 1,800-6,300 then, so a point meant 4-15x more than now: results are given in R (profit / stop distance), with
the app's costs in points (0.9 fees + 0.5 slip per market fill, heavy for those years) and with no costs at all."""
import json, math, sys, os
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
R="/home/user/Trading/"; sys.path[:0]=[R+"trade-desk",R+"research"]
def ny(d): d=d.copy(); d.index=d.index.tz_convert("America/New_York"); return d
def vs(d,fee,slip):
    from engine import volspike as V
    d=ny(d); m=d.index.hour*60+d.index.minute; f=d[(m>=570)&(m<955)].resample("5min").agg(dict(open="first",high="max",low="min",close="last",volume="sum")).dropna()
    return pd.DataFrame([dict(t=t["ts"],side=t["side"],pts=t["pts"],risk=t["risk"]) for t in V.trades(f,fee,slip)[0]])
def ote(d,fee,slip):
    import ote_ifvg as M; M.FEE,M.SLIP=fee,slip
    x=M.run(d[["open","high","low","close"]]); return pd.DataFrame(dict(t=pd.to_datetime(x.t_in).dt.tz_localize("UTC").dt.tz_convert("America/New_York"),side=x.d,pts=x.pts,risk=(x.e-x.sl).abs()))
def zk(path,fee,slip):
    from engine import sim, data as D; from engine.search import to_params
    sim.FEE,sim.SLIP=fee,slip; g=json.load(open(R+"trade-desk/seed_strategies.json"))["FVG Zone Killer"]["g"]
    _,d1=D.load_sessions(path,both=True); p,di,r,mae,s,c=sim.run(d1,to_params(g,400.0),full=True)
    return pd.DataFrame(dict(t=pd.to_datetime([str(d1["days"][i]) for i in di]),side=s,pts=p,risk=r))
def job(a):
    name,per,fee,slip=a; p=R+"data/"+dict(fresh="NQ_1m_2010_2017.parquet",known="NQ_1m.parquet")[per]
    x=zk(p,fee,slip) if name=="FVG Zone Killer" else dict(volume_spike=vs,ote_ifvg=ote)[name](pd.read_parquet(p),fee,slip)
    x["R"]=x.pts/x.risk; yr=[t.year for t in x.t]; n=len(x); t=lambda v:v.mean()/(v.std(ddof=1)/math.sqrt(n))
    eq=np.r_[0,x.pts.cumsum()*2]; y=x.groupby(yr).R.mean()
    return dict(name=name,period=per,costs="yes" if fee else "none",n=n,win=round(100*(x.pts>0).mean()),avg_pts=round(x.pts.mean(),2),avg_R=round(x.R.mean(),3),t_R=round(t(x.R),2),usd_1MNQ=round(eq[-1]),dd=round((np.maximum.accumulate(eq)-eq).max()),stop=round(x.risk.median(),1),yrs="%d/%d"%((y>0).sum(),len(y))),(name,per,fee,{int(k):(int((np.array(yr)==k).sum()),round(v,2)) for k,v in y.items()})
if __name__=="__main__":
    J=[(n,p,f,s) for n in ("volume_spike","ote_ifvg","FVG Zone Killer") for p in ("fresh","known") for f,s in ((0.9,0.5),(0.0,0.0))]
    with ProcessPoolExecutor(3) as e: o=list(e.map(job,J))
    T=pd.DataFrame([a for a,_ in o]); T.to_csv(R+"research/fresh_2010_2017.csv",index=False); print(T.to_string(index=False))
    for _,b in o:
        if b[0]=="volume_spike" and b[1]=="fresh": print(b)
