package com.lyra.assistant.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.CutCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DirectionsCar
import androidx.compose.material.icons.filled.Hearing
import androidx.compose.material.icons.filled.Keyboard
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lyra.assistant.core.Assistant
import com.lyra.assistant.core.Mode
import kotlinx.coroutines.delay
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@Composable
fun HudScreen(onSettings: () -> Unit, onToggleWake: () -> Unit) {
    val a = Assistant
    val mode by a.mode.collectAsState()
    val level by a.level.collectAsState()
    val partial by a.partial.collectAsState()
    val lines by a.transcript.collectAsState()
    val info by a.hud.collectAsState()
    val wake by a.wakeListening.collectAsState()
    val drive by a.driveMode.collectAsState()
    val speed by a.speedKmh.collectAsState()
    var typing by remember { mutableStateOf(false) }
    var typed by remember { mutableStateOf("") }
    var clock by remember { mutableStateOf(Date()) }

    LaunchedEffect(Unit) {
        while (true) { clock = Date(); delay(1000) }
    }
    LaunchedEffect(drive) {
        while (drive) { a.updateSpeed(); delay(2000) }
    }

    Box(
        Modifier.fillMaxSize().background(
            Brush.radialGradient(listOf(Color(0xFF0A1E30), Hud.bg), radius = 1400f)
        )
    ) {
        GridBackground()
        Column(Modifier.fillMaxSize().systemBarsPadding().imePadding().padding(horizontal = 16.dp)) {
            // ---------- Top bar ----------
            Row(Modifier.fillMaxWidth().padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(12.dp).border(2.dp, Hud.cyan, CutCornerShape(50)))
                Spacer(Modifier.width(10.dp))
                Text(a.settings.assistantName.uppercase(), style = Hud.title)
                Spacer(Modifier.weight(1f))
                Column(horizontalAlignment = Alignment.End) {
                    Text(SimpleDateFormat("HH:mm", Locale.getDefault()).format(clock),
                        color = Hud.text, fontFamily = Hud.mono, fontSize = 20.sp)
                    Text(SimpleDateFormat("EEE dd MMM", Locale.getDefault()).format(clock).uppercase(), style = Hud.label)
                }
            }
            Row(Modifier.padding(top = 2.dp), verticalAlignment = Alignment.CenterVertically) {
                Dot(if (a.settings.apiKey.isBlank()) Hud.amber else Hud.green)
                Text(if (a.settings.apiKey.isBlank()) " SETUP NEEDED" else " ONLINE", style = Hud.label)
                Text("  ·  ", style = Hud.label)
                Dot(if (wake) Hud.green else Hud.muted)
                Text(if (wake) " WAKE WORD ON" else " WAKE WORD OFF", style = Hud.label)
                if (drive) { Text("  ·  ", style = Hud.label); Dot(Hud.amber); Text(" DRIVE", style = Hud.label) }
            }

            Spacer(Modifier.height(14.dp))

            // ---------- Info strip / drive panel ----------
            if (drive) {
                Panel(Modifier.fillMaxWidth()) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text("SPEED", style = Hud.label)
                            Row(verticalAlignment = Alignment.Bottom) {
                                Text(speed?.toInt()?.toString() ?: "--", color = Hud.cyan, fontFamily = Hud.mono, fontSize = 54.sp, fontWeight = FontWeight.Light)
                                Text(" km/h", style = Hud.label, modifier = Modifier.padding(bottom = 10.dp))
                            }
                        }
                        Column(Modifier.weight(1f), horizontalAlignment = Alignment.End) {
                            Text("${info.weatherIcon} ${info.temp}", color = Hud.text, fontSize = 22.sp)
                            Text(info.place, style = Hud.label, maxLines = 2, textAlign = TextAlign.End)
                            Text("TAP CAR TO EXIT", style = Hud.label.copy(color = Hud.amber), modifier = Modifier.padding(top = 4.dp))
                        }
                    }
                }
            } else {
                Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    InfoTile("WEATHER", "${info.weatherIcon} ${info.temp}", info.place, Modifier.weight(1f)) {
                        a.handle("What's the weather like today?")
                    }
                    InfoTile("MAIL", info.unread?.toString() ?: "--", if (info.unread == null) "not linked" else "unread", Modifier.weight(0.8f)) {
                        a.handle("Check my email, anything important?")
                    }
                    InfoTile("NEXT", if (info.nextEvent.isNotBlank()) "◷" else if (info.nextTask.isNotBlank()) "◆" else "—",
                        info.nextEvent.ifBlank { info.nextTask.ifBlank { "all clear" } }, Modifier.weight(1.2f)) {
                        a.handle("What's on my schedule and to-do list today?")
                    }
                }
            }

            // ---------- Orb ----------
            Box(Modifier.fillMaxWidth().weight(1f), contentAlignment = Alignment.Center) {
                Orb(mode, level, Modifier.fillMaxWidth(0.82f).aspectRatio(1f).clickable { a.stopAll() })
            }
            Text(
                when (mode) {
                    Mode.IDLE -> if (wake) "SAY \"${a.settings.assistantName.uppercase()}\" OR HOLD TO TALK" else "HOLD TO TALK"
                    Mode.LISTENING -> "LISTENING"
                    Mode.THINKING -> "PROCESSING"
                    Mode.SPEAKING -> "SPEAKING · TAP ORB TO STOP"
                }, style = Hud.label.copy(color = Hud.cyanSoft), modifier = Modifier.align(Alignment.CenterHorizontally)
            )

            // ---------- Transcript ----------
            val listState = rememberLazyListState()
            LaunchedEffect(lines.size, partial) { if (lines.isNotEmpty()) listState.animateScrollToItem(lines.size) }
            LazyColumn(Modifier.fillMaxWidth().height(110.dp).padding(top = 8.dp), state = listState) {
                items(lines) { l ->
                    Text(
                        (if (l.fromUser) "› " else "◇ ") + l.text,
                        color = if (l.fromUser) Hud.muted else Hud.text,
                        fontSize = 14.sp, modifier = Modifier.fillMaxWidth().padding(vertical = 2.dp),
                        textAlign = if (l.fromUser) TextAlign.End else TextAlign.Start,
                    )
                }
                item {
                    if (partial.isNotBlank()) Text("› $partial…", color = Hud.green, fontSize = 14.sp,
                        modifier = Modifier.fillMaxWidth(), textAlign = TextAlign.End)
                }
            }

            // ---------- Quick actions ----------
            Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(vertical = 8.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Chip("BRIEF ME") { a.handle("Give me a quick briefing: weather, important email, my schedule and tasks.") }
                Chip("TRAFFIC HOME") { a.handle("How's the traffic going home? What's the fastest route?") }
                Chip("NAVIGATE HOME") { a.handle("Take me home.") }
                Chip("MUSIC") { a.handle("Play some music I'd like.") }
                Chip("MY TASKS") { a.handle("What's on my to-do list?") }
            }

            AnimatedVisibility(typing) {
                OutlinedTextField(
                    typed, { typed = it }, Modifier.fillMaxWidth().padding(bottom = 8.dp),
                    placeholder = { Text("Type to ${a.settings.assistantName}…", color = Hud.muted) },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
                    keyboardActions = KeyboardActions(onSend = {
                        if (typed.isNotBlank()) { a.handle(typed.trim()); typed = "" }
                    }),
                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = Hud.cyan, unfocusedBorderColor = Hud.line),
                )
            }

            // ---------- Controls ----------
            Row(Modifier.fillMaxWidth().padding(bottom = 14.dp), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceEvenly) {
                SmallButton(Icons.Filled.Hearing, if (wake) Hud.green else Hud.muted, "WAKE") { onToggleWake() }
                SmallButton(Icons.Filled.DirectionsCar, if (drive) Hud.amber else Hud.muted, "DRIVE") {
                    a.driveMode.value = !drive
                    if (!drive) a.speedKmh.value = null
                }
                PushToTalk(mode)
                SmallButton(Icons.Filled.Keyboard, if (typing) Hud.cyan else Hud.muted, "TYPE") { typing = !typing }
                SmallButton(Icons.Filled.Settings, Hud.muted, "SETUP") { onSettings() }
            }
        }
    }
}

