package com.slidebeam.app.ui

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.slidebeam.app.net.ConnState
import com.slidebeam.app.net.RemoteUiState
import com.slidebeam.app.ui.theme.Sb

@Composable
fun RemoteScreen(
    state: RemoteUiState,
    onPrev: () -> Unit,
    onNext: () -> Unit,
    onStart: () -> Unit,
    onBlack: () -> Unit,
    onExit: () -> Unit,
    onLaserDown: () -> Unit,
    onLaserUp: () -> Unit,
    onRecenter: () -> Unit,
    onSettings: () -> Unit,
    onReconnect: () -> Unit,
    onRepair: () -> Unit,
    onOpenPairing: () -> Unit,
    onRemoteVisible: (Boolean) -> Unit,
    modifier: Modifier = Modifier,
) {
    val connected = state.isConnected
    var confirmExit by remember { mutableStateOf(false) }
    val view = LocalView.current

    DisposableEffect(Unit) {
        onRemoteVisible(true)
        onDispose {
            onRemoteVisible(false)
            onLaserUp()
        }
    }
    DisposableEffect(connected) {
        view.keepScreenOn = connected
        onDispose { view.keepScreenOn = false }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(Sb.Background)
            .safeDrawingPadding()
            .padding(horizontal = 16.dp, vertical = 8.dp),
    ) {
        StatusHeader(state = state, onSettings = onSettings)
        ConnectionBanner(
            state = state,
            onReconnect = onReconnect,
            onRepair = onRepair,
            onOpenPairing = onOpenPairing,
        )

        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            RemoteButton(
                label = "PREV",
                hint = "Left",
                enabled = connected,
                modifier = Modifier
                    .weight(1f)
                    .height(96.dp),
                onClick = onPrev,
            )
            RemoteButton(
                label = "NEXT",
                hint = "Right",
                enabled = connected,
                modifier = Modifier
                    .weight(1f)
                    .height(96.dp),
                onClick = onNext,
            )
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            RemoteButton(
                label = "START",
                hint = "F5",
                enabled = connected,
                modifier = Modifier
                    .weight(1f)
                    .height(74.dp),
                onClick = onStart,
            )
            RemoteButton(
                label = "BLACK",
                hint = "B",
                enabled = connected,
                modifier = Modifier
                    .weight(1f)
                    .height(74.dp),
                onClick = onBlack,
            )
            RemoteButton(
                label = "EXIT",
                hint = "Esc",
                enabled = connected,
                danger = true,
                modifier = Modifier
                    .weight(1f)
                    .height(74.dp),
                onClick = { confirmExit = true },
            )
        }
        Spacer(Modifier.height(10.dp))
        LaserPad(
            state = state,
            enabled = connected,
            onDown = onLaserDown,
            onUp = onLaserUp,
            modifier = Modifier
                .weight(1f)
                .fillMaxWidth(),
        )
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = onRecenter, enabled = connected) {
                Text(
                    "Center dot",
                    color = if (connected) Sb.Muted else Sb.Muted.copy(alpha = 0.4f),
                    fontSize = 13.sp,
                )
            }
            Spacer(Modifier.weight(1f))
            TextButton(onClick = onOpenPairing) {
                Text("Pair another desktop", color = Sb.Muted, fontSize = 13.sp)
            }
        }
    }

    if (confirmExit) {
        AlertDialog(
            onDismissRequest = { confirmExit = false },
            title = { Text("Leave the slideshow?") },
            text = {
                Text(
                    "This sends Esc to the desktop. You can reopen the slideshow from the remote " +
                        "or with the Start button.",
                )
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        confirmExit = false
                        onExit()
                    },
                ) {
                    Text("Send Esc", color = Sb.Accent, fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                TextButton(onClick = { confirmExit = false }) { Text("Cancel", color = Sb.Muted) }
            },
            containerColor = Sb.Surface,
            titleContentColor = Sb.Text,
            textContentColor = Sb.Muted,
        )
    }
}

