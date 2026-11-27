package com.lyra.assistant.services

import android.Manifest
import android.app.SearchManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.media.AudioManager
import android.net.Uri
import android.os.BatteryManager
import android.provider.AlarmClock
import android.provider.ContactsContract
import android.provider.MediaStore
import android.view.KeyEvent
import androidx.core.content.ContextCompat

/** Opening apps, music and media keys, phone calls, texts, alarms and timers. */
class DeviceControl(private val context: Context) {
    private val pm: PackageManager = context.packageManager
    private val audio = context.getSystemService(AudioManager::class.java)

    data class AppEntry(val label: String, val pkg: String)

    fun installedApps(): List<AppEntry> {
        val i = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        return pm.queryIntentActivities(i, 0).map {
            AppEntry(it.loadLabel(pm).toString(), it.activityInfo.packageName)
        }.distinctBy { it.pkg }.sortedBy { it.label.lowercase() }
    }

    private fun norm(s: String) = s.lowercase().replace(Regex("[^a-z0-9]"), "")

    fun findApp(name: String): AppEntry? {
        val apps = installedApps()
        val n = norm(name)
        return apps.firstOrNull { norm(it.label) == n }
            ?: apps.firstOrNull { norm(it.label).startsWith(n) }
            ?: apps.firstOrNull { norm(it.label).contains(n) }
            ?: apps.firstOrNull { it.pkg.lowercase().contains(n) }
            ?: apps.minByOrNull { levenshtein(norm(it.label), n) }?.takeIf { levenshtein(norm(it.label), n) <= 2 }
    }

    fun openApp(name: String): String {
        val app = findApp(name) ?: return "I couldn't find an app called $name on your phone."
        val launch = pm.getLaunchIntentForPackage(app.pkg) ?: return "${app.label} can't be opened directly."
        context.startActivity(launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        return "Opened ${app.label}."
    }

    private fun levenshtein(a: String, b: String): Int {
        val d = IntArray(b.length + 1) { it }
        for (i in 1..a.length) {
            var prev = d[0]; d[0] = i
            for (j in 1..b.length) {
                val t = d[j]
                d[j] = minOf(d[j] + 1, d[j - 1] + 1, prev + if (a[i - 1] == b[j - 1]) 0 else 1)
                prev = t
            }
        }
        return d[b.length]
    }

    // ---------- Music ----------
    private val musicPackages = mapOf(
        "spotify" to "com.spotify.music",
        "youtube music" to "com.google.android.apps.youtube.music",
        "youtube" to "com.google.android.youtube",
        "apple music" to "com.apple.android.music",
        "deezer" to "deezer.android.app",
        "amazon music" to "com.amazon.mp3",
    )

    fun playMusic(query: String, preferred: String, kind: String): String {
        val pkg = musicPackages[preferred.lowercase()]?.takeIf { isInstalled(it) }
            ?: musicPackages.values.firstOrNull { isInstalled(it) }
        val intent = Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH).apply {
            putExtra(SearchManager.QUERY, query)
            when (kind) {
                "artist" -> { putExtra(MediaStore.EXTRA_MEDIA_FOCUS, MediaStore.Audio.Artists.ENTRY_CONTENT_TYPE); putExtra(MediaStore.EXTRA_MEDIA_ARTIST, query) }
                "album" -> { putExtra(MediaStore.EXTRA_MEDIA_FOCUS, MediaStore.Audio.Albums.ENTRY_CONTENT_TYPE); putExtra(MediaStore.EXTRA_MEDIA_ALBUM, query) }
                "playlist" -> { putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/playlist"); putExtra("android.intent.extra.playlist", query) }
                "song" -> { putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/audio"); putExtra(MediaStore.EXTRA_MEDIA_TITLE, query) }
            }
            if (pkg != null) setPackage(pkg)
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        return try {
            context.startActivity(intent)
            "Playing \"$query\"" + (pkg?.let { " in ${musicPackages.entries.first { e -> e.value == it }.key}" } ?: "") + "."
        } catch (e: Exception) {
            if (pkg == "com.spotify.music") {
                context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("spotify:search:${Uri.encode(query)}"))
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                "Opened Spotify search for $query."
            } else "No music app that can play by search is installed."
        }
    }

    fun mediaKey(action: String): String {
        val code = when (action) {
            "play" -> KeyEvent.KEYCODE_MEDIA_PLAY
            "pause" -> KeyEvent.KEYCODE_MEDIA_PAUSE
            "toggle" -> KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE
            "next" -> KeyEvent.KEYCODE_MEDIA_NEXT
            "previous" -> KeyEvent.KEYCODE_MEDIA_PREVIOUS
            "stop" -> KeyEvent.KEYCODE_MEDIA_STOP
            else -> return "Unknown media action $action."
        }
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_DOWN, code))
        audio.dispatchMediaKeyEvent(KeyEvent(KeyEvent.ACTION_UP, code))
        return "Done: $action."
    }

