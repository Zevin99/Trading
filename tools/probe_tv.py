"""How Tradovate's public page code labels the account numbers on screen. No login is made."""
import re
from playwright.sync_api import sync_playwright
note = lambda s: print("::notice::" + str(s).replace("%", "%25").replace("\n", " ")[:3900])
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(); js = {}
    def on(r):
        if r.request.resource_type == "script" and "trader.tradovate.com" in r.url:
            try: js[r.url.split("/")[-1]] = r.text()
            except Exception: pass
    pg.on("response", on); pg.goto("https://trader.tradovate.com", timeout=30000, wait_until="domcontentloaded"); pg.wait_for_timeout(9000); b.close()
allt = "\n".join(js.values())
def ctx(rx, n, a=150, z=260):
    out, seen = [], set()
    for m in re.finditer(rx, allt):
        c = allt[max(0, m.start() - a):m.end() + z]
        if c[a:a + 90] in seen: continue
        seen.add(c[a:a + 90]); out.append(c)
        if len(out) >= n: break
    return out
for name, rx, n in (("ACCTCLASS", r'className:"[^"]*account[^"]*"', 9), ("EQUITYLABEL", r'"(?:Equity|EQUITY|Open P/L|Dollar Open P/L|Total P/L)"', 9), ("HEADERCOLS", r"openPL|dollarOpenPL|totalPL", 7), ("AUTOLIQ", r"trailingMaxDrawdown", 7), ("ACCTSEL", r"account-selector|accountSelector", 6), ("POSCOL", r'"Net Pos|netPos"|"Avg Price|"Buy Price', 6)):
    note(name + " " + " ## ".join(ctx(rx, n)))
note("CLASSES " + " ".join(sorted(set(re.findall(r'"((?:account|equity|balance|currency|position|pnl|pl)[a-z]*-[a-z-]+)"', allt)))))
