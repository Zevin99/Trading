# TradingView Pixel Mascot (Claude Vision)

A Manifest V3 Chrome extension. A 32x32 pixel-art mascot sits on your TradingView chart, takes a screenshot on demand (or on a timer),
asks Claude (`claude-sonnet-5-5`, effort `medium`) to read NQ / MNQ price action, and walks to the exact candle or level it finds.

Load the `tv-mascot/` folder (the six files: `manifest.json`, `background.js`, `content.js`, `content.css`, `popup.html`, `popup.js`).

| | |
|---|---|
| `background.js` | the only place that talks to Anthropic and takes the screenshot; reads the key from `chrome.storage.local` |
| `content.js` + `content.css` | the mascot (inline SVG pixel grid), speech bubble, control pill; never calls the API |
| `popup.html` + `popup.js` | key entry (masked), Scan Chart, auto-scan interval, last 5 scans |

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
node chrome-extension/test/image.cjs    # the screenshot downscaler (retina / 4K captures)
```

The API is replaced by a local server, so these prove the request shape (URL, headers, model, max_tokens, output_config, base64 JPEG),
parsing, error handling and the on-screen behaviour. They cannot prove that Anthropic accepts `output_config: { effort: "medium" }` for your key:
if it does not, the 400 message is shown in the bubble and in the popup history.
