package com.goldsignal.app.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.ZoneOffset
import java.time.ZonedDateTime
import kotlin.math.sin

class SessionsTest {
    private fun utc(y: Int, mo: Int, d: Int, h: Int, mi: Int = 0) =
        ZonedDateTime.of(y, mo, d, h, mi, 0, 0, ZoneOffset.UTC).toInstant().toEpochMilli()

    @Test fun winterHours() {
        // Wed 25 Nov 2026: London = UTC, New York = UTC-5. Window 08:00–22:00 UTC.
        assertFalse(Sessions.isOpen(utc(2026, 11, 25, 7, 30)))
        assertEquals(listOf("London"), Sessions.active(utc(2026, 11, 25, 8, 30)))
        assertEquals(listOf("London", "New York"), Sessions.active(utc(2026, 11, 25, 14, 0)))
        assertEquals(listOf("New York"), Sessions.active(utc(2026, 11, 25, 21, 30)))
        assertFalse(Sessions.isOpen(utc(2026, 11, 25, 22, 30)))
    }

    @Test fun summerHoursShiftWithDaylightSaving() {
        // Wed 15 Jul 2026: London = UTC+1, New York = UTC-4. Window 07:00–21:00 UTC.
        assertTrue(Sessions.isOpen(utc(2026, 7, 15, 7, 30)))
        assertTrue(Sessions.isOpen(utc(2026, 7, 15, 20, 30)))
        assertFalse(Sessions.isOpen(utc(2026, 7, 15, 21, 30)))
    }

    @Test fun weekendClosedAndNextOpenIsMondayLondon() {
        val sat = utc(2026, 11, 28, 12)
        assertFalse(Sessions.isOpen(sat))
        assertEquals(utc(2026, 11, 30, 8, 0), Sessions.nextOpen(sat))
        assertEquals(utc(2026, 11, 26, 8, 0), Sessions.nextOpen(utc(2026, 11, 26, 3, 17)))
    }

    @Test fun filterTurnsOffHoursSignalIntoWait() {
        // Same clean uptrend as SignalEngineTest, but ending at 03:00 UTC (Asian session).
        val now = utc(2026, 11, 25, 3)
        fun series(n: Int, step: Long, drift: Double, wave: Double, per: Double) = List(n) { i ->
            val c = 2600.0 + i * drift + sin(i / per) * wave
            val o = c - drift
            Candle(now - (n - 1 - i) * step, o, maxOf(o, c) + 1.5, minOf(o, c) - 1.5, c)
        }
        val m15 = series(201, 900_000, 0.3, 5.0, 4.0)
        val h1 = series(300, 3_600_000, 0.8, 1.0, 3.0)
        val off = SignalEngine.analyze(m15, h1, now, sessionOnly = false)
        assertEquals(Action.BUY, off.action) // allowed, just lower confidence
        val on = SignalEngine.analyze(m15, h1, now, sessionOnly = true)
        assertEquals(Action.WAIT, on.action)
        assertTrue(on.warnings.any { it.contains("outside London/New York") })
    }
}
