"""Which public Vest market-data address answers, and in what shape. Reads only; no login, no orders."""
import json, urllib.request, time
out = []
H = {"User-Agent": "Mozilla/5.0", "xrestservermm": "restserver0"}
for base in ("https://server-prod.hz.vestmarkets.com/v2", "https://serverprod.vest.exchange/v2", "https://next.vestmarkets.com/api/v2"):
    for p in ("/klines?symbol=NAS100-PERP&interval=1m&limit=3", "/klines?symbol=NAS100-PERP&interval=5m&limit=1000", "/klines?symbol=BTC-PERP&interval=1m&limit=2", "/ticker/latest?symbols=NAS100-PERP,BTC-PERP,GOLD-PERP", "/exchangeInfo?symbols=NAS100-PERP"):
        try:
            r = urllib.request.urlopen(urllib.request.Request(base + p, headers=H), timeout=12); b = r.read().decode("utf-8", "replace")
            try: j = json.loads(b); n = len(j) if isinstance(j, list) else list(j)[:5]
            except ValueError: n = "not json"
            out.append("%s%s -> %s n=%s %s" % (base[8:30], p[:44], r.status, n, b[:230].replace("\n", " ")))
        except Exception as e: out.append("%s%s -> %s" % (base[8:30], p[:44], str(e)[:90]))
print("now ms", int(time.time() * 1000))
for i, x in enumerate(out): print("::notice::" + x.replace("%", "%25")) if " -> 2" in x else print(x)
print("::notice::PROBE failed: " + " || ".join(x for x in out if " -> 2" not in x)[:900])
