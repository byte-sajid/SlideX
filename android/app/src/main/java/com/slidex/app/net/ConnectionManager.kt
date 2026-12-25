package com.slidex.app.net

import android.content.Context
import android.os.Build
import android.util.Log
import com.slidex.app.BuildConfig
import com.slidex.app.RemoteService
import com.slidex.app.sensor.GyroStreamer
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.util.concurrent.atomic.AtomicBoolean

data class RemoteUiState(
    val host: PairedHost?,
    val connection: ConnState,
    val laserActive: Boolean,
    val inputBackend: String,
    val welcome: WelcomeInfo?,
    val settings: AppSettings,
    val notice: String?,
    val desktopLaser: DesktopLaserSettings,
) {
    val isConnected: Boolean get() = connection is ConnState.Connected
}

data class DesktopLaserSettings(
    val corePx: Float,
    val glowPx: Float,
    val color: String,
) {
    fun sanitized(): DesktopLaserSettings = copy(
        corePx = corePx.coerceIn(1f, 40f),
        glowPx = glowPx.coerceIn(2f, 120f),
        color = color.uppercase().takeIf { Regex("^#[0-9A-F]{6}$").matches(it) } ?: "#FF2A2A",
    )
}

private data class CoreState(
    val host: PairedHost?,
    val connection: ConnState,
    val laserActive: Boolean,
    val inputBackend: String,
    val settings: AppSettings,
)

/**
 * Owns the TCP session loop, UDP sender, gyro streamer and persisted settings.
 * One instance per process (created from the Application context).
 */
class ConnectionManager private constructor(context: Context) {
    private val appContext = context.applicationContext
    private val store = PairedHostStore(appContext)
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val deviceName: String = buildDeviceName()
    private val tcp = TcpClient(deviceName = deviceName, appVersion = BuildConfig.VERSION_NAME)
    private val udp = UdpMotionSender()
    private val gyro = GyroStreamer(appContext) { dx, dy -> udp.send(dx, dy) }
    private val networkMonitor = NetworkMonitor(appContext) {
        scope.launch { reconnectSignal.trySend(Unit) }
    }
    private val reconnectSignal = Channel<Unit>(Channel.CONFLATED)
    private val laserHeld = AtomicBoolean(false)

    /** RTT updates re-emit Connected on every pong; only edges are transitions. */
    private var wasConnected = false

    private val _hosts = MutableStateFlow(store.hosts())
    private val _host = MutableStateFlow(store.latest())
    private val _connection = MutableStateFlow<ConnState>(ConnState.Idle)
    private val _laserActive = MutableStateFlow(false)
    private val _inputBackend = MutableStateFlow("")
    private val _welcome = MutableStateFlow<WelcomeInfo?>(null)
    private val _settings = MutableStateFlow(store.settings())
    private val _desktopLaser = MutableStateFlow(
        DesktopLaserSettings(_settings.value.pointerCorePx, _settings.value.pointerGlowPx, _settings.value.pointerColor),
    )
    private val _notice = MutableStateFlow<String?>(null)

    private var connectJob: Job? = null
    private var noticeJob: Job? = null
    private var pointerSettingsJob: Job? = null

    val hosts: StateFlow<List<PairedHost>> = _hosts.asStateFlow()
    val settings: StateFlow<AppSettings> = _settings.asStateFlow()
    val welcome: StateFlow<WelcomeInfo?> = _welcome.asStateFlow()

    val uiState: StateFlow<RemoteUiState> = combine(
        _host,
        _connection,
        _laserActive,
        _inputBackend,
        _settings,
    ) { host, connection, laser, backend, settings ->
        CoreState(host, connection, laser, backend, settings)
    }.combine(_notice) { core, notice ->
        RemoteUiState(
            host = core.host,
            connection = core.connection,
            laserActive = core.laserActive,
            inputBackend = core.inputBackend,
            welcome = _welcome.value,
            settings = core.settings,
            notice = notice,
            desktopLaser = _desktopLaser.value,
        )
    }.stateIn(
        scope = scope,
        started = SharingStarted.Eagerly,
        initialValue = RemoteUiState(
            host = _host.value,
            connection = ConnState.Idle,
            laserActive = false,
            inputBackend = "",
            welcome = null,
            settings = _settings.value,
            notice = null,
            desktopLaser = _desktopLaser.value,
        ),
    )

    val isConnected: Boolean get() = tcp.connected
    val udpPacketsSent: Long get() = udp.packetsSent

