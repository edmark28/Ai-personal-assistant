package com.goldsignal.app

import android.app.Application
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.goldsignal.app.alerts.SignalAlerts
import com.goldsignal.app.core.Backtest
import com.goldsignal.app.core.BacktestResult
import com.goldsignal.app.core.Candle
import com.goldsignal.app.core.Signal
import com.goldsignal.app.core.SignalEngine
import com.goldsignal.app.core.Trade
import com.goldsignal.app.data.MarketData
import com.goldsignal.app.data.Settings
import com.goldsignal.app.data.SettingsStore
import com.goldsignal.app.data.TradeStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.withContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

data class SignalState(
    val loading: Boolean = false,
    val signal: Signal? = null,
    val source: String = "",
    val updatedAt: Long = 0,
    val error: String? = null,
    val m15: List<Candle> = emptyList(),
    val h1: List<Candle> = emptyList(),
)

data class BacktestState(
    val loading: Boolean = false,
    val result: BacktestResult? = null,
    /** Same period with the session filter flipped, for comparison. */
    val comparison: BacktestResult? = null,
    val source: String = "",
    val error: String? = null,
)

class MainViewModel(app: Application) : AndroidViewModel(app) {
    private val market = MarketData()
    private val tradeStore = TradeStore(app)
    private val settingsStore = SettingsStore(app)

    private val _signal = MutableStateFlow(SignalState())
    val signal: StateFlow<SignalState> = _signal.asStateFlow()

    private val _trades = MutableStateFlow(tradeStore.load())
    val trades: StateFlow<List<Trade>> = _trades.asStateFlow()

    private val _settings = MutableStateFlow(settingsStore.load())
    val settings: StateFlow<Settings> = _settings.asStateFlow()

    private var refreshJob: Job? = null

    private val _backtest = MutableStateFlow(BacktestState())
    val backtest: StateFlow<BacktestState> = _backtest.asStateFlow()

    private var history: com.goldsignal.app.data.MarketSnapshot? = null

    private suspend fun replay(snap: com.goldsignal.app.data.MarketSnapshot): BacktestState {
        val on = _settings.value.sessionOnly
        val (result, comparison) = withContext(Dispatchers.Default) {
            Backtest.run(snap.m15, snap.h1, sessionOnly = on) to Backtest.run(snap.m15, snap.h1, sessionOnly = !on)
        }
        return BacktestState(false, result, comparison, snap.source, null)
    }

    fun runBacktest() {
        if (_backtest.value.loading) return
        viewModelScope.launch {
            _backtest.update { it.copy(loading = true, error = null) }
            try {
                val snap = market.loadHistory(_settings.value.twelveDataKey)
                history = snap
                _backtest.value = replay(snap)
            } catch (e: Exception) {
                _backtest.update { it.copy(loading = false, error = e.message ?: "Couldn't load price history.") }
            }
        }
    }

    init {
        SignalAlerts.schedule(app, _settings.value.alertsEnabled)
        // Refresh the signal every minute while the app is open.
        viewModelScope.launch {
            while (true) {
                refresh()
                delay(60_000)
            }
        }
    }

    fun refresh() {
        if (refreshJob?.isActive == true) return
        refreshJob = viewModelScope.launch {
            _signal.update { it.copy(loading = true, error = null) }
            try {
                val snap = market.load(_settings.value.twelveDataKey)
                val sig = SignalEngine.analyze(snap.m15, snap.h1, System.currentTimeMillis(), _settings.value.sessionOnly)
                _signal.value = SignalState(false, sig, snap.source, System.currentTimeMillis(), null, snap.m15, snap.h1)
                SignalAlerts.process(getApplication(), sig)
            } catch (e: Exception) {
                _signal.update {
                    it.copy(loading = false, error = e.message ?: "Couldn't load prices. Check your internet.")
                }
            }
        }
    }

    fun addTrade(trade: Trade) {
        _trades.update { (it + trade).sortedByDescending { t -> t.time } }
        tradeStore.save(_trades.value)
    }

    fun deleteTrade(id: Long) {
        _trades.update { list -> list.filterNot { it.id == id } }
        tradeStore.save(_trades.value)
    }

    fun saveSettings(s: Settings) {
        val keyChanged = s.twelveDataKey != _settings.value.twelveDataKey
        val sessionChanged = s.sessionOnly != _settings.value.sessionOnly
        _settings.value = s
        settingsStore.save(s)
        SignalAlerts.schedule(getApplication(), s.alertsEnabled)
        if (keyChanged || sessionChanged) { refreshJob?.cancel(); refresh() }
        // Re-score the cached backtest so it matches the new filter setting (no re-download).
        val snap = history
        if (sessionChanged && snap != null && !keyChanged) {
            viewModelScope.launch { _backtest.value = replay(snap) }
        } else if (keyChanged) {
            history = null
            _backtest.value = BacktestState()
        }
    }
}
