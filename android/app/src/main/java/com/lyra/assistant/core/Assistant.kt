package com.lyra.assistant.core

import android.annotation.SuppressLint
import android.content.Context
import android.media.AudioManager
import android.media.ToneGenerator
import android.os.Handler
import android.os.Looper
import android.speech.SpeechRecognizer
import com.lyra.assistant.services.CalendarService
import com.lyra.assistant.services.DeviceControl
import com.lyra.assistant.services.LocationService
import com.lyra.assistant.services.Mail
import com.lyra.assistant.services.Memory
import com.lyra.assistant.services.Navigation
import com.lyra.assistant.services.Tasks
import com.lyra.assistant.services.Twilio
import com.lyra.assistant.services.Weather
import com.lyra.assistant.voice.Listener
import com.lyra.assistant.voice.Speaker
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

enum class Mode { IDLE, LISTENING, THINKING, SPEAKING }

data class HudInfo(
    val place: String = "Locating…",
    val temp: String = "--",
    val weather: String = "",
    val weatherIcon: String = "☁",
    val unread: Int? = null,
    val nextTask: String = "",
    val nextEvent: String = "",
)

data class Line(val fromUser: Boolean, val text: String)

/** The coordinator: listens, thinks with Claude, talks back, and keeps the HUD state. */
@SuppressLint("StaticFieldLeak")
object Assistant {
    lateinit var app: Context
    lateinit var settings: Settings
    lateinit var speaker: Speaker
    lateinit var location: LocationService
    lateinit var nav: Navigation
    lateinit var mail: Mail
    lateinit var device: DeviceControl
    lateinit var calendar: CalendarService
    lateinit var tasks: Tasks
    lateinit var memory: Memory
    lateinit var twilio: Twilio
    lateinit var brain: Brain

    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val main = Handler(Looper.getMainLooper())

    val mode = MutableStateFlow(Mode.IDLE)
    val partial = MutableStateFlow("")
    val level = MutableStateFlow(0f)
    val transcript = MutableStateFlow(listOf<Line>())
    val hud = MutableStateFlow(HudInfo())
    val wakeListening = MutableStateFlow(false)
    val driveMode = MutableStateFlow(false)
    val speedKmh = MutableStateFlow<Float?>(null)

    // Set by the wake-word service while it runs.
    @Volatile var pauseWake: () -> Unit = {}
    @Volatile var resumeWake: () -> Unit = {}

    private var listener: Listener? = null
    private var thinking: Job? = null
    private var followUp = false

    fun init(context: Context) {
        app = context.applicationContext
        settings = Settings(app)
        speaker = Speaker(app, settings)
        location = LocationService(app)
        nav = Navigation(app, location)
        mail = Mail(settings)
        device = DeviceControl(app)
        calendar = CalendarService(app)
        tasks = Tasks(app)
        memory = Memory(app)
        twilio = Twilio(settings)
        brain = Brain(this)
        speaker.onStart = { mode.value = Mode.SPEAKING }
        speaker.onDone = { main.post { afterSpeaking() } }
    }

    // ---------------- Listening ----------------

    /** Push-to-talk pressed (or her name was heard on its own). */
    fun startListening(chime: Boolean = false) = main.post {
        speaker.stop()
        thinking?.cancel()
        pauseWake()
        if (chime) beep()
        val l = listener ?: Listener(app).also { listener = it }
        if (!l.available()) { say("Speech recognition isn't available on this phone. Install the Google app to enable it."); return@post }
        mode.value = Mode.LISTENING
        partial.value = ""
        l.start(object : Listener.Callbacks {
            override fun onPartial(text: String) { partial.value = text }
            override fun onRms(db: Float) { level.value = ((db + 2f) / 12f).coerceIn(0f, 1f) }
            override fun onResult(alternatives: List<String>) {
                level.value = 0f
                val text = alternatives.firstOrNull().orEmpty().trim()
                // If they started with her name anyway, drop it.
                val cleaned = extractCommand(text)?.takeIf { it.isNotBlank() } ?: text
                if (cleaned.isBlank()) idle() else handle(cleaned)
            }
            override fun onError(code: Int) {
                level.value = 0f
                if (code == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) say("I need microphone permission to hear you.")
                else idle()
            }
        }, longPause = true)
    }

