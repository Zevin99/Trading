# TradingView Pixel Mascot

An orange pixel-art mascot that lives on your TradingView chart. You take the screenshot yourself, Claude reads it in a normal chat, and you paste Claude's short reply into the extension. The mascot then walks to the spot Claude pointed at and shows a speech bubble.

The mascot roams the chart and the bar shows a built-in **BUY / SELL / WAIT** signal. The extension never takes screenshots and never needs an API key. Permissions: `storage`, TradingView pages, and `query1.finance.yahoo.com` (free delayed 5-minute prices for the signal).

## Install (Chrome / Edge / Brave)

1. Unzip `tv-mascot.zip`. You should get a folder named `tv-mascot` that contains `manifest.json`.
2. Open `chrome://extensions`, switch on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `tv-mascot` folder (the one that holds `manifest.json`, not a folder above it).
4. Open a chart on tradingview.com. The mascot and a small bar (bottom-left, drag it by the grip) appear.

After you reload or update the extension, refresh the TradingView tab. An open tab shows "Extension was updated" with a Refresh button until you do.

## The built-in signal

A plain rule, the 45-minute opening-range breakout on the New York cash session (range = 9:30 to 10:15 NY time, from 5-minute bars):

- **BUY**: the latest 5-minute bar closed above the range high. **SELL**: closed below the range low.
- **WAIT**: inside the range. **RANGE**: still forming. **FLAT**: after 15:55 NY.
- Outside market hours it shows the last session, marked `(last)`. Click the badge for the levels.
- Works for NQ, MNQ, ES, MES, YM, RTY charts (symbol read from the tab title). Prices are about 10 minutes delayed.

It is a rule readout, not advice. My own backtests found this kind of breakout has little reliable edge and that the SELL side lost more than the BUY side. Paper-trade it first.

## Use (optional: Claude reading)

1. Click the extension icon, press **Copy instructions for Claude**, and paste that as the first message in a Claude chat.
2. Screenshot your chart (Windows `Win+Shift+S`, Mac `Cmd+Shift+4`), paste it into the same chat, send.
3. Copy Claude's reply, paste it in the popup box, press **Show on chart**.

States: **watching** (calm), **alert** (a setup was spotted, the mascot walks to it), **no setup** (shrug). Last five readings are listed in the popup.

## Privacy

Nothing about you is sent anywhere. The only request is a public price lookup for the symbol on your chart. Older versions stored an API key or bridge token; the update deletes them.

## Tests

`node test/signal.cjs` (the rule, roaming, badge), `node test/manual.cjs` (paste flow) and `node test/reload.cjs` (update notice). They need Playwright with Chromium and use a fake TradingView page.

`folder-guide.png` shows which folder to pick in step 3.
