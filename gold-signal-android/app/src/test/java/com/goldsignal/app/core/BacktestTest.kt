package com.goldsignal.app.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.ZoneOffset
import java.time.ZonedDateTime
import kotlin.math.sin

class BacktestTest {
    // Buy at 2000, risk $10: SL 1990, TP1 2010 (1R), TP2 2020 (2R).
    private val buy = Signal(
        action = Action.BUY, confidence = 70, score = 5, maxScore = 7, price = 2000.0,
        stopLoss = 1990.0, takeProfit1 = 2010.0, takeProfit2 = 2020.0, atr = 6.67, rsi = 60.0,
        h1Trend = Action.BUY, reasons = emptyList(), warnings = emptyList(), candleTime = 0,
    )

    private fun bars(vararg hl: Pair<Double, Double>): List<Candle> =
        listOf(Candle(0, 2000.0, 2000.0, 2000.0, 2000.0)) +
            hl.mapIndexed { i, (h, l) -> Candle((i + 1).toLong(), (h + l) / 2, h, l, (h + l) / 2) }

    private fun sim(c: List<Candle>, spread: Double = 0.0) = Backtest.simulate(c, 0, buy, spread, 48).first

    @Test fun stopFirstLosesOneR() {
        val t = sim(bars(2005.0 to 1995.0, 2003.0 to 1989.0))
        assertEquals(Outcome.STOP, t.outcome)
        assertEquals(-1.0, t.r, 1e-9)
        assertFalse(t.hitTp1)
    }

    @Test fun tp1ThenBreakevenBanksHalf() {
        val t = sim(bars(2011.0 to 2001.0, 2005.0 to 1999.0))
        assertEquals(Outcome.BREAKEVEN, t.outcome)
        assertEquals(0.5, t.r, 1e-9)
        assertTrue(t.hitTp1)
    }

    @Test fun fullTargetIsOnePointFiveR() {
        val t = sim(bars(2011.0 to 2001.0, 2021.0 to 2008.0))
        assertEquals(Outcome.TARGET, t.outcome)
        assertEquals(1.5, t.r, 1e-9)
    }

    @Test fun sameCandleStopAndTargetAssumesStop() {
        val t = sim(bars(2015.0 to 1985.0))
        assertEquals(Outcome.STOP, t.outcome)
    }

    @Test fun spreadIsCharged() {
        val t = sim(bars(2005.0 to 1989.0), spread = 0.5)
        assertEquals(-1.05, t.r, 1e-9)
    }

    @Test fun timeoutClosesAtMarket() {
        val c = bars(*Array(60) { 2004.0 to 1996.0 })
        val t = sim(c)
        assertEquals(Outcome.TIMEOUT, t.outcome)
        assertEquals(0.0, t.r, 1e-9)
    }

    @Test fun replayFindsWinningTradesInATrendAndStats() {
        val end = ZonedDateTime.of(2026, 11, 25, 20, 0, 0, 0, ZoneOffset.UTC).toInstant().toEpochMilli()
        val m15Ms = 15 * 60 * 1000L
        val h1Ms = 60 * 60 * 1000L
        fun series(n: Int, step: Long, drift: Double, wave: Double, per: Double) = List(n) { i ->
            val c = 2600.0 + i * drift + sin(i / per) * wave
            val o = c - drift
            Candle(end - (n - 1 - i) * step, o, maxOf(o, c) + 1.5, minOf(o, c) - 1.5, c)
        }
        // 15M covers the last 10 days; 1H covers 30 days, so the 1H trend is established.
        val m15 = series(960, m15Ms, 0.08, 5.0, 4.0)
        val h1 = series(720, h1Ms, 0.32, 1.0, 3.0)
        val res = Backtest.run(m15, h1, spread = 0.0)
        assertTrue("expected trades", res.count > 0)
        assertTrue(res.trades.all { it.direction == Action.BUY })
        assertTrue("uptrend should be profitable, got ${res.totalR}", res.totalR > 0)
        // Trades never overlap.
        res.trades.zipWithNext().forEach { (a, b) -> assertTrue(b.entryTime > a.exitTime - 1) }
        assertEquals(res.equity.last(), res.totalR, 1e-9)
    }
}
