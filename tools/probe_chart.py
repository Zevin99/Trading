"""Can a mark be placed on Vest's own public chart? Draws on a throw-away page in this test machine only; no login, no orders."""
import base64, json
from playwright.sync_api import sync_playwright
note = lambda s: print("::notice::" + str(s).replace("%", "%25").replace("\n", " ")[:60000])
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 800}); err = []; px = [None]
    pg.on("pageerror", lambda e: err.append(str(e)[:80]))
    def on(r):
        if "klines" in r.url and px[0] is None:
            try: px[0] = r.json()["data"][0][4]
            except Exception: pass
    pg.on("response", on)
    for f in ("mascot", "paperchart"): pg.add_init_script(path="tools/probe_ui/%s.js" % f)
    pg.goto("https://next.vestmarkets.com/trade/NAS100-PERP", timeout=30000, wait_until="domcontentloaded"); pg.wait_for_timeout(14000)
    import time
    t = int(time.time()); x = px[0] or 28000; mk = lambda i, dt, buy, pr, **k: dict(id=i, t=t - dt, buy=buy, price=pr, fill=pr, text="Vest $500", **k)
    d = dict(enabled=True, lines=["<b>No trade yet.</b>"], signal=None, market="NAS100", chart=None, marks=dict(marks=[mk("a", 3300, True, x - 12), mk("b", 1500, False, x + 14, result="+$3.54"), mk("c", 240, True, x)], today=dict(n=1, won=1, usd=3.54)),
             paper=dict(capital=503.54, left=13.54, pos=dict(side=1, entry=x, stop=x - 10, target=x + 20, qty=0.3, unreal_usd=0.4)))
    pg.evaluate("d=>window.__ppMascot(d)", d); pg.wait_for_timeout(2500); note(json.dumps(pg.evaluate("()=>window.__ppMarks()"))); pg.evaluate("d=>window.__ppMascot(d)", d); pg.wait_for_timeout(1500)
    note("again " + json.dumps(pg.evaluate("()=>window.__ppMarks()")) + " bar: " + pg.evaluate("()=>document.getElementById('ppq').innerText.replace(/\\s+/g,' ')") + " errors %s" % err[:4])
    r = pg.evaluate("()=>{const r=[...document.querySelectorAll('iframe')].map(f=>f.getBoundingClientRect()).sort((a,b)=>b.width*b.height-a.width*a.height)[0];return [r.x,r.y,r.width,r.height]}")
    im = base64.b64encode(pg.screenshot(type="jpeg", quality=26, clip=dict(x=r[0], y=r[1], width=r[2], height=r[3]))).decode(); n = 4000; note("IMGLEN %d box %s" % (len(im), r))
    for i in range(0, min(len(im), 7 * n), n): note("IMG%02d %s" % (i // n, im[i:i + n]))
    e = dict(d, marks=dict(marks=[], today=d["marks"]["today"]), paper=dict(d["paper"], pos=None)); pg.evaluate("d=>window.__ppMascot(d)", e); pg.wait_for_timeout(1500); print("cleared", pg.evaluate("()=>window.__ppMarks()"))
    b.close()
# 1797913447
# 1797913528
