package com.lyra.assistant.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import com.lyra.assistant.core.Mode
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/** Lyra's "face": a reactor-style orb whose rings and colors follow what she's doing. */
@Composable
fun Orb(mode: Mode, level: Float, modifier: Modifier = Modifier) {
    val t = rememberInfiniteTransition(label = "orb")
    val spin by t.animateFloat(0f, 360f, infiniteRepeatable(tween(if (mode == Mode.THINKING) 1600 else 14000, easing = LinearEasing)), label = "spin")
    val spin2 by t.animateFloat(360f, 0f, infiniteRepeatable(tween(if (mode == Mode.THINKING) 2400 else 22000, easing = LinearEasing)), label = "spin2")
    val breathe by t.animateFloat(0.92f, 1.06f, infiniteRepeatable(tween(if (mode == Mode.SPEAKING) 380 else 2400), RepeatMode.Reverse), label = "b")
    val wave by t.animateFloat(0f, (2 * PI).toFloat(), infiniteRepeatable(tween(1400, easing = LinearEasing)), label = "w")
    val lvl by animateFloatAsState(level, tween(90), label = "lvl")

    val color by animateColorAsState(
        when (mode) {
            Mode.IDLE -> Hud.cyan
            Mode.LISTENING -> Hud.green
            Mode.THINKING -> Hud.violet
            Mode.SPEAKING -> Hud.pink
        }, tween(500), label = "c"
    )

    Canvas(modifier) {
        val c = center
        val r = size.minDimension / 2f
        // soft glow
        drawCircle(Brush.radialGradient(listOf(color.copy(alpha = 0.28f), Color.Transparent), c, r), r, c)

        // outer tick ring
        rotate(spin2, c) {
            for (i in 0 until 72) {
                val a = i * 5.0 * PI / 180
                val len = if (i % 6 == 0) r * 0.07f else r * 0.03f
                val o = r * 0.96f
                drawLine(
                    color.copy(alpha = if (i % 6 == 0) 0.8f else 0.35f),
                    Offset(c.x + cos(a).toFloat() * o, c.y + sin(a).toFloat() * o),
                    Offset(c.x + cos(a).toFloat() * (o - len), c.y + sin(a).toFloat() * (o - len)), 2f
                )
            }
        }
        // segmented arcs
        val r2 = r * 0.78f
        rotate(spin, c) {
            listOf(0f to 70f, 100f to 40f, 160f to 90f, 280f to 50f).forEach { (s, sweep) ->
                drawArc(color, s, sweep, false, Offset(c.x - r2, c.y - r2), Size(r2 * 2, r2 * 2),
                    style = Stroke(r * 0.025f, cap = StrokeCap.Round))
            }
        }
        val r3 = r * 0.64f
        rotate(spin2 * 1.5f, c) {
            listOf(30f to 120f, 210f to 120f).forEach { (s, sweep) ->
                drawArc(Hud.violet.copy(alpha = 0.7f), s, sweep, false, Offset(c.x - r3, c.y - r3), Size(r3 * 2, r3 * 2),
                    style = Stroke(r * 0.012f, cap = StrokeCap.Round))
            }
        }

        // voice waveform ring (listening = mic level, speaking = animated)
        val amp = when (mode) {
            Mode.LISTENING -> 0.04f + lvl * 0.18f
            Mode.SPEAKING -> 0.09f
            else -> 0.015f
        }
        val base = r * 0.48f
        val pts = 120
        var prev: Offset? = null
        for (k in 0..pts) {
            val a = k * 2 * PI / pts
            val n = sin(a * 6 + wave) * 0.6 + sin(a * 11 - wave * 2) * 0.4
            val rr = base * (1 + amp * n.toFloat())
            val p = Offset(c.x + cos(a).toFloat() * rr, c.y + sin(a).toFloat() * rr)
            prev?.let { drawLine(color, it, p, r * 0.012f) }
            prev = p
        }

        // core
        val core = r * 0.28f * breathe * (if (mode == Mode.LISTENING) 1f + lvl * 0.25f else 1f)
        drawCircle(Brush.radialGradient(listOf(Color.White, color, color.copy(alpha = 0f)), c, core * 1.6f), core * 1.6f, c)
        drawCircle(Color.White.copy(alpha = 0.9f), core * 0.35f, c)
    }
}
