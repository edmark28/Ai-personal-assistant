package com.goldsignal.app

import android.Manifest
import android.os.Build
import android.os.Bundle
import androidx.activity.result.contract.ActivityResultContracts
import com.goldsignal.app.alerts.SignalAlerts
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.viewModels
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DateRange
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import com.goldsignal.app.core.Action
import com.goldsignal.app.ui.AddTradeDialog
import com.goldsignal.app.ui.BacktestScreen
import com.goldsignal.app.ui.Bg
import com.goldsignal.app.ui.Gold
import com.goldsignal.app.ui.GoldTheme
import com.goldsignal.app.ui.JournalScreen
import com.goldsignal.app.ui.Muted
import com.goldsignal.app.ui.ProgressScreen
import com.goldsignal.app.ui.SettingsScreen
import com.goldsignal.app.ui.SignalScreen
import com.goldsignal.app.ui.SurfaceHi
import com.goldsignal.app.ui.TradeDraft

class MainActivity : ComponentActivity() {
    private val vm: MainViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        askForNotificationsOnce()
        setContent { GoldTheme { App(vm) } }
    }

    private val notificationPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    /** Android 13+ needs permission for signal alerts. Ask once on first launch; Settings can ask again. */
    private fun askForNotificationsOnce() {
        if (Build.VERSION.SDK_INT < 33 || SignalAlerts.canNotify(this)) return
        val prefs = getSharedPreferences("alerts", MODE_PRIVATE)
        if (prefs.getBoolean("askedPermission", false)) return
        prefs.edit().putBoolean("askedPermission", true).apply()
        notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
    }
}

private data class Tab(val label: String, val icon: ImageVector)

private val tabs = listOf(
    Tab("Signal", Icons.Filled.Home),
    Tab("Journal", Icons.Filled.List),
    Tab("Progress", Icons.Filled.DateRange),
    Tab("Settings", Icons.Filled.Settings),
)

@Suppress("DEPRECATION")
@Composable
private fun App(vm: MainViewModel) {
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var draft by remember { mutableStateOf<TradeDraft?>(null) }
    val signal by vm.signal.collectAsState()
    val trades by vm.trades.collectAsState()
    val settings by vm.settings.collectAsState()
    val backtest by vm.backtest.collectAsState()
    var showBacktest by rememberSaveable { mutableStateOf(false) }
    BackHandler(enabled = showBacktest) { showBacktest = false }

    Scaffold(
        containerColor = Bg,
        bottomBar = {
            NavigationBar(containerColor = SurfaceHi) {
                tabs.forEachIndexed { i, t ->
                    NavigationBarItem(
                        selected = tab == i,
                        onClick = { tab = i; showBacktest = false },
                        icon = { Icon(t.icon, contentDescription = t.label) },
                        label = { Text(t.label) },
                        colors = NavigationBarItemDefaults.colors(
                            selectedIconColor = Gold,
                            selectedTextColor = Gold,
                            indicatorColor = Gold.copy(alpha = 0.15f),
                            unselectedIconColor = Muted,
                            unselectedTextColor = Muted,
                        ),
                    )
                }
            }
        },
    ) { padding ->
        val m = Modifier.padding(padding)
        if (showBacktest) {
            BacktestScreen(backtest, settings, m, onRun = vm::runBacktest, onBack = { showBacktest = false })
        } else when (tab) {
            0 -> SignalScreen(signal, trades, settings, m, onRefresh = vm::refresh, onLog = { s ->
                draft = TradeDraft(direction = if (s.action == Action.SELL) Action.SELL else Action.BUY, entry = s.price)
            }, backtest = backtest, onOpenBacktest = {
                showBacktest = true
                if (backtest.result == null) vm.runBacktest()
            })
            1 -> JournalScreen(trades, m, onAdd = { draft = TradeDraft() }, onDelete = vm::deleteTrade)
            2 -> ProgressScreen(trades, settings, m)
            3 -> SettingsScreen(settings, m, onSave = vm::saveSettings)
        }
    }

    draft?.let { d ->
        AddTradeDialog(
            initial = d,
            contractSize = settings.contractSize,
            onDismiss = { draft = null },
            onSave = { trade -> vm.addTrade(trade); draft = null; tab = 1 },
        )
    }
}
