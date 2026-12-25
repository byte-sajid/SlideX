package com.slidex.app.net

import org.json.JSONException
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.util.Locale

/** Thrown when a scanned or typed pairing code does not follow PROTOCOL §1. */
class InvalidPairingUri(reason: String) : IllegalArgumentException(reason)

data class PairingUri(
    val host: String,
    val tcpPort: Int,
    val udpPort: Int,
    val token: String,
) {
    fun toUriString(): String = "slidex://$host:$tcpPort:$udpPort:$token"
}

enum class Action(val wire: String) {
    NEXT("next"),
    PREV("prev"),
    START("start"),
    EXIT("exit"),
    BLACK("black"),
    LASER_ON("laser_on"),
    LASER_OFF("laser_off"),
    RECENTER("recenter"),
    STOP("stop"),
}

data class WelcomeInfo(
    val session: String,
    val server: String,
    val version: String,
    val os: String,
    val screenWidth: Int,
    val screenHeight: Int,
    val features: List<String>,
    val heartbeatMs: Long,
    val maxDeltaRad: Float,
)

    data class LaserStateInfo(
    val active: Boolean,
    val clients: Int,
    val backend: String,
)

sealed interface ServerMessage {
    data class Welcome(val info: WelcomeInfo) : ServerMessage
    data class AuthError(val code: String, val message: String, val retryAfterMs: Long) : ServerMessage
    data class Ack(val id: String, val ok: Boolean, val error: String?) : ServerMessage
    data class Pong(val t: Long, val serverT: Long) : ServerMessage
    data class LaserState(val info: LaserStateInfo) : ServerMessage
    data class RemoteSettings(val actions: Map<String, String>, val laser: Map<String, Any>) : ServerMessage
    data class ServerError(val code: String, val message: String) : ServerMessage
    data object Shutdown : ServerMessage
    data class Unknown(val type: String) : ServerMessage
}

/** Wire-format mirror of `desktop/slidex/net/protocol.py`. Frozen at v1. */
object Protocol {
    const val VERSION = 1
    const val DEFAULT_TCP_PORT = 8765
    const val DEFAULT_UDP_PORT = 8766
    const val TOKEN_LENGTH = 6
    const val MAX_FRAME_BYTES = 8192
    const val MOTION_PACKET_BYTES = 20
    const val FLAG_LASER_ACTIVE = 0x01
    const val FLAG_CENTER = 0x02

    const val TOKEN_ALPHABET = "23456789ABCDEFGHJKMNPQRSTUVWXYZ"
    private const val SCHEME = "slidex://"
    private val TOKEN_REGEX = Regex("^[2-9A-HJKMNP-Z]{6}$")
    private val MAGIC = byteArrayOf(0x53, 0x42) // "SB"

    fun normalizeToken(raw: String): String = raw.trim().uppercase(Locale.US)

    fun isValidToken(raw: String): Boolean = TOKEN_REGEX.matches(normalizeToken(raw))

    fun isValidIpv4(value: String): Boolean {
        val parts = value.split('.')
        if (parts.size != 4) return false
        val octets = IntArray(4)
        parts.forEachIndexed { index, part ->
            if (part.isEmpty() || part.length > 3 || part.any { !it.isDigit() }) return false
            if (part.length > 1 && part.startsWith("0")) return false
            val number = part.toIntOrNull() ?: return false
            if (number !in 0..255) return false
            octets[index] = number
        }
        if (octets.all { it == 0 }) return false // 0.0.0.0
        if (octets[0] == 127) return false // loopback
        if (octets[0] in 224..239) return false // multicast
        return true
    }

    fun parseUri(raw: String): PairingUri {
        val text = raw.trim()
        if (!text.startsWith(SCHEME, ignoreCase = true)) {
            throw InvalidPairingUri("Not a SlideX code")
        }
        val rest = text.substring(SCHEME.length)
        if (rest.isEmpty() || rest.any { it.isWhitespace() }) {
            throw InvalidPairingUri("Malformed pairing code")
        }
        val parts = rest.split(':')
        if (parts.size != 4) throw InvalidPairingUri("Malformed pairing code")

        val host = parts[0]
        if (!isValidIpv4(host)) throw InvalidPairingUri("Invalid IP address")
        val tcpPort = parsePort(parts[1], "TCP")
        val udpPort = parsePort(parts[2], "UDP")
        if (tcpPort == udpPort) throw InvalidPairingUri("TCP and UDP ports must differ")

        val token = normalizeToken(parts[3])
        if (!isValidToken(token)) throw InvalidPairingUri("Invalid session token")
        return PairingUri(host, tcpPort, udpPort, token)
    }

    private fun parsePort(value: String, label: String): Int {
        if (value.isEmpty() || value.length > 5 || value.any { !it.isDigit() }) {
            throw InvalidPairingUri("Invalid $label port")
        }
        val port = value.toIntOrNull() ?: throw InvalidPairingUri("Invalid $label port")
        if (port !in 1..65535) throw InvalidPairingUri("Invalid $label port")
        return port
    }

    fun encodeMotion(token: String, seq: Int, dx: Float, dy: Float, flags: Int): ByteArray {
        val buffer = ByteBuffer.allocate(MOTION_PACKET_BYTES).order(ByteOrder.LITTLE_ENDIAN)
        buffer.put(MAGIC)
        buffer.put(VERSION.toByte())
        buffer.put((flags and 0xFF).toByte())
        val tokenBytes = ByteArray(TOKEN_LENGTH)
        val ascii = token.toByteArray(Charsets.US_ASCII)
        ascii.copyInto(tokenBytes, 0, 0, minOf(TOKEN_LENGTH, ascii.size))
        buffer.put(tokenBytes)
        buffer.putShort((seq and 0xFFFF).toShort())
        buffer.putFloat(dx)
        buffer.putFloat(dy)
        return buffer.array()
    }

