package com.slidex.app.net

import android.content.Context
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

data class PairedHost(
    val host: String,
    val tcpPort: Int,
    val udpPort: Int,
    val token: String,
    val lastConnectedAt: Long = 0L,
    val deviceName: String = "",
) {
    val addressLabel: String get() = "$host:$tcpPort"

    fun toJson(): JSONObject = JSONObject()
        .put("host", host)
        .put("tcp", tcpPort)
        .put("udp", udpPort)
        .put("token", token)
        .put("last", lastConnectedAt)
        .put("device", deviceName)

    companion object {
        fun fromUri(
            uri: PairingUri,
            deviceName: String = "",
            now: Long = System.currentTimeMillis(),
        ): PairedHost = PairedHost(
            host = uri.host,
            tcpPort = uri.tcpPort,
            udpPort = uri.udpPort,
            token = uri.token,
            lastConnectedAt = now,
            deviceName = deviceName,
        )

        /** Returns null when any persisted field is invalid, so corrupt entries are skipped. */
        fun fromJson(value: JSONObject): PairedHost? {
            val host = value.optString("host")
            val tcpPort = value.optInt("tcp", -1)
            val udpPort = value.optInt("udp", -1)
            val token = Protocol.normalizeToken(value.optString("token"))
            if (!Protocol.isValidIpv4(host)) return null
            if (tcpPort !in 1..65535 || udpPort !in 1..65535 || tcpPort == udpPort) return null
            if (!Protocol.isValidToken(token)) return null
            return PairedHost(
                host = host,
                tcpPort = tcpPort,
                udpPort = udpPort,
                token = token,
                lastConnectedAt = value.optLong("last", 0L),
                deviceName = value.optString("device"),
            )
        }
    }
}

data class AppSettings(
    val sensitivity: Float = 1.0f,
    val deadzone: Float = 0.035f,
    val invertX: Boolean = false,
    val invertY: Boolean = false,
    val haptics: Boolean = true,
    val pointerCorePx: Float = 7f,
    val pointerGlowPx: Float = 30f,
    val pointerColor: String = "#FF2A2A",
) {
    fun sanitized(): AppSettings = copy(
        sensitivity = sensitivity.coerceIn(MIN_SENSITIVITY, MAX_SENSITIVITY),
        deadzone = deadzone.coerceIn(MIN_DEADZONE, MAX_DEADZONE),
        pointerCorePx = pointerCorePx.coerceIn(1f, 40f),
        pointerGlowPx = pointerGlowPx.coerceIn(2f, 120f),
        pointerColor = pointerColor.uppercase().takeIf { COLOR_PATTERN.matches(it) } ?: "#FF2A2A",
    )

    companion object {
        const val MIN_SENSITIVITY = 0.25f
        const val MAX_SENSITIVITY = 3.0f
        const val MIN_DEADZONE = 0.0f
        const val MAX_DEADZONE = 0.2f
        private val COLOR_PATTERN = Regex("^#[0-9A-F]{6}$")
    }
}

/** SharedPreferences-backed storage for paired desktops and laser settings. */
class PairedHostStore(context: Context) {
    private val prefs = context.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE)

    fun hosts(): List<PairedHost> {
        val raw = prefs.getString(KEY_HOSTS, null) ?: return emptyList()
        val parsed: List<PairedHost> = try {
            val array = JSONArray(raw)
            buildList {
                for (index in 0 until array.length()) {
                    val obj = array.optJSONObject(index) ?: continue
                    val parsedHost = PairedHost.fromJson(obj) ?: continue
                    add(parsedHost)
                }
            }
        } catch (_: JSONException) {
            return emptyList()
        }
        return parsed.sortedByDescending { it.lastConnectedAt }.take(MAX_HOSTS)
    }

    fun save(host: PairedHost): List<PairedHost> {
        val merged = buildList {
            add(host)
            addAll(hosts().filterNot { it.host == host.host && it.tcpPort == host.tcpPort })
        }.sortedByDescending { it.lastConnectedAt }.take(MAX_HOSTS)
        persist(merged)
        return merged
    }

    fun remove(host: PairedHost): List<PairedHost> {
        val remaining = hosts().filterNot { it.host == host.host && it.tcpPort == host.tcpPort }
        persist(remaining)
        return remaining
    }

    fun latest(): PairedHost? = hosts().maxByOrNull { it.lastConnectedAt }

    fun clearHosts() {
        prefs.edit().remove(KEY_HOSTS).apply()
    }

    fun settings(): AppSettings = AppSettings(
        sensitivity = prefs.getFloat(KEY_SENSITIVITY, 1.0f),
        deadzone = prefs.getFloat(KEY_DEADZONE, 0.035f),
        invertX = prefs.getBoolean(KEY_INVERT_X, false),
        invertY = prefs.getBoolean(KEY_INVERT_Y, false),
        haptics = prefs.getBoolean(KEY_HAPTICS, true),
        pointerCorePx = prefs.getFloat(KEY_POINTER_CORE_PX, 7f),
        pointerGlowPx = prefs.getFloat(KEY_POINTER_GLOW_PX, 30f),
        pointerColor = prefs.getString(KEY_POINTER_COLOR, "#FF2A2A") ?: "#FF2A2A",
    ).sanitized()

    fun saveSettings(settings: AppSettings) {
        val clean = settings.sanitized()
        prefs.edit()
            .putFloat(KEY_SENSITIVITY, clean.sensitivity)
            .putFloat(KEY_DEADZONE, clean.deadzone)
            .putBoolean(KEY_INVERT_X, clean.invertX)
            .putBoolean(KEY_INVERT_Y, clean.invertY)
            .putBoolean(KEY_HAPTICS, clean.haptics)
            .putFloat(KEY_POINTER_CORE_PX, clean.pointerCorePx)
            .putFloat(KEY_POINTER_GLOW_PX, clean.pointerGlowPx)
            .putString(KEY_POINTER_COLOR, clean.pointerColor)
            .apply()
    }

    private fun persist(hosts: List<PairedHost>) {
        val array = JSONArray()
        hosts.forEach { array.put(it.toJson()) }
        prefs.edit().putString(KEY_HOSTS, array.toString()).apply()
    }

    companion object {
        private const val PREFS_NAME = "slidex"
        private const val KEY_HOSTS = "hosts"
        private const val KEY_SENSITIVITY = "sensitivity"
        private const val KEY_DEADZONE = "deadzone"
        private const val KEY_INVERT_X = "invert_x"
        private const val KEY_INVERT_Y = "invert_y"
        private const val KEY_HAPTICS = "haptics"
        private const val KEY_POINTER_CORE_PX = "pointer_core_px"
        private const val KEY_POINTER_GLOW_PX = "pointer_glow_px"
        private const val KEY_POINTER_COLOR = "pointer_color"
        private const val MAX_HOSTS = 6
    }
}
