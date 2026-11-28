package com.goldsignal.app.core

import java.time.DayOfWeek
import java.time.Instant
import java.time.ZoneOffset
import kotlin.math.abs
import kotlin.math.roundToInt

enum class Action { BUY, SELL, WAIT }

data class Reason(val text: String, val bullish: Boolean?)

data class Signal(
    val action: Action,
    /** 0–100. How strongly the checks agree, after filters. */
    val confidence: Int,
    /** Net score, from -[maxScore] (all bearish) to +[maxScore] (all bullish). */
    val score: Int,
    val maxScore: Int,
    val price: Double,
    val stopLoss: Double?,
    val takeProfit1: Double?,
    val takeProfit2: Double?,
    val atr: Double,
    val rsi: Double,
    val h1Trend: Action,
    val reasons: List<Reason>,
    val warnings: List<String>,
    val candleTime: Long,
)

/**
 * A trend-following rule set for XAU/USD, built the way a disciplined intraday gold trader works:
 *
 *  1. Trade with the 1-hour trend (EMA 50 vs EMA 200, price vs EMA 50, EMA 50 slope).
 *  2. Time entries on the 15-minute chart (EMA 9/21, MACD histogram, RSI, price vs EMA 21).
 *  3. Don't chase: skip trades when RSI is stretched or price is far from its mean.
 *  4. Prefer the London/New York sessions, when gold is most liquid.
 *  5. Size stops by volatility (ATR) and aim for at least 1:1, ideally 1:2, reward to risk.
 *
 * It is a probability tool, not a crystal ball.
 */
object SignalEngine {

    const val MAX_SCORE = 7
    private const val ENTRY_THRESHOLD = 4
    const val SL_ATR = 1.5
    const val TP1_ATR = 1.5
    const val TP2_ATR = 3.0