    fun setVolume(percent: Int?, change: String?): String {
        val max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        when {
            percent != null -> audio.setStreamVolume(AudioManager.STREAM_MUSIC, (max * percent.coerceIn(0, 100) / 100.0).toInt(), 0)
            change == "up" -> repeat(2) { audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_RAISE, 0) }
            change == "down" -> repeat(2) { audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_LOWER, 0) }
            change == "mute" -> audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_MUTE, 0)
            change == "unmute" -> audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, AudioManager.ADJUST_UNMUTE, 0)
        }
        return "Media volume is now ${audio.getStreamVolume(AudioManager.STREAM_MUSIC) * 100 / max}%."
    }

    fun nowPlayingActive() = audio.isMusicActive

    private fun isInstalled(pkg: String) = try { pm.getPackageInfo(pkg, 0); true } catch (e: Exception) { false }

    // ---------- Contacts, calls, texts ----------
    fun findContact(name: String): Pair<String, String>? {
        if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED) return null
        val uri = ContactsContract.CommonDataKinds.Phone.CONTENT_URI
        val proj = arrayOf(ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER)
        context.contentResolver.query(uri, proj, "${ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME} LIKE ?",
            arrayOf("%$name%"), null)?.use { c ->
            if (c.moveToFirst()) return c.getString(0) to c.getString(1)
        }
        return null
    }

    fun call(nameOrNumber: String): String {
        val (label, number) = if (nameOrNumber.any { it.isDigit() } && nameOrNumber.count { it.isDigit() } >= 3)
            nameOrNumber to nameOrNumber
        else findContact(nameOrNumber) ?: return "I couldn't find $nameOrNumber in your contacts" +
            if (ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) != PackageManager.PERMISSION_GRANTED)
                " (I need contacts permission)." else "."
        val canCall = ContextCompat.checkSelfPermission(context, Manifest.permission.CALL_PHONE) == PackageManager.PERMISSION_GRANTED
        val i = Intent(if (canCall) Intent.ACTION_CALL else Intent.ACTION_DIAL, Uri.parse("tel:${Uri.encode(number)}"))
        context.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        return if (canCall) "Calling $label." else "Opened the dialer for $label, tap call."
    }

    fun text(nameOrNumber: String, message: String): String {
        val (label, number) = if (nameOrNumber.count { it.isDigit() } >= 3) nameOrNumber to nameOrNumber
        else findContact(nameOrNumber) ?: return "I couldn't find $nameOrNumber in your contacts."
        val i = Intent(Intent.ACTION_SENDTO, Uri.parse("smsto:${Uri.encode(number)}")).putExtra("sms_body", message)
        context.startActivity(i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        return "Opened a text to $label with your message ready, just tap send."
    }

    // ---------- Alarms & timers ----------
    fun setAlarm(hour: Int, minute: Int, label: String): String {
        val i = Intent(AlarmClock.ACTION_SET_ALARM).putExtra(AlarmClock.EXTRA_HOUR, hour)
            .putExtra(AlarmClock.EXTRA_MINUTES, minute).putExtra(AlarmClock.EXTRA_MESSAGE, label)
            .putExtra(AlarmClock.EXTRA_SKIP_UI, true).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(i)
        return "Alarm set for %02d:%02d.".format(hour, minute)
    }

    fun setTimer(seconds: Int, label: String): String {
        val i = Intent(AlarmClock.ACTION_SET_TIMER).putExtra(AlarmClock.EXTRA_LENGTH, seconds)
            .putExtra(AlarmClock.EXTRA_MESSAGE, label).putExtra(AlarmClock.EXTRA_SKIP_UI, true)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        context.startActivity(i)
        return "Timer set for ${seconds / 60} min ${seconds % 60} s."
    }

    fun battery(): String {
        val bm = context.getSystemService(BatteryManager::class.java)
        val pct = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
        return "Battery $pct%${if (bm.isCharging) ", charging" else ""}."
    }
}
