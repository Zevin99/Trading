#!/usr/bin/env python3
"""Build a self-contained HTML chart of candidate A (backtest/out/candidate_a_chart.html): equity + drawdown, by-year bars, and a trade explorer
that draws every one of its trades on 5-minute candles.  Every trade is re-derived here from the 1-minute bars and checked against the numba
simulator (prop_mffu25.trade_paths) to the cent.

    python backtest/build_chart_a.py
"""
import os, sys, json, datetime
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import prop_mffu25 as X, miner100k as M

OUT = os.path.join(os.path.dirname(__file__), "out", "candidate_a_chart.html")
A = [0, 0, 45, 5, 0, 270, 0, 0, 0.0, 1, 0, 0.25, 0, 0, 0]          # see candidate100k.py
W, TF, T1, STOPK = 45, 5, 270, 0.25


def main():
    D, P, arr = X.build()
    O, H, L, C = P["O"], P["H"], P["L"], P["C"]; atr, F = P["atr"], P["F"]
    S = len(atr); days = pd.DatetimeIndex(D["days"])
    has, pnl, nbars, best, worst = X.paths(A, P, arr)
    trades = []
    for d in range(S):
        if not F[1, d]:
            continue
        hi = H[d, :W].max(); lo = L[d, :W].min()
        m = TF * ((max(0, W) + TF) // TF)
        sig = -1
        while m <= T1 and m - 1 < M.SLOT_END - 6:
            if C[d, m - 1] > hi: sig = m - 1; break
            m += TF
        if sig < 0: continue
        f = sig + 1; ent = O[d, f] + M.SLIP; sd = STOPK * atr[d]
        if sd < 2.0: continue
        stop = ent - sd; ex = None; xm = M.SLOT_END; why = "held to 15:55"
        for j in range(f, M.SLOT_END):
            if L[d, j] <= stop:
                ex = min(stop, O[d, j]) - M.SLIP; xm = j; why = "stopped out"; break
        if ex is None: ex = O[d, M.SLOT_END] - M.SLIP
        usd = ((ex - ent) - M.FEE_PTS) * 2.0
        assert has[d] and abs(usd - pnl[d]) < 1e-6, (days[d], usd, pnl[d])
        nb5 = 77
        cs = []
        for i in range(nb5):
            a, b = i * 5, i * 5 + 5
            cs += [int(round(O[d, a] * 4)), int(round(H[d, a:b].max() * 4)), int(round(L[d, a:b].min() * 4)), int(round(C[d, b - 1] * 4))]
        trades.append(dict(d=str(days[d].date()), y=int(days[d].year), usd=round(float(usd), 2), f=int(f), ent=round(float(ent), 2), xm=int(xm), ex=round(float(ex), 2),
                           stop=round(float(stop), 2), orh=round(float(hi), 2), orl=round(float(lo), 2), pc=round(float(P["pc"][d]), 2), op=round(float(P["d_open"][d]), 2),
                           atr=round(float(atr[d]), 1), why=why, c=cs))
    assert len(trades) == int(has.sum()), (len(trades), int(has.sum()))
    usd = np.array([t["usd"] for t in trades]); eq = np.cumsum(usd); dd = np.maximum.accumulate(np.maximum(eq, 0)) - eq
    yrs = np.array([t["y"] for t in trades])
    print("trades %d  net $%.0f  max drawdown $%.0f  holdout (2024+) $%.0f n=%d  [matches numba simulator on every trade]" % (
        len(trades), usd.sum(), dd.max(), usd[yrs >= 2024].sum(), (yrs >= 2024).sum()))
    byyear = [dict(y=int(y), usd=round(float(usd[yrs == y].sum()), 0), n=int((yrs == y).sum()), win=round(float(100 * (usd[yrs == y] > 0).mean()), 0)) for y in sorted(set(yrs))]
    stats = dict(n=len(trades), net=round(float(usd.sum())), avg=round(float(usd.mean()), 1), win=round(float(100 * (usd > 0).mean()), 1), dd=round(float(dd.max())),
                 ho_net=round(float(usd[yrs >= 2024].sum())), ho_n=int((yrs >= 2024).sum()), sessions=int(P["F"][0].sum()),
                 pf=round(float(usd[usd > 0].sum() / -usd[usd < 0].sum()), 2), ho_pf=round(float(usd[(yrs >= 2024) & (usd > 0)].sum() / -usd[(yrs >= 2024) & (usd < 0)].sum()), 2),
                 worst=round(float(usd.min())), best=round(float(usd.max())))
    html = TEMPLATE.replace("/*DATA*/", json.dumps(dict(trades=trades, byyear=byyear, stats=stats, built=datetime.date.today().isoformat()), separators=(",", ":")))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, "w", encoding="utf-8").write(html)
    print("wrote %s (%.1f MB)" % (OUT, len(html) / 1e6))