    init {
        tcp.listener = object : TcpClient.Listener {
            override fun onState(state: ConnState) {
                _connection.value = state
                val connected = state is ConnState.Connected
                when {
                    connected -> {
                        if (!wasConnected) {
                            // One startForegroundService per connection edge.
                            // Repeating it on every RTT update made the system
                            // kill the process: startForeground() is not called
                            // again while the service is already foreground.
                            RemoteService.start(appContext)
                            // Resume a held laser only when the link really came
                            // back. Doing this on every RTT update would re-center
                            // the dot and reset the gyro filter every heartbeat.
                            if (laserHeld.get()) restoreLaser()
                        }
                    }

                    state is ConnState.RePairRequired || state is ConnState.Idle -> Unit

                    else -> {
                        // Connecting/handshaking/disconnected/desktop-closed: motion is suspended.
                        stopStreaming()
                    }
                }
                wasConnected = connected
            }

            override fun onWelcome(info: WelcomeInfo) {
                _welcome.value = info
                scope.launch { tcp.sendLaserSettings(_settings.value) }
            }

            override fun onLaserState(state: LaserStateInfo) {
                _laserActive.value = state.active
                _inputBackend.value = state.backend
            }

            override fun onRemoteSettings(actions: Map<String, String>, laser: Map<String, Any>) {
                val old = _desktopLaser.value
                val clean = DesktopLaserSettings(
                    corePx = (laser["core_px"] as? Number)?.toFloat() ?: old.corePx,
                    glowPx = (laser["glow_px"] as? Number)?.toFloat() ?: old.glowPx,
                    color = laser["color"] as? String ?: old.color,
                ).sanitized()
                _desktopLaser.value = clean
                val updated = _settings.value.copy(
                    pointerCorePx = clean.corePx,
                    pointerGlowPx = clean.glowPx,
                    pointerColor = clean.color,
                ).sanitized()
                if (updated != _settings.value) {
                    _settings.value = updated
                    store.saveSettings(updated)
                }
            }

            override fun onAck(id: String, ok: Boolean, error: String?) {
                if (ok) return
                when (error) {
                    "injection_unavailable" -> notify(
                        "Desktop cannot inject keys. On Wayland install ydotool; elsewhere install pynput.",
                    )

                    "injection_failed" -> notify("Key injection failed on the desktop.")
                    "rate_limited" -> notify("Too many commands — slow down.")
                    else -> error?.let { notify("Desktop rejected command: $it") }
                }
            }

            override fun onServerError(code: String, message: String) {
                if (message.isNotEmpty()) notify(message)
            }
        }
    }

    fun onForeground() {
        networkMonitor.start()
        val host = _host.value ?: return
        if (_connection.value is ConnState.RePairRequired) return
        RemoteService.start(appContext)
        if (connectJob?.isActive != true) {
            connectJob = scope.launch { connectionLoop(host) }
        }
    }

    fun onBackground() {
        networkMonitor.stop()
    }

    fun connect(host: PairedHost) {
        val stamped = host.copy(lastConnectedAt = System.currentTimeMillis())
        _host.value = stamped
        _hosts.value = store.save(stamped)
        _welcome.value = null
        _notice.value = null
        _laserActive.value = false
        _connection.value = ConnState.Connecting(0)
        stopStreaming()
        RemoteService.start(appContext)
        connectJob?.cancel()
        connectJob = scope.launch { connectionLoop(stamped) }
    }

    fun reconnectNow() {
        val host = _host.value ?: return
        if (connectJob?.isActive == true) {
            scope.launch { reconnectSignal.trySend(Unit) }
            return
        }
        _connection.value = ConnState.Connecting(0)
        connectJob = scope.launch { connectionLoop(host) }
    }

    fun disconnect() {
        connectJob?.cancel()
        connectJob = null
        laserHeld.set(false)
        stopStreaming()
        _inputBackend.value = ""
        _welcome.value = null
        _notice.value = null
        _connection.value = ConnState.Idle
        RemoteService.stop(appContext)
        scope.launch {
            withContext(NonCancellable + Dispatchers.IO) {
                tcp.sayGoodbye()
                tcp.close()
            }
        }
    }

    fun forget(host: PairedHost) {
        val remaining = store.remove(host)
        _hosts.value = remaining
        val current = _host.value
        if (current != null && current.host == host.host && current.tcpPort == host.tcpPort) {
            disconnect()
            _host.value = remaining.maxByOrNull { it.lastConnectedAt }
        }
    }

    fun updateSettings(updated: AppSettings) {
        val clean = updated.sanitized()
        val previous = _settings.value
        _settings.value = clean
        store.saveSettings(clean)
        gyro.updateSettings(clean)
        if (previous.pointerCorePx != clean.pointerCorePx ||
            previous.pointerGlowPx != clean.pointerGlowPx ||
            previous.pointerColor != clean.pointerColor
        ) {
            pointerSettingsJob?.cancel()
            pointerSettingsJob = scope.launch {
                delay(120)
                if (tcp.connected) tcp.sendLaserSettings(_settings.value)
            }
        }
    }

    fun clearNotice() {
        noticeJob?.cancel()
        _notice.value = null
    }

    fun next() = command(Action.NEXT)

    fun prev() = command(Action.PREV)

    fun start() = command(Action.START)

    fun black() = command(Action.BLACK)

    fun exitSlideshow() = command(Action.EXIT)

    fun recenter() = command(Action.RECENTER)