    /** Push-to-talk released. */
    fun stopListening() = main.post { if (mode.value == Mode.LISTENING) listener?.stop() }

    fun wakeAndListen() = startListening(chime = true)

    private fun beep() = try {
        ToneGenerator(AudioManager.STREAM_MUSIC, 60).startTone(ToneGenerator.TONE_PROP_ACK, 150)
    } catch (_: Exception) { false }

    /** Returns the command after her name, "" if only her name was said, or null if she wasn't addressed. */
    fun extractCommand(heard: String): String? {
        val t = heard.lowercase().trim()
        for (w in settings.wakeWordList) {
            val idx = Regex("\\b${Regex.escape(w)}\\b").find(t) ?: continue
            if (idx.range.first > 12) continue // name must come near the start
            return heard.trim().substring(idx.range.last + 1).trim().trimStart(',', '.', '!', '?', ' ')
        }
        return null
    }

    // ---------------- Thinking & talking ----------------

    fun handle(text: String) {
        addLine(Line(true, text))
        partial.value = ""
        val t = text.lowercase().trim().trimEnd('.', '!')
        if (t in setOf("stop", "cancel", "never mind", "nevermind", "shut up", "be quiet", "that's all", "thanks", "thank you")) {
            speaker.stop()
            if (t.startsWith("thank")) say("Anytime.") else idle()
            return
        }
        mode.value = Mode.THINKING
        thinking = scope.launch {
            val reply = try { brain.chat(text) } catch (e: Exception) { "Sorry, something went wrong: ${e.message}" }
            say(reply)
            refreshHud()
        }
    }

    fun say(text: String) {
        if (text.isBlank()) { idle(); return }
        addLine(Line(false, text))
        followUp = text.trim().endsWith("?")
        mode.value = Mode.SPEAKING
        pauseWake()
        speaker.speak(text)
    }

    private fun afterSpeaking() {
        if (mode.value != Mode.SPEAKING) return
        // Keep the conversation going hands-free when she asked you something.
        if (followUp && (wakeListening.value || driveMode.value)) { followUp = false; startListening(); return }
        idle()
    }

    fun stopAll() {
        speaker.stop()
        thinking?.cancel()
        main.post { listener?.cancel() }
        idle()
    }

    private fun idle() {
        mode.value = Mode.IDLE
        partial.value = ""
        level.value = 0f
        resumeWake()
    }

    private fun addLine(l: Line) { transcript.value = (transcript.value + l).takeLast(30) }

    // ---------------- HUD data ----------------

    /** Cheap GPS-only refresh for the drive-mode speedometer. */
    suspend fun updateSpeed() {
        val loc = withContext(Dispatchers.IO) { location.current() } ?: return
        speedKmh.value = if (loc.hasSpeed()) loc.speed * 3.6f else 0f
    }

    fun refreshHud() = scope.launch(Dispatchers.IO) {
        val loc = location.current()
        if (loc != null) {
            try {
                val place = location.describe(loc.latitude, loc.longitude).split(",").take(2).joinToString(",")
                val w = Weather.fetch(loc.latitude, loc.longitude, settings.units == "imperial", 1).getJSONObject("current")
                val code = w.optInt("weather_code")
                hud.value = hud.value.copy(
                    place = place, temp = "${Math.round(w.optDouble("temperature_2m"))}°",
                    weather = Weather.describe(code), weatherIcon = Weather.icon(code),
                )
            } catch (_: Exception) { }
        } else if (!location.hasPermission()) hud.value = hud.value.copy(place = "Location off")
        val next = tasks.open().firstOrNull()
        hud.value = hud.value.copy(nextTask = next?.title.orEmpty())
        try {
            val now = System.currentTimeMillis()
            val ev = calendar.events(now, now + 24 * 3600_000L).firstOrNull { it.end > now }
            hud.value = hud.value.copy(nextEvent = ev?.let {
                java.text.SimpleDateFormat("h:mm a", java.util.Locale.getDefault()).format(java.util.Date(it.start)) + " " + it.title
            }.orEmpty())
        } catch (_: Exception) { }
        if (mail.configured) try {
            hud.value = hud.value.copy(unread = withContext(Dispatchers.IO) { mail.recent(1, true).first })
        } catch (_: Exception) { }
    }
}
