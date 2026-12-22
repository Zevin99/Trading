"""Does Tradovate's public login page open sockets in the page or in a worker? No login is made."""
import json, re, collections
from playwright.sync_api import sync_playwright
note = lambda s: print("::notice::" + str(s).replace("%", "%25").replace("\n", " ")[:3900])
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1300, "height": 800}); ws, wk, js, hosts = [], [], [], collections.Counter()
    pg.on("websocket", lambda w: ws.append(w.url[:120])); pg.on("worker", lambda w: wk.append(w.url[:140])); pg.on("request", lambda r: hosts.update([re.sub(r"^https?://([^/]+).*", r"\1", r.url)]))
    def on(r):
        if r.request.resource_type == "script" and "tradovate" in r.url:
            try:
                t = r.text(); hit = {k: len(re.findall(k, t)) for k in ("syncrequest", "new WebSocket", "new Worker", "SharedWorker", "cashBalance", "userAccountAutoLiq", "accountRiskStatus", "serviceWorker")}
                js.append((r.url[-60:], len(t), {k: v for k, v in hit.items() if v}, [t[max(0, m.start() - 120):m.end() + 160] for m in list(re.finditer("new WebSocket|new Worker|syncrequest", t))[:5]]))
            except Exception as e: js.append((r.url[-60:], str(e)[:50]))
    pg.on("response", on)
    r = pg.goto("https://trader.tradovate.com", timeout=30000, wait_until="domcontentloaded"); pg.wait_for_timeout(12000)
    note("PAGE %s %s title %s" % (r.status, pg.url, pg.title())); note("WS %s WORKERS %s FRAMES %s" % (ws, wk, [f.url[:80] for f in pg.frames])); note("HOSTS %s" % dict(hosts)); note("TEXT " + pg.inner_text("body")[:500])
    for x in sorted(js, key=lambda x: -len(str(x)))[:5]: note("JS %s" % (x,))
    b.close()
