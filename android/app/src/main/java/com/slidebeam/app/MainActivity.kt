package com.slidebeam.app

import android.Manifest
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.view.KeyEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.slidebeam.app.net.ConnectionManager
import com.slidebeam.app.net.PairedHost
import com.slidebeam.app.scan.QrScannerScreen
import com.slidebeam.app.ui.PairingScreen
import com.slidebeam.app.ui.RemoteScreen
import com.slidebeam.app.ui.SettingsSheet
import com.slidebeam.app.ui.theme.SlideBeamTheme
import com.slidebeam.app.util.Haptics

class MainActivity : ComponentActivity() {
    private lateinit var manager: ConnectionManager
    private lateinit var haptics: Haptics

    @Volatile
    private var remoteVisible = false

    private val notificationPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { /* A denied notification only hides the ongoing card; the session still works. */ }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        manager = ConnectionManager.get(this)
        haptics = Haptics(this)

        setContent {
            SlideBeamTheme {
                val state by manager.uiState.collectAsStateWithLifecycle()
                val hosts by manager.hosts.collectAsStateWithLifecycle()
                var showPairing by rememberSaveable { mutableStateOf(manager.hosts.value.isEmpty()) }
                var showScanner by rememberSaveable { mutableStateOf(false) }
                var showSettings by remember { mutableStateOf(false) }

                LaunchedEffect(Unit) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                        ContextCompat.checkSelfPermission(
                            this@MainActivity,
                            Manifest.permission.POST_NOTIFICATIONS,
                        ) != PackageManager.PERMISSION_GRANTED
                    ) {
                        notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
                    }
                }

                LaunchedEffect(state.isConnected) {
                    if (state.isConnected) showPairing = false
                }

                BackHandler(enabled = showScanner) { showScanner = false }
                BackHandler(enabled = !showPairing && !showScanner) { showPairing = true }

                if (showPairing) {
                    PairingScreen(
                        hosts = hosts,
                        connectedHost = state.host.takeIf { state.isConnected },
                        onScan = { showScanner = true },
                        onConnect = { host ->
                            tap()
                            manager.connect(host)
                            showPairing = false
                        },
                        onForget = { manager.forget(it) },
                        onOpenRemote = { showPairing = false },
                    )
                } else {
                    RemoteScreen(
                        state = state,
                        onPrev = {
                            tap()
                            manager.prev()
                        },
                        onNext = {
                            tap()
                            manager.next()
                        },
                        onStart = {
                            tap()
                            manager.start()
                        },
                        onBlack = {
                            tap()
                            manager.black()
                        },
                        onExit = {
                            tap()
                            manager.exitSlideshow()
                        },
                        onLaserDown = {
                            tap(20)
                            manager.laserDown()
                        },
                        onLaserUp = {
                            tap(20)
                            manager.laserUp()
                        },
                        onRecenter = {
                            tap()
                            manager.recenter()
                        },
                        onSettings = { showSettings = true },
                        onReconnect = {
                            tap()
                            manager.reconnectNow()
                        },
                        onRepair = {
                            manager.disconnect()
                            showPairing = true
                        },
                        onOpenPairing = { showPairing = true },
                        onRemoteVisible = { remoteVisible = it },
                    )
                }

                if (showScanner) {
                    QrScannerScreen(
                        onCode = { uri ->
                            showScanner = false
                            manager.connect(
                                PairedHost.fromUri(uri),
                            )
                            showPairing = false
                        },
                        onClose = { showScanner = false },
                    )
                }

                if (showSettings) {
                    SettingsSheet(
                        state = state,
                        udpPackets = manager.udpPacketsSent,
                        onChange = { manager.updateSettings(it) },
                        onReconnect = {
                            showSettings = false
                            manager.reconnectNow()
                        },
                        onDisconnect = {
                            showSettings = false
                            manager.disconnect()
                        },
                        onForget = {
                            showSettings = false
                            state.host?.let { host ->
                                manager.forget(host)
                                showPairing = true
                            }
                        },
                        onDismiss = { showSettings = false },
                    )
                }
            }
        }
    }

    override fun onStart() {
        super.onStart()
        manager.onForeground()
    }

    override fun onStop() {
        manager.onBackground()
        super.onStop()
    }

    /**
     * Volume keys drive the slides only while the remote is visible and a
     * session is live; otherwise they keep their normal volume behaviour.
     */
    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        if (remoteVisible && manager.isConnected) {
            when (keyCode) {
                KeyEvent.KEYCODE_VOLUME_UP -> {
                    if (event.repeatCount == 0) {
                        tap()
                        manager.next()
                    }
                    return true
                }

                KeyEvent.KEYCODE_VOLUME_DOWN -> {
                    if (event.repeatCount == 0) {
                        tap()
                        manager.prev()
                    }
                    return true
                }
            }
        }
        return super.onKeyDown(keyCode, event)
    }

    override fun onKeyUp(keyCode: Int, event: KeyEvent): Boolean {
        if (remoteVisible && manager.isConnected) {
            if (keyCode == KeyEvent.KEYCODE_VOLUME_UP || keyCode == KeyEvent.KEYCODE_VOLUME_DOWN) {
                return true
            }
        }
        return super.onKeyUp(keyCode, event)
    }

    private fun tap(millis: Long = 10L) {
        if (manager.settings.value.haptics) haptics.tick(millis)
    }
}
