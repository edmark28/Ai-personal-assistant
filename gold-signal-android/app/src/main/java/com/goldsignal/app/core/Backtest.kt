package com.goldsignal.app.core

import kotlin.math.abs

enum class Outcome { STOP, BREAKEVEN, TARGET, TIMEOUT }

data class BacktestTrade(
    val entryTime: Long,
    val exitTime: Long,
    val direction: Action,
    val confidence: Int,
    val entry: Double,
    val stopLoss: Double,
    val r: Double,
    val outcome: Outcome,
    /** True if TP1 was reached before the stop: the trade made money. */
    val hitTp1: Boolean,
)

data class BacktestResult(
    val trades: List<BacktestTrade>,
    val from: Long,
    val to: Long,
    val spread: Double,
    val sessionOnly: Boolean = false,
) {
    val count get() = trades.size
    val wins get() = trades.count { it.r > 0 }
    val losses get() = trades.count { it.r <= 0 }
    val winRate get() = if (count == 0) 0.0 else wins * 100.0 / count
    val totalR get() = trades.sumOf { it.r }
    val avgR get() = if (count == 0) 0.0 else totalR / count
    val profitFactor: Double?
        get() {
            val gain = trades.filter { it.r > 0 }.sumOf { it.r }
            val loss = -trades.filter { it.r < 0 }.sumOf { it.r }
            return if (loss == 0.0) null else gain / loss
        }
    /** Running total in R after each trade. */
    val equity: List<Double>
        get() {
            var run = 0.0
            return trades.map { run += it.r; run }
        }
    val maxDrawdownR: Double
        get() {
            var peak = 0.0
            var dd = 0.0
            equity.forEach { peak = maxOf(peak, it); dd = maxOf(dd, peak - it) }
            return dd
        }
    val maxLosingStreak: Int
        get() {
            var best = 0
            var cur = 0
            trades.forEach { if (it.r <= 0) { cur++; best = maxOf(best, cur) } else cur = 0 }
            return best
        }

    fun winRateOf(direction: Action): Pair<Double, Int> {
        val list = trades.filter { it.direction == direction }
        return (if (list.isEmpty()) 0.0 else list.count { it.r > 0 } * 100.0 / list.size) to list.size
    }

    fun countOf(outcome: Outcome) = trades.count { it.outcome == outcome }
}

/**
 * Replays [SignalEngine] candle by candle over past data, with no peeking into the future.
 *
 * At the close of every 15-minute candle the engine sees only the candles up to that point
 * (and only *completed* 1-hour candles). When it says BUY or SELL, a trade opens at that close
 * and is managed exactly as the app recommends:
 *  - stop loss hit first → -1R
 *  - TP1 hit first → half closed at TP1, stop moved to breakeven, rest runs to TP2
 *  - still open after [maxBars] candles → closed at market
 * If the stop and a target are touched in the same candle, the stop is assumed (worst case).
 * The [spread] in dollars is charged on every trade. One trade at a time.
 */
object Backtest {
    private const val M15_MS = 15 * 60 * 1000L
    private const val H1_MS = 60 * 60 * 1000L

    fun run(
        m15: List<Candle>,
        h1: List<Candle>,
        spread: Double = 0.30,
        maxBars: Int = 48,
        m15Window: Int = 300,
        h1Window: Int = 400,
        sessionOnly: Boolean = false,
    ): BacktestResult {
        val trades = mutableListOf<BacktestTrade>()
        var h1End = 0 // exclusive: h1[0 until h1End] are completed as of the current 15M close
        var i = 60
        while (i < m15.size - 1) {
            val closeTime = m15[i].time + M15_MS
            while (h1End < h1.size && h1[h1End].time + H1_MS <= closeTime) h1End++
            if (h1End < 210) { i++; continue }

            val signal = SignalEngine.analyze(
                m15.subList((i + 1 - m15Window).coerceAtLeast(0), i + 1),
                h1.subList((h1End - h1Window).coerceAtLeast(0), h1End),
                closeTime,
                sessionOnly,
            )
            if (signal.action == Action.WAIT) { i++; continue }

            val t = simulate(m15, i, signal, spread, maxBars)
            trades += t.first
            i = t.second + 1
        }
        return BacktestResult(trades, m15.firstOrNull()?.time ?: 0, m15.lastOrNull()?.time ?: 0, spread, sessionOnly)
    }

    /** Plays one trade forward from candle [entryIndex]. Returns the trade and the index it closed on. */
    fun simulate(
        candles: List<Candle>,
        entryIndex: Int,
        signal: Signal,
        spread: Double,
        maxBars: Int,
    ): Pair<BacktestTrade, Int> {
        val d = if (signal.action == Action.BUY) 1.0 else -1.0
        val entry = signal.price
        val sl = signal.stopLoss!!
        val tp1 = signal.takeProfit1!!
        val tp2 = signal.takeProfit2!!
        val risk = abs(entry - sl)
        fun rAt(p: Double) = (p - entry) * d / risk
        val r1 = rAt(tp1)
        val r2 = rAt(tp2)

        var tp1Hit = false
        var r: Double? = null
        var outcome = Outcome.TIMEOUT
        val last = (entryIndex + maxBars).coerceAtMost(candles.lastIndex)
        var k = entryIndex + 1
        while (k <= last) {
            val c = candles[k]
            val adverse = if (d > 0) c.low else c.high
            val favorable = if (d > 0) c.high else c.low
            if (!tp1Hit) {
                if (rAt(adverse) <= -1.0) { r = -1.0; outcome = Outcome.STOP; break }
                if (rAt(favorable) >= r1) {
                    tp1Hit = true
                    // Same candle: we can't know if price came back to entry first, so only check TP2.
                    if (rAt(favorable) >= r2) { r = 0.5 * r1 + 0.5 * r2; outcome = Outcome.TARGET; break }
                }
            } else {
                if (rAt(adverse) <= 0.0) { r = 0.5 * r1; outcome = Outcome.BREAKEVEN; break }
                if (rAt(favorable) >= r2) { r = 0.5 * r1 + 0.5 * r2; outcome = Outcome.TARGET; break }
            }
            k++
        }
        val exitIndex = k.coerceAtMost(last)
        if (r == null) {
            val close = rAt(candles[exitIndex].close)
            r = if (tp1Hit) 0.5 * r1 + 0.5 * close else close
        }
        val net = r - spread / risk
        return BacktestTrade(
            entryTime = candles[entryIndex].time + M15_MS,
            exitTime = candles[exitIndex].time + M15_MS,
            direction = signal.action,
            confidence = signal.confidence,
            entry = entry,
            stopLoss = sl,
            r = net,
            outcome = outcome,
            hitTp1 = tp1Hit,
        ) to exitIndex
    }
}