@Composable
private fun StatusHeader(state: RemoteUiState, onSettings: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Box(
            modifier = Modifier
                .size(11.dp)
                .clip(CircleShape)
                .background(statusColor(state.connection)),
        )
        Spacer(Modifier.width(9.dp))
        Column(Modifier.weight(1f)) {
            Text(
                text = statusText(state.connection),
                color = Sb.Text,
                fontSize = 15.sp,
                fontWeight = FontWeight.SemiBold,
            )
            val subtitle = state.host?.let { host ->
                val name = host.deviceName.ifBlank { "Desktop" }
                "$name · ${host.addressLabel}"
            } ?: "No desktop paired"
            Text(
                text = subtitle,
                color = Sb.Muted,
                fontSize = 12.sp,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        IconButton(onClick = onSettings) {
            Icon(Icons.Filled.Settings, contentDescription = "Settings", tint = Sb.Muted)
        }
    }
}

@Composable
private fun ConnectionBanner(
    state: RemoteUiState,
    onReconnect: () -> Unit,
    onRepair: () -> Unit,
    onOpenPairing: () -> Unit,
) {
    val connection = state.connection
    val backendDown = state.inputBackend == "none" ||
        state.inputBackend.startsWith("Keyboard injection unavailable")
    val notice = state.notice

    when {
        connection is ConnState.RePairRequired -> {
            Spacer(Modifier.height(8.dp))
            Banner(connection.message, "Re-pair", onRepair, Sb.Accent)
        }

        connection is ConnState.Disconnected -> {
            Spacer(Modifier.height(8.dp))
            Banner(connection.message, "Retry now", onReconnect, Sb.Amber)
        }

        connection is ConnState.DesktopClosed -> {
            Spacer(Modifier.height(8.dp))
            Banner(connection.message, "Retry now", onReconnect, Sb.Amber)
        }

        connection is ConnState.Connecting -> {
            Spacer(Modifier.height(8.dp))
            Banner("Connecting to ${state.host?.addressLabel ?: "desktop"}…", null, {}, Sb.Amber)
        }

        connection is ConnState.Handshaking -> {
            Spacer(Modifier.height(8.dp))
            Banner("Authenticating…", null, {}, Sb.Amber)
        }

        state.host == null -> {
            Spacer(Modifier.height(8.dp))
            Banner("No desktop paired yet", "Pair", onOpenPairing, Sb.Amber)
        }

        connection is ConnState.Idle -> {
            Spacer(Modifier.height(8.dp))
            Banner("Not connected", "Connect", onReconnect, Sb.Muted)
        }

        notice != null -> {
            Spacer(Modifier.height(8.dp))
            Banner(notice, null, {}, Sb.Amber)
        }

        backendDown && connection is ConnState.Connected -> {
            Spacer(Modifier.height(8.dp))
            Banner("Desktop cannot inject keys — slide buttons will not work.", null, {}, Sb.Amber)
        }
    }
}

@Composable
private fun Banner(
    message: String,
    action: String?,
    onAction: () -> Unit,
    accent: Color,
) {
    Surface(
        color = accent.copy(alpha = 0.12f),
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, accent.copy(alpha = 0.35f)),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Row(
            modifier = Modifier.padding(start = 12.dp, end = 4.dp, top = 4.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = message,
                color = Sb.Text,
                fontSize = 13.sp,
                lineHeight = 18.sp,
                modifier = Modifier
                    .weight(1f)
                    .padding(vertical = 8.dp),
            )
            if (action != null) {
                TextButton(onClick = onAction) {
                    Text(action, color = accent, fontSize = 13.sp, fontWeight = FontWeight.SemiBold)
                }
            }
        }
    }
}

