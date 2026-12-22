# Prop Pimpin' guide

## What it is
Prop Pimpin' paper-trades NQ with four strategy "books" against simulated MyFundedFutures Builder 25K accounts, learns from every trade, improves its strategies, and only unlocks a Live section once a book has proven itself on paper. **It never sends real orders.**

## Quick start
1. Open Prop Pimpin' (Desktop icon). The first launch can say "Starting the engine" for up to a minute.
2. Press **Start paper trading**. The books watch NQ from 9:30 to 16:00 ET on free, delayed quotes.
3. Leave it running on market days. Trades, balances and equity curves fill in as setups trigger.
4. Press **Replay session** any time to run today's (or the last) session through every book without counting it. Good for checking that everything works.

## The four books
| Book | Strategy |
|---|---|
| FVG 5m | Fair value gap retest on 5-minute bars |
| FVG 1m | Fair value gap retest on 1-minute bars |
| Supertrend 5m | Supertrend flip, stop rides the band |
| Order Block 5m | Last opposite candle before a displacement move, retest entry |

Each book has its own simulated account: **Balance**, **Trailing floor** ($1,000 end-of-day trailing drawdown, locks at +$100), **To $1,500 target**, trades, open trade, and an equity curve. Fees and slippage are included (change them in Settings).

## Bots (sidebar and the floating bot window)
Each bot paper-trades its own simulated Builder 25K account on delayed 1-minute NQ quotes, with fees and slippage.
- **Scalper**: enters when a closed 1-minute bar breaks the last few bars' high or low; tight stop and target; daily trade limit.
- **Trigger**: you set a price ("long if NQ closes above 26,700"); it fires once with your stop and target, then disarms.
- **Coin flip**: random long or short on a timer. This is gambling: after costs it loses money on average.
- **Copy trade**: copies another bot's or strategy book's trades into its own account, times a size multiplier.
- **Manual** and **+ Add account**: your own paper accounts with Buy, Sell and Flatten.

**+ Add bot** adds another bot of any kind. Click a bot in the sidebar to open the small bot window (Switch, START/STOP, PAPER | LIVE). **LIVE is locked**: a bot has to pass the Live gate on paper, and a broker connection has to be built and tested on a demo account first. Nothing sends real orders.

## Learning from every trade
Every paper trade is journaled with its half-hour, side, whether it went with the daily trend and the day type. **What it learned** (inside each book) shows the stats. A condition is blocked only after 20+ trades there **and** losses beyond chance (t <= -2). Blocked trades keep being tracked, so a rule that turns out wrong gets lifted. Switch this per book in Settings.

## Improving the strategies
- **Improve strategy** (each book): searches 9 years of NQ history for that strategy family and shows the best version next to the current one, including how it did on data the search never saw. **Adopt** switches to it (its paper record starts fresh).
- **After each close** (Settings): at 4:15 pm ET on weekdays it improves every book and switches only when the new version is clearly better on unseen data.

## Live trading
Locked until a book passes every check on paper: 30+ trades over 10+ days, net profit after costs, profit factor >= 1.3, worst drawdown under $600, account never blown. Connecting a broker (Tradovate for MyFundedFutures/Topstep) is a later step that needs your broker login and a demo test first. **STOP All** pauses all paper trading and turns the Live kill switch on.

