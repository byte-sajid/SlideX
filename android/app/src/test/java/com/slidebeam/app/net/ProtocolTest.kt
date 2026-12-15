package com.slidebeam.app.net

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class ProtocolTest {

    @Test
    fun parsesValidPairingUri() {
        val uri = Protocol.parseUri("slidebeam://192.168.43.117:8765:8766:K7M2QX")
        assertEquals("192.168.43.117", uri.host)
        assertEquals(8765, uri.tcpPort)
        assertEquals(8766, uri.udpPort)
        assertEquals("K7M2QX", uri.token)
        assertEquals("slidebeam://192.168.43.117:8765:8766:K7M2QX", uri.toUriString())
    }

    @Test
    fun acceptsSchemeCaseAndNormalizesToken() {
        val uri = Protocol.parseUri("  SlideBeam://10.0.0.5:9000:9001:k7m2qx  ")
        assertEquals("K7M2QX", uri.token)
    }

    @Test
    fun rejectsMalformedPairingUris() {
        val invalid = listOf(
            "http://192.168.1.5:8765:8766:K7M2QX",
            "slidebeam:/192.168.1.5:8765:8766:K7M2QX",
            "slidebeam://192.168.1.5:8765:8766:K7M2QX/",
            "slidebeam://192.168.1.5:8765:8766",
            "slidebeam://192.168.1.5:8765:8766:K7M2QX:extra",
            "slidebeam://192.168.1.5:0:8766:K7M2QX",
            "slidebeam://192.168.1.5:8765:70000:K7M2QX",
            "slidebeam://192.168.1.5:8765:8765:K7M2QX",
            "slidebeam://127.0.0.1:8765:8766:K7M2QX",
            "slidebeam://0.0.0.0:8765:8766:K7M2QX",
            "slidebeam://224.0.0.1:8765:8766:K7M2QX",
            "slidebeam://example.com:8765:8766:K7M2QX",
            "slidebeam://192.168.01.5:8765:8766:K7M2QX",
            "slidebeam://192.168.1.500:8765:8766:K7M2QX",
            "slidebeam://192.168.1.5:8765:8766:K7M2Q0",
            "slidebeam://192.168.1.5:8765:8766:K7M2OI",
            "slidebeam://192.168.1.5:8765:8766:K7M2Q",
            "slidebeam://192.168.1.5:8765:8766: K7M2QX",
        )
        invalid.forEach { raw ->
            assertThrows("expected rejection: $raw", InvalidPairingUri::class.java) {
                Protocol.parseUri(raw)
            }
        }
    }

    @Test
    fun tokenValidationUsesDocumentedAlphabet() {
        assertTrue(Protocol.isValidToken("K7M2QX"))
        assertTrue(Protocol.isValidToken("234567"))
        assertTrue(Protocol.isValidToken("ZZZZZZ"))
        assertFalse(Protocol.isValidToken("K7M2Q0"))
        assertFalse(Protocol.isValidToken("K7M2QI"))
        assertFalse(Protocol.isValidToken("K7M2QL"))
        assertFalse(Protocol.isValidToken("K7M2QO"))
        assertFalse(Protocol.isValidToken("K7M2Q1"))
        assertFalse(Protocol.isValidToken("K7M2Q"))
        assertFalse(Protocol.isValidToken("K7M2QXY"))
    }

    @Test
    fun ipv4ValidationMatchesProtocolRules() {
        assertTrue(Protocol.isValidIpv4("192.168.1.5"))
        assertTrue(Protocol.isValidIpv4("10.0.0.1"))
        assertTrue(Protocol.isValidIpv4("172.20.10.2"))
        assertFalse(Protocol.isValidIpv4("256.1.1.1"))
        assertFalse(Protocol.isValidIpv4("192.168.1"))
        assertFalse(Protocol.isValidIpv4("192.168.1.1.1"))
        assertFalse(Protocol.isValidIpv4("192.168.1.-1"))
        assertFalse(Protocol.isValidIpv4("localhost"))
    }

    @Test
    fun motionPacketIsExactLittleEndianLayout() {
        val payload = Protocol.encodeMotion(
            token = "K7M2QX",
            seq = 513,
            dx = 0.5f,
            dy = -0.25f,
            flags = Protocol.FLAG_LASER_ACTIVE or Protocol.FLAG_CENTER,
        )
        assertEquals(Protocol.MOTION_PACKET_BYTES, payload.size)
        assertEquals('S'.code.toByte(), payload[0])
        assertEquals('B'.code.toByte(), payload[1])
        assertEquals(1, payload[2].toInt())
        assertEquals(3, payload[3].toInt())
        assertEquals("K7M2QX", String(payload, 4, 6, Charsets.US_ASCII))
        // 513 = 0x0201 -> little-endian 0x01 0x02
        assertEquals(0x01, payload[10].toInt())
        assertEquals(0x02, payload[11].toInt())

        val decoded = Protocol.decodeMotion(payload)
        assertEquals(1, decoded?.version)
        assertEquals(3, decoded?.flags)
        assertEquals("K7M2QX", decoded?.token)
        assertEquals(513, decoded?.seq)
        assertEquals(0.5f, decoded?.dx ?: 0f, 1e-6f)
        assertEquals(-0.25f, decoded?.dy ?: 0f, 1e-6f)
    }

    @Test
    fun sequenceWrapsAtSixteenBits() {
        val payload = Protocol.encodeMotion("K7M2QX", 70_000, 0f, 0f, Protocol.FLAG_LASER_ACTIVE)
        assertEquals(70_000 and 0xFFFF, Protocol.decodeMotion(payload)?.seq)
    }

    @Test
    fun rejectsWrongLengthAndMagic() {
        assertNull(Protocol.decodeMotion(ByteArray(19)))
        assertNull(Protocol.decodeMotion(ByteArray(21)))
        val payload = Protocol.encodeMotion("K7M2QX", 0, 0f, 0f, 0)
        payload[0] = 0x00
        assertNull(Protocol.decodeMotion(payload))
    }

    @Test
    fun helloFrameCarriesProtocolVersionAndUdpFlag() {
        val frame = JSONObject(Protocol.helloFrame("k7m2qx", "Pixel 8", "1.0.0"))
        assertEquals(1, frame.getInt("v"))
        assertEquals("hello", frame.getString("type"))
        assertEquals("K7M2QX", frame.getString("token"))
        assertEquals("Pixel 8", frame.getString("device"))
        assertEquals("1.0.0", frame.getString("app"))
        assertTrue(frame.getBoolean("udp"))
    }

    @Test
    fun commandFrameIsCompactAndAcknowledged() {
        val raw = Protocol.cmdFrame(Action.NEXT, "c-17", ack = true)
        assertFalse(raw.contains(" "))
        val frame = JSONObject(raw)
        assertEquals("cmd", frame.getString("type"))
        assertEquals("next", frame.getString("action"))
        assertEquals("c-17", frame.getString("id"))
        assertTrue(frame.getBoolean("ack"))
    }

    @Test
    fun telemetryFramesHaveExpectedShape() {
        val ping = JSONObject(Protocol.pingFrame(1765800123456L))
        assertEquals("ping", ping.getString("type"))
        assertEquals(1765800123456L, ping.getLong("t"))

        val bye = JSONObject(Protocol.byeFrame())
        assertEquals("bye", bye.getString("type"))
        assertEquals(1, bye.getInt("v"))
    }

    @Test
    fun parsesWelcomeAndScreenGeometry() {
        val line = """
            {"v":1,"type":"welcome","session":"9f3c1a","server":"SlideBeam","version":"0.1.0",
             "os":"linux","screen":{"x":0,"y":0,"width":1920,"height":1080},
             "features":["laser","udp"],"heartbeat_ms":2000,"max_delta_rad":0.35}
        """.trimIndent()
        val message = Protocol.parseServerMessage(line) as ServerMessage.Welcome
        assertEquals("9f3c1a", message.info.session)
        assertEquals("linux", message.info.os)
        assertEquals(1920, message.info.screenWidth)
        assertEquals(1080, message.info.screenHeight)
        assertEquals(listOf("laser", "udp"), message.info.features)
        assertEquals(2000L, message.info.heartbeatMs)
        assertEquals(0.35f, message.info.maxDeltaRad, 1e-6f)
    }

    @Test
    fun parsesAuthAckPongStateAndShutdown() {
        val auth = Protocol.parseServerMessage(
            """{"v":1,"type":"auth_error","code":"bad_token","message":"Invalid session token","retry_after_ms":5000}""",
        ) as ServerMessage.AuthError
        assertEquals("bad_token", auth.code)
        assertEquals(5000L, auth.retryAfterMs)

        val ack = Protocol.parseServerMessage(
            """{"v":1,"type":"ack","id":"c-18","ok":false,"error":"injection_unavailable"}""",
        ) as ServerMessage.Ack
        assertEquals("c-18", ack.id)
        assertFalse(ack.ok)
        assertEquals("injection_unavailable", ack.error)

        val okAck = Protocol.parseServerMessage("""{"v":1,"type":"ack","id":"c-1","ok":true}""") as ServerMessage.Ack
        assertNull(okAck.error)

        val pong = Protocol.parseServerMessage(
            """{"v":1,"type":"pong","t":1765800123456,"server_t":1765800123459}""",
        ) as ServerMessage.Pong
        assertEquals(1765800123456L, pong.t)

        val state = Protocol.parseServerMessage(
            """{"v":1,"type":"state","laser":true,"clients":1,"input_backend":"pynput"}""",
        ) as ServerMessage.LaserState
        assertTrue(state.info.active)
        assertEquals("pynput", state.info.backend)

        assertEquals(ServerMessage.Shutdown, Protocol.parseServerMessage("""{"v":1,"type":"shutdown"}"""))
    }

    @Test
    fun toleratesUnknownAndBrokenFrames() {
        assertNull(Protocol.parseServerMessage("not json"))
        assertNull(Protocol.parseServerMessage(""))
        val unknown = Protocol.parseServerMessage("""{"v":1,"type":"future_thing"}""")
        assertNotEquals(null, unknown)
        assertTrue(unknown is ServerMessage.Unknown)
    }
}
