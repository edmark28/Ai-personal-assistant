package com.goldsignal.app.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.goldsignal.app.core.Stats
import com.goldsignal.app.core.Trade
import com.goldsignal.app.data.Settings
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlin.math.abs

@Composable
fun ProgressScreen(trades: List<Trade>, settings: Settings, modifier: Modifier) {
    val zone = ZoneId.systemDefault()
    val today = LocalDate.now(zone)
    val o = Stats.overview(trades, today, zone)
    val days = Stats.daily(trades, zone)

    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Progress", fontSize = 26.sp, fontWeight = FontWeight.Bold)

        // Today
        Panel {
            SectionTitle("Today")
            Text(signedMoney(o.today), color = pnlColor(o.today), fontSize = 40.sp, fontWeight = FontWeight.Black)
            if (settings.dailyTarget > 0) {
                val pct = (o.today / settings.dailyTarget).coerceIn(0.0, 1.0).toFloat()
                Text("Daily target ${money(settings.dailyTarget)}", color = Muted, fontSize = 12.sp)
                Box(Modifier.fillMaxWidth().height(8.dp).clip(RoundedCornerShape(4.dp)).background(SurfaceHi)) {
                    Box(Modifier.fillMaxWidth(pct).fillMaxHeight().background(Green))
                }
            }
            if (settings.dailyLossLimit > 0 && o.today < 0) {
                val used = (-o.today / settings.dailyLossLimit * 100).toInt()
                Text("$used% of your daily loss limit used", color = if (used >= 100) Red else Amber, fontSize = 12.sp)
            }
        }

        // Week / Month / All
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            StatTile("This week", o.week, Modifier.weight(1f))
            StatTile("This month", o.month, Modifier.weight(1f))
            StatTile("All time", o.total, Modifier.weight(1f))
        }

        if (trades.isEmpty()) {
            Panel { Text("Log trades in the Journal tab to see your stats and equity curve here.", color = Muted) }
            return@Column
        }

        Panel {
            SectionTitle("Performance")
            KeyValue("Win rate", "${"%.0f".format(o.winRate)}%  (${o.wins}W / ${o.losses}L)",
                if (o.winRate >= 50) Green else Amber)
            KeyValue("Average win", signedMoney(o.avgWin), Green)
            KeyValue("Average loss", signedMoney(o.avgLoss), Red)
            o.profitFactor?.let { KeyValue("Profit factor", "%.2f".format(it), if (it >= 1) Green else Red) }
            KeyValue("Green / red days", "${o.greenDays} / ${o.redDays}")
            o.bestDay?.let { KeyValue("Best day", "${signedMoney(it.pnl)} · ${short(it.date)}", Green) }
            o.worstDay?.let { KeyValue("Worst day", "${signedMoney(it.pnl)} · ${short(it.date)}", Red) }
            if (o.losses > 0 && o.avgWin < abs(o.avgLoss)) {
                Text(
                    "Your average loss is bigger than your average win. Let winners reach TP2 and keep stops tight.",
                    color = Amber, fontSize = 12.sp,
                )
            }
        }

        val curve = Stats.equityCurve(trades, zone)
        if (curve.size >= 2) {
            Panel {
                SectionTitle("Equity curve")
                EquityChart(curve.map { it.second })
            }
        }

        Panel {
            SectionTitle("Daily P/L · last 14 trading days")
            val recent = days.take(14)
            val maxAbs = recent.maxOf { abs(it.pnl) }.takeIf { it > 0 } ?: 1.0
            recent.forEach { d ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(dayLabel(d.date, zone).let { if (it.length > 9) short(d.date) else it },
                        color = Muted, fontSize = 12.sp, modifier = Modifier.width(76.dp))
                    Box(Modifier.weight(1f).height(14.dp)) {
                        Box(
                            Modifier.fillMaxWidth((abs(d.pnl) / maxAbs).toFloat().coerceAtLeast(0.02f))
                                .fillMaxHeight().clip(RoundedCornerShape(4.dp)).background(pnlColor(d.pnl))
                        )
                    }
                    Text(signedMoney(d.pnl), color = pnlColor(d.pnl), fontSize = 13.sp,
                        fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(start = 8.dp).width(92.dp))
                }
            }
        }
    }
}

@Composable
private fun StatTile(label: String, value: Double, modifier: Modifier) {
    Column(
        modifier.clip(RoundedCornerShape(14.dp)).background(Surface).padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Text(label, color = Muted, fontSize = 11.sp)
        Text(signedMoney(value), color = pnlColor(value), fontWeight = FontWeight.Bold, fontSize = 15.sp, maxLines = 1)
    }
}

@Composable
private fun EquityChart(values: List<Double>) {
    val all = values + 0.0
    val min = all.min()
    val max = all.max()
    val range = (max - min).takeIf { it > 0 } ?: 1.0
    val lineColor = if (values.last() >= 0) Green else Red
    Canvas(Modifier.fillMaxWidth().height(160.dp)) {
        fun x(i: Int) = i * size.width / (values.size - 1)
        fun y(v: Double) = (size.height - ((v - min) / range * size.height)).toFloat()
        // zero line
        drawLine(Muted.copy(alpha = 0.5f), Offset(0f, y(0.0)), Offset(size.width, y(0.0)),
            strokeWidth = 1.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(8f, 8f)))
        val line = Path().apply {
            values.forEachIndexed { i, v -> if (i == 0) moveTo(x(i), y(v)) else lineTo(x(i), y(v)) }
        }
        val fill = Path().apply {
            addPath(line)
            lineTo(size.width, y(0.0))
            lineTo(0f, y(0.0))
            close()
        }
        drawPath(fill, Brush.verticalGradient(listOf(lineColor.copy(alpha = 0.35f), lineColor.copy(alpha = 0f))))
        drawPath(line, lineColor, style = Stroke(width = 2.5.dp.toPx()))
    }
}

private fun short(d: LocalDate) = d.format(DateTimeFormatter.ofPattern("MMM d"))
