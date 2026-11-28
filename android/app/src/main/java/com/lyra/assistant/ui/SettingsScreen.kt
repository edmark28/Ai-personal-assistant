package com.lyra.assistant.ui

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.provider.Settings as AndroidSettings
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CutCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.runtime.rememberCoroutineScope
import com.lyra.assistant.alerts.Scheduler
import com.lyra.assistant.core.Assistant
import com.lyra.assistant.services.Twilio
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

@Composable
fun SettingsScreen(onBack: () -> Unit) {
    val s = Assistant.settings
    val ctx = LocalContext.current
    Column(
        Modifier.fillMaxSize().background(Hud.bg).systemBarsPadding().imePadding()
            .verticalScroll(rememberScrollState()).padding(16.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = {
                Assistant.speaker.applyVoice(); Assistant.brain.reset(); Scheduler.scheduleBriefing(ctx); Assistant.refreshHud(); onBack()
            }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back", tint = Hud.cyan) }
            Text("SETUP", style = Hud.title)
        }

        Section("BRAIN")
        Field("Anthropic API key", s.apiKey, secret = true, hint = "From platform.claude.com, starts with sk-ant-") { s.apiKey = it }
        Choice("Model", s.model, listOf(
            "claude-opus-5-5" to "Opus 5.5: smartest (default)",
            "claude-sonnet-5-5" to "Sonnet 5.5: great, about half the cost",
            "claude-haiku-5-5" to "Haiku 5.5: fastest and cheapest",
        )) { s.model = it }

        Section("ABOUT YOU")
        Field("Your name", s.userName) { s.userName = it }
        Field("Home address", s.homeAddress, hint = "For \"take me home\"") { s.homeAddress = it }
        Field("Work address", s.workAddress) { s.workAddress = it }
        Choice("Units", s.units, listOf("metric" to "Metric (°C, km)", "imperial" to "Imperial (°F, mi)")) { s.units = it }

        Section("HER VOICE & NAME")
        Field("Assistant name", s.assistantName, hint = "Her wake word too") { s.assistantName = it }
        Field("Extra wake words", s.wakeWords, hint = "Comma-separated spellings speech recognition might hear") { s.wakeWords = it }
        VoicePicker()
        Slider2("Speaking speed", s.speechRate, 0.6f, 1.6f) { s.speechRate = it; Assistant.speaker.applyVoice() }
        Slider2("Pitch", s.speechPitch, 0.7f, 1.4f) { s.speechPitch = it; Assistant.speaker.applyVoice() }

        Section("EMAIL")
        Note("Gmail: turn on 2-Step Verification, then create an App Password at myaccount.google.com/apppasswords and paste it here.")
        Field("Email address", s.mailUser, keyboard = KeyboardType.Email) { s.mailUser = it }
        Field("App password", s.mailPassword, secret = true) { s.mailPassword = it }
        Field("IMAP server", s.imapHost) { s.imapHost = it }
        Field("SMTP server", s.smtpHost) { s.smtpHost = it }
        Field("VIP senders", s.importantSenders, hint = "Names or addresses, comma-separated: she always calls for these") { s.importantSenders = it }
        Field("Urgent keywords", s.importantKeywords) { s.importantKeywords = it }

        Section("MAPS, TRAFFIC & MUSIC")
        Note("Optional: a Google Maps Platform key with the Routes API enabled gives her live traffic and delay estimates. Without it she still navigates, using typical drive times.")
        Field("Google Maps API key", s.mapsApiKey, secret = true) { s.mapsApiKey = it }
        Choice("Navigation app", s.navApp, listOf("google" to "Google Maps", "waze" to "Waze")) { s.navApp = it }
        Choice("Music app", s.musicApp, listOf(
            "spotify" to "Spotify", "youtube music" to "YouTube Music", "youtube" to "YouTube",
            "apple music" to "Apple Music", "deezer" to "Deezer", "amazon music" to "Amazon Music")) { s.musicApp = it }

        Section("REAL PHONE CALLS (TWILIO)")
        Note("With Twilio she phones your actual number, even when the app is closed. Create an account at twilio.com, " +
            "get a phone number (a trial can only call numbers you've verified in the console), then copy the Account SID " +
            "and Auth Token from the console's home page.")
        Field("Account SID", s.twilioSid, hint = "Starts with AC") { s.twilioSid = it }
        Field("Auth Token", s.twilioToken, secret = true) { s.twilioToken = it }
        Field("Twilio phone number", s.twilioFrom, keyboard = KeyboardType.Phone, hint = "The number she calls from, e.g. +15551234567") { s.twilioFrom = it }
        Field("Your phone number", s.myPhone, keyboard = KeyboardType.Phone, hint = "Full international format, e.g. +639171234567") { s.myPhone = it }
        Choice("How she calls you", s.callMode, listOf(
            "phone" to "Call my real number (falls back to the app if it fails)",
            "both" to "Call my number and ring in the app",
            "app" to "Ring in the app only",
        )) { s.callMode = it }
        Choice("Her voice on calls", s.callVoice, Twilio.VOICES) { s.callVoice = it }
        Toggle("Text me the message if I miss the call", s.textIfMissed) { s.textIfMissed = it }
        Toggle("Always text me a copy", s.smsCopy) { s.smsCopy = it }
        TwilioTest()

        Section("CALLS & BRIEFINGS")
        Toggle("Call me for important email", s.callOnImportantEmail) { s.callOnImportantEmail = it }
        Field("Quiet hours", s.quietHours, hint = "e.g. 23-7: no automatic calls overnight") { s.quietHours = it }
        Field("Morning briefing call", s.morningBriefing, hint = "HH:MM, e.g. 07:30 (blank = off)") { s.morningBriefing = it }
        ActionButton("Test: have her call me in 5 seconds (using the setting above)") {
            Scheduler.scheduleCall(ctx, System.currentTimeMillis() + 5000, "This is a test call. If you can hear me, everything works.")
        }

        Section("PHONE PERMISSIONS")
        if (Build.VERSION.SDK_INT >= 34) ActionButton("Allow full-screen calls (needed for her to call you)") {
            open(ctx, Intent(AndroidSettings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT, Uri.parse("package:${ctx.packageName}")))
        }
        ActionButton("Let her run in the background (battery settings)") {
            open(ctx, Intent(AndroidSettings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
        }
        ActionButton("Make her your default assistant (long-press home)") {
            open(ctx, Intent(AndroidSettings.ACTION_VOICE_INPUT_SETTINGS))
        }
        ActionButton("App permissions") {
            open(ctx, Intent(AndroidSettings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${ctx.packageName}")))
        }
        Spacer(Modifier.height(40.dp))
    }
}

private fun open(ctx: Context, i: Intent) = try { ctx.startActivity(i) } catch (e: Exception) {
    ctx.startActivity(Intent(AndroidSettings.ACTION_SETTINGS))
}

@Composable
private fun Section(t: String) = Text(t, style = Hud.label.copy(color = Hud.cyan, fontSize = 12.sp), modifier = Modifier.padding(top = 22.dp, bottom = 6.dp))

@Composable
private fun Note(t: String) = Text(t, color = Hud.muted, fontSize = 12.sp, modifier = Modifier.padding(bottom = 6.dp))

@Composable
private fun Field(label: String, initial: String, secret: Boolean = false, hint: String = "",
                  keyboard: KeyboardType = KeyboardType.Text, onChange: (String) -> Unit) {
    var v by remember { mutableStateOf(initial) }
    OutlinedTextField(
        v, { v = it; onChange(it) }, Modifier.fillMaxWidth().padding(vertical = 4.dp),
        label = { Text(label) }, singleLine = true,
        supportingText = if (hint.isNotBlank()) ({ Text(hint, fontSize = 11.sp) }) else null,
        visualTransformation = if (secret) PasswordVisualTransformation() else VisualTransformation.None,
        keyboardOptions = KeyboardOptions(keyboardType = if (secret) KeyboardType.Password else keyboard),
        colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Hud.cyan, unfocusedBorderColor = Hud.line),
    )
}

@Composable
private fun Choice(label: String, initial: String, options: List<Pair<String, String>>, onChange: (String) -> Unit) {
    var v by remember { mutableStateOf(initial) }
    var open by remember { mutableStateOf(false) }
    Box(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Column(Modifier.fillMaxWidth().border(1.dp, Hud.line, CutCornerShape(6.dp)).clickable { open = true }.padding(12.dp)) {
            Text(label, style = Hud.label.copy(fontSize = 10.sp))
            Text(options.firstOrNull { it.first == v }?.second ?: v, color = Hud.text)
        }
        DropdownMenu(open, { open = false }) {
            options.forEach { (k, t) -> DropdownMenuItem({ Text(t) }, { v = k; onChange(k); open = false }) }
        }
    }
}

@Composable
private fun Toggle(label: String, initial: Boolean, onChange: (Boolean) -> Unit) {
    var v by remember { mutableStateOf(initial) }
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, color = Hud.text, modifier = Modifier.weight(1f))
        Switch(v, { v = it; onChange(it) })
    }
}

@Composable
private fun Slider2(label: String, initial: Float, min: Float, max: Float, onChange: (Float) -> Unit) {
    var v by remember { mutableStateOf(initial) }
    Column(Modifier.padding(vertical = 4.dp)) {
        Text("$label: ${"%.2f".format(v)}", style = Hud.label)
        Slider(v, { v = it }, valueRange = min..max, onValueChangeFinished = { onChange(v) })
    }
}

@Composable
private fun ActionButton(text: String, onClick: () -> Unit) {
    Box(Modifier.fillMaxWidth().padding(vertical = 4.dp).border(1.dp, Hud.lineStrong, CutCornerShape(6.dp))
        .clickable(onClick = onClick).padding(14.dp)) {
        Text(text, color = Hud.cyanSoft, fontSize = 14.sp)
    }
}

@Composable
private fun TwilioTest() {
    val scope = rememberCoroutineScope()
    var status by remember { mutableStateOf(Scheduler.lastPhoneError?.let { "Last call failed: $it" } ?: "") }
    ActionButton("Test: call my phone now") {
        val t = Assistant.twilio
        if (!t.configured) { status = "Fill in all four Twilio fields first."; return@ActionButton }
        status = "Calling…"
        scope.launch {
            status = withContext(Dispatchers.IO) {
                try {
                    t.call(Scheduler.greeting(), "This is a test call. If you can hear me, phone calls are working.")
                    "Calling ${Twilio.normalize(Assistant.settings.myPhone)} now. Your phone should ring in a few seconds."
                } catch (e: Exception) { e.message ?: "Call failed." }
            }
        }
    }
    if (status.isNotBlank()) Text(status, color = if (status.startsWith("Calling")) Hud.green else Hud.amber, fontSize = 13.sp)
}

@Composable
private fun VoicePicker() {
    val sp = Assistant.speaker
    val s = Assistant.settings
    val female = remember { sp.femaleVoices() }
    val all = remember { sp.allVoices() }
    var open by remember { mutableStateOf(false) }
    var current by remember { mutableStateOf(s.voiceName.ifBlank { female.firstOrNull()?.name ?: "System default" }) }
    Box(Modifier.fillMaxWidth().padding(vertical = 4.dp)) {
        Column(Modifier.fillMaxWidth().border(1.dp, Hud.line, CutCornerShape(6.dp)).clickable { open = true }.padding(12.dp)) {
            Text("VOICE (${female.size} female voices found)", style = Hud.label.copy(fontSize = 10.sp))
            Text(current, color = Hud.text)
            Text("Tip: for more natural voices, install Google's \"Speech Recognition & Synthesis\" voice data in Android's text-to-speech settings.",
                color = Hud.muted, fontSize = 11.sp)
        }
        DropdownMenu(open, { open = false }) {
            (female + all.filter { it !in female }).take(80).forEach { v ->
                DropdownMenuItem(
                    { Text((if (v in female) "♀ " else "   ") + "${v.name}  (${v.locale.displayName})", fontSize = 13.sp) },
                    {
                        s.voiceName = v.name; current = v.name; open = false
                        sp.preview(v, "Hi${if (s.userName.isNotBlank()) " ${s.userName}" else ""}, I'm ${s.assistantName}. How do I sound?")
                    })
            }
        }
    }
}