@Composable
private fun RemoteButton(
    label: String,
    hint: String,
    enabled: Boolean,
    modifier: Modifier = Modifier,
    danger: Boolean = false,
    onClick: () -> Unit,
) {
    val container = when {
        !enabled -> Sb.Surface
        danger -> Sb.AccentMuted
        else -> Sb.SurfaceRaised
    }
    val content = when {
        !enabled -> Sb.Muted.copy(alpha = 0.45f)
        danger -> Sb.Accent
        else -> Sb.Text
    }
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier,
        shape = RoundedCornerShape(20.dp),
        colors = ButtonDefaults.buttonColors(
            containerColor = container,
            contentColor = content,
            disabledContainerColor = Sb.Surface,
            disabledContentColor = Sb.Muted.copy(alpha = 0.4f),
        ),
        contentPadding = PaddingValues(4.dp),
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                text = label,
                fontSize = 19.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = 1.sp,
            )
            Text(text = hint, fontSize = 11.sp, color = content.copy(alpha = 0.65f))
        }
    }
}

@Composable
private fun LaserPad(
    state: RemoteUiState,
    enabled: Boolean,
    onDown: () -> Unit,
    onUp: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val active = state.laserActive
    val pulse by rememberInfiniteTransition(label = "laser-pulse").animateFloat(
        initialValue = 0.55f,
        targetValue = 1f,
        animationSpec = infiniteRepeatable(
            animation = tween(durationMillis = 700, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse,
        ),
        label = "laser-alpha",
    )

    val gestureModifier = if (enabled) {
        Modifier.pointerInput(Unit) {
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = false)
                down.consume()
                onDown()
                var pressed = true
                while (pressed) {
                    val event = awaitPointerEvent()
                    val change = event.changes.firstOrNull { it.id == down.id }
                    if (change == null || !change.pressed) {
                        pressed = false
                        onUp()
                    }
                }
            }
        }
    } else {
        Modifier
    }

    Box(
        modifier = modifier
            .clip(RoundedCornerShape(24.dp))
            .background(if (active) Color(0xFF1B0606) else Sb.Surface)
            .border(2.dp, if (active) Sb.Accent else Sb.Border, RoundedCornerShape(24.dp))
            .then(gestureModifier),
        contentAlignment = Alignment.Center,
    ) {
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.padding(horizontal = 18.dp, vertical = 12.dp),
        ) {
            Box(
                modifier = Modifier
                    .size(if (active) 52.dp else 40.dp)
                    .clip(CircleShape)
                    .background(if (active) Sb.Accent.copy(alpha = pulse) else Sb.Border),
            )
            Spacer(Modifier.height(12.dp))
            Text(
                text = when {
                    active -> "LASER ON"
                    enabled -> "HOLD TO AIM"
                    else -> "OFFLINE"
                },
                color = if (active) Sb.Accent else Sb.Text,
                fontSize = 18.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = 1.2.sp,
            )
            Spacer(Modifier.height(4.dp))
            Text(
                text = when {
                    active -> "Move your phone — release to hide the dot"
                    enabled -> "Press and hold, then tilt the phone"
                    else -> "Connect to enable the laser"
                },
                color = Sb.Muted,
                fontSize = 13.sp,
            )
        }
    }
}

internal fun statusText(connection: ConnState): String = when (connection) {
    is ConnState.Idle -> "Not connected"
    is ConnState.Connecting -> "Connecting…"
    is ConnState.Handshaking -> "Authenticating…"
    is ConnState.Connected ->
        if (connection.rttMs > 0L) "Connected · ${connection.rttMs} ms" else "Connected"

    is ConnState.Disconnected -> "Disconnected"
    is ConnState.RePairRequired -> "Token rejected"
    is ConnState.DesktopClosed -> "Desktop closed"
}

internal fun statusColor(connection: ConnState): Color = when (connection) {
    is ConnState.Connected -> Sb.Green
    is ConnState.Connecting, is ConnState.Handshaking, is ConnState.Disconnected, is ConnState.DesktopClosed -> Sb.Amber
    is ConnState.RePairRequired -> Sb.Accent
    is ConnState.Idle -> Sb.Muted
}