@Composable
private fun PushToTalk(mode: Mode) {
    val active = mode == Mode.LISTENING
    val c = if (active) Hud.green else Hud.cyan
    Box(
        Modifier.size(84.dp).clip(CircleShape)
            .background(Brush.radialGradient(listOf(c.copy(alpha = if (active) 0.55f else 0.25f), Hud.bg)))
            .border(2.dp, c, CircleShape)
            .pointerInput(Unit) {
                detectTapGestures(onPress = {
                    if (Assistant.mode.value == Mode.SPEAKING || Assistant.mode.value == Mode.THINKING) {
                        Assistant.stopAll(); return@detectTapGestures
                    }
                    val start = System.currentTimeMillis()
                    Assistant.startListening()
                    tryAwaitRelease()
                    // Hold = push-to-talk (release sends). Quick tap = hands-free, she stops when you pause.
                    if (System.currentTimeMillis() - start > 350) Assistant.stopListening()
                })
            },
        contentAlignment = Alignment.Center,
    ) {
        Icon(if (mode == Mode.SPEAKING || mode == Mode.THINKING) Icons.Filled.Stop else Icons.Filled.Mic, "Talk",
            tint = c, modifier = Modifier.size(36.dp))
    }
}

@Composable
private fun SmallButton(icon: ImageVector, tint: Color, label: String, onClick: () -> Unit) {
    Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.clickable(onClick = onClick).padding(4.dp)) {
        Box(Modifier.size(44.dp).border(1.dp, tint.copy(alpha = 0.6f), CutCornerShape(8.dp)), contentAlignment = Alignment.Center) {
            Icon(icon, label, tint = tint, modifier = Modifier.size(22.dp))
        }
        Text(label, style = Hud.label.copy(fontSize = 9.sp), modifier = Modifier.padding(top = 3.dp))
    }
}