    /**
     * @param sessionOnly when true, signals outside London/New York hours become WAIT.
     *   When false they're allowed, but with lower confidence.
     */
    fun analyze(m15: List<Candle>, h1: List<Candle>, nowMillis: Long, sessionOnly: Boolean = false): Signal {
        require(m15.size >= 60) { "Not enough 15-minute data (${m15.size} bars)" }
        require(h1.size >= 210) { "Not enough 1-hour data (${h1.size} bars)" }

        val reasons = mutableListOf<Reason>()
        val warnings = mutableListOf<String>()

        // ---- 1-hour trend -------------------------------------------------------------
        val hClose = h1.map { it.close }
        val ema50 = Indicators.ema(hClose, 50)
        val ema200 = Indicators.ema(hClose, 200)
        val hl = h1.lastIndex
        val e50 = ema50[hl]!!
        val e200 = ema200[hl]!!
        val e50Prev = ema50[hl - 5]!!

        var h1Score = 0
        h1Score += vote(e50 > e200, reasons,
            "1H trend up: EMA 50 is above EMA 200", "1H trend down: EMA 50 is below EMA 200")
        h1Score += vote(hClose[hl] > e50, reasons,
            "1H price is holding above EMA 50", "1H price is below EMA 50")
        h1Score += vote(e50 > e50Prev, reasons,
            "1H EMA 50 is rising", "1H EMA 50 is falling")

        // ---- 15-minute momentum -------------------------------------------------------
        val mClose = m15.map { it.close }
        val ml = m15.lastIndex
        val price = mClose[ml]
        val ema9 = Indicators.ema(mClose, 9)[ml]!!
        val ema21 = Indicators.ema(mClose, 21)[ml]!!
        val hist = Indicators.macd(mClose).histogram[ml]!!
        val rsi = Indicators.rsi(mClose, 14)[ml]!!
        val atr = Indicators.atr(m15, 14)[ml]!!

        var m15Score = 0
        m15Score += vote(ema9 > ema21, reasons,
            "15M EMA 9 is above EMA 21 (short-term up)", "15M EMA 9 is below EMA 21 (short-term down)")
        m15Score += vote(price > ema21, reasons,
            "15M price is above EMA 21", "15M price is below EMA 21")
        m15Score += vote(hist > 0, reasons,
            "15M MACD momentum is positive", "15M MACD momentum is negative")
        val rsiText = "RSI ${rsi.roundToInt()}"
        m15Score += when {
            rsi > 55 -> { reasons += Reason("$rsiText: buyers in control", true); 1 }
            rsi < 45 -> { reasons += Reason("$rsiText: sellers in control", false); -1 }
            else -> { reasons += Reason("$rsiText: neutral momentum", null); 0 }
        }

        val score = h1Score + m15Score
        val h1Trend = when {
            h1Score > 0 -> Action.BUY
            h1Score < 0 -> Action.SELL
            else -> Action.WAIT
        }

        // ---- Decide ---------------------------------------------------------------------
        var action = when {
            score >= ENTRY_THRESHOLD && h1Score > 0 -> Action.BUY
            score <= -ENTRY_THRESHOLD && h1Score < 0 -> Action.SELL
            else -> Action.WAIT
        }
        if (action == Action.WAIT) {
            warnings += when {
                score > 0 -> "Leaning bullish, but not enough confirmation yet."
                score < 0 -> "Leaning bearish, but not enough confirmation yet."
                else -> "Mixed signals. No edge right now."
            }
        }

        // Don't chase stretched moves.
        val stretch = abs(price - ema21) / atr
        if (action == Action.BUY && rsi > 72) {
            action = Action.WAIT
            warnings += "RSI is overbought. Wait for a pullback before buying."
        } else if (action == Action.SELL && rsi < 28) {
            action = Action.WAIT
            warnings += "RSI is oversold. Wait for a bounce before selling."
        } else if (action != Action.WAIT && stretch > 2.0) {
            action = Action.WAIT
            warnings += "Price is stretched ${"%.1f".format(stretch)}× ATR from EMA 21. Wait for a pullback."
        }

        // Session / market-hours context.
        val now = Instant.ofEpochMilli(nowMillis).atZone(ZoneOffset.UTC)
        val hour = now.hour
        var penalty = 0
        val weekend = now.dayOfWeek == DayOfWeek.SATURDAY ||
            (now.dayOfWeek == DayOfWeek.SUNDAY && hour < 22) ||
            (now.dayOfWeek == DayOfWeek.FRIDAY && hour >= 22)
        val lastBar = m15[ml].time
        if (weekend || nowMillis - lastBar > 2 * 60 * 60 * 1000L) {
            warnings += "The market looks closed or the data is delayed. Don't trade on this."
            action = Action.WAIT
        } else if (!Sessions.isOpen(nowMillis)) {
            if (sessionOnly) {
                if (action != Action.WAIT) warnings += "A ${action.name} setup formed, but it's outside London/New York hours (session filter is on)."
                else warnings += "Outside London/New York hours. The session filter is on."
                action = Action.WAIT
            } else {
                penalty = 15
                warnings += "Outside London/New York hours: gold is less liquid. Breakouts often fail."
            }
        }

        val confidence = if (action == Action.WAIT) {
            (abs(score) * 100.0 / MAX_SCORE * 0.5).roundToInt()
        } else {
            val base = 50 + (abs(score) - ENTRY_THRESHOLD) * 45.0 / (MAX_SCORE - ENTRY_THRESHOLD)
            (base - penalty).roundToInt().coerceIn(0, 100)
        }

        val (sl, tp1, tp2) = when (action) {
            Action.BUY -> Triple(price - SL_ATR * atr, price + TP1_ATR * atr, price + TP2_ATR * atr)
            Action.SELL -> Triple(price + SL_ATR * atr, price - TP1_ATR * atr, price - TP2_ATR * atr)
            Action.WAIT -> Triple(null, null, null)
        }

        return Signal(
            action = action,
            confidence = confidence,
            score = score,
            maxScore = MAX_SCORE,
            price = price,
            stopLoss = sl,
            takeProfit1 = tp1,
            takeProfit2 = tp2,
            atr = atr,
            rsi = rsi,
            h1Trend = h1Trend,
            reasons = reasons,
            warnings = warnings,
            candleTime = lastBar,
        )
    }

    private fun vote(bull: Boolean, reasons: MutableList<Reason>, bullText: String, bearText: String): Int {
        reasons += if (bull) Reason(bullText, true) else Reason(bearText, false)
        return if (bull) 1 else -1
    }

    /**
     * Lot size that risks [riskPercent] of [balance] if the stop is hit.
     * XAU/USD standard lot = [contractSize] oz (usually 100), so $1 move = $100 per lot.
     */
    fun lotSize(balance: Double, riskPercent: Double, stopDistance: Double, contractSize: Double): Double {
        if (balance <= 0 || riskPercent <= 0 || stopDistance <= 0 || contractSize <= 0) return 0.0
        val lots = balance * riskPercent / 100.0 / (stopDistance * contractSize)
        return kotlin.math.floor(lots * 100) / 100.0 // brokers step in 0.01 lots
    }
}
