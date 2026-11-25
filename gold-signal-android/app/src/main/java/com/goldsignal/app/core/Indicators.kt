package com.goldsignal.app.core

import kotlin.math.abs
import kotlin.math.max

/** One OHLC price bar. [time] is epoch milliseconds (UTC) of the bar's open. */
data class Candle(
    val time: Long,
    val open: Double,
    val high: Double,
    val low: Double,
    val close: Double,
)

/**
 * Classic technical indicators. Every function returns a list the same length as its input,
 * with `null` where there isn't enough history yet.
 */
object Indicators {

    fun ema(values: List<Double>, period: Int): List<Double?> {
        val out = MutableList<Double?>(values.size) { null }
        if (period <= 0 || values.size < period) return out
        var prev = values.subList(0, period).average()
        out[period - 1] = prev
        val k = 2.0 / (period + 1)
        for (i in period until values.size) {
            prev = values[i] * k + prev * (1 - k)
            out[i] = prev
        }
        return out
    }

    /** Wilder's RSI. */
    fun rsi(closes: List<Double>, period: Int = 14): List<Double?> {
        val out = MutableList<Double?>(closes.size) { null }
        if (closes.size <= period) return out
        var gain = 0.0
        var loss = 0.0
        for (i in 1..period) {
            val d = closes[i] - closes[i - 1]
            if (d > 0) gain += d else loss -= d
        }
        var avgGain = gain / period
        var avgLoss = loss / period
        out[period] = rsiOf(avgGain, avgLoss)
        for (i in period + 1 until closes.size) {
            val d = closes[i] - closes[i - 1]
            avgGain = (avgGain * (period - 1) + max(d, 0.0)) / period
            avgLoss = (avgLoss * (period - 1) + max(-d, 0.0)) / period
            out[i] = rsiOf(avgGain, avgLoss)
        }
        return out
    }

    private fun rsiOf(avgGain: Double, avgLoss: Double): Double = when {
        avgLoss == 0.0 && avgGain == 0.0 -> 50.0
        avgLoss == 0.0 -> 100.0
        else -> 100.0 - 100.0 / (1.0 + avgGain / avgLoss)
    }

    /** Wilder's Average True Range. */
    fun atr(candles: List<Candle>, period: Int = 14): List<Double?> {
        val out = MutableList<Double?>(candles.size) { null }
        if (candles.size <= period) return out
        fun tr(i: Int): Double {
            val c = candles[i]
            val prevClose = candles[i - 1].close
            return maxOf(c.high - c.low, abs(c.high - prevClose), abs(c.low - prevClose))
        }
        var value = (1..period).sumOf { tr(it) } / period
        out[period] = value
        for (i in period + 1 until candles.size) {
            value = (value * (period - 1) + tr(i)) / period
            out[i] = value
        }
        return out
    }

    data class Macd(val macd: List<Double?>, val signal: List<Double?>, val histogram: List<Double?>)

    fun macd(closes: List<Double>, fast: Int = 12, slow: Int = 26, signal: Int = 9): Macd {
        val fastEma = ema(closes, fast)
        val slowEma = ema(closes, slow)
        val macdLine = closes.indices.map { i ->
            val f = fastEma[i]
            val s = slowEma[i]
            if (f != null && s != null) f - s else null
        }
        val firstValid = macdLine.indexOfFirst { it != null }
        val signalLine = MutableList<Double?>(closes.size) { null }
        if (firstValid >= 0) {
            val tail = macdLine.subList(firstValid, macdLine.size).map { it!! }
            ema(tail, signal).forEachIndexed { j, v -> signalLine[firstValid + j] = v }
        }
        val hist = closes.indices.map { i ->
            val m = macdLine[i]
            val s = signalLine[i]
            if (m != null && s != null) m - s else null
        }
        return Macd(macdLine, signalLine, hist)
    }
}
