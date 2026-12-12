# Does running candidate A on 5-MINUTE bars reproduce the 1-minute result? (needed before testing other markets,
# where only 5-minute history is deep enough). Both run on the SAME Databento sessions.
import sys; sys.path.insert(0,'/home/user/Trading/backtest')
import numpy as np, prop_mffu25 as X, miner100k as M
D,P,arr=X.build(); yrs=P['years']
O,H,L,C,atr,F=P['O'],P['H'],P['L'],P['C'],P['atr'],P['F']
A=np.array([0,0,45,5,0,270,0,0,0.0,1,0,0.25,0,0,0],float)
has,pnl=X.paths(A,P,arr)[:2]
SLIP,FEE,W,TF,T1,SK,END=0.25,0.62,45,5,270,0.25,385
def run5(d):
    """A on 5-minute bars only: entry at the next 5-min bar's OPEN, stop checked on 5-min lows"""
    if not F[1,d] or SK*atr[d]<2.0: return None
    nb=END//TF
    o=np.array([O[d,k*TF] for k in range(nb)]); h=np.array([H[d,k*TF:k*TF+TF].max() for k in range(nb)])
    l=np.array([L[d,k*TF:k*TF+TF].min() for k in range(nb)]); c=np.array([C[d,k*TF+TF-1] for k in range(nb)])
    hi=h[:W//TF].max(); sd=SK*atr[d]
    for k in range(W//TF, T1//TF+1):
        if c[k]>hi:
            f=k+1
            if f>=nb: return None
            ent=o[f]+SLIP; stop=ent-sd; ex=None
            for j in range(f,nb):
                if l[j]<=stop: ex=min(stop,o[j])-SLIP; break
            if ex is None: ex=O[d,END]-SLIP
            return ((ex-ent)-FEE)*2.0
    return None
d1=[];d5=[];days=[]
for d in range(len(atr)):
    r5=run5(d)
    if has[d] or r5 is not None:
        d1.append(pnl[d] if has[d] else 0.0); d5.append(r5 if r5 is not None else 0.0); days.append(d)
d1=np.array(d1);d5=np.array(d5);days=np.array(days)
both=(np.array([has[d] for d in days]))&(np.array([run5(d) is not None for d in days]))
print("candidate A: 1-minute engine vs a 5-minute-bar version, same %d sessions"%len(atr))
print("  trades  1m %d | 5m %d | both fire on %d sessions"%(has.sum(),sum(1 for d in range(len(atr)) if run5(d) is not None),both.sum()))
print("  net     1m $%.0f | 5m $%.0f"%(d1.sum(),d5.sum()))
print("  per trade 1m $%.1f | 5m $%.1f   correlation of daily results %.3f"%(d1[d1!=0].mean(),d5[d5!=0].mean(),np.corrcoef(d1,d5)[0,1]))
for nm,m in (("2016-20",yrs[days]<=2020),("2021-23",(yrs[days]>=2021)&(yrs[days]<=2023)),("2024-26",yrs[days]>=2024)):
    print("  %s: 1m $%6.0f | 5m $%6.0f"%(nm,d1[m].sum(),d5[m].sum()))
