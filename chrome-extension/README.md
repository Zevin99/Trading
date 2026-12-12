# TradingView Pixel Mascot

An orange pixel-art mascot that lives on your TradingView chart. You take the screenshot yourself, Claude reads it in a normal chat, and you paste Claude's short reply into the extension. The mascot then walks to the spot Claude pointed at and shows a speech bubble.

The mascot roams the chart and the bar shows a built-in **BUY / WAIT / SKIP** indicator. The extension never takes screenshots and never needs an API key. Permissions: `storage`, TradingView pages, and `query1.finance.yahoo.com` (free delayed 5-minute prices for the signal).

## Install (Chrome / Edge / Brave)

1. Unzip `tv-mascot.zip`. You should get a folder named `tv-mascot` that contains `manifest.json`.
2. Open `chrome://extensions`, switch on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `tv-mascot` folder (the one that holds `manifest.json`, not a folder above it).
4. Open a chart on tradingview.com. The mascot and a small bar (bottom-left, drag it by the grip) appear.

After you reload or update the extension, refresh the TradingView tab. An open tab shows "Extension was updated" with a Refresh button until you do.

## The built-in signal

The kept strategy "Candidate A" (`daybot/RULES.md`): a gap-up opening-range long on the New York cash session, from 5-minute bars:

1. **Gap**: today's 9:30 open must be more than 0.15% above yesterday's 16:00 close. If not, the badge says **SKIP** (no trade today).
2. **Range**: the high of 9:30 to 10:15 NY. **RANGE** while it is forming.
3. **BUY**: a 5-minute bar closes above that high, with the close between 10:20 and 14:00. One trade a day. The bubble gives the entry, the stop (0.25 x 14-day ATR, at most 125 points) and "out at 15:55". No target.
4. **WAIT**: waiting for that close. **SKIP** also after a stop-out or if nothing triggered by 14:00. **FLAT**: after 15:55. Long only, it never shows SELL.
- Outside market hours it shows the last session, marked `(last)`. Click the badge for the levels.
- Works for NQ, MNQ, ES, MES, YM, RTY charts (symbol read from the tab title). Prices are about 10 minutes delayed; the ATR comes from the last month of 5-minute bars.

It is a rule readout, not advice. On 10 years of NQ it made about $17.8k at 1 MNQ (PF 1.69), but it lost money in 2024-25 once prop-account costs are counted and has no proven edge on new data. Paper-trade it first.
