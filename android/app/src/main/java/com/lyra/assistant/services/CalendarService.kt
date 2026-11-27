package com.lyra.assistant.services

import android.Manifest
import android.content.ContentValues
import android.content.Context
import android.content.pm.PackageManager
import android.provider.CalendarContract
import androidx.core.content.ContextCompat
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone

/** Reads and writes the phone's calendars (Google Calendar included, via the system calendar). */
class CalendarService(private val context: Context) {
    private fun allowed(p: String) = ContextCompat.checkSelfPermission(context, p) == PackageManager.PERMISSION_GRANTED
    private val fmt = SimpleDateFormat("EEE d MMM, h:mm a", Locale.getDefault())

    data class Event(val title: String, val start: Long, val end: Long, val allDay: Boolean, val location: String)

    fun events(fromMs: Long, toMs: Long): List<Event> {
        if (!allowed(Manifest.permission.READ_CALENDAR)) error("I need calendar permission. Tap the calendar chip in the HUD to allow it.")
        val uri = CalendarContract.Instances.CONTENT_URI.buildUpon().also {
            android.content.ContentUris.appendId(it, fromMs)
            android.content.ContentUris.appendId(it, toMs)
        }.build()
        val proj = arrayOf(
            CalendarContract.Instances.TITLE, CalendarContract.Instances.BEGIN, CalendarContract.Instances.END,
            CalendarContract.Instances.ALL_DAY, CalendarContract.Instances.EVENT_LOCATION,
        )
        val out = mutableListOf<Event>()
        context.contentResolver.query(uri, proj, null, null, "${CalendarContract.Instances.BEGIN} ASC")?.use { c ->
            while (c.moveToNext()) out += Event(c.getString(0) ?: "(no title)", c.getLong(1), c.getLong(2), c.getInt(3) == 1, c.getString(4) ?: "")
        }
        return out
    }

    fun describe(list: List<Event>) = if (list.isEmpty()) "No events." else list.joinToString("\n") {
        (if (it.allDay) "All day ${SimpleDateFormat("EEE d MMM", Locale.getDefault()).format(Date(it.start))}" else
            "${fmt.format(Date(it.start))} to ${SimpleDateFormat("h:mm a", Locale.getDefault()).format(Date(it.end))}") +
            ": ${it.title}" + (if (it.location.isNotBlank()) " at ${it.location}" else "")
    }

    fun add(title: String, startMs: Long, endMs: Long, location: String): String {
        if (!allowed(Manifest.permission.WRITE_CALENDAR)) error("I need calendar permission to add events.")
        val calId = context.contentResolver.query(
            CalendarContract.Calendars.CONTENT_URI,
            arrayOf(CalendarContract.Calendars._ID, CalendarContract.Calendars.IS_PRIMARY, CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL),
            "${CalendarContract.Calendars.CALENDAR_ACCESS_LEVEL} >= ${CalendarContract.Calendars.CAL_ACCESS_CONTRIBUTOR}", null, null
        )?.use { c ->
            var best: Long? = null
            while (c.moveToNext()) {
                if (best == null) best = c.getLong(0)
                if (c.getInt(1) == 1) { best = c.getLong(0); break }
            }
            best
        } ?: error("No writable calendar found on this phone.")
        val values = ContentValues().apply {
            put(CalendarContract.Events.CALENDAR_ID, calId)
            put(CalendarContract.Events.TITLE, title)
            put(CalendarContract.Events.DTSTART, startMs)
            put(CalendarContract.Events.DTEND, endMs)
            put(CalendarContract.Events.EVENT_LOCATION, location)
            put(CalendarContract.Events.EVENT_TIMEZONE, TimeZone.getDefault().id)
        }
        context.contentResolver.insert(CalendarContract.Events.CONTENT_URI, values)
        return "Added \"$title\" on ${fmt.format(Date(startMs))}."
    }
}