@Composable
private fun Panel(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Box(modifier.border(1.dp, Hud.line, CutCornerShape(topStart = 10.dp, bottomEnd = 10.dp))
        .background(Hud.panel, CutCornerShape(topStart = 10.dp, bottomEnd = 10.dp)).padding(12.dp)) { content() }
}

@Composable
private fun InfoTile(label: String, value: String, sub: String, modifier: Modifier, onClick: () -> Unit) {
    Panel(modifier.fillMaxHeight().clickable(onClick = onClick)) {
        Column {
            Text(label, style = Hud.label.copy(fontSize = 9.sp))
            Text(value, color = Hud.cyan, fontSize = 22.sp, fontFamily = Hud.mono, maxLines = 1)
            Text(sub, color = Hud.muted, fontSize = 11.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun Chip(text: String, onClick: () -> Unit) {
    Box(Modifier.border(1.dp, Hud.lineStrong, CutCornerShape(6.dp)).clickable(onClick = onClick)
        .padding(horizontal = 12.dp, vertical = 7.dp)) {
        Text(text, style = Hud.label.copy(color = Hud.cyanSoft, fontSize = 10.sp))
    }
}

@Composable
private fun Dot(c: Color) = Box(Modifier.size(6.dp).clip(CircleShape).background(c))

@Composable
private fun GridBackground() {
    Canvas(Modifier.fillMaxSize()) {
        val step = 48.dp.toPx()
        val col = Hud.cyan.copy(alpha = 0.035f)
        var x = 0f
        while (x < size.width) { drawLine(col, androidx.compose.ui.geometry.Offset(x, 0f), androidx.compose.ui.geometry.Offset(x, size.height)); x += step }
        var y = 0f
        while (y < size.height) { drawLine(col, androidx.compose.ui.geometry.Offset(0f, y), androidx.compose.ui.geometry.Offset(size.width, y)); y += step }
    }
}
