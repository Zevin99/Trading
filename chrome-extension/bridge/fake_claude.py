#!/usr/bin/env python3
"""A stand-in for the `claude` command, used only by the tests. Behaviour comes from the FAKE_MODE environment variable.
It checks what the bridge sends (a stream-json user message with an image block) and records it in FAKE_LOG / FAKE_DUMP."""
import base64, json, os, sys, time
mode = os.environ.get("FAKE_MODE", "ok")
raw = sys.stdin.read()
log = os.environ.get("FAKE_LOG")
try:
    msg = json.loads(raw.splitlines()[0])
    blocks = msg["message"]["content"]
    img = next(b for b in blocks if b["type"] == "image")
    data = base64.b64decode(img["source"]["data"])
    text = next(b for b in blocks if b["type"] == "text")["text"]
    ok_input = True
except Exception as e:
    ok_input, data, text = False, b"", ""
if log:
    with open(log, "a") as fh:
        fh.write(json.dumps({"argv": sys.argv[1:], "ok_input": ok_input, "image_bytes": len(data), "media_type": img["source"]["media_type"] if ok_input else None,
                             "text_has_rules": "COORDINATES" in text and "Reply with only the JSON object" in text, "cwd": os.getcwd()}) + "\n")
dump = os.environ.get("FAKE_DUMP")
if dump and data:
    open(dump, "wb").write(data)

ALERT = {"state": "alert", "ticker": "NQ1!", "timeframe": "5m", "pattern": "Sell-side Liquidity Sweep + Bullish FVG", "x_pct": 40, "y_pct": 55,
         "confidence": "high", "reason": "Last 5m candle wicked under the 09:30 low and closed back above."}
def emit(text, is_error=False):
    print(json.dumps({"type": "system", "subtype": "init"}))
    print(json.dumps({"type": "result", "subtype": "success", "is_error": is_error, "result": text, "total_cost_usd": 0.0123, "modelUsage": {"fake-model-1": {}}}))
    sys.stdout.flush()

if mode == "ok": emit(json.dumps(ALERT))
elif mode == "fenced": emit("Sure.\n```json\n" + json.dumps(ALERT) + "\n```\nDone!")
elif mode == "fraction": emit(json.dumps(dict(ALERT, x_pct=0.4, y_pct=0.55)))
elif mode == "prose": emit("I think the chart looks bullish.")
elif mode == "badstate": emit(json.dumps(dict(ALERT, state="buy")))
elif mode == "iserror": emit("Invalid API key. Please run /login", is_error=True)
elif mode == "noresult": print("something went wrong", file=sys.stderr); sys.exit(1)
elif mode == "sleep": time.sleep(float(os.environ.get("FAKE_SLEEP", "1.5"))); emit(json.dumps(ALERT))
else: emit(json.dumps(ALERT))