    fun decodeMotion(bytes: ByteArray): MotionPacket? {
        if (bytes.size != MOTION_PACKET_BYTES) return null
        val buffer = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        val magic = byteArrayOf(buffer.get(), buffer.get())
        if (!magic.contentEquals(MAGIC)) return null
        val version = buffer.get().toInt() and 0xFF
        val flags = buffer.get().toInt() and 0xFF
        val tokenBytes = ByteArray(TOKEN_LENGTH)
        buffer.get(tokenBytes)
        val seq = buffer.short.toInt() and 0xFFFF
        val dx = buffer.float
        val dy = buffer.float
        return MotionPacket(
            version = version,
            flags = flags,
            token = tokenBytes.toString(Charsets.US_ASCII).trimEnd('\u0000'),
            seq = seq,
            dx = dx,
            dy = dy,
        )
    }

    fun helloFrame(token: String, device: String, appVersion: String): String = JSONObject()
        .put("v", VERSION)
        .put("type", "hello")
        .put("token", normalizeToken(token))
        .put("device", device.take(64))
        .put("app", appVersion)
        .put("udp", true)
        .toString()

    fun cmdFrame(action: Action, id: String?, ack: Boolean = true): String {
        val frame = JSONObject()
            .put("v", VERSION)
            .put("type", "cmd")
            .put("action", action.wire)
        if (id != null) frame.put("id", id.take(32))
        if (ack) frame.put("ack", true)
        return frame.toString()
    }

    fun pingFrame(epochMillis: Long): String = JSONObject()
        .put("v", VERSION)
        .put("type", "ping")
        .put("t", epochMillis)
        .toString()

    fun laserSettingsFrame(settings: AppSettings): String = JSONObject()
        .put("v", VERSION)
        .put("type", "settings")
        .put(
            "laser",
            JSONObject()
                .put("core_px", settings.pointerCorePx.toDouble())
                .put("glow_px", settings.pointerGlowPx.toDouble())
                .put("color", settings.pointerColor),
        )
        .toString()

    fun byeFrame(): String = JSONObject()
        .put("v", VERSION)
        .put("type", "bye")
        .toString()

    fun parseServerMessage(line: String): ServerMessage? {
        val frame = try {
            JSONObject(line)
        } catch (_: JSONException) {
            return null
        }
        return when (frame.optString("type")) {
            "welcome" -> {
                val screen = frame.optJSONObject("screen")
                val featuresArray = frame.optJSONArray("features")
                val features = buildList {
                    if (featuresArray != null) {
                        for (index in 0 until featuresArray.length()) {
                            featuresArray.optString(index).takeIf { it.isNotEmpty() }?.let(::add)
                        }
                    }
                }
                ServerMessage.Welcome(
                    WelcomeInfo(
                        session = frame.optString("session"),
                        server = frame.optString("server", "SlideX"),
                        version = frame.optString("version"),
                        os = frame.optString("os"),
                        screenWidth = screen?.optInt("width", 0) ?: 0,
                        screenHeight = screen?.optInt("height", 0) ?: 0,
                        features = features,
                        heartbeatMs = frame.optLong("heartbeat_ms", 2000L).coerceIn(500L, 10_000L),
                        maxDeltaRad = frame.optDouble("max_delta_rad", 0.35).toFloat(),
                    ),
                )
            }

            "auth_error" -> ServerMessage.AuthError(
                code = frame.optString("code", "bad_token"),
                message = frame.optString("message", "Authentication failed"),
                retryAfterMs = frame.optLong("retry_after_ms", 5000L),
            )

            "ack" -> ServerMessage.Ack(
                id = frame.optString("id"),
                ok = frame.optBoolean("ok"),
                error = frame.optString("error").takeIf { it.isNotEmpty() },
            )

            "pong" -> ServerMessage.Pong(
                t = frame.optLong("t"),
                serverT = frame.optLong("server_t"),
            )

            "state" -> ServerMessage.LaserState(
                LaserStateInfo(
                    active = frame.optBoolean("laser"),
                    clients = frame.optInt("clients"),
                    backend = frame.optString("input_backend"),
                ),
            )

            "settings" -> {
                val actionObject = frame.optJSONObject("actions")
                val actions = buildMap {
                    actionObject?.keys()?.forEach { key ->
                        actionObject.optString(key).takeIf { it.isNotBlank() }?.let { put(key, it) }
                    }
                }
                val laserObject = frame.optJSONObject("laser")
                val laser = buildMap<String, Any> {
                    laserObject?.let { obj ->
                        if (obj.has("core_px")) put("core_px", obj.optDouble("core_px"))
                        if (obj.has("glow_px")) put("glow_px", obj.optDouble("glow_px"))
                        if (obj.has("color")) put("color", obj.optString("color"))
                        if (obj.has("opacity")) put("opacity", obj.optDouble("opacity"))
                    }
                }
                ServerMessage.RemoteSettings(actions, laser)
            }

            "error" -> ServerMessage.ServerError(
                code = frame.optString("code"),
                message = frame.optString("message"),
            )

            "shutdown" -> ServerMessage.Shutdown

            else -> ServerMessage.Unknown(frame.optString("type"))
        }
    }
}

data class MotionPacket(
    val version: Int,
    val flags: Int,
    val token: String,
    val seq: Int,
    val dx: Float,
    val dy: Float,
)
