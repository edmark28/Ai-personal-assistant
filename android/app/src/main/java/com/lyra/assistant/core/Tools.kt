package com.lyra.assistant.core

import com.anthropic.core.JsonValue
import com.anthropic.models.beta.messages.BetaTool
import com.lyra.assistant.alerts.Scheduler
import com.lyra.assistant.services.Weather
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime
import java.time.ZoneId
import java.time.format.DateTimeFormatter

/** The tools Claude can call, and what each one does on the phone. */
class Tools(private val a: Assistant) {

    private class Spec(val name: String, val desc: String, val props: Map<String, Map<String, Any>>, val required: List<String>)

    private fun str(desc: String) = mapOf("type" to "string", "description" to desc)
    private fun int(desc: String) = mapOf("type" to "integer", "description" to desc)
    private fun bool(desc: String) = mapOf("type" to "boolean", "description" to desc)
    private fun enum(desc: String, vararg v: String) = mapOf("type" to "string", "enum" to v.toList(), "description" to desc)

    private val specs = listOf(
        Spec("get_location", "The user's current location (address and coordinates).", emptyMap(), emptyList()),
        Spec("get_weather", "Current weather and forecast. Defaults to the user's location.", mapOf(
            "place" to str("Optional city or place; omit for current location"),
            "days" to int("Forecast days, 1-7 (default 3)")), emptyList()),
        Spec("route_info", "Live-traffic routes from the user's current location to a destination, fastest first, with delays. Use for 'how's traffic to X', 'fastest way to X', 'how long to get home'.", mapOf(
            "destination" to str("Place name, address, or 'home' / 'work'"),
            "mode" to enum("Travel mode", "drive", "two_wheeler", "walk", "bike", "transit")), listOf("destination")),
        Spec("start_navigation", "Start turn-by-turn voice navigation to a destination in Google Maps (or Waze). Picks the fastest route with traffic.", mapOf(
            "destination" to str("Place name, address, or 'home' / 'work'"),
            "mode" to enum("Travel mode", "drive", "two_wheeler", "walk", "bike"),
            "app" to enum("Navigation app; omit for the user's default", "google", "waze")), listOf("destination")),
        Spec("set_drive_mode", "Turn driving mode on or off (big speed readout, hands-free follow-ups, extra brief replies).", mapOf(
            "on" to bool("true to turn on")), listOf("on")),
        Spec("check_email", "List recent emails in the inbox (unread by default) with uid, sender, subject.", mapOf(
            "unread_only" to bool("Only unread (default true)"),
            "limit" to int("Max emails (default 8)")), emptyList()),
        Spec("read_email", "Read the full text of one email by uid.", mapOf("uid" to int("Email uid from check_email/search_email")), listOf("uid")),
        Spec("search_email", "Search recent email by sender name/address or subject words.", mapOf("query" to str("Sender or subject text")), listOf("query")),
        Spec("send_email", "Send an email. Only call after the user has confirmed recipient, subject and wording.", mapOf(
            "to" to str("Recipient email address"), "subject" to str("Subject"), "body" to str("Plain-text body")), listOf("to", "subject", "body")),
        Spec("play_music", "Play music by search in the user's music app (Spotify, YouTube Music...).", mapOf(
            "query" to str("Song, artist, album, playlist or mood, e.g. 'lofi beats'"),
            "kind" to enum("What the query is", "any", "song", "artist", "album", "playlist"),
            "app" to enum("Music app; omit for the user's default", "spotify", "youtube music", "youtube", "apple music", "deezer", "amazon music")), listOf("query")),
        Spec("media_control", "Control whatever is playing.", mapOf(
            "action" to enum("Action", "play", "pause", "toggle", "next", "previous", "stop")), listOf("action")),
        Spec("set_volume", "Set media volume to a percent or nudge it.", mapOf(
            "percent" to int("0-100"), "change" to enum("Relative change", "up", "down", "mute", "unmute")), emptyList()),
        Spec("open_app", "Open any installed app by name (e.g. 'Grab', 'camera', 'GCash', 'Messenger', 'settings').", mapOf(
            "name" to str("App name as the user said it")), listOf("name")),
        Spec("list_apps", "List installed apps, optionally filtered.", mapOf("filter" to str("Optional text to filter by")), emptyList()),
        Spec("call_contact", "Phone a contact or number. Confirm with the user first.", mapOf("who" to str("Contact name or phone number")), listOf("who")),
        Spec("send_text", "Prepare an SMS to a contact (the user taps send). Confirm wording first.", mapOf(
            "who" to str("Contact name or number"), "message" to str("Message text")), listOf("who", "message")),
        Spec("set_alarm", "Set an alarm in the clock app.", mapOf(
            "time" to str("24h time HH:MM"), "label" to str("Label")), listOf("time")),
        Spec("set_timer", "Start a countdown timer.", mapOf(
            "seconds" to int("Length in seconds"), "label" to str("Label")), listOf("seconds")),
        Spec("calendar_events", "Events from the phone's calendars.", mapOf(
            "start_date" to str("YYYY-MM-DD, default today"), "days" to int("How many days (default 1)")), emptyList()),
        Spec("add_calendar_event", "Add an event to the phone's primary calendar.", mapOf(
            "title" to str("Title"), "start" to str("Local start YYYY-MM-DDTHH:MM"),
            "end" to str("Local end YYYY-MM-DDTHH:MM (default 1 hour later)"), "location" to str("Optional location")), listOf("title", "start")),
        Spec("add_task", "Add a to-do / reminder. With a due time she reminds the user then; priority high or call_me=true makes her ring the user's phone like a call.", mapOf(
            "title" to str("What to do"), "due" to str("Optional local due time YYYY-MM-DDTHH:MM"),
            "priority" to enum("Priority", "low", "normal", "high"), "call_me" to bool("Ring the user like a phone call when due"),
            "notes" to str("Optional notes")), listOf("title")),
        Spec("list_tasks", "List open tasks with due times (overdue flagged).", mapOf("include_done" to bool("Include completed")), emptyList()),
        Spec("complete_task", "Mark a task done.", mapOf("task" to str("Task title words or id")), listOf("task")),
        Spec("delete_task", "Delete a task.", mapOf("task" to str("Task title words or id")), listOf("task")),
        Spec("call_me", "Call the user's phone (their real number via Twilio when set up, otherwise an in-app call) and say a message, now or later (e.g. 'call me in 20 minutes to remind me to leave').", mapOf(
            "message" to str("What to say when the user answers"),
            "in_minutes" to int("Minutes from now"), "at" to str("Or a local time YYYY-MM-DDTHH:MM")), listOf("message")),
        Spec("text_me", "Send a text message (SMS) to the user's own phone number, e.g. an address, a list or a note to keep.", mapOf(
            "message" to str("The text")), listOf("message")),
        Spec("battery_status", "Phone battery level and charging state.", emptyMap(), emptyList()),
        Spec("remember", "Save a lasting fact about the user (preferences, people, dates).", mapOf("fact" to str("The fact")), listOf("fact")),
        Spec("forget", "Forget saved facts that contain the given text.", mapOf("query" to str("Text to match")), listOf("query")),
    )

