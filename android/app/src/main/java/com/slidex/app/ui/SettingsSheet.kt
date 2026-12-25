package com.slidex.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.BottomSheetDefaults
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.slidex.app.net.AppSettings
import com.slidex.app.net.RemoteUiState
import com.slidex.app.ui.theme.Sb
import java.util.Locale

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SettingsSheet(
    state: RemoteUiState,
    udpPackets: Long,
    onChange: (AppSettings) -> Unit,
    onReconnect: () -> Unit,
    onDisconnect: () -> Unit,
    onForget: () -> Unit,
    onDismiss: () -> Unit,
) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val settings = state.settings

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = Sb.Surface,
        contentColor = Sb.Text,
        dragHandle = { BottomSheetDefaults.DragHandle(color = Sb.Border) },
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .navigationBarsPadding(),
        ) {
            Text("Laser & controls", color = Sb.Text, fontSize = 22.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(4.dp))
            Text(
                "Tune how the dot follows your phone. Changes apply live.",
                color = Sb.Muted,
                fontSize = 13.sp,
            )
            Spacer(Modifier.height(18.dp))

            Text("Desktop pointer", color = Sb.Text, fontSize = 16.sp, fontWeight = FontWeight.SemiBold)
            Spacer(Modifier.height(6.dp))
            SliderRow(
                title = "Dot size",
                valueLabel = String.format(Locale.US, "%.0f px", state.desktopLaser.corePx),
                value = state.desktopLaser.corePx,
                range = 2f..20f,
                onChange = { onChange(settings.copy(pointerCorePx = it)) },
            )
            SliderRow(
                title = "Glow size",
                valueLabel = String.format(Locale.US, "%.0f px", state.desktopLaser.glowPx),
                value = state.desktopLaser.glowPx,
                range = 8f..80f,
                onChange = { onChange(settings.copy(pointerGlowPx = it)) },
            )
            PointerColorPicker(
                color = state.desktopLaser.color,
                onChange = { onChange(settings.copy(pointerColor = it)) },
            )

            Spacer(Modifier.height(12.dp))
            HorizontalDivider(color = Sb.Border)
            Spacer(Modifier.height(12.dp))

            SliderRow(
                title = "Sensitivity",
                valueLabel = String.format(Locale.US, "%.2f×", settings.sensitivity),
                value = settings.sensitivity,
                range = AppSettings.MIN_SENSITIVITY..AppSettings.MAX_SENSITIVITY,
                onChange = { onChange(settings.copy(sensitivity = it)) },
            )
            SliderRow(
                title = "Deadzone",
                valueLabel = String.format(Locale.US, "%.3f rad/s", settings.deadzone),
                value = settings.deadzone,
                range = 0f..0.12f,
                onChange = { onChange(settings.copy(deadzone = it)) },
            )

            ToggleRow(
                title = "Invert horizontal",
                subtitle = "Use if the dot moves the wrong way left/right",
                checked = settings.invertX,
                onChange = { onChange(settings.copy(invertX = it)) },
            )
            ToggleRow(
                title = "Invert vertical",
                subtitle = "Use if the dot moves the wrong way up/down",
                checked = settings.invertY,
                onChange = { onChange(settings.copy(invertY = it)) },
            )
            ToggleRow(
                title = "Haptics",
                subtitle = "Short vibration on buttons and laser",
                checked = settings.haptics,
                onChange = { onChange(settings.copy(haptics = it)) },
            )

            Spacer(Modifier.height(14.dp))
            HorizontalDivider(color = Sb.Border)
            Spacer(Modifier.height(14.dp))

            InfoRow("Session", state.welcome?.session?.ifBlank { "—" } ?: "—")
            InfoRow("Desktop", state.welcome?.let { "${it.os.ifBlank { "?" }} · v${it.version.ifBlank { "?" }}" } ?: "—")
            InfoRow(
                "Input backend",
                when (state.inputBackend) {
                    "" -> "—"
                    "none" -> "unavailable"
                    else -> state.inputBackend
                },
            )
            InfoRow("UDP packets sent", udpPackets.toString())
            state.host?.let { host ->
                InfoRow("Address", "${host.addressLabel} · UDP ${host.udpPort}")
            }

            Spacer(Modifier.height(18.dp))

            OutlinedButton(
                onClick = onReconnect,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(52.dp),
                shape = RoundedCornerShape(16.dp),
                border = BorderStroke(1.dp, Sb.Border),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Sb.Text),
            ) {
                Text("Reconnect now")
            }
            Spacer(Modifier.height(8.dp))
            OutlinedButton(
                onClick = onDisconnect,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(52.dp),
                shape = RoundedCornerShape(16.dp),
                border = BorderStroke(1.dp, Sb.Border),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = Sb.Muted),
            ) {
                Text("Disconnect")
            }

            state.host?.let { host ->
                Spacer(Modifier.height(8.dp))
                Surface(
                    color = Sb.AccentMuted,
                    shape = RoundedCornerShape(16.dp),
                    modifier = Modifier.fillMaxWidth(),
                ) {
                    Button(
                        onClick = onForget,
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(52.dp),
                        shape = RoundedCornerShape(16.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Color.Transparent,
                            contentColor = Sb.Accent,
                        ),
                    ) {
                        Text("Forget ${host.deviceName.ifBlank { host.addressLabel }}")
                    }
                }
            }

            Spacer(Modifier.height(26.dp))
        }
    }
}

