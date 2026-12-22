"""Can a mark be placed on Vest's own public chart? Draws on a throw-away page in this test machine only; no login, no orders."""
import base64, json
from playwright.sync_api import sync_playwright
note = lambda s: print("::notice::" + str(s).replace("%", "%25").replace("\n", " ")[:60000])
JS = """async()=>{const o=[];for(const f of document.querySelectorAll('iframe')){const r=f.getBoundingClientRect();let w=null,k=[];try{w=f.contentWindow;k=Object.keys(w).filter(x=>/trading|widget|chart|tv/i.test(x)).slice(0,25)}catch(e){k=['ERR '+e.message.slice(0,60)]}
const i={id:f.id,w:Math.round(r.width),h:Math.round(r.height),src:(f.src||'').slice(0,60),keys:k};try{const a=w.tradingViewApi;i.api=!!a;if(a){const c=a.activeChart();i.sym=c.symbol();i.res=c.resolution();i.vis=c.getVisibleRange();i.fn=['createExecutionShape','createShape','createMultipointShape','createPositionLine','createOrderLine','removeEntity','onVisibleRangeChanged'].filter(n=>typeof c[n]==='function');
const t=Math.floor(Date.now()/1000);const last=__PX__;const out={};
for(const [n,side,dt,p] of [['BOUGHT','buy',3600,last-10],['SOLD','sell',1200,last+10]]){try{let e=c.createExecutionShape();if(e&&e.then)e=await e;e.setText('You '+n+' '+p).setTooltip('paper').setTextColor(side==='buy'?'#22c55e':'#ef4444').setArrowColor(side==='buy'?'#22c55e':'#ef4444').setDirection(side).setTime(t-dt).setPrice(p);out['exec '+n]='ok '+e.getPrice()}catch(x){out['exec '+n]=String(x.message).slice(0,120)}
try{let s=c.createShape({time:t-dt-600,price:p},{shape:side==='buy'?'arrow_up':'arrow_down',text:n,lock:true,disableSave:true,disableSelection:true,disableUndo:true});if(s&&s.then)s=await s;out['shape '+n]='ok '+s}catch(x){out['shape '+n]=String(x.message).slice(0,120)}}
i.made=out}}catch(e){i.err=String(e.message).slice(0,120)}o.push(i)}return {frames:o,top:Object.keys(window).filter(x=>/tradingview|tvwidget|chart/i.test(x)).slice(0,20)}}"""
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 800})
    px = [None]
    def on(r):
        if "klines" in r.url and px[0] is None:
            try: px[0] = r.json()["data"][0][4]
            except Exception: pass
    pg.on("response", on); pg.goto("https://next.vestmarkets.com/trade/NAS100-PERP", timeout=30000, wait_until="domcontentloaded"); pg.wait_for_timeout(15000)
    note("px %s" % px[0]); note(json.dumps(pg.evaluate(JS.replace("__PX__", str(px[0] or 28000))))); pg.wait_for_timeout(2500)
    im = base64.b64encode(pg.screenshot(type="jpeg", quality=30, clip=dict(x=0, y=60, width=950, height=620))).decode(); n = 50000
    for i in range(0, len(im), n): note("IMG%d %s" % (i // n, im[i:i + n]))
    b.close()
