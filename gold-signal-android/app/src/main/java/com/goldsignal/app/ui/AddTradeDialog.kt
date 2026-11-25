package com.goldsignal.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.goldsignal.app.core.Action
import com.goldsignal.app.core.Trade
import com.goldsignal.app.core.TradeMath
import java.time.LocalDate
import java.time.LocalTime
import java.time.ZoneId

data class TradeDraft(val direction: Action = Action.BUY, val entry: Double? = null)

private fun num(s: String): Double? = s.trim().replace(",", "").toDoubleOrNull()

@Composable
fun AddTradeDialog(
    initial: TradeDraft,
    contractSize: Double,
    onDismiss: () -> Unit,
    onSave: (Trade) -> Unit,
) {
    var direction by remember { mutableStateOf(initial.direction) }
    var lots by remember { mutableStateOf("0.01") }
    var entry by remember { mutableStateOf(initial.entry?.let { "%.2f".format(java.util.Locale.US, it) } ?: "") }
    var exit by remember { mutableStateOf("") }
    var pnlText by remember { mutableStateOf("") }
    var date by remember { mutableStateOf(LocalDate.now().toString()) }
    var note by remember { mutableStateOf("") }

    val autoPnl = run {
        val l = num(lots); val e = num(entry); val x = num(exit)
        if (l != null && e != null && x != null) TradeMath.pnl(direction, l, e, x, contractSize) else null
    }
    val manualPnl = num(pnlText)
    val finalPnl = manualPnl ?: autoPnl
    val parsedDate = runCatching { LocalDate.parse(date.trim()) }.getOrNull()
    val canSave = finalPnl != null && num(lots) != null && parsedDate != null

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = Surface,
        title = { Text("Log a trade") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    listOf(Action.BUY to Green, Action.SELL to Red).forEach { (a, c) ->
                        FilterChip(
                            selected = direction == a,
                            onClick = { direction = a },
                            label = { Text(a.name) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = c.copy(alpha = 0.25f),
                                selectedLabelColor = c,
                            ),
                        )
                    }
                }
                Field("Lot size", lots) { lots = it }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Field("Entry price", entry, Modifier.weight(1f)) { entry = it }
                    Field("Exit price", exit, Modifier.weight(1f)) { exit = it }
                }
                Field(
                    "Profit / loss in $ (optional)", pnlText,
                    placeholder = autoPnl?.let { "%.2f".format(java.util.Locale.US, it) } ?: "e.g. 45.20 or -30",
                    keyboard = KeyboardType.Text, // number pads on some phones have no minus key
                ) { pnlText = it }
                Text(
                    "Fill in entry and exit and the P/L is worked out for you (${trim(contractSize)} oz per lot). " +
                        "Type your broker's exact figure to include commission and swap.",
                    color = Muted, fontSize = 12.sp,
                )
                OutlinedTextField(
                    value = date, onValueChange = { date = it }, singleLine = true,
                    label = { Text("Date (YYYY-MM-DD)") }, isError = parsedDate == null,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = note, onValueChange = { note = it }, singleLine = true,
                    label = { Text("Note (optional)") }, modifier = Modifier.fillMaxWidth(),
                )
                finalPnl?.let {
                    Text("Result: ${signedMoney(it)}", color = pnlColor(it), fontSize = 18.sp)
                }
            }
        },
        confirmButton = {
            TextButton(enabled = canSave, onClick = {
                val zone = ZoneId.systemDefault()
                val time = if (parsedDate == LocalDate.now(zone)) System.currentTimeMillis()
                else parsedDate!!.atTime(LocalTime.NOON).atZone(zone).toInstant().toEpochMilli()
                onSave(
                    Trade(
                        id = System.nanoTime(),
                        time = time,
                        direction = direction,
                        lots = num(lots)!!,
                        entry = num(entry),
                        exit = num(exit),
                        pnl = finalPnl!!,
                        note = note.trim(),
                    )
                )
            }) { Text("Save", color = if (canSave) Gold else Muted) }
        },
        dismissButton = { TextButton(onClick = onDismiss) { Text("Cancel", color = Muted) } },
    )
}

@Composable
private fun Field(
    label: String,
    value: String,
    modifier: Modifier = Modifier.fillMaxWidth(),
    placeholder: String? = null,
    keyboard: KeyboardType = KeyboardType.Decimal,
    onChange: (String) -> Unit,
) {
    OutlinedTextField(
        value = value,
        onValueChange = onChange,
        label = { Text(label) },
        placeholder = placeholder?.let { { Text(it) } },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = keyboard),
        modifier = modifier,
    )
}