@Composable
private fun PointerColorPicker(color: String, onChange: (String) -> Unit) {
    val presets = listOf("#FF2A2A", "#FF8A00", "#FFD400", "#35C759", "#00B7FF", "#5E6BFF", "#D946EF", "#FFFFFF")
    Column(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
        Text("Pointer colour", color = Sb.Text, fontSize = 15.sp)
        Spacer(Modifier.height(8.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
            presets.forEach { preset ->
                Surface(
                    modifier = Modifier
                        .weight(1f)
                        .height(34.dp)
                        .clickable { onChange(preset) },
                    shape = RoundedCornerShape(50),
                    color = parseColor(preset),
                    border = BorderStroke(if (preset.equals(color, ignoreCase = true)) 3.dp else 1.dp, if (preset.equals(color, ignoreCase = true)) Sb.Text else Sb.Border),
                ) {}
            }
        }
        Text("Selected: ${color.uppercase()}", color = Sb.Muted, fontSize = 12.sp)
    }
}

private fun parseColor(value: String): Color = try {
    Color(android.graphics.Color.parseColor(value))
} catch (_: IllegalArgumentException) {
    Color(0xFFFF2A2A)
}

@Composable
private fun SliderRow(
    title: String,
    valueLabel: String,
    value: Float,
    range: ClosedFloatingPointRange<Float>,
    onChange: (Float) -> Unit,
) {
    Column(Modifier.padding(vertical = 6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(title, color = Sb.Text, fontSize = 15.sp)
            Spacer(Modifier.weight(1f))
            Text(valueLabel, color = Sb.Muted, fontSize = 13.sp)
        }
        Slider(
            value = value,
            onValueChange = onChange,
            valueRange = range,
            colors = SliderDefaults.colors(
                thumbColor = Sb.Accent,
                activeTrackColor = Sb.Accent,
                inactiveTrackColor = Sb.Border,
            ),
        )
    }
}

@Composable
private fun ToggleRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    onChange: (Boolean) -> Unit,
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, color = Sb.Text, fontSize = 15.sp)
            Text(subtitle, color = Sb.Muted, fontSize = 12.sp)
        }
        Switch(
            checked = checked,
            onCheckedChange = onChange,
            colors = SwitchDefaults.colors(
                checkedThumbColor = Color.White,
                checkedTrackColor = Sb.Accent,
                uncheckedThumbColor = Sb.Muted,
                uncheckedTrackColor = Sb.SurfaceRaised,
                uncheckedBorderColor = Sb.Border,
            ),
        )
    }
}

@Composable
private fun InfoRow(label: String, value: String) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 3.dp),
    ) {
        Text(label, color = Sb.Muted, fontSize = 13.sp, modifier = Modifier.width(130.dp))
        Text(value, color = Sb.Text, fontSize = 13.sp, modifier = Modifier.weight(1f))
    }
}
