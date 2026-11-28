package com.goldsignal.app.core

import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalTime
import java.time.ZoneId

/**
 * London and New York trading sessions, in each city's own clock so daylight saving is handled
 * (the UK and US switch on different dates). Gold is most liquid from the London open to the
 * New York close; outside that, moves are thinner and breakouts fail more often.
 */
object Sessions {
    private val LONDON: ZoneId = ZoneId.of("Europe/London")
    private val NEW_YORK: ZoneId = ZoneId.of("America/New_York")
    private val OPEN: LocalTime = LocalTime.of(8, 0)
    private val CLOSE: LocalTime = LocalTime.of(17, 0)

    private fun inSession(nowMillis: Long, zone: ZoneId): Boolean {
        val t = Instant.ofEpochMilli(nowMillis).atZone(zone)
        if (t.dayOfWeek == DayOfWeek.SATURDAY || t.dayOfWeek == DayOfWeek.SUNDAY) return false
        val time = t.toLocalTime()
        return !time.isBefore(OPEN) && time.isBefore(CLOSE)
    }

    /** Names of the sessions open right now: "London", "New York", both, or none. */
    fun active(nowMillis: Long): List<String> = buildList {
        if (inSession(nowMillis, LONDON)) add("London")
        if (inSession(nowMillis, NEW_YORK)) add("New York")
    }

    fun isOpen(nowMillis: Long): Boolean = active(nowMillis).isNotEmpty()

    /** When the next session opens (to the minute), or [nowMillis] if one is open already. */
    fun nextOpen(nowMillis: Long): Long {
        if (isOpen(nowMillis)) return nowMillis
        val minute = 60_000L
        var t = nowMillis - nowMillis % minute + minute
        // At most ~3.5 days away (Friday close to Monday open); step 15 minutes, then refine.
        while (!isOpen(t)) t += 15 * minute
        while (isOpen(t - minute)) t -= minute
        return t
    }
}
