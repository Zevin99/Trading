import pandas as pd, numpy as np
from math import sqrt
df=pd.read_csv('/home/user/Trading/data/orderflow_nyopen_5m_NQ_signed.csv')
bad={'2025-09-17','2025-09-24','2025-11-28','2026-03-16','2026-04-10'}
df=df[~df.date.isin(bad)].copy(); df['hm']=df.ts_ny.str[11:16]
rows=[]
for d,g in df.groupby('date'):
    g=g.set_index('hm')
    if len(g)!=12: continue
    w=g.loc[['09:45','09:50','09:55']]; pre=g.loc[['09:30','09:35','09:40']]
    ent=g.loc['10:00','open']; ex=g.loc['10:25','close']
    vol=w.volume.sum()
    # tick-rule proxy from OHLCV only (what the earlier study could use): bar up -> buy
    prox=sum(np.sign(r.close-r.open)*r.volume for r in w.itertuples())/vol
    rng=g.loc['09:30':'09:55','high'].max()-g.loc['09:30':'09:55','low'].min()
    rows.append(dict(date=d,delta=w.delta.sum()/vol,delta_pre=pre.delta.sum()/pre.volume.sum(),proxy=prox,
        move=w.close.iloc[-1]-w.open.iloc[0],fwd=ex-ent,rng=rng,fwd_to_end=ex-ent))
r=pd.DataFrame(rows); r['era']=np.where(r.date<'2025-01-01','train',np.where(r.date<'2026-01-01','validate','holdout'))
print('sessions',len(r),r.era.value_counts().to_dict(),'| mean |fwd| pts %.1f'%r.fwd.abs().mean())
print('\ncorr with forward 10:00->10:30 move (Pearson / Spearman):')
for era,g in [('all',r)]+list(r.groupby('era')):
    print('%-9s n=%3d  true delta %+.3f/%+.3f   proxy %+.3f   same-window price move %+.3f'%(era,len(g),g.delta.corr(g.fwd),g.delta.rank().corr(g.fwd.rank()),g.proxy.corr(g.fwd),g.move.corr(g.fwd)))
COST=1.1  # round turn, points (from the repo's earlier study)
print('\nTrade 10:00 open -> 10:30, direction = sign(delta), cost %.1f pt (NQ $20/pt):'%COST)
def stats(x):
    n=len(x); m=x.mean(); t=m/(x.std(ddof=1)/sqrt(n)) if n>2 else np.nan
    return n,m,t,(x>0).mean()
for mode,sgn in [('follow',1),('fade',-1)]:
  for th in [0,0.05,0.10]:
    out=[]
    for era,g in r.groupby('era'):
        s=g[g.delta.abs()>=th]; x=sgn*np.sign(s.delta)*s.fwd-COST
        n,m,t,w=stats(x); out.append('%s n=%d net %+.1fpt t=%+.2f win %.0f%%'%(era[:5],n,m,t,w*100))
    print('%-6s |delta|>=%.2f  '%(mode,th)+' | '.join(out))
print('\nMean fwd move (pts) by delta tercile, train+validate / holdout:')
tv=r[r.era!='holdout']; q=tv.delta.quantile([1/3,2/3]).values
for lab,f in [('low',lambda x:x<q[0]),('mid',lambda x:(x>=q[0])&(x<q[1])),('high',lambda x:x>=q[1])]:
    a=tv[f(tv.delta)].fwd; b=r[(r.era=='holdout')&f(r.delta)].fwd
    print('%-5s %+6.1f (n=%d)   %+6.1f (n=%d)'%(lab,a.mean(),len(a),b.mean(),len(b)))
print('\nstderr of a mean fwd move over n=250: %.1f pts (sd %.0f)'%(r.fwd.std()/sqrt(250),r.fwd.std()))
