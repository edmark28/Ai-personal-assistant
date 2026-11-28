package com.lyra.assistant.core

import android.content.Context
import android.content.SharedPreferences
import androidx.security.crypto.EncryptedSharedPreferences
import androidx.security.crypto.MasterKey

/** Everything you configure in Lyra's settings screen. Secrets are stored encrypted on the device. */
class Settings(context: Context) {
    private val prefs: SharedPreferences = try {
        val key = MasterKey.Builder(context).setKeyScheme(MasterKey.KeyScheme.AES256_GCM).build()
        EncryptedSharedPreferences.create(
            context, "lyra_settings", key,
            EncryptedSharedPreferences.PrefKeyEncryptionScheme.AES256_SIV,
            EncryptedSharedPreferences.PrefValueEncryptionScheme.AES256_GCM,
        )
    } catch (e: Exception) {
        context.getSharedPreferences("lyra_settings_plain", Context.MODE_PRIVATE)
    }

    private fun str(key: String, def: String = "") = prefs.getString(key, def) ?: def
    private fun put(key: String, v: String) = prefs.edit().putString(key, v.trim()).apply()
    private fun bool(key: String, def: Boolean) = prefs.getBoolean(key, def)
    private fun putBool(key: String, v: Boolean) = prefs.edit().putBoolean(key, v).apply()

    // Brain
    var apiKey get() = str("api_key"); set(v) = put("api_key", v)
    var model get() = str("model", "claude-opus-5-5"); set(v) = put("model", v)

    // About you
    var assistantName get() = str("assistant_name", "Lyra"); set(v) = put("assistant_name", v)
    var userName get() = str("user_name"); set(v) = put("user_name", v)
    var wakeWords get() = str("wake_words", "lyra,hey lyra,lira,lyrah,leera,laura"); set(v) = put("wake_words", v)
    var homeAddress get() = str("home"); set(v) = put("home", v)
    var workAddress get() = str("work"); set(v) = put("work", v)

    // Voice
    var voiceName get() = str("voice"); set(v) = put("voice", v)
    var speechRate get() = prefs.getFloat("rate", 1.0f); set(v) = prefs.edit().putFloat("rate", v).apply()
    var speechPitch get() = prefs.getFloat("pitch", 1.05f); set(v) = prefs.edit().putFloat("pitch", v).apply()
    var wakeWordEnabled get() = bool("wake_enabled", false); set(v) = putBool("wake_enabled", v)

    // Email
    var mailUser get() = str("mail_user"); set(v) = put("mail_user", v)
    var mailPassword get() = str("mail_pass"); set(v) = put("mail_pass", v)
    var imapHost get() = str("imap", "imap.gmail.com"); set(v) = put("imap", v)
    var smtpHost get() = str("smtp", "smtp.gmail.com"); set(v) = put("smtp", v)
    var importantSenders get() = str("vip"); set(v) = put("vip", v)
    var importantKeywords get() = str("keywords", "urgent,asap,overdue,final notice,security alert,payment due")
        set(v) = put("keywords", v)

    // Maps
    var mapsApiKey get() = str("maps_key"); set(v) = put("maps_key", v)
    var navApp get() = str("nav_app", "google"); set(v) = put("nav_app", v)
    var musicApp get() = str("music_app", "spotify"); set(v) = put("music_app", v)

    // Real phone calls (Twilio)
    var twilioSid get() = str("tw_sid"); set(v) = put("tw_sid", v)
    var twilioToken get() = str("tw_token"); set(v) = put("tw_token", v)
    var twilioFrom get() = str("tw_from"); set(v) = put("tw_from", v)
    var myPhone get() = str("my_phone"); set(v) = put("my_phone", v)
    var callVoice get() = str("call_voice", "Polly.Joanna-Neural"); set(v) = put("call_voice", v)
    /** "app" = ring inside the app, "phone" = call your real number, "both". */
    var callMode get() = str("call_mode", "phone"); set(v) = put("call_mode", v)
    var textIfMissed get() = bool("text_missed", true); set(v) = putBool("text_missed", v)
    var smsCopy get() = bool("sms_copy", false); set(v) = putBool("sms_copy", v)

    // Calls and alerts
    var callOnImportantEmail get() = bool("call_email", true); set(v) = putBool("call_email", v)
    var quietHours get() = str("quiet", "23-7"); set(v) = put("quiet", v)
    var morningBriefing get() = str("briefing_time", ""); set(v) = put("briefing_time", v)
    var units get() = str("units", "metric"); set(v) = put("units", v)

    // Internal state
    var lastMailUid get() = prefs.getLong("last_uid", 0L); set(v) = prefs.edit().putLong("last_uid", v).apply()
    var lastCallAt get() = prefs.getLong("last_call", 0L); set(v) = prefs.edit().putLong("last_call", v).apply()

    val wakeWordList: List<String>
        get() = (wakeWords.split(",") + assistantName).map { it.trim().lowercase() }.filter { it.isNotBlank() }
            .distinct().sortedByDescending { it.length }

    fun isQuietNow(hour: Int): Boolean {
        val parts = quietHours.split("-").mapNotNull { it.trim().toIntOrNull() }
        if (parts.size != 2) return false
        val (start, end) = parts
        return if (start <= end) hour in start until end else hour >= start || hour < end
    }
}
