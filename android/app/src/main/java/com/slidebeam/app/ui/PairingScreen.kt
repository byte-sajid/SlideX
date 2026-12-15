package com.slidebeam.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.slidebeam.app.net.PairedHost
import com.slidebeam.app.net.Protocol
import com.slidebeam.app.ui.theme.Sb
import java.util.Locale

data class ManualFormErrors(
    val ip: String? = null,
    val tcp: String? = null,
    val udp: String? = null,
    val token: String? = null,
) {
    val isValid: Boolean get() = ip == null && tcp == null && udp == null && token == null
}

@Composable
fun PairingScreen(
    hosts: List<PairedHost>,
    connectedHost: PairedHost?,
    onScan: () -> Unit,
    onConnect: (PairedHost) -> Unit,
    onForget: (PairedHost) -> Unit,
    onOpenRemote: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var manualOpen by rememberSaveable { mutableStateOf(hosts.isEmpty()) }
    var ip by rememberSaveable { mutableStateOf("") }
    var tcp by rememberSaveable { mutableStateOf(Protocol.DEFAULT_TCP_PORT.toString()) }
    var udp by rememberSaveable { mutableStateOf(Protocol.DEFAULT_UDP_PORT.toString()) }
    var token by rememberSaveable { mutableStateOf("") }
    var errors by remember { mutableStateOf(ManualFormErrors()) }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(Sb.Background)
            .safeDrawingPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 22.dp, vertical = 14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Box(
                modifier = Modifier
                    .size(38.dp)
                    .clip(CircleShape)
                    .background(Sb.Accent),
            )
            Spacer(Modifier.width(12.dp))
            Column {
                Text("SlideBeam", style = MaterialTheme.typography.headlineMedium, color = Sb.Text)
                Text(
                    "Presentation remote · no internet needed",
                    color = Sb.Muted,
                    fontSize = 13.sp,
                )
            }
        }

        Spacer(Modifier.height(22.dp))

        connectedHost?.let { host ->
            Surface(
                color = Sb.AccentMuted,
                shape = RoundedCornerShape(20.dp),
                border = BorderStroke(1.dp, Sb.Accent.copy(alpha = 0.5f)),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 16.dp, vertical = 14.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Box(
                        modifier = Modifier
                            .size(10.dp)
                            .clip(CircleShape)
                            .background(Sb.Green),
                    )
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text("Connected", fontWeight = FontWeight.SemiBold, color = Sb.Text)
                        Text(host.addressLabel, color = Sb.Muted, fontSize = 13.sp)
                    }
                    TextButton(onClick = onOpenRemote) { Text("Open remote") }
                }
            }
            Spacer(Modifier.height(18.dp))
        }

        Button(
            onClick = onScan,
            modifier = Modifier
                .fillMaxWidth()
                .height(88.dp),
            shape = RoundedCornerShape(22.dp),
            colors = ButtonDefaults.buttonColors(
                containerColor = Sb.Accent,
                contentColor = androidx.compose.ui.graphics.Color.White,
            ),
        ) {
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                Text("SCAN QR CODE", fontSize = 18.sp, fontWeight = FontWeight.Bold, letterSpacing = 1.sp)
                Text("Fastest way to pair", fontSize = 13.sp, color = androidx.compose.ui.graphics.Color.White.copy(alpha = 0.8f))
            }
        }

        Spacer(Modifier.height(10.dp))

        TextButton(onClick = { manualOpen = !manualOpen }, modifier = Modifier.fillMaxWidth()) {
            Text(
                text = if (manualOpen) "Hide manual entry" else "Enter code manually",
                color = Sb.Muted,
            )
        }

        if (manualOpen) {
            Spacer(Modifier.height(6.dp))
            Surface(
                color = Sb.Surface,
                shape = RoundedCornerShape(22.dp),
                border = BorderStroke(1.dp, Sb.Border),
                modifier = Modifier.fillMaxWidth(),
            ) {
                Column(Modifier.padding(16.dp)) {
                    Text("Desktop address", fontWeight = FontWeight.SemiBold, color = Sb.Text)
                    Spacer(Modifier.height(12.dp))
                    OutlinedTextField(
                        value = ip,
                        onValueChange = {
                            ip = it
                            errors = errors.copy(ip = null)
                        },
                        label = { Text("IP address") },
                        placeholder = { Text("192.168.1.20") },
                        singleLine = true,
                        isError = errors.ip != null,
                        supportingText = errors.ip?.let { message -> { Text(message) } },
                        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(6.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        OutlinedTextField(
                            value = tcp,
                            onValueChange = {
                                tcp = it.filter(Char::isDigit).take(5)
                                errors = errors.copy(tcp = null, udp = null)
                            },
                            label = { Text("TCP port") },
                            singleLine = true,
                            isError = errors.tcp != null,
                            supportingText = errors.tcp?.let { message -> { Text(message) } },
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                            modifier = Modifier.weight(1f),
                        )
                        OutlinedTextField(
                            value = udp,
                            onValueChange = {
                                udp = it.filter(Char::isDigit).take(5)
                                errors = errors.copy(udp = null)
                            },
                            label = { Text("UDP port") },
                            singleLine = true,
                            isError = errors.udp != null,
                            supportingText = errors.udp?.let { message -> { Text(message) } },
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                            modifier = Modifier.weight(1f),
                        )
                    }
                    Spacer(Modifier.height(6.dp))
                    OutlinedTextField(
                        value = token,
                        onValueChange = {
                            token = it.uppercase(Locale.US).take(Protocol.TOKEN_LENGTH)
                            errors = errors.copy(token = null)
                        },
                        label = { Text("6-character code") },
                        placeholder = { Text("K7M2QX") },
                        singleLine = true,
                        isError = errors.token != null,
                        supportingText = errors.token?.let { message -> { Text(message) } },
                        keyboardOptions = KeyboardOptions(
                            capitalization = KeyboardCapitalization.Characters,
                            keyboardType = KeyboardType.Ascii,
                        ),
                        modifier = Modifier.fillMaxWidth(),
                    )
                    Spacer(Modifier.height(8.dp))
                    Button(
                        onClick = {
                            val cleanIp = ip.trim()
                            val tcpPort = tcp.toIntOrNull()
                            val udpPort = udp.toIntOrNull()
                            val cleanToken = Protocol.normalizeToken(token)
                            val next = ManualFormErrors(
                                ip = if (!Protocol.isValidIpv4(cleanIp)) {
                                    "Enter a valid LAN IPv4 address"
                                } else {
                                    null
                                },
                                tcp = if (tcpPort == null || tcpPort !in 1..65535) "1–65535" else null,
                                udp = when {
                                    udpPort == null || udpPort !in 1..65535 -> "1–65535"
                                    udpPort == tcpPort -> "Must differ from TCP"
                                    else -> null
                                },
                                token = if (!Protocol.isValidToken(cleanToken)) {
                                    "6 characters, no 0 / O / 1 / I / L"
                                } else {
                                    null
                                },
                            )
                            errors = next
                            if (next.isValid && tcpPort != null && udpPort != null) {
                                onConnect(PairedHost(cleanIp, tcpPort, udpPort, cleanToken))
                            }
                        },
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(58.dp),
                        shape = RoundedCornerShape(16.dp),
                        colors = ButtonDefaults.buttonColors(
                            containerColor = Sb.SurfaceRaised,
                            contentColor = Sb.Text,
                        ),
                    ) {
                        Text("Connect to this desktop")
                    }
                }
            }
        }

        Spacer(Modifier.height(22.dp))

        if (hosts.isNotEmpty()) {
            Text(
                text = "RECENT DESKTOPS",
                color = Sb.Muted,
                fontSize = 11.sp,
                letterSpacing = 1.6.sp,
                fontWeight = FontWeight.SemiBold,
            )
            Spacer(Modifier.height(10.dp))
            hosts.forEach { host ->
                HostRow(
                    host = host,
                    onOpen = { onConnect(host) },
                    onForget = { onForget(host) },
                )
                Spacer(Modifier.height(8.dp))
            }
        }

        Spacer(Modifier.height(18.dp))
        Text(
            text = "Both devices must be on the same Wi-Fi network or phone hotspot. " +
                "The app only talks to your computer on the local network.",
            color = Sb.Muted,
            fontSize = 12.sp,
            lineHeight = 18.sp,
        )
        Spacer(Modifier.height(12.dp))
    }
}