    fun definitions(): List<BetaTool> = specs.map { s ->
        val props = BetaTool.InputSchema.Properties.builder()
        s.props.forEach { (k, v) -> props.putAdditionalProperty(k, JsonValue.from(v)) }
        BetaTool.builder().name(s.name).description(s.desc)
            .inputSchema(BetaTool.InputSchema.builder().properties(props.build()).required(s.required).build())
            .build()
    }

    private val zone get() = ZoneId.systemDefault()
    private fun parseLocal(s: String): Long {
        val t = s.trim().replace(" ", "T")
        val dt = try { LocalDateTime.parse(t) } catch (e: Exception) {
            try { LocalDateTime.parse(t, DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm")) } catch (e2: Exception) {
                LocalDate.parse(t.take(10)).atTime(9, 0)
            }
        }
        return dt.atZone(zone).toInstant().toEpochMilli()
    }

    private fun JSONObject.s(k: String) = optString(k, "").takeIf { has(k) && !isNull(k) }.orEmpty()

    suspend fun run(name: String, i: JSONObject): String = when (name) {
        "get_location" -> {
            val l = a.location.current() ?: error("Location unavailable. Turn on location and allow Lyra to use it.")
            "${a.location.describe(l.latitude, l.longitude)} (lat ${l.latitude}, lon ${l.longitude}, accuracy ${l.accuracy.toInt()} m" +
                (if (l.hasSpeed()) ", moving at ${(l.speed * 3.6).toInt()} km/h" else "") + ")"
        }
        "get_weather" -> {
            val imperial = a.settings.units == "imperial"
            val place = i.s("place")
            if (place.isNotBlank()) {
                val p = a.location.geocode(place, a.location.last) ?: error("Couldn't find $place.")
                "Weather for ${p.label}:\n" + Weather.summary(p.lat, p.lon, imperial, i.optInt("days", 3))
            } else {
                val l = a.location.current() ?: error("Location unavailable; ask which city.")
                Weather.summary(l.latitude, l.longitude, imperial, i.optInt("days", 3))
            }
        }
        "route_info" -> {
            val l = a.location.current() ?: error("Location unavailable.")
            val dest = i.s("destination")
            val p = a.nav.resolve(dest, a.settings.homeAddress, a.settings.workAddress, l)
                ?: error(if (dest.lowercase() in listOf("home", "work")) "The user's $dest address isn't saved in settings." else "Couldn't find $dest.")
            a.nav.routeInfo(l, p, i.s("mode").ifBlank { "drive" }, a.settings.mapsApiKey)
        }
        "start_navigation" -> {
            val dest = i.s("destination")
            val p = a.nav.resolve(dest, a.settings.homeAddress, a.settings.workAddress, a.location.current())
            if (p == null && dest.lowercase() in listOf("home", "work")) error("The user's $dest address isn't saved in settings.")
            a.driveMode.value = true
            withContext(Dispatchers.Main) { a.nav.startNavigation(p, dest, i.s("mode").ifBlank { "drive" }, i.s("app").ifBlank { a.settings.navApp }) } +
                " Drive mode is on."
        }
        "set_drive_mode" -> { a.driveMode.value = i.optBoolean("on"); "Drive mode ${if (a.driveMode.value) "on" else "off"}." }
        "check_email" -> {
            val (unread, list) = a.mail.recent(i.optInt("limit", 8), i.optBoolean("unread_only", true))
            "Unread in inbox: $unread\n" + list.joinToString("\n") { "uid ${it.uid} | ${it.fromName} <${it.from}> | ${it.subject} | ${it.date}" }
        }
        "read_email" -> a.mail.read(i.getLong("uid"))?.let { "From: ${it.fromName} <${it.from}>\nSubject: ${it.subject}\nDate: ${it.date}\n\n${it.snippet}" }
            ?: "Email not found."
        "search_email" -> a.mail.search(i.s("query")).joinToString("\n") { "uid ${it.uid} | ${it.fromName} <${it.from}> | ${it.subject} | ${it.date}" }
            .ifBlank { "No matching emails in the recent inbox." }
        "send_email" -> { a.mail.send(i.s("to"), i.s("subject"), i.s("body")); "Sent." }
        "play_music" -> withContext(Dispatchers.Main) { a.device.playMusic(i.s("query"), i.s("app").ifBlank { a.settings.musicApp }, i.s("kind")) }
        "media_control" -> a.device.mediaKey(i.s("action"))
        "set_volume" -> a.device.setVolume(if (i.has("percent")) i.optInt("percent") else null, i.s("change").ifBlank { null })
        "open_app" -> withContext(Dispatchers.Main) { a.device.openApp(i.s("name")) }
        "list_apps" -> a.device.installedApps().filter { i.s("filter").isBlank() || it.label.contains(i.s("filter"), true) }
            .joinToString(", ") { it.label }
        "call_contact" -> withContext(Dispatchers.Main) { a.device.call(i.s("who")) }
        "send_text" -> withContext(Dispatchers.Main) { a.device.text(i.s("who"), i.s("message")) }
        "set_alarm" -> {
            val t = LocalTime.parse(i.s("time").padStart(5, '0'))
            withContext(Dispatchers.Main) { a.device.setAlarm(t.hour, t.minute, i.s("label").ifBlank { a.settings.assistantName }) }
        }
        "set_timer" -> withContext(Dispatchers.Main) { a.device.setTimer(i.getInt("seconds"), i.s("label")) }
        "calendar_events" -> {
            val start = i.s("start_date").ifBlank { LocalDate.now().toString() }
            val from = LocalDate.parse(start).atStartOfDay(zone).toInstant().toEpochMilli()
            val to = from + i.optInt("days", 1).coerceIn(1, 31) * 86_400_000L
            a.calendar.describe(a.calendar.events(from, to))
        }
        "add_calendar_event" -> {
            val start = parseLocal(i.s("start"))
            val end = i.s("end").takeIf { it.isNotBlank() }?.let { parseLocal(it) } ?: (start + 3600_000)
            a.calendar.add(i.s("title"), start, end, i.s("location"))
        }
        "add_task" -> {
            val due = i.s("due").takeIf { it.isNotBlank() }?.let { parseLocal(it) }
            val t = a.tasks.add(i.s("title"), due, i.s("priority").ifBlank { "normal" }, i.optBoolean("call_me"), i.s("notes"))
            "Added task ${t.id}" + (if (due != null) (if (t.callMe) ", I'll call the user when it's due" else ", with a reminder when due") else "") + "."
        }
        "list_tasks" -> a.tasks.describe(if (i.optBoolean("include_done")) a.tasks.all() else a.tasks.open())
        "complete_task" -> a.tasks.match(i.s("task"))?.let { a.tasks.complete(it.id); "Completed: ${it.title}" } ?: "No matching open task."
        "delete_task" -> a.tasks.match(i.s("task"))?.let { a.tasks.delete(it.id); "Deleted: ${it.title}" } ?: "No matching task."
        "call_me" -> {
            val at = when {
                i.has("in_minutes") -> System.currentTimeMillis() + i.getInt("in_minutes") * 60_000L
                i.s("at").isNotBlank() -> parseLocal(i.s("at"))
                else -> System.currentTimeMillis() + 5_000
            }
            Scheduler.scheduleCall(a.app, at, i.s("message"))
            (if (a.twilio.configured && a.settings.callMode != "app") "I'll phone the user's number" else "I'll ring the user in the app") + " at ${java.text.SimpleDateFormat("h:mm a", java.util.Locale.getDefault()).format(java.util.Date(at))}."
        }
        "text_me" -> { a.twilio.text("${a.settings.assistantName}: ${i.s("message")}"); "Texted." }
        "battery_status" -> a.device.battery()
        "remember" -> { a.memory.remember(i.s("fact")); "Saved." }
        "forget" -> "Forgot ${a.memory.forget(i.s("query"))} fact(s)."
        else -> error("Unknown tool $name")
    }.also { if (name in setOf("add_task", "complete_task", "delete_task")) a.refreshHud() }
}
