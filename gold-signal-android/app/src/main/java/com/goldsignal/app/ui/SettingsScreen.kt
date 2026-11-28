package com.goldsignal.app.ui

import android.Manifest
import android.os.Build
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.LocalContext
import com.goldsignal.app.alerts.SignalAlerts
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.goldsignal.app.data.Settings

@Composable
fun SettingsScreen(settings: Settings, modifier: Modifier, onSave: (Settings) -> Unit) {
    fun fmt(v: Double) = if (v == 0.0) "" else trim(v)
    var balance by remember(settings) { mutableStateOf(fmt(settings.balance)) }
    var risk by remember(settings) { mutableStateOf(fmt(settings.riskPercent)) }
    var contract by remember(settings) { mutableStateOf(fmt(settings.contractSize)) }
    var lossLimit by remember(settings) { mutableStateOf(fmt(settings.dailyLossLimit)) }
    var target by remember(settings) { mutableStateOf(fmt(settings.dailyTarget)) }
    var apiKey by remember(settings) { mutableStateOf(settings.twelveDataKey) }
    var alerts by remember(settings) { mutableStateOf(settings.alertsEnabled) }
    var sessionOnly by remember(settings) { mutableStateOf(settings.sessionOnly) }
    var minConf by remember(settings) { mutableStateOf(settings.alertMinConfidence.toString()) }
    var saved by remember { mutableStateOf(false) }
    val context = LocalContext.current
    var permissionGranted by remember { mutableStateOf(SignalAlerts.canNotify(context)) }
    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        permissionGranted = it
    }

    fun d(s: String, default: Double) = s.trim().replace(",", "").toDoubleOrNull() ?: default

    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Settings", fontSize = 26.sp, fontWeight = FontWeight.Bold)

        Panel {
            SectionTitle("Risk management")
            NumField("Account balance ($)", balance) { balance = it; saved = false }
            NumField("Risk per trade (%)", risk) { risk = it; saved = false }
            Text("Pros risk 0.5–2% per trade. That way 10 losses in a row won't wipe you out.", color = Muted, fontSize = 12.sp)
            NumField("Daily loss limit ($)", lossLimit) { lossLimit = it; saved = false }
            NumField("Daily profit target ($)", target) { target = it; saved = false }
        }

        Panel {
            SectionTitle("Trading hours")
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Only trade London & New York hours")
                    Text(
                        "08:00–17:00 London time and 08:00–17:00 New York time, weekdays. Outside these " +
                            "hours the signal says WAIT and no alerts are sent.",
                        color = Muted, fontSize = 12.sp,
                    )
                }
                Switch(
                    checked = sessionOnly,
                    onCheckedChange = { sessionOnly = it; saved = false },
                    colors = SwitchDefaults.colors(checkedTrackColor = Gold),
                )
            }
            Text("Daylight saving is handled for both cities automatically.", color = Muted, fontSize = 12.sp)
        }

        Panel {
            SectionTitle("Signal alerts")
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Push notification on new BUY / SELL")
                    Text("Checks every 15 minutes, even when the app is closed.", color = Muted, fontSize = 12.sp)
                }
                Switch(
                    checked = alerts,
                    onCheckedChange = {
                        alerts = it; saved = false
                        if (it && !permissionGranted && Build.VERSION.SDK_INT >= 33) {
                            permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                        }
                    },
                    colors = SwitchDefaults.colors(checkedTrackColor = Gold),
                )
            }
            NumField("Only alert at confidence ≥ (%)", minConf) { minConf = it; saved = false }
            if (alerts && !permissionGranted) {
                Banner("Notifications are blocked. Allow them in Android Settings → Apps → Gold Signal.", Amber)
            }
            Text(
                "Tip: if alerts arrive late, set Gold Signal's battery usage to \"Unrestricted\" in Android settings.",
                color = Muted, fontSize = 12.sp,
            )
        }

        Panel {
            SectionTitle("Broker")
            NumField("Contract size (oz per 1.00 lot)", contract) { contract = it; saved = false }
            Text("Most brokers use 100 oz per lot, so a $1 move is $1 per 0.01 lot.", color = Muted, fontSize = 12.sp)
        }

        Panel {
            SectionTitle("Price data")
            OutlinedTextField(
                value = apiKey, onValueChange = { apiKey = it; saved = false },
                label = { Text("Twelve Data API key (optional)") },
                singleLine = true, visualTransformation = PasswordVisualTransformation(),
                modifier = Modifier.fillMaxWidth(),
            )
            Text(
                "Without a key the app uses free gold futures prices from Yahoo Finance. These move the same " +
                    "way as spot but sit a few dollars higher. For exact XAU/USD spot prices, get a free key at " +
                    "twelvedata.com and paste it here.",
                color = Muted, fontSize = 12.sp,
            )
        }

        Button(
            onClick = {
                onSave(
                    settings.copy(
                        balance = d(balance, 0.0),
                        riskPercent = d(risk, 1.0).coerceIn(0.01, 100.0),
                        contractSize = d(contract, 100.0).takeIf { it > 0 } ?: 100.0,
                        dailyLossLimit = d(lossLimit, 0.0),
                        dailyTarget = d(target, 0.0),
                        twelveDataKey = apiKey.trim(),
                        alertsEnabled = alerts,
                        sessionOnly = sessionOnly,
                        alertMinConfidence = (minConf.trim().toIntOrNull() ?: 60).coerceIn(50, 95),
                    )
                )
                saved = true
            },
            modifier = Modifier.fillMaxWidth().height(52.dp),
            colors = ButtonDefaults.buttonColors(containerColor = Gold),
            shape = RoundedCornerShape(14.dp),
        ) { Text(if (saved) "Saved ✓" else "Save settings", fontWeight = FontWeight.SemiBold) }
    }
}

@Composable
private fun NumField(label: String, value: String, onChange: (String) -> Unit) {
    OutlinedTextField(
        value = value, onValueChange = onChange, label = { Text(label) }, singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        modifier = Modifier.fillMaxWidth(),
    )
}
