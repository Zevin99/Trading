# TradingView Pixel Mascot (Claude Vision)

A Manifest V3 Chrome extension. A 32x32 pixel-art mascot sits on your TradingView chart, takes a screenshot on demand (or on a timer),
asks Claude (`claude-sonnet-5-5`, effort `medium`) to read NQ / MNQ price action, and walks to the exact candle or level it finds.

Load the `tv-mascot/` folder (the six files: `manifest.json`, `background.js`, `content.js`, `content.css`, `popup.html`, `popup.js`).

| | |
|---|---|
| `background.js` | the only place that talks to Anthropic and takes the screenshot; reads the key from `chrome.storage.local` |
| `content.js` + `content.css` | the mascot (inline SVG pixel grid), speech bubble, control pill; never calls the API |
| `popup.html` + `popup.js` | key entry (masked), Scan Chart, auto-scan interval, last 5 scans |

## No API key? Manual mode

The extension cannot use a Claude.ai subscription directly (only an API key can call the Messages API). Manual mode uses a Claude chat instead:

1. Popup -> tick **Manual mode**. The pill's button becomes **Copy Chart** and auto-scan is switched off.
2. Popup -> **Copy instructions for Claude**, and send that as the first message of a chat. Claude replies "Ready".
3. On the chart press **Copy Chart** (or Alt+Shift+S). A lossless PNG of the bare chart (no mascot, no pill) goes to the clipboard.
   If Chrome refuses clipboard access, for example after the keyboard shortcut, the PNG is saved to Downloads instead.
4. Paste the image into the chat. Claude answers with only the JSON.
5. Copy that reply, paste it into the popup's box and press **Show on chart**. The mascot walks to the spot.

No key is stored and no API request is made in this mode.

## Automatic, no API key: the Python bridge

`bridge/chart_bridge.py` is a small helper that runs on your own computer (Python 3.8+, standard library only, nothing to pip install).
The extension sends it each screenshot, it asks Claude through the **Claude Code command line** (`claude -p`, which signs in with your Claude
subscription), and sends the reading back. Scan Now and Auto-Scan then work by themselves, with no copying and pasting.

```bash
npm install -g @anthropic-ai/claude-code     # once; then run `claude` once and sign in
python chart_bridge.py --serve               # leave this window open; it prints a token
```

Popup -> **Python bridge**: paste the token, tick **Use the Python bridge**, press **Save**, then **Test connection**.

| | |
|---|---|
| Speed | about 5 s a reading in testing |
| Cost | each reading is one Claude call against your plan's usage; keep auto-scan at 60 s or slower |
| `python chart_bridge.py --image chart.png` | read one saved screenshot and print the JSON, no extension involved |
| `--backend api` | use an Anthropic API key instead (set `ANTHROPIC_API_KEY`) |
| `--model`, `--effort`, `--timeout`, `--min-gap`, `--log file.jsonl` | optional |

Safety: the server listens on 127.0.0.1 only and refuses anything else; every request needs the secret token, so a web page cannot make
it spend your Claude usage; it rejects foreign Host headers, sends no CORS headers, caps uploads at 15 MB and reads one screenshot at a time.
The extension in turn refuses any bridge address that is not on this computer. Order of precedence if several are switched on: Manual mode,
then the Python bridge, then the API key.

## Why `<all_urls>`

`chrome.tabs.captureVisibleTab` only works with the `<all_urls>` permission, or with `activeTab`, which Chrome grants on a toolbar click or a
keyboard shortcut but not for the page's own **Scan Now** button or for auto-scan. A tradingview.com host permission is not enough (tested: Chrome
answers "Either the '<all_urls>' or 'activeTab' permission is required"). `background.js` therefore refuses to screenshot anything that is not a
tradingview.com tab, and the API key is kept out of reach of content scripts (`storage.local.setAccessLevel`).

## Privacy and cost

Each scan sends one screenshot of the visible tab to Anthropic with your key, so keep other windows' contents (balances, orders) off the screen.
Auto-scan every 15 s is about 240 calls an hour: start with 60 s. The mascot and the control pill are hidden for the instant of the capture,
so Claude sees the bare chart.

## Tests

```bash
node chrome-extension/test/e2e.cjs      # real Chromium + the extension + a mock chart + a local stand-in for api.anthropic.com
node chrome-extension/test/manual.cjs   # manual mode: clipboard PNG, download fallback, pasted JSON, no API calls
node chrome-extension/test/bridge.cjs   # the Python bridge end to end (extension -> chart_bridge.py -> stand-in claude -> mascot)
python3 chrome-extension/bridge/test_bridge.py   # the bridge on its own: parsing, security, every failure path
node chrome-extension/test/image.cjs    # the screenshot downscaler (retina / 4K captures)
```

The API is replaced by a local server, so these prove the request shape (URL, headers, model, max_tokens, output_config, base64 JPEG),
parsing, error handling and the on-screen behaviour. They cannot prove that Anthropic accepts `output_config: { effort: "medium" }` for your key:
if it does not, the 400 message is shown in the bubble and in the popup history.
