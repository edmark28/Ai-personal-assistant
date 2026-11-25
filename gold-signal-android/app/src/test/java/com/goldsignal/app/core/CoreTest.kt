package com.goldsignal.app.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneOffset
import java.time.ZonedDateTime
import kotlin.math.sin

class IndicatorsTest {

    @Test fun emaOfConstantIsConstant() {
        val e = Indicators.ema(List(30) { 5.0 }, 10)
        assertNull(e[8])
        assertEquals(5.0, e[9]!!, 1e-9)
        assertEquals(5.0, e[29]!!, 1e-9)
    }

    @Test fun emaMatchesHandCalculation() {
        val e = Indicators.ema(listOf(1.0, 2.0, 3.0, 4.0), 3)
        assertEquals(2.0, e[2]!!, 1e-9)          // SMA seed
        assertEquals(4.0 * 0.5 + 2.0 * 0.5, e[3]!!, 1e-9) // k = 2/(3+1)
    }

    @Test fun rsiExtremes() {
        val up = List(30) { it.toDouble() }
        assertEquals(100.0, Indicators.rsi(up)[29]!!, 1e-9)
        val down = List(30) { 100.0 - it }
        assertEquals(0.0, Indicators.rsi(down)[29]!!, 1e-9)
        val flat = List(30) { 7.0 }
        assertEquals(50.0, Indicators.rsi(flat)[29]!!, 1e-9)
    }

    @Test fun atrOfFixedRangeBars() {
        val candles = List(30) { Candle(it.toLong(), 100.0, 102.0, 98.0, 100.0) }
        assertEquals(4.0, Indicators.atr(candles)[29]!!, 1e-9)
    }

    @Test fun macdPositiveInUptrend() {
        val closes = List(100) { 2000.0 + it * 2 }
        val m = Indicators.macd(closes)
        assertTrue(m.macd.last()!! > 0)
        assertNotNull(m.histogram.last())
    }
}

class SignalEngineTest {
    // Wednesday 14:00 UTC: London/New York overlap.
    private val now = ZonedDateTime.of(2026, 11, 25, 14, 0, 0, 0, ZoneOffset.UTC).toInstant().toEpochMilli()

    /** Builds a series ending at [now] with a steady drift plus a small wave. */
    private fun series(n: Int, stepMs: Long, drift: Double, wave: Double = 1.0, period: Double = 3.0): List<Candle> =
        List(n) { i ->
            val c = 2600.0 + i * drift + sin(i / period) * wave
            val o = c - drift
            Candle(now - (n - 1 - i) * stepMs, o, maxOf(o, c) + 1.5, minOf(o, c) - 1.5, c)
        }

    private val m15Ms = 15 * 60 * 1000L
    private val h1Ms = 60 * 60 * 1000L

    @Test fun uptrendGivesBuyWithLevelsBelowAndAbove() {
        // Gentle uptrend so price isn't "stretched".
        val s = SignalEngine.analyze(series(201, m15Ms, 0.3, 5.0, 4.0), series(300, h1Ms, 0.8), now)
        assertEquals(Action.BUY, s.action)
        assertTrue(s.stopLoss!! < s.price && s.takeProfit1!! > s.price && s.takeProfit2!! > s.takeProfit1!!)
        assertTrue(s.confidence in 50..95)
    }

    @Test fun downtrendGivesSell() {
        val s = SignalEngine.analyze(series(201, m15Ms, -0.3, 5.0, 4.0), series(300, h1Ms, -0.8), now)
        assertEquals(Action.SELL, s.action)
        assertTrue(s.stopLoss!! > s.price && s.takeProfit1!! < s.price)
    }

    @Test fun counterTrendSetupWaits() {
        // 15M going up but 1H firmly down: don't buy against the bigger trend.
        val s = SignalEngine.analyze(series(201, m15Ms, 0.3, 5.0, 4.0), series(300, h1Ms, -0.8), now)
        assertEquals(Action.WAIT, s.action)
        assertNull(s.stopLoss)
    }

    @Test fun overboughtParabolicMoveWaits() {
        val s = SignalEngine.analyze(series(200, m15Ms, 3.0, 0.0), series(300, h1Ms, 0.8), now)
        assertEquals(Action.WAIT, s.action)
        assertTrue(s.warnings.any { it.contains("overbought") || it.contains("stretched") })
    }

    @Test fun staleDataWaits() {
        val later = now + 5 * h1Ms
        val s = SignalEngine.analyze(series(201, m15Ms, 0.3, 5.0, 4.0), series(300, h1Ms, 0.8), later)
        assertEquals(Action.WAIT, s.action)
    }

    @Test fun lotSizeRisksTheRightAmount() {
        // $10,000 at 1% = $100 risk. $10 stop × 100 oz = $1,000 per lot → 0.10 lots.
        assertEquals(0.10, SignalEngine.lotSize(10_000.0, 1.0, 10.0, 100.0), 1e-9)
        assertEquals(0.0, SignalEngine.lotSize(0.0, 1.0, 10.0, 100.0), 1e-9)
    }
}

class JournalTest {
    private val zone = ZoneOffset.UTC
    private fun at(date: LocalDate, hour: Int = 12) = date.atTime(hour, 0).toInstant(zone).toEpochMilli()

    @Test fun pnlForBuyAndSell() {
        assertEquals(150.0, TradeMath.pnl(Action.BUY, 0.1, 2650.0, 2665.0), 1e-9)
        assertEquals(150.0, TradeMath.pnl(Action.SELL, 0.1, 2665.0, 2650.0), 1e-9)
        assertEquals(-50.0, TradeMath.pnl(Action.BUY, 0.05, 2650.0, 2640.0), 1e-9)
    }

    @Test fun overviewAggregatesByDay() {
        val today = LocalDate.of(2026, 11, 25) // Wednesday
        val trades = listOf(
            Trade(1, at(today), Action.BUY, 0.1, null, null, 120.0),
            Trade(2, at(today), Action.SELL, 0.1, null, null, -40.0),
            Trade(3, at(today.minusDays(1)), Action.BUY, 0.1, null, null, -60.0),
            Trade(4, at(today.minusDays(3)), Action.BUY, 0.1, null, null, 200.0), // previous week (Sunday)
            Trade(5, at(LocalDate.of(2026, 10, 30)), Action.BUY, 0.1, null, null, 10.0), // previous month
        )
        val o = Stats.overview(trades, today, zone)
        assertEquals(80.0, o.today, 1e-9)
        assertEquals(20.0, o.week, 1e-9)
        assertEquals(220.0, o.month, 1e-9)
        assertEquals(230.0, o.total, 1e-9)
        assertEquals(60.0, o.winRate, 1e-9)
        assertEquals(200.0, o.bestDay!!.pnl, 1e-9)
        assertEquals(-60.0, o.worstDay!!.pnl, 1e-9)

        val days = Stats.daily(trades, zone)
        assertEquals(today, days.first().date)
        assertEquals(2, days.first().trades)

        val curve = Stats.equityCurve(trades, zone)
        assertEquals(230.0, curve.last().second, 1e-9)
    }
}
