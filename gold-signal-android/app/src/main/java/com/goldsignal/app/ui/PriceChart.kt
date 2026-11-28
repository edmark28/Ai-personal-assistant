package com.goldsignal.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.width
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.TextMeasurer
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.goldsignal.app.core.Action
import com.goldsignal.app.core.Candle
import com.goldsignal.app.core.Indicators
import com.goldsignal.app.core.Signal
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlin.math.floor
import kotlin.math.log10
import kotlin.math.pow

private const val VISIBLE = 60

/** Candlestick chart with an EMA trend line and the signal's entry / SL / TP levels. */
@Composable
fun PriceChartCard(m15: List<Candle>, h1: List<Candle>, signal: Signal?) {
    var tf by rememberSaveable { mutableStateOf("15M") }
    var selected by remember { mutableStateOf<Int?>(null) }
    val all = if (tf == "15M") m15 else h1
    if (all.size < 2) return
    val emaPeriod = if (tf == "15M") 21 else 50
    val ema = Indicators.ema(all.map { it.close }, emaPeriod)
    val from = (all.size - VISIBLE).coerceAtLeast(0)
    val candles = all.subList(from, all.size)
    val emaVisible = ema.subList(from, ema.size)

    Panel {
        Row(verticalAlignment = Alignment.CenterVertically) {
            SectionTitle("Chart")
            Spacer(Modifier.weight(1f))
            listOf("15M", "1H").forEach { t ->
                FilterChip(
                    selected = tf == t,
                    onClick = { tf = t; selected = null },
                    label = { Text(t, fontSize = 12.sp) },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = Gold.copy(alpha = 0.2f),
                        selectedLabelColor = Gold,
                        labelColor = Muted,
                    ),
                    modifier = Modifier.height(30.dp),
                )
                Spacer(Modifier.width(6.dp))
            }
        }

        // Readout: the touched candle, or the latest one.
        val c = candles[(selected ?: candles.lastIndex).coerceIn(0, candles.lastIndex)]
        val time = Instant.ofEpochMilli(c.time).atZone(ZoneId.systemDefault())
            .format(DateTimeFormatter.ofPattern("EEE HH:mm"))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(time, color = Muted, fontSize = 11.sp)
            Text("O ${price(c.open)}", fontSize = 11.sp)
            Text("H ${price(c.high)}", fontSize = 11.sp)
            Text("L ${price(c.low)}", fontSize = 11.sp)
            Text("C ${price(c.close)}", fontSize = 11.sp, color = if (c.close >= c.open) Green else Red)
        }

        val measurer = rememberTextMeasurer()
        Canvas(
            Modifier.fillMaxWidth().height(240.dp)
                .pointerInput(candles.size, tf) {
                    detectTapGestures { selected = indexAt(it.x, size.width.toFloat(), candles.size, 56.dp.toPx()) }
                }
                .pointerInput(candles.size, tf) {
                    // Horizontal only, so vertical swipes still scroll the screen.
                    detectHorizontalDragGestures(
                        onDragStart = { selected = indexAt(it.x, size.width.toFloat(), candles.size, 56.dp.toPx()) },
                        onDragEnd = { selected = null },
                        onDragCancel = { selected = null },
                    ) { change, _ ->
                        selected = indexAt(change.position.x, size.width.toFloat(), candles.size, 56.dp.toPx())
                    }
                }
        ) {
            drawChart(candles, emaVisible, signal, selected, measurer)
        }

        Row(verticalAlignment = Alignment.CenterVertically) {
            Canvas(Modifier.width(14.dp).height(2.dp)) { drawRect(Gold) }
            Text("  EMA $emaPeriod", color = Muted, fontSize = 11.sp)
            if (signal != null && signal.action != Action.WAIT) {
                Text("   ·   dashed lines = your trade plan", color = Muted, fontSize = 11.sp)
            }
            Spacer(Modifier.weight(1f))
            Text("Drag to inspect", color = Muted, fontSize = 11.sp)
        }
    }
}

private fun indexAt(x: Float, width: Float, count: Int, gutter: Float): Int {
    val slot = (width - gutter) / count
    return (x / slot).toInt().coerceIn(0, count - 1)
}