@Composable
private fun HostRow(
    host: PairedHost,
    onOpen: () -> Unit,
    onForget: () -> Unit,
) {
    Surface(
        color = Sb.Surface,
        shape = RoundedCornerShape(18.dp),
        border = BorderStroke(1.dp, Sb.Border),
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(18.dp))
            .clickable(onClick = onOpen),
    ) {
        Row(
            modifier = Modifier.padding(start = 16.dp, end = 6.dp, top = 12.dp, bottom = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f)) {
                Text(host.addressLabel, color = Sb.Text, fontWeight = FontWeight.SemiBold, fontSize = 16.sp)
                Text(
                    text = "${host.deviceName.ifBlank { "Desktop" }} · ${relativeTime(host.lastConnectedAt)}",
                    color = Sb.Muted,
                    fontSize = 12.sp,
                )
            }
            IconButton(onClick = onForget) {
                Icon(Icons.Filled.Delete, contentDescription = "Forget ${host.addressLabel}", tint = Sb.Muted)
            }
        }
    }
}

private fun relativeTime(epochMillis: Long): String {
    if (epochMillis <= 0L) return "not used yet"
    val delta = (System.currentTimeMillis() - epochMillis).coerceAtLeast(0L)
    return when {
        delta < 60_000L -> "just now"
        delta < 3_600_000L -> "${delta / 60_000L} min ago"
        delta < 86_400_000L -> "${delta / 3_600_000L} h ago"
        else -> "${delta / 86_400_000L} d ago"
    }
}
