"""What the public Vest page loads for its chart: request addresses and the shape of the price messages. Reads only, no login."""
import json, re, time, collections
from playwright.sync_api import sync_playwright
note = lambda s: print("::notice::" + str(s).replace("%", "%25").replace("\n", " ")[:3800])
req, ws, frames, bodies = collections.Counter(), [], collections.defaultdict(list), {}
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1500, "height": 900})
    def onreq(r):
        if r.resource_type in ("fetch", "xhr"): req[r.method + " " + re.sub(r"\d{9,}", "<ms>", r.url)[:190]] += 1
    def onres(r):
        if re.search(r"kline|candle|history|ohlc|bars|ticker|price", r.url, re.I) and r.request.resource_type in ("fetch", "xhr"):
            try: bodies.setdefault(re.sub(r"\d{9,}", "<ms>", r.url)[:150], "%s %s" % (r.status, r.text()[:330]))
            except Exception as e: bodies.setdefault(r.url[:150], "ERR " + str(e)[:60])
    def onws(w):
        ws.append(w.url[:200])
        w.on("framesent", lambda f: frames["SENT"].append(str(f)[:260])); w.on("framereceived", lambda f: frames["GOT"].append(repr(f)[:260]))
    pg.on("request", onreq); pg.on("response", onres); pg.on("websocket", onws)
    for u in ("https://next.vestmarkets.com/trade/NAS100-PERP", "https://next.vestmarkets.com/perps/NAS100-PERP", "https://next.vestmarkets.com"):
        try: r = pg.goto(u, timeout=30000, wait_until="domcontentloaded"); pg.wait_for_timeout(12000); note("PAGE %s -> %s now %s | title %s | iframes %s canvases %d" % (u, r and r.status, pg.url, pg.title(), [f.url[:90] for f in pg.frames][1:4], pg.locator("canvas").count()))
        except Exception as e: note("PAGE %s ERR %s" % (u, str(e)[:150])); continue
        if ws or bodies: break
    links = pg.eval_on_selector_all("a[href]", "a=>[...new Set(a.map(x=>x.getAttribute('href')))].slice(0,40)")
    note("LINKS %s" % links); note("REQ " + " || ".join("%dx %s" % (n, u) for u, n in req.most_common(22))); note("WS %s" % ws)
    note("SENT " + " || ".join(frames["SENT"][:8])); k = [f for f in frames["GOT"]]; note("GOT n=%d " % len(k) + " || ".join(k[:6])); note("BODIES " + " || ".join("%s => %s" % x for x in list(bodies.items())[:7]))
    b.close()