private fun DrawScope.drawChart(
    candles: List<Candle>,
    ema: List<Double?>,
    signal: Signal?,
    selected: Int?,
    measurer: TextMeasurer,
) {
    val gutter = 56.dp.toPx()
    val plotW = size.width - gutter
    val plotH = size.height
    val levels = buildList {
        if (signal != null && signal.action != Action.WAIT) {
            add(Triple("Entry", signal.price, Muted))
            signal.stopLoss?.let { add(Triple("SL", it, Red)) }
            signal.takeProfit1?.let { add(Triple("TP1", it, Green)) }
            signal.takeProfit2?.let { add(Triple("TP2", it, Green)) }
        }
    }

    var lo = candles.minOf { it.low }
    var hi = candles.maxOf { it.high }
    levels.forEach { lo = minOf(lo, it.second); hi = maxOf(hi, it.second) }
    val pad = (hi - lo) * 0.06
    lo -= pad; hi += pad
    val range = (hi - lo).takeIf { it > 0 } ?: 1.0
    fun y(v: Double) = (plotH - (v - lo) / range * plotH).toFloat()
    val slot = plotW / candles.size
    fun cx(i: Int) = slot * i + slot / 2

    val labelStyle = TextStyle(color = Muted, fontSize = 10.sp)

    // Recessive grid + right-hand price axis.
    val step = niceStep(range / 4)
    var g = Math.ceil(lo / step) * step
    while (g < hi) {
        val gy = y(g)
        drawLine(Muted.copy(alpha = 0.15f), Offset(0f, gy), Offset(plotW, gy), 1.dp.toPx())
        val t = measurer.measure(price(g), labelStyle)
        drawText(t, topLeft = Offset(plotW + 6.dp.toPx(), gy - t.size.height / 2))
        g += step
    }

    // Candles: 1dp wick, body ~60% of slot, rounded ends.
    val bodyW = (slot * 0.6f).coerceAtLeast(1.5f)
    candles.forEachIndexed { i, c ->
        val color = if (c.close >= c.open) Green else Red
        val x = cx(i)
        drawLine(color, Offset(x, y(c.high)), Offset(x, y(c.low)), 1.dp.toPx())
        val top = y(maxOf(c.open, c.close))
        val h = (y(minOf(c.open, c.close)) - top).coerceAtLeast(1.dp.toPx())
        drawRoundRect(color, Offset(x - bodyW / 2, top), Size(bodyW, h), CornerRadius(1.5.dp.toPx()))
    }

    // EMA trend line, 2dp.
    val path = Path()
    var started = false
    ema.forEachIndexed { i, v ->
        if (v == null) return@forEachIndexed
        if (!started) { path.moveTo(cx(i), y(v)); started = true } else path.lineTo(cx(i), y(v))
    }
    if (started) drawPath(path, Gold, style = Stroke(width = 2.dp.toPx()))

    // Trade-plan levels: dashed line + label chip at the left.
    val dash = PathEffect.dashPathEffect(floatArrayOf(10f, 8f))
    levels.forEach { (name, v, color) ->
        val ly = y(v)
        drawLine(color.copy(alpha = 0.8f), Offset(0f, ly), Offset(plotW, ly), 1.5.dp.toPx(), pathEffect = dash)
        val t = measurer.measure("$name ${price(v)}", TextStyle(color = TextMain, fontSize = 10.sp, fontWeight = FontWeight.Medium))
        val px = 4.dp.toPx()
        drawRoundRect(Surface, Offset(4.dp.toPx(), ly - t.size.height / 2 - 2), Size(t.size.width + px * 2, t.size.height + 4f), CornerRadius(4.dp.toPx()))
        drawRoundRect(color, Offset(4.dp.toPx(), ly - t.size.height / 2 - 2), Size(3.dp.toPx(), t.size.height + 4f), CornerRadius(2f))
        drawText(t, topLeft = Offset(4.dp.toPx() + px + 2, ly - t.size.height / 2))
    }

    // Last-price tag on the axis.
    val last = candles.last()
    val lastY = y(last.close)
    val lastColor = if (last.close >= last.open) Green else Red
    drawLine(lastColor.copy(alpha = 0.5f), Offset(0f, lastY), Offset(plotW, lastY), 1.dp.toPx(),
        pathEffect = PathEffect.dashPathEffect(floatArrayOf(3f, 5f)))
    val tag = measurer.measure(price(last.close), TextStyle(color = Color.Black, fontSize = 10.sp, fontWeight = FontWeight.Bold))
    drawRoundRect(lastColor, Offset(plotW + 2.dp.toPx(), lastY - tag.size.height / 2 - 2),
        Size(gutter - 2.dp.toPx(), tag.size.height + 4f), CornerRadius(4.dp.toPx()))
    drawText(tag, topLeft = Offset(plotW + 6.dp.toPx(), lastY - tag.size.height / 2))

    // Crosshair on the touched candle.
    selected?.let { i ->
        val x = cx(i.coerceIn(0, candles.lastIndex))
        drawLine(TextMain.copy(alpha = 0.5f), Offset(x, 0f), Offset(x, plotH), 1.dp.toPx())
    }
}

/** A "nice" gridline step (1, 2, 2.5 or 5 × 10ⁿ) near [raw]. */
private fun niceStep(raw: Double): Double {
    if (raw <= 0) return 1.0
    val mag = 10.0.pow(floor(log10(raw)))
    val n = raw / mag
    val nice = when {
        n <= 1 -> 1.0
        n <= 2 -> 2.0
        n <= 2.5 -> 2.5
        n <= 5 -> 5.0
        else -> 10.0
    }
    return nice * mag
}
