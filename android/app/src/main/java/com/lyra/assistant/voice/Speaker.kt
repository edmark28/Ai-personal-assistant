package com.lyra.assistant.voice

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.os.Bundle
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import com.lyra.assistant.core.Settings
import java.util.Locale
import java.util.UUID

/**
 * Lyra's voice: Android text-to-speech with a female voice picked automatically
 * (you can choose a different one in settings). Music ducks while she talks.
 */
class Speaker(private val context: Context, private val settings: Settings) {
    private var tts: TextToSpeech? = null
    @Volatile var ready = false
        private set
    var onStart: () -> Unit = {}
    var onDone: () -> Unit = {}
    private val pending = mutableListOf<String>()
    private val audio = context.getSystemService(AudioManager::class.java)
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK)
        .setAudioAttributes(
            AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
        ).build()

    init {
        tts = TextToSpeech(context.applicationContext) { status ->
            if (status == TextToSpeech.SUCCESS) {
                ready = true
                applyVoice()
                synchronized(pending) { pending.toList().also { pending.clear() } }.forEach { speak(it) }
            }
        }
        tts?.setAudioAttributes(
            AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ASSISTANT)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
        )
        tts?.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(id: String?) = onStart()
            override fun onDone(id: String?) {
                if (tts?.isSpeaking != true) { audio.abandonAudioFocusRequest(focus); onDone() }
            }
            @Deprecated("Deprecated in Java")
            override fun onError(id: String?) { audio.abandonAudioFocusRequest(focus); onDone() }
            override fun onStop(id: String?, interrupted: Boolean) { audio.abandonAudioFocusRequest(focus); onDone() }
        })
    }

    /** Female voices, best first. */
    fun femaleVoices(): List<Voice> {
        val all = try { tts?.voices?.toList().orEmpty() } catch (e: Exception) { emptyList() }
        val lang = Locale.getDefault().language
        return all.filter { v -> !v.features.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) && isFemale(v) }
            .sortedWith(compareByDescending<Voice> { it.locale.language == lang }
                .thenByDescending { it.locale == Locale.getDefault() }
                .thenByDescending { it.locale.country == "US" }
                .thenByDescending { !it.isNetworkConnectionRequired }
                .thenByDescending { it.quality })
    }

    fun allVoices(): List<Voice> = try {
        tts?.voices?.filter { !it.features.contains(TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED) }
            ?.sortedBy { it.name }.orEmpty()
    } catch (e: Exception) { emptyList() }

    private fun isFemale(v: Voice): Boolean {
        val n = v.name.lowercase()
        if ("female" in n) return true
        if ("male" in n) return false
        // Google TTS voice codes known to be female
        val googleFemale = listOf("sfg", "tpf", "tpc", "iob", "iog", "cfn", "gba", "rjs", "fis", "tag", "nfh", "esc", "afh")
        if (googleFemale.any { "-x-$it" in n }) return true
        // Samsung: SMTf00 = female, SMTm00 = male
        if (Regex("smtf\\d").containsMatchIn(n)) return true
        return false
    }

    fun applyVoice() {
        val t = tts ?: return
        val wanted = settings.voiceName
        val v = t.voices?.firstOrNull { it.name == wanted } ?: femaleVoices().firstOrNull()
        if (v != null) t.voice = v else t.language = Locale.getDefault()
        t.setSpeechRate(settings.speechRate)
        t.setPitch(settings.speechPitch)
    }

    fun speak(text: String, flush: Boolean = true) {
        val t = tts
        if (t == null || !ready) { synchronized(pending) { pending += text }; return }
        audio.requestAudioFocus(focus)
        val chunks = text.chunked(3500)
        chunks.forEachIndexed { i, c ->
            t.speak(c, if (flush && i == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, Bundle(), UUID.randomUUID().toString())
        }
    }

    fun preview(voice: Voice, text: String) {
        tts?.voice = voice
        speak(text)
    }

    fun stop() { tts?.stop(); audio.abandonAudioFocusRequest(focus) }
    val speaking get() = tts?.isSpeaking == true
    fun shutdown() { tts?.shutdown() }
}
