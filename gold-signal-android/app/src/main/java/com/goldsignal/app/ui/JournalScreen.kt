package com.goldsignal.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.ExtendedFloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.goldsignal.app.core.Action
import com.goldsignal.app.core.Stats
import com.goldsignal.app.core.Trade
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter

@Composable
fun JournalScreen(trades: List<Trade>, modifier: Modifier, onAdd: () -> Unit, onDelete: (Long) -> Unit) {
    val zone = ZoneId.systemDefault()
    val days = Stats.daily(trades, zone)
    val byDay = trades.groupBy { Stats.dateOf(it, zone) }
    var confirmDelete by remember { mutableStateOf<Trade?>(null) }

    Box(modifier.fillMaxSize()) {
        if (trades.isEmpty()) {
            Column(
                Modifier.fillMaxSize().padding(32.dp),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                Text("No trades yet", fontSize = 20.sp, fontWeight = FontWeight.Bold)
                Text(
                    "Log every trade, wins and losses. Tracking honestly is how traders improve.",
                    color = Muted,
                )
            }
        } else {
            LazyColumn(
                contentPadding = PaddingValues(16.dp, 16.dp, 16.dp, 96.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                item { Text("Journal", fontSize = 26.sp, fontWeight = FontWeight.Bold) }
                items(days, key = { it.date.toString() }) { day ->
                    Panel {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Text(dayLabel(day.date, zone), fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                            Text(signedMoney(day.pnl), color = pnlColor(day.pnl), fontWeight = FontWeight.Bold)
                        }
                        Text("${day.trades} trade${if (day.trades == 1) "" else "s"} · ${day.wins} won", color = Muted, fontSize = 12.sp)
                        byDay[day.date].orEmpty().forEach { t -> TradeRow(t, zone) { confirmDelete = t } }
                    }
                }
            }
        }
        ExtendedFloatingActionButton(
            onClick = onAdd,
            modifier = Modifier.align(Alignment.BottomEnd).padding(16.dp),
            containerColor = Gold,
            icon = { Icon(Icons.Filled.Add, null) },
            text = { Text("Add trade") },
        )
    }

    confirmDelete?.let { t ->
        AlertDialog(
            onDismissRequest = { confirmDelete = null },
            title = { Text("Delete trade?") },
            text = { Text("${t.direction} ${t.lots} lots · ${signedMoney(t.pnl)}") },
            confirmButton = { TextButton(onClick = { onDelete(t.id); confirmDelete = null }) { Text("Delete", color = Red) } },
            dismissButton = { TextButton(onClick = { confirmDelete = null }) { Text("Cancel") } },
        )
    }
}

@Composable
private fun TradeRow(t: Trade, zone: ZoneId, onDelete: () -> Unit) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(
            t.direction.name,
            color = if (t.direction == Action.BUY) Green else Red,
            fontWeight = FontWeight.Bold, fontSize = 13.sp,
            modifier = Modifier.padding(end = 10.dp),
        )
        Column(Modifier.weight(1f)) {
            val prices = if (t.entry != null && t.exit != null) " · ${price(t.entry)} → ${price(t.exit)}" else ""
            Text("${t.lots} lots$prices", fontSize = 14.sp)
            val time = Instant.ofEpochMilli(t.time).atZone(zone).format(DateTimeFormatter.ofPattern("HH:mm"))
            Text(if (t.note.isBlank()) time else "$time · ${t.note}", color = Muted, fontSize = 12.sp)
        }
        Text(signedMoney(t.pnl), color = pnlColor(t.pnl), fontWeight = FontWeight.SemiBold)
        IconButton(onClick = onDelete) { Icon(Icons.Filled.Delete, "Delete", tint = Muted) }
    }
}

fun dayLabel(date: LocalDate, zone: ZoneId): String {
    val today = LocalDate.now(zone)
    return when (date) {
        today -> "Today"
        today.minusDays(1) -> "Yesterday"
        else -> date.format(DateTimeFormatter.ofPattern("EEE, MMM d, yyyy"))
    }
}
