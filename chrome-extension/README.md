# TradingView Pixel Mascot

An orange pixel-art mascot that lives on your TradingView chart. You take the screenshot yourself, Claude reads it in a normal chat, and you paste Claude's short reply into the extension. The mascot then walks to the spot Claude pointed at and shows a speech bubble.

The extension never takes screenshots, never calls an API and never needs a key. It only has the `storage` permission and runs on `https://*.tradingview.com/*`.

## Install (Chrome / Edge / Brave)

1. Unzip `tv-mascot.zip`. You should get a folder named `tv-mascot` that contains `manifest.json`.
2. Open `chrome://extensions`, switch on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `tv-mascot` folder (the one that holds `manifest.json`, not a folder above it).
4. Open a chart on tradingview.com. The mascot and a small bar (bottom-left, drag it by the grip) appear.

After you reload or update the extension, refresh the TradingView tab. An open tab shows "Extension was updated" with a Refresh button until you do.

## Use

1. Click the extension icon, press **Copy instructions for Claude**, and paste that as the first message in a Claude chat.
2. Screenshot your chart (Windows `Win+Shift+S`, Mac `Cmd+Shift+4`), paste it into the same chat, send.
3. Copy Claude's reply, paste it in the popup box, press **Show on chart**.

States: **watching** (calm), **alert** (a setup was spotted, the mascot walks to it), **no setup** (shrug). Last five readings are listed in the popup.

## Privacy

Everything stays in your browser. Nothing is sent anywhere by the extension. Older versions stored an API key or bridge token; the update deletes them.

## Tests

`node test/manual.cjs` (paste flow, mascot position, bad replies) and `node test/reload.cjs` (update notice). They need Playwright with Chromium and use a fake TradingView page.

`folder-guide.png` shows which folder to pick in step 3.
