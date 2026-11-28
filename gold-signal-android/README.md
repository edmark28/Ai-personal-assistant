# Gold Signal: XAU/USD buy/sell helper + P/L tracker (Android)

A simple, dark, gold-themed Android app with four tabs:

| Tab | What it does |
|---|---|
| **Signal** | Live gold price, a candlestick chart (15M / 1H, EMA line, trade-plan levels drawn on it), and a **BUY / SELL / WAIT** call with a confidence score. Includes entry, stop loss, two take-profits, a suggested lot size for your risk, and the reasons behind the call. Refreshes every minute. |
| **Journal** | Log each trade (direction, lots, entry/exit, or your broker's exact P/L). Trades are grouped by day with a daily total. |
| **Progress** | Shows your P/L for today, this week, this month and all time. Also: win rate, average win/loss, profit factor, an equity curve, and daily bars for the last 14 trading days. |
| **Settings** | Balance, risk % per trade, daily loss limit, daily target, contract size, signal alerts, and an optional price-data key. |

## Push notifications

When a **new** BUY or SELL appears, you get a notification with entry, SL, TP1 and TP2. Tap it to open the app.

- It checks in the background **every 15 minutes, even with the app closed**. That's the shortest interval Android allows. While the app is open, it checks every minute.
- One alert per signal: a BUY that stays a BUY doesn't keep pinging you. The same direction won't alert again within an hour, so a setup that keeps flipping between BUY and WAIT won't spam you. A reversal (BUY → SELL) alerts right away.
- Only signals at or above your minimum confidence are sent (default 60%; change it in **Settings → Signal alerts**).
- On Android 13+ the app asks for notification permission on first launch.
- If alerts arrive late, set the app's battery usage to **Unrestricted** in Android settings. Battery savers can delay background checks.

## Trading hours filter

**Settings → Trading hours → Only trade London & New York hours** is on by default. Gold is most liquid from the London open to the New York close. Outside that window moves are thin and breakouts often fail.

- **Session hours:** 08:00–17:00 London time and 08:00–17:00 New York time, Monday to Friday. Each city's own clock is used, so daylight saving is handled automatically. In UTC that's about 08:00–22:00 in winter and 07:00–21:00 in summer.
- **When the filter is on:** outside those hours the signal says **WAIT** (it still tells you if a setup formed) and no alerts are sent.
- **When the filter is off:** off-hours signals are still allowed, with 15% lower confidence.
- **Status chip:** the Signal screen shows which session is open, or how long until the next one opens.
- **Backtest comparison:** the backtest runs with and without the filter on the same data, so you can see if it helps.

## Backtest (signal track record)

On the Signal screen, tap **Run backtest** under "Track record". The app downloads about 2 months of 15-minute candles and replays the **exact same signal rules** candle by candle. At each step it only sees data that existed at that moment, so it can't cheat by looking ahead. Every BUY/SELL is traded the way the app recommends:

- Stop loss hit first → **−1R** (R = the amount you risk per trade)
- TP1 hit first → half closed at **+1R**, stop moved to breakeven. The rest either reaches TP2 (**+1.5R** total) or is stopped at breakeven (**+0.5R**).
- Still open after 12 hours → closed at market
- Stop and target in the same candle → counted as a loss (worst case). A $0.30 spread is charged on every trade.

It shows:
- **Win rate**: how often TP1 was reached before the stop
- total and average R, and profit factor
- the equity curve
- BUY vs SELL results
- the worst losing streak and the max drawdown
- if your balance is set, all of that in dollars at your risk size

Win rate alone can mislead. Check total R and profit factor too: a profit factor above 1 means the rules made money.

## How the signal works

It follows the playbook of a disciplined intraday gold trader:

1. **Trade with the 1-hour trend.** It checks EMA 50 vs EMA 200, whether price is above or below EMA 50, and the EMA 50 slope.
2. **Time entries on the 15-minute chart.** It checks EMA 9 vs EMA 21, price vs EMA 21, the MACD histogram and RSI.
3. Each check scores +1 (bullish) or −1 (bearish), for a range of −7 to +7. You get **BUY** at **+4 or more** only when the 1H trend is up. You get **SELL** at **−4 or less** only when the 1H trend is down. Everything else is **WAIT**.
4. **It won't chase.** It switches to WAIT when RSI is above 72 (for buys) or below 28 (for sells), or when price is more than 2× ATR away from EMA 21.
5. **Session aware.** It lowers confidence during the Asian session. It says WAIT on weekends or when the data is stale.
6. **Volatility-based levels.** SL = 1.5 × ATR. TP1 = 1.5 × ATR (1:1). TP2 = 3 × ATR (1:2).
7. **Discipline guard.** A banner tells you to stop once you hit your daily loss limit.

> ⚠️ No app can know for sure where gold will go. This is a rules-based assistant, not financial
> advice. Always use a stop loss and risk only a small % of your account per trade.

## Price data

- **Default (no setup):** Yahoo Finance gold futures (`GC=F`), free. It moves in the same direction as spot, but the price is usually a few dollars above your broker's XAU/USD. That's why SL/TP are also shown as **distances** (e.g. −$12.40), which you can apply to your broker's price.
- **Exact spot:** get a free API key at twelvedata.com and paste it in **Settings → Price data**.

## Get the APK

Every push that changes this folder runs the **Gold Signal Android APK** GitHub Action. To install:

1. Open the repo on GitHub, then **Actions**, then the latest run, and download **GoldSignal-apk**.
2. Unzip it and copy `app-release.apk` to your phone.
3. Open it and allow "Install unknown apps" when asked.

To build it yourself, open this folder in Android Studio and press Run, or use:

```bash
./gradlew assembleRelease    # APK in app/build/outputs/apk/release/
./gradlew testDebugUnitTest  # tests for the indicators, signal rules and P/L math
```

## Code layout

```
app/src/main/java/com/goldsignal/app/
  core/       Pure Kotlin: Indicators (EMA, RSI, ATR, MACD), SignalEngine, Backtest, AlertPolicy, Journal stats
  alerts/     Notifications + 15-minute background check (WorkManager)
  data/       MarketData (Yahoo / Twelve Data), TradeStore (JSON file), SettingsStore
  ui/         Jetpack Compose screens
  MainActivity.kt, MainViewModel.kt
```

Your trades are stored only on your phone, in the app's private storage.