    /** One tap turns the dot on, the next tap turns it off. */
    fun toggleLaser() {
        if (laserHeld.get()) laserUp() else laserDown()
    }

    fun laserDown() {
        if (!laserHeld.compareAndSet(false, true)) return
        val host = _host.value
        if (host == null || !tcp.connected) {
            laserHeld.set(false)
            return
        }
        scope.launch {
            if (!udp.open(host.host, host.udpPort, host.token)) {
                notify("Could not open the motion channel. Check the network.")
                laserHeld.set(false)
                return@launch
            }
            // Command first, then the re-center datagram, then the stream: the
            // desktop ignores motion until it has seen laser_on.
            tcp.sendCommand(Action.LASER_ON)
            udp.send(0f, 0f, center = true)
            if (!gyro.start(_settings.value) && !gyro.available) {
                notify("No gyroscope on this device — the laser dot stays centered.")
            }
            _laserActive.value = true
        }
    }

    fun laserUp() {
        if (!laserHeld.compareAndSet(true, false)) {
            _laserActive.value = false
            return
        }
        gyro.stop()
        _laserActive.value = false
        scope.launch { tcp.sendCommand(Action.LASER_OFF) }
    }

    private fun command(action: Action) {
        scope.launch { tcp.sendCommand(action) }
    }

    private fun restoreLaser() {
        val host = _host.value ?: return
        scope.launch {
            if (!udp.open(host.host, host.udpPort, host.token)) return@launch
            if (!tcp.sendCommand(Action.LASER_ON)) return@launch
            udp.send(0f, 0f, center = true)
            gyro.start(_settings.value)
            _laserActive.value = true
        }
    }

    private fun stopStreaming() {
        gyro.stop()
        udp.close()
        _laserActive.value = false
    }

    private suspend fun connectionLoop(initial: PairedHost) {
        var attempt = 0
        while (currentCoroutineContext().isActive) {
            val result = tcp.runSession(initial, attempt)
            Log.d(TAG, "session ended: $result (attempt $attempt)")
            when (result) {
                is SessionResult.AuthFailed -> {
                    stopStreaming()
                    _connection.value = ConnState.RePairRequired(authMessage(result))
                    return
                }

                SessionResult.DesktopShutdown -> {
                    stopStreaming()
                    _connection.value = ConnState.DesktopClosed("Desktop closed — retrying in 5 s")
                    withTimeoutOrNull(SHUTDOWN_RETRY_MS) { reconnectSignal.receive() }
                    attempt = 0
                }

                is SessionResult.Closed -> {
                    stopStreaming()
                    attempt += 1
                    val wait = backoffMs(attempt)
                    _connection.value = ConnState.Disconnected(disconnectMessage(result.reason), wait)
                    withTimeoutOrNull(wait) { reconnectSignal.receive() }
                }
            }
        }
    }

    private fun authMessage(result: SessionResult.AuthFailed): String = when (result.code) {
        "bad_token", "missing_token" -> "Token rejected — re-pair with the desktop."
        "banned" -> "Too many attempts from this phone. Wait 60 s, then re-pair."
        "unsupported_version" -> "Desktop runs a different protocol version — update the app."
        else -> result.message.ifBlank { "Authentication failed." }
    }

    private fun disconnectMessage(reason: String): String = when (reason) {
        "connect_refused" -> "Desktop not reachable — is SlideX running?"
        "connect_timeout", "unreachable", "unknown_host" -> "Desktop unreachable on this network."
        "hello_timeout" -> "Desktop did not answer the handshake."
        "heartbeat_timeout" -> "Heartbeat lost — reconnecting…"
        "write_failed", "io_error", "eof" -> "Connection lost — reconnecting…"
        else -> "Disconnected — reconnecting…"
    }

    private fun backoffMs(attempt: Int): Long {
        val step = BACKOFF_MS.getOrElse(attempt - 1) { BACKOFF_MS.last() }
        return step
    }

    private fun notify(message: String) {
        _notice.value = message
        noticeJob?.cancel()
        noticeJob = scope.launch {
            delay(NOTICE_MS)
            _notice.value = null
        }
    }

    companion object {
        private const val TAG = "SlideX"
        private val BACKOFF_MS = longArrayOf(500, 1000, 2000, 4000, 5000)
        private const val SHUTDOWN_RETRY_MS = 5000L
        private const val NOTICE_MS = 7000L

        @Volatile
        private var instance: ConnectionManager? = null

        fun get(context: Context): ConnectionManager = instance ?: synchronized(this) {
            instance ?: ConnectionManager(context.applicationContext).also { instance = it }
        }

        private fun buildDeviceName(): String {
            val manufacturer = Build.MANUFACTURER.orEmpty().trim()
            val model = Build.MODEL.orEmpty().trim()
            val combined = listOf(manufacturer, model)
                .filter { it.isNotEmpty() }
                .joinToString(" ")
                .replaceFirstChar { if (it.isLowerCase()) it.titlecase() else it.toString() }
            return combined.ifEmpty { "Android" }.take(48)
        }
    }
}
