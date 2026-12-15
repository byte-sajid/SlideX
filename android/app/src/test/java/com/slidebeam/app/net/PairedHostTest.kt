package com.slidebeam.app.net

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class PairedHostTest {

    private val uri = PairingUri("192.168.43.117", 8765, 8766, "K7M2QX")

    @Test
    fun fromUriStampsConnectionTime() {
        val host = PairedHost.fromUri(uri, deviceName = "Pixel 8", now = 1_700_000_000_000L)
        assertEquals("192.168.43.117", host.host)
        assertEquals(8765, host.tcpPort)
        assertEquals(8766, host.udpPort)
        assertEquals("K7M2QX", host.token)
        assertEquals("Pixel 8", host.deviceName)
        assertEquals(1_700_000_000_000L, host.lastConnectedAt)
        assertEquals("192.168.43.117:8765", host.addressLabel)
    }

    @Test
    fun jsonRoundTripPreservesFields() {
        val original = PairedHost("10.0.0.7", 9000, 9001, "AB23CD", 99L, "Tablet")
        val restored = PairedHost.fromJson(JSONObject(original.toJson().toString()))
        assertEquals(original, restored)
    }

    @Test
    fun invalidPersistedEntriesAreRejected() {
        fun entry(host: String, tcp: Int, udp: Int, token: String): JSONObject = JSONObject()
            .put("host", host)
            .put("tcp", tcp)
            .put("udp", udp)
            .put("token", token)

        assertNull(PairedHost.fromJson(entry("example.com", 8765, 8766, "K7M2QX")))
        assertNull(PairedHost.fromJson(entry("192.168.1.5", 8765, 8766, "K7M2Q0")))
        assertNull(PairedHost.fromJson(entry("192.168.1.5", 8765, 8765, "K7M2QX")))
        assertNull(PairedHost.fromJson(entry("192.168.1.5", 0, 8766, "K7M2QX")))
        assertNull(PairedHost.fromJson(JSONObject()))
    }

    @Test
    fun settingsAreClampedToSafeRanges() {
        val wild = AppSettings(sensitivity = 99f, deadzone = -1f).sanitized()
        assertTrue(wild.sensitivity <= AppSettings.MAX_SENSITIVITY)
        assertTrue(wild.deadzone >= AppSettings.MIN_DEADZONE)

        val tiny = AppSettings(sensitivity = 0.001f, deadzone = 9f).sanitized()
        assertTrue(tiny.sensitivity >= AppSettings.MIN_SENSITIVITY)
        assertTrue(tiny.deadzone <= AppSettings.MAX_DEADZONE)

        assertEquals(AppSettings(), AppSettings().sanitized())
    }
}
