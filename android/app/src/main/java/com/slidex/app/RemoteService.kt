package com.slidex.app

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.os.IBinder
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.slidex.app.net.ConnState
import com.slidex.app.net.ConnectionManager
import com.slidex.app.net.RemoteUiState
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch

/**
 * Keeps the control session alive when the app is not in front. The ongoing
 * notification doubles as the remote "task list": Prev / Next / Disconnect
 * work without reopening the activity.
 */
class RemoteService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var observeJob: Job? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        ensureChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val manager = ConnectionManager.get(this)
        when (intent?.action) {
            ACTION_PREV -> manager.prev()
            ACTION_NEXT -> manager.next()
            ACTION_BLACK -> manager.black()
            ACTION_DISCONNECT -> {
                manager.disconnect()
                stopSelf()
                return START_NOT_STICKY
            }
        }

        // Required on every startForegroundService() request, including while
        // the service is already foreground; skipping it makes Android kill the
        // process with ForegroundServiceDidNotStartInTimeException.
        startForeground(NOTIFICATION_ID, buildNotification(manager.uiState.value))
        if (observeJob == null) {
            observeJob = scope.launch {
                manager.uiState
                    .map { notificationSignature(it) }
                    .distinctUntilChanged()
                    .collect {
                        notificationManager().notify(
                            NOTIFICATION_ID,
                            buildNotification(manager.uiState.value),
                        )
                    }
            }
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        observeJob?.cancel()
        super.onDestroy()
    }

    private fun ensureChannel() {
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Remote session",
            NotificationManager.IMPORTANCE_LOW,
        ).apply {
            description = "SlideX connection status and quick slide buttons"
            setShowBadge(false)
            enableLights(false)
            enableVibration(false)
            setSound(null, null)
        }
        notificationManager().createNotificationChannel(channel)
    }

    private fun notificationManager(): NotificationManager =
        getSystemService(NotificationManager::class.java)

    private fun buildNotification(state: RemoteUiState): Notification {
        val open = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_stat_slidex)
            .setContentTitle("SlideX")
            .setContentText(notificationText(state))
            .setContentIntent(open)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setSilent(true)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .addAction(0, "Prev", servicePending(ACTION_PREV, 1))
            .addAction(0, "Next", servicePending(ACTION_NEXT, 2))
            .addAction(0, "Disconnect", servicePending(ACTION_DISCONNECT, 3))
            .build()
    }

    private fun servicePending(action: String, requestCode: Int): PendingIntent = PendingIntent.getService(
        this,
        requestCode,
        Intent(this, RemoteService::class.java).setAction(action),
        PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
    )

    private fun notificationSignature(state: RemoteUiState): String =
        "${state.connection.javaClass.simpleName}:${state.host?.addressLabel}:${state.laserActive}"

    private fun notificationText(state: RemoteUiState): String {
        val where = state.host?.let { "${it.deviceName.ifBlank { "Desktop" }} · ${it.addressLabel}" }
            ?: "No desktop paired"
        return when (val connection = state.connection) {
            is ConnState.Connected -> {
                val laser = if (state.laserActive) " · laser on" else ""
                "Connected to $where$laser"
            }

            is ConnState.Connecting, ConnState.Handshaking -> "Connecting to $where…"
            is ConnState.Disconnected -> "Disconnected — retrying automatically"
            is ConnState.DesktopClosed -> "Desktop closed — waiting for it to restart"
            is ConnState.RePairRequired -> "Token rejected — open SlideX to re-pair"
            ConnState.Idle -> where
        }
    }

    companion object {
        private const val CHANNEL_ID = "slidex_remote"
        private const val NOTIFICATION_ID = 4801

        private const val ACTION_PREV = "com.slidex.app.PREV"
        private const val ACTION_NEXT = "com.slidex.app.NEXT"
        private const val ACTION_BLACK = "com.slidex.app.BLACK"
        private const val ACTION_DISCONNECT = "com.slidex.app.DISCONNECT"

        fun start(context: Context) {
            val intent = Intent(context, RemoteService::class.java)
            try {
                ContextCompat.startForegroundService(context, intent)
            } catch (_: Exception) {
                // Android may refuse a background FGS start; the in-app connection still works.
            }
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, RemoteService::class.java))
        }
    }
}