TEMPLATE = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Candidate A on a chart — gap-up opening-range breakout, MNQ</title>
<meta name="claude:search" content="Charts of candidate A, the best MNQ day-trade strategy from a 120,000-config search: a cumulative profit curve with drawdown at 1 MNQ, profit by year, and an explorer that draws each of its 590 trades on 5-minute candles with the opening range, stop, entry and exit.">
<style>
:root{color-scheme:light;--bg:#f6f7f9;--surface:#fff;--surface2:#f0f2f5;--line:#e3e6ea;--text:#191919;--text2:#5f6670;--s1:#257de0;--s2:#f47230;--grid:#e8eaee;--band:#257de012;--band0:#00000007}
@media (prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#121315;--surface:#191919;--surface2:#222426;--line:#2c2f33;--text:#efefef;--text2:#9c9c9c;--s1:#338ced;--s2:#e76624;--grid:#2a2d31;--band:#338ced1c;--band0:#ffffff08}}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:26px;line-height:1.2;margin:6px 0 6px;letter-spacing:-.01em}h2{font-size:19px;margin:30px 0 4px}p{margin:6px 0}.muted{color:var(--text2)}.small{font-size:13px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:14px}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}
.kpi{background:var(--surface);border:1px solid var(--line);border-radius:12px;padding:12px}.kpi b{display:block;font-size:24px;letter-spacing:-.01em;font-variant-numeric:tabular-nums}.kpi span{color:var(--text2);font-size:12.5px}
.rule{border-left:4px solid var(--s1)}.rule ol{margin:6px 0 2px 20px;padding:0}.rule li{margin:2px 0}
.leg{display:flex;gap:16px;flex-wrap:wrap;font-size:13px;color:var(--text2);margin:6px 0}.sw{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px;vertical-align:-1px}
canvas{display:block;width:100%;touch-action:pan-y}
.ctrl{display:flex;flex-wrap:wrap;gap:8px;align-items:end;margin:10px 0}.ctrl label{display:flex;flex-direction:column;font-size:12px;color:var(--text2);gap:3px}
select,button{background:var(--surface);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:6px 12px;font:inherit;font-size:13.5px;min-height:36px;cursor:pointer}
button:hover,select:hover{background:var(--surface2)}
.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px;margin-top:10px}.g div{background:var(--surface2);border-radius:8px;padding:8px;font-size:12.5px;color:var(--text2)}.g b{display:block;font-size:15px;color:var(--text);font-variant-numeric:tabular-nums}
.pos{color:#0a7d28}.neg{color:#c42b2c}@media (prefers-color-scheme:dark){.pos{color:#0aac23}.neg{color:#eb6263}}
.tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--text);border:1px solid var(--line);border-radius:8px;padding:6px 8px;font-size:12.5px;box-shadow:0 4px 18px #0003;z-index:9;display:none;white-space:nowrap}
.warn{border-left:4px solid var(--s2)}ul{margin:6px 0 6px 18px;padding:0}li{margin:3px 0}
table.t{border-collapse:collapse;width:100%;font-size:13.5px}table.t th,table.t td{padding:5px 8px;border-bottom:1px solid var(--line);text-align:right}table.t th:first-child,table.t td:first-child{text-align:left}table.t th{color:var(--text2);font-weight:600;font-size:12.5px}
details{margin-top:10px}summary{cursor:pointer;font-size:13px;color:var(--text2)}
</style>
</head>
<body>
<div class="wrap">
<div class="small muted" id="gen"></div>
<h1>Candidate A on a chart</h1>
<p class="muted">Long opening-range breakouts on gap-up days, MNQ, 1 contract, real 1-minute prices 2016 – Nov 2026. Costs and slippage are inside every number. Research only; nothing here places an order.</p>

<div class="card rule"><b>The rule, in plain words</b>
<ol>
<li>Only on a day that opens <b>more than 0.15% above</b> yesterday's close (a gap up).</li>
<li>Wait for the first <b>5-minute candle that closes above the high of the first 45 minutes</b> (9:30–10:15). Look until 14:00.</li>
<li><b>Buy</b> at the next minute's open (plus one tick of slippage). Put the <b>stop 0.25 × the 14-day average daily range</b> below.</li>
<li>No profit target. <b>Exit at 15:55</b> unless the stop is hit first. One trade a day at most.</li>
</ol></div>

<div class="kpis" id="kpis"></div>

<h2>Cumulative profit and drawdown</h2>
<p class="muted small">Profit from trading <b>1 MNQ</b> through every trade, in dollars. The blue shading is the <b>2024–Nov 2026 holdout</b>: data the strategy was never chosen on. Hover for a trade; <b>click one to see it on candles below</b>.</p>
<div class="card"><canvas id="eq" height="380"></canvas></div>

<h2>Profit by year</h2>
<div class="card"><canvas id="yr" height="250"></canvas></div>

<h2>Every trade, drawn</h2>
<p class="muted small">5-minute candles for the trade's day. Open candles closed up, filled candles closed down. The shaded box is the opening range (9:30–10:15); the entry is the first minute after a 5-minute candle closes above its high.</p>
<div class="ctrl">
<label>Year<select id="selY"></select></label>
<button id="prev" title="Previous trade (←)">◀ Prev</button><button id="next" title="Next trade (→)">Next ▶</button>
<button id="bLast">Latest</button><button id="bBest">Biggest win</button><button id="bWorst">Biggest loss</button><button id="bRand">Random</button>
</div>
<div class="card"><div id="tt" style="font-weight:600;margin-bottom:4px"></div><canvas id="cd" height="430"></canvas><div class="g" id="det"></div></div>

<div class="card warn" style="margin-top:22px"><b>What this does not show</b>
<ul>
<li>It is the best of five near-identical variants I looked at after the fact, so expect the live edge to be smaller. It only goes long, in a decade that mostly went up.</li>
<li>The edge is small (about $30 a trade) and <b>2025 was flat</b>. Volatility has doubled since early November, so one stop now risks up to about $443 per contract.</li>
<li>On a 25K MyFundedFutures account, 1 MNQ on the official rules pays about $1,100 per account over two years on average. See the strategies report for the account simulation.</li>
</ul></div>
</div>
<div class="tip" id="tip"></div>
<script id="data" type="application/json">/*DATA*/</script>
<script>
(function(){
const DATA=JSON.parse(document.getElementById("data").textContent), T=DATA.trades, ST=DATA.stats;
const $=(i)=>document.getElementById(i), css=(v)=>getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const money=(v,sg)=>(v<0?"−":(sg?"+":""))+"$"+Math.abs(Math.round(v)).toLocaleString("en-US");
const mfmt=(v)=>(v<0?"−":"+")+"$"+Math.abs(v).toFixed(0);
$("gen").textContent="Built "+DATA.built+" from backtest/build_chart_a.py";
$("kpis").innerHTML=[[money(ST.net),"net profit, "+ST.n+" trades, 1 MNQ"],[money(ST.ho_net),"of it in the 2024–26 holdout ("+ST.ho_n+" trades)"],[ST.pf+" / "+ST.ho_pf,"profit factor, all / holdout"],[ST.win+"%","trades that made money"],[money(ST.avg),"average per trade"],[money(ST.dd),"deepest drawdown, closed trades"]]
 .map(([a,b])=>`<div class="kpi"><b>${a}</b><span>${b}</span></div>`).join("");

// ---------- shared canvas helper
function setup(cv){const r=cv.getBoundingClientRect(),dpr=window.devicePixelRatio||1,h=+cv.getAttribute("height");cv.width=Math.round(r.width*dpr);cv.height=Math.round(h*dpr);const g=cv.getContext("2d");g.setTransform(dpr,0,0,dpr,0,0);return {g,w:r.width,h};}
const FONT='12px system-ui,-apple-system,"Segoe UI",Roboto,sans-serif';
function niceStep(range,n){const raw=range/n,p=Math.pow(10,Math.floor(Math.log10(raw))),m=raw/p;return (m<1.5?1:m<3?2:m<7?5:10)*p;}

// ---------- equity + drawdown
const dts=T.map(t=>Date.parse(t.d)), usd=T.map(t=>t.usd);
const eqv=[];let run=0;usd.forEach(u=>{run+=u;eqv.push(run);});
const ddv=[];let pk=0;eqv.forEach(e=>{pk=Math.max(pk,e);ddv.push(e-pk);});
let sel=T.length-1, eqGeom=null;
function drawEq(hover){
 const {g,w,h}=setup($("eq")); g.clearRect(0,0,w,h); g.font=FONT;
 const L=56,R=14,top=20,bot=30,H1=h-top-bot-96,gap=34,H2=62, x0=L,x1=w-R;
 const t0=dts[0],t1=dts[dts.length-1]+86400000*20; const X=(t)=>x0+(t-t0)/(t1-t0)*(x1-x0);
 const yMax=Math.max(...eqv),yMin0=Math.min(0,...eqv),yMin=yMin0>-0.3*niceStep(yMax-yMin0,5)?0:yMin0,step=niceStep(yMax-yMin,5),ya=Math.floor(yMin/step)*step,yb=Math.ceil(yMax/step)*step;
 const Y=(v)=>top+(yb-v)/(yb-ya)*H1;
 const dmin=Math.min(...ddv,-1),dstep=niceStep(-dmin,2),dyb=Math.ceil(-dmin/dstep)*dstep, Yd=(v)=>top+H1+gap+(-v)/dyb*H2;
 const hoX=X(Date.parse("2024-01-01"));
 g.fillStyle=css("--band");g.fillRect(hoX,top,x1-hoX,H1+gap+H2);
 g.fillStyle=css("--text2");g.textAlign="left";
 const nr=w<600;[[nr?"train":"train 2016–20",X(dts[0])],[nr?"validate":"validate 2021–23",X(Date.parse("2021-01-01"))],[nr?"holdout":"holdout 2024–26",hoX]].forEach(([s,x])=>{g.fillText(s,x+4,top-6);});
 g.strokeStyle=css("--grid");g.lineWidth=1;g.fillStyle=css("--text2");g.textAlign="right";
 for(let v=ya;v<=yb+1e-9;v+=step){const y=Math.round(Y(v))+.5;g.beginPath();g.moveTo(x0,y);g.lineTo(x1,y);g.stroke();g.fillText(money(v),x0-6,y+4);}
 for(let v=0;v<=dyb+1e-9;v+=dstep){const y=Math.round(Yd(-v))+.5;g.beginPath();g.moveTo(x0,y);g.lineTo(x1,y);g.stroke();g.fillText(v?"−"+money(v):"$0",x0-6,y+4);}
 g.textAlign="center";for(let yr=2016;yr<=2026;yr++){const x=X(Date.parse(yr+"-01-01"));if(!nr||yr%2===0)g.fillText(nr?"'"+String(yr).slice(2):yr,x+(nr?8:14),top+H1+gap+H2+20);g.strokeStyle=css("--grid");g.beginPath();g.moveTo(x+.5,top+H1+gap+H2);g.lineTo(x+.5,top+H1+gap+H2+4);g.stroke();}
 g.save();g.fillStyle=css("--text2");g.textAlign="left";g.fillText("profit at 1 MNQ",x0+4,top+12);g.fillText("drawdown from the best point so far",x0+4,top+H1+gap-8);g.restore();
 // equity line (step)
 g.strokeStyle=css("--s1");g.lineWidth=2;g.lineJoin="round";g.beginPath();g.moveTo(X(dts[0]),Y(0));
 for(let i=0;i<T.length;i++){g.lineTo(X(dts[i]),Y(i?eqv[i-1]:0));g.lineTo(X(dts[i]),Y(eqv[i]));}
 g.lineTo(x1,Y(eqv[eqv.length-1]));g.stroke();
 // drawdown area
 g.fillStyle=css("--s2");g.globalAlpha=.55;g.beginPath();g.moveTo(X(dts[0]),Yd(0));
 for(let i=0;i<T.length;i++){g.lineTo(X(dts[i]),Yd(i?ddv[i-1]:0));g.lineTo(X(dts[i]),Yd(ddv[i]));}
 g.lineTo(x1,Yd(0));g.closePath();g.fill();g.globalAlpha=1;
 // end label
 g.fillStyle=css("--text");g.textAlign="right";g.fillText(money(eqv[eqv.length-1],true),x1-2,Y(eqv[eqv.length-1])-8);
 // selected trade
 const sx=X(dts[sel]),sy=Y(eqv[sel]);
 g.fillStyle=css("--surface");g.strokeStyle=css("--text");g.lineWidth=2;g.beginPath();g.arc(sx,sy,5,0,7);g.fill();g.stroke();
 if(hover!=null){const hx=X(dts[hover]);g.strokeStyle=css("--text2");g.lineWidth=1;g.setLineDash([3,3]);g.beginPath();g.moveTo(hx+.5,top);g.lineTo(hx+.5,top+H1+gap+H2);g.stroke();g.setLineDash([]);
  g.fillStyle=css("--s1");g.beginPath();g.arc(hx,Y(eqv[hover]),4,0,7);g.fill();}
 eqGeom={X,x0,x1,top,hh:H1+gap+H2};
}
function nearest(px){if(!eqGeom)return 0;const t=dts[0]+(px-eqGeom.x0)/(eqGeom.x1-eqGeom.x0)*(dts[dts.length-1]+86400000*20-dts[0]);let lo=0,hi=dts.length-1;while(lo<hi){const m=(lo+hi)>>1;if(dts[m]<t)lo=m+1;else hi=m;}
 return (lo>0&&Math.abs(dts[lo-1]-t)<Math.abs(dts[lo]-t))?lo-1:lo;}
const tip=$("tip");
$("eq").addEventListener("mousemove",(e)=>{const r=$("eq").getBoundingClientRect(),i=nearest(e.clientX-r.left);drawEq(i);const t=T[i];
 tip.style.display="block";tip.style.left=Math.min(e.clientX+14,innerWidth-230)+"px";tip.style.top=(e.clientY+14)+"px";
 tip.innerHTML=`<b>${t.d}</b><br>this trade <b class="${t.usd>=0?"pos":"neg"}">${mfmt(t.usd)}</b> · ${t.why}<br>cumulative ${money(eqv[i])}<br>drawdown ${money(ddv[i])}<br><span class="muted">click to draw it</span>`;});
$("eq").addEventListener("mouseleave",()=>{tip.style.display="none";drawEq();});
$("eq").addEventListener("click",(e)=>{const r=$("eq").getBoundingClientRect();select(nearest(e.clientX-r.left),true);});

// ---------- by year
function drawYr(){
 const {g,w,h}=setup($("yr"));g.clearRect(0,0,w,h);g.font=FONT;const Y=DATA.byyear,L=56,R=14,top=26,bot=44,n=Y.length;
 const mx=Math.max(...Y.map(y=>Math.abs(y.usd))),step=niceStep(mx*1.2,4),ymax=Math.ceil(Math.max(...Y.map(y=>y.usd))/step)*step,ymin=Math.min(0,Math.floor(Math.min(...Y.map(y=>y.usd))/step)*step);
 const H1=h-top-bot,Yp=(v)=>top+(ymax-v)/(ymax-ymin)*H1,bw=(w-L-R)/n,nr=bw<56;
 g.strokeStyle=css("--grid");g.fillStyle=css("--text2");g.textAlign="right";
 for(let v=ymin;v<=ymax+1e-9;v+=step){const y=Math.round(Yp(v))+.5;g.beginPath();g.moveTo(L,y);g.lineTo(w-R,y);g.stroke();g.fillText(money(v),L-6,y+4);}
 Y.forEach((y,i)=>{const x=L+i*bw+bw*.18,ww=bw*.64,y0=Yp(0),y1=Yp(y.usd);
  g.fillStyle=y.usd>=0?css("--s1"):css("--s2");const r=4;g.beginPath();
  if(y.usd>=0){g.moveTo(x,y0);g.lineTo(x,y1+r);g.quadraticCurveTo(x,y1,x+r,y1);g.lineTo(x+ww-r,y1);g.quadraticCurveTo(x+ww,y1,x+ww,y1+r);g.lineTo(x+ww,y0);}
  else{g.moveTo(x,y0);g.lineTo(x,y1-r);g.quadraticCurveTo(x,y1,x+r,y1);g.lineTo(x+ww-r,y1);g.quadraticCurveTo(x+ww,y1,x+ww,y1-r);g.lineTo(x+ww,y0);}
  g.closePath();g.fill();
  g.fillStyle=css("--text");g.textAlign="center";g.font=nr?'11px system-ui,sans-serif':FONT;g.fillText(nr?(y.usd<0?"−":"")+"$"+(Math.abs(y.usd)/1000).toFixed(1)+"k":money(y.usd,true),x+ww/2,y.usd>=0?y1-6:y1+14);g.font=FONT;
  g.fillStyle=css("--text2");g.fillText(nr?"'"+String(y.y).slice(2):String(y.y),x+ww/2,top+H1+16);if(!nr)g.fillText(y.n+" trades",x+ww/2,top+H1+31);});
 g.strokeStyle=css("--text2");g.beginPath();g.moveTo(L,Math.round(Yp(0))+.5);g.lineTo(w-R,Math.round(Yp(0))+.5);g.stroke();
 const hx=L+Y.findIndex(y=>y.y===2024)*bw;g.fillStyle=css("--band");g.fillRect(hx,top-18,(w-R)-hx,H1+18+bot);g.fillStyle=css("--text2");g.textAlign="left";g.fillText(nr?"holdout":"holdout (not used to choose the rule)",hx+4,top-6);
}

// ---------- candles
function drawCandles(){
 const t=T[sel],{g,w,h}=setup($("cd"));g.clearRect(0,0,w,h);g.font=FONT;
 const nr=w<600,L=nr?50:64,R=nr?74:84,top=14,bot=26,N=77,cw=(w-L-R)/N,c=t.c;
 let lo=Math.min(t.stop,t.orl,t.pc),hi=Math.max(t.orh);for(let i=0;i<N;i++){hi=Math.max(hi,c[i*4+1]/4);lo=Math.min(lo,c[i*4+2]/4);}
 hi=Math.max(hi,t.ex,t.ent);lo=Math.min(lo,t.ex);const pad=(hi-lo)*.06;hi+=pad;lo-=pad;
 const Y=(p)=>top+(hi-p)/(hi-lo)*(h-top-bot),Xm=(m)=>L+(m/5)*cw;
 const step=niceStep(hi-lo,6);g.strokeStyle=css("--grid");g.fillStyle=css("--text2");g.textAlign="right";
 for(let v=Math.ceil(lo/step)*step;v<=hi;v+=step){const y=Math.round(Y(v))+.5;g.beginPath();g.moveTo(L,y);g.lineTo(w-R,y);g.stroke();g.fillText(v.toLocaleString("en-US",{maximumFractionDigits:0}),L-6,y+4);}
 g.textAlign="center";for(let hh=10;hh<=15;hh+=(nr?2:1)){const m=(hh-9)*60-30,x=Xm(m);g.fillText(hh+":00",x,h-8);g.strokeStyle=css("--grid");g.beginPath();g.moveTo(Math.round(x)+.5,top);g.lineTo(Math.round(x)+.5,h-bot);g.stroke();}
 // opening range box
 g.fillStyle=css("--band");g.fillRect(Xm(0),Y(t.orh),Xm(45)-Xm(0),Y(t.orl)-Y(t.orh));
 // trade span shading
 const xe=Xm(t.f+.5),xx=Xm(t.xm+.5);g.fillStyle=t.usd>=0?"#0a7d2818":"#c42b2c18";g.fillRect(xe,top,xx-xe,h-top-bot);
 // reference lines
 const hl=(p,col,dash,label,x0)=>{g.strokeStyle=col;g.lineWidth=1.5;g.setLineDash(dash);g.beginPath();g.moveTo(x0,Math.round(Y(p))+.5);g.lineTo(w-R,Math.round(Y(p))+.5);g.stroke();g.setLineDash([]);g.fillStyle=col;g.textAlign="left";g.fillText(label,w-R+6,Y(p)+4);};
 hl(t.pc,css("--text2"),[2,4],"prior close",L);
 hl(t.orh,css("--s1"),[6,4],"range high",Xm(45));
 hl(t.stop,css("--s2"),[6,3],"stop",xe);
 // candles
 for(let i=0;i<N;i++){const o=c[i*4]/4,hi_=c[i*4+1]/4,lo_=c[i*4+2]/4,cl=c[i*4+3]/4,x=L+i*cw+cw/2,up=cl>=o,col=up?css("--s1"):css("--s2");
  g.strokeStyle=col;g.fillStyle=col;g.lineWidth=1;g.beginPath();g.moveTo(Math.round(x)+.5,Y(hi_));g.lineTo(Math.round(x)+.5,Y(lo_));g.stroke();
  const bt=Y(Math.max(o,cl)),bh=Math.max(1.5,Math.abs(Y(o)-Y(cl))),bw=Math.max(1.5,cw*.7);
  if(up){g.fillStyle=css("--surface");g.fillRect(x-bw/2,bt,bw,bh);g.strokeRect(x-bw/2+.5,bt+.5,bw-1,Math.max(1,bh-1));}else g.fillRect(x-bw/2,bt,bw,bh);}
 // entry + exit markers
 const ey=Y(t.ent),xy=Y(t.ex);
 g.fillStyle=css("--text");g.beginPath();g.moveTo(xe,ey-2);g.lineTo(xe-7,ey+11);g.lineTo(xe+7,ey+11);g.closePath();g.fill();
 g.fillRect(xx-5,xy-5,10,10);
 g.font='600 12px system-ui,sans-serif';g.textAlign="center";g.fillStyle=css("--text");
 const clock=(m)=>{const k=570+m;return String(Math.floor(k/60))+":"+String(k%60).padStart(2,"0");};
 const halo=(s,x,y)=>{g.lineJoin="round";g.lineWidth=4;g.strokeStyle=css("--surface");g.strokeText(s,x,y);g.fillStyle=css("--text");g.fillText(s,x,y);};
 halo("buy "+clock(t.f),xe,Math.min(ey+26,h-bot-6));
 g.textAlign=xx>w-R-90?"right":"left";halo((t.why==="stopped out"?"stopped ":"sold ")+clock(t.xm),xx+(xx>w-R-90?-8:8),xy-9);
 g.font=FONT;
}
function details(){
 const t=T[sel],rk=t.stop,sd=(t.ent-t.stop)*2,gap=(t.op-t.pc)/t.pc*100;
 $("tt").innerHTML=`${t.d} <span class="${t.usd>=0?"pos":"neg"}">${mfmt(t.usd)}</span> <span class="muted" style="font-weight:400">· trade ${sel+1} of ${T.length}</span>`;
 $("det").innerHTML=[["Gap at the open","+"+gap.toFixed(2)+"%"],["Buy","~"+t.ent.toLocaleString("en-US",{minimumFractionDigits:2})],["Stop","~"+t.stop.toLocaleString("en-US",{minimumFractionDigits:2})],["Risk per contract",money(sd)],["Exit",t.why+" at "+t.ex.toLocaleString("en-US",{minimumFractionDigits:2})],["Result, 1 MNQ",`<span class="${t.usd>=0?"pos":"neg"}">${mfmt(t.usd)}</span>`]].map(([a,b])=>`<div>${a}<b>${b}</b></div>`).join("");
}
function select(i,scroll){sel=Math.max(0,Math.min(T.length-1,i));$("selY").value=T[sel].y;details();drawCandles();drawEq();if(scroll)$("cd").scrollIntoView({behavior:"smooth",block:"center"});}
const years=[...new Set(T.map(t=>t.y))];$("selY").innerHTML=years.map(y=>`<option>${y}</option>`).join("");
$("selY").onchange=()=>select(T.findIndex(t=>t.y===+$("selY").value));
$("prev").onclick=()=>select(sel-1);$("next").onclick=()=>select(sel+1);
$("bLast").onclick=()=>select(T.length-1);$("bBest").onclick=()=>select(usd.indexOf(Math.max(...usd)));$("bWorst").onclick=()=>select(usd.indexOf(Math.min(...usd)));$("bRand").onclick=()=>select(Math.floor(Math.random()*T.length));
addEventListener("keydown",(e)=>{if(e.target.tagName==="SELECT")return;if(e.key==="ArrowLeft")select(sel-1);if(e.key==="ArrowRight")select(sel+1);});
function all(){drawEq();drawYr();drawCandles();}
addEventListener("resize",all);matchMedia("(prefers-color-scheme:dark)").addEventListener("change",all);
select(T.length-1);drawYr();window.__ready=true;
})();
</script>
</body>
</html>
'''

if __name__ == "__main__":
    main()