## Top bar
- **Connections**: green dot when the engine and price feed are working. Click for details on the engine, the price feed, GitHub and the broker.
- **Backups**: save your paper records, learned rules, adopted strategies and settings; restore any backup (your current state is backed up first).
- **Guide**: this guide.
- **Themes**: Dark, Midnight, Carbon, Light.
- **Settings** (gear): start paper trading on launch, fees, slippage, after-close improvement, learned rules per book, first browser site, automatic crash reports, version.
- **Check for Updates**: checks for a newer build; if there is one it asks you, then closes, updates and reopens. Your records, rules and logins are kept. No key needed.
- **STOP All**: pauses everything and turns the Live kill switch on.
- **Browser**: Vest Markets, MyFundedFutures, Tradovate (where your MyFundedFutures account trades) and Topstep open in the docked browser window on the right; it remembers your logins. Closing it just hides it; click a site to bring it back. (Vest Markets is crypto perpetuals: these NQ strategies don't trade there.)

## Bugs
The app has a built-in **Bug fixer** (bottom of the dashboard). It runs by itself when the app starts and every 10 minutes after (or press **Check now**):
- a damaged saved file is restored from the newest good backup, or started fresh if there is none. The damaged file is kept in `desk_state\broken`;
- impossible settings, bot entries and trade records are repaired;
- a damaged speed cache is cleared;
- one automatic backup is made each day (the last 14 are kept).

It can't rewrite the app's code. For that, report the bug.

To report a bug:
1. Go to **Report a bug** at the bottom of the dashboard.
2. Press **Copy report for Claude**. This copies your note, the app's error log, recent activity and the build number. It's also saved as `bug_report.txt`, and crashes are saved there automatically.
3. Paste it into your chat with Claude.

Every evening (7:41 pm ET), Claude also tests the app by itself:
- runs the engine and every screen;
- checks the latest Windows build;
- fixes anything that is actually broken and confirms the fix on a Windows test machine.

Then press **Check for update** in the app to get the fix.

## Where things are kept
In the app folder (`%LOCALAPPDATA%\Programs\TradeDesk`): `desk_state` (records, rules, settings), `backups`, `browser_profile` (logins), `trade-desk-error.log` (errors).

## Journal and learning from every scan
- **📓 Journal** (top bar) has three tabs:
  - **Trades**: every paper trade, with a note on what went right or wrong.
  - **Mascot reads**: everything the mascot read and said, at every change and at least once a minute.
  - **Edges it found**
- Files, all of which open in Excel:
  - `trade_journal.csv`
  - `journal\mascot_reads_DATE.csv`
  - `journal\vest_ticks_DATE.csv` (every live Vest price)
- **Learning from scans:**
  - Every minute the mascot scans NAS100, BTC and Gold. It writes down the situation: time, trend, momentum, place in the range, FVG zone, and its call.
  - 5, 15 and 30 minutes later it scores what price actually did.
  - On first start it also learns from the last week of 1-minute bars.
- **What counts as an edge:**
  - It needs 30+ non-overlapping scans.
  - It must beat the chance bar for the number of patterns tested.
  - "Watching" means promising, but it could still be luck.
  - An edge from a week of data is not proven. Paper only.

## What runs by itself
- **Updates:** when you open the app and a new build is out, it installs and reopens by itself. Never while a paper trade is open. Turn it off in Settings > Automatic.
- **Bug fixer:** at start and every 10 minutes.
- **Volume Spike bot:** starts on its own and paper trades 1 MNQ with locked rules. If the app was closed, it catches up on what it missed (up to about 60 days). Trades over your risk limit (Settings) are skipped, but still tracked in the Journal. Its rules were the best of 6,480 tested, and made almost nothing on 2010-2017 data it had never seen. Probably mostly luck: paper only.
- **Strategies (top of the dashboard):** every strategy tested so far, with its backtest, its check on older years, its verdict and how its paper bot is doing.
- **Gap-Up Range 45 bot:** starts on its own and paper trades 1 MNQ, long only, on days Nasdaq opens 0.15% or more above yesterday's close. It is the best-supported rule so far (it also made money in 7 of 8 years from 2010 to 2017), but it is not proven: paper only.
- **Opening Range 30 bot:** failed its last check: on 2010-2017 data it lost in all 8 years. It stays so its paper record can finish; you can remove it.

## Does my computer have to be on?
Paper trading runs on your computer, inside this app. With the computer off or asleep, or the app closed, nothing runs. When you open it again it catches up from price history and records the trades it would have taken: **Volume Spike**, **Opening Range 30** and **Gap-Up Range 45** up to about 60 days back, the **strategy books** and **FVG Zone Killer** about 5 to 7 days, **Scalper** and **Trigger** about 1 to 2 days, and the **copy bots** whatever their leader caught up on. Opening the app once every few days is enough.
## Fees and slippage
Every paper trade pays its own website's costs. Set them in **Settings**. MyFundedFutures lists $1.90 per MNQ, in and out. The Topstep fee and the Vest slippage are estimates: check them against your statements. The strategy books use the MyFundedFutures costs. Opening Range 30 always uses at least its own 1.5 points of slippage per fill.
## The browser
The built-in browser uses Chromium, the engine Google Chrome is built on. **Open in Chrome** opens the page you are on in your own Chrome, with your logins and extensions. The mascot and the paper chart only work in the built-in browser.

## The mascot's calls
The mascot reads Vest's own live candles and uses your two strategies, **OTE + iFVG** and **FVG Zone Killer**. A bubble above it says **LONG NOW** or **SHORT NOW** with the entry, stop, target and size. If you are late it says so. Every call is scored under **Mascot calls** on the dashboard. Over 9 years of NQ neither strategy was a proven winner, so practise on paper until the score says otherwise. It never places a trade.

He learns from every finished call: he writes down what went right or wrong, keeps conditions that win beyond luck and skips ones that keep losing (20 or more calls). Skipped calls are still followed, and skipping turns itself off if they would have won.

## Your real account
Click **Tradovate** in the browser and log in with your MyFundedFutures details. While that page is open, the dashboard shows your real Equity, Open P/L, what you closed today, how much room you have before you blow the account, and what is left to pass. The app only reads the numbers on the screen. It never clicks, never trades and never sees your password. Tradovate has not approved this kind of reading, so check with MyFundedFutures support; you can turn it off in Settings. It does not know about days before you started using it, so your MFFU dashboard is the one that counts.

## Where you bought and sold
When you buy or sell on paper, Vest's own live chart shows it: a green BOUGHT arrow and a red SOLD arrow with the price and the profit or loss, and lines for your open trade, its stop and its target. The PAPER bar on the chart has Buy, Sell and Flat, and counts today's trades. These marks are only on your screen. No real order is sent.

## Copy bots
Ten copy bots run by themselves on paper. Each repeats its leader's closed trades on its own account, at that website's costs. Pick a **Leader account** and all of them follow it: a bot, a strategy book or your own manual account. **+ Add copy** adds one, **x** or **Remove** deletes one. Copies of one leader win and lose together.
