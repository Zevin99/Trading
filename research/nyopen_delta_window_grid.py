import pandas as pd, numpy as np
from math import sqrt
df=pd.read_csv('/home/user/Trading/data/orderflow_nyopen_5m_NQ_signed.csv')
bad={'2025-09-17','2025-09-24','2025-11-28','2026-03-16','2026-04-10'}
df=df[~df.date.isin(bad)].copy(); df['hm']=df.ts_ny.str[11:16]
BARS=['09:30','09:35','09:40','09:45','09:50','09:55','10:00','10:05','10:10','10:15','10:20','10:25']
# (label, signal bars, entry bar(open), exit bar(close))
SPECS=[
 ("sig 09:30-09:45 -> trade 09:45-10:00", ['09:30','09:35','09:40'], '09:45','09:55'),
 ("sig 09:30-09:45 -> trade 09:45-10:30", ['09:30','09:35','09:40'], '09:45','10:25'),
 ("sig 09:30-10:00 -> trade 10:00-10:30", ['09:30','09:35','09:40','09:45','09:50','09:55'], '10:00','10:25'),
 ("sig 09:45-10:00 -> trade 10:00-10:30 (prev)", ['09:45','09:50','09:55'], '10:00','10:25'),
]
sess={d:g.set_index('hm') for d,g in df.groupby('date') if len(g)==12}
print('sessions %d  (5 degraded days excluded)\n'%len(sess))
COST=1.1
def era(d): return 'train' if d<'2025-01-01' else ('validate' if d<'2026-01-01' else 'holdout')
for lab,sig,ein,exb in SPECS:
    rows=[]
    for d,g in sess.items():
        w=g.loc[sig]; v=w.volume.sum()
        if v<=0: continue
        rows.append(dict(date=d,era=era(d),delta=w.delta.sum()/v,
                         fwd=g.loc[exb,'close']-g.loc[ein,'open']))
    r=pd.DataFrame(rows)
    print('=== %s   (n=%d, mean |move| %.1f pt, sd %.0f)'%(lab,len(r),r.fwd.abs().mean(),r.fwd.std()))
    c=['%s %+.3f'%(e,g.delta.corr(g.fwd)) for e,g in r.groupby('era')]
    cs=['%s %+.3f'%(e,g.delta.rank().corr(g.fwd.rank())) for e,g in r.groupby('era')]
    print('   corr   : '+'  '.join(c)+'   | all %+.3f'%r.delta.corr(r.fwd))
    print('   spearman: '+'  '.join(cs))
    for mode,sgn in [('follow',1),('fade',-1)]:
        out=[]
        for e in ['train','validate','holdout']:
            g=r[r.era==e]; x=sgn*np.sign(g.delta)*g.fwd-COST
            t=x.mean()/(x.std(ddof=1)/sqrt(len(x)))
            out.append('%s n=%d %+.1fpt t=%+.2f win %.0f%%'%(e[:5],len(x),x.mean(),t,(x>0).mean()*100))
        print('   %-6s : '%mode+' | '.join(out))
    tv=r[r.era!='holdout']; q=tv.delta.quantile([1/3,2/3]).values
    ter=[]
    for nm,f in [('low',lambda x:x<q[0]),('mid',lambda x:(x>=q[0])&(x<q[1])),('high',lambda x:x>=q[1])]:
        ter.append('%s tv %+.1f / ho %+.1f'%(nm,tv[f(tv.delta)].fwd.mean(),r[(r.era=='holdout')&f(r.delta)].fwd.mean()))
    print('   terciles: '+' | '.join(ter)+'\n')
