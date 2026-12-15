package com.slidebeam.app.net

import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress

/**
 * Fire-and-forget UDP motion sender. A single socket is reused for the whole
 * laser session; send failures are counted, never thrown at the sensor thread.
 */
class UdpMotionSender {
    private val lock = Any()
    private var socket: DatagramSocket? = null
    private var address: InetAddress? = null
    private var port: Int = 0
    private var token: String = ""
    private var sequence: Int = 0

    @Volatile
    private var sent: Long = 0

    @Volatile
    private var failed: Long = 0

    val packetsSent: Long get() = sent
    val sendErrors: Long get() = failed

    fun open(host: String, udpPort: Int, token: String): Boolean = synchronized(lock) {
        closeLocked()
        return try {
            val resolved = InetAddress.getByName(host)
            val created = DatagramSocket()
            created.sendBufferSize = 8192
            address = resolved
            port = udpPort
            this.token = token
            sequence = 0xFFFF // first packet is seq 0, as PROTOCOL §3.3 requires
            socket = created
            true
        } catch (_: Exception) {
            false
        }
    }

    /** Sends one displacement packet. `center` requests the desktop to re-center the dot. */
    fun send(dx: Float, dy: Float, center: Boolean = false): Boolean = synchronized(lock) {
        val created = socket ?: return false
        val resolved = address ?: return false
        sequence = (sequence + 1) and 0xFFFF
        val flags = Protocol.FLAG_LASER_ACTIVE or if (center) Protocol.FLAG_CENTER else 0
        val payload = Protocol.encodeMotion(
            token = token,
            seq = sequence,
            dx = if (center) 0f else dx,
            dy = if (center) 0f else dy,
            flags = flags,
        )
        return try {
            created.send(DatagramPacket(payload, payload.size, resolved, port))
            sent += 1
            true
        } catch (_: Exception) {
            failed += 1
            false
        }
    }

    fun close() = synchronized(lock) { closeLocked() }

    private fun closeLocked() {
        try {
            socket?.close()
        } catch (_: Exception) {
            // Nothing to do.
        }
        socket = null
        address = null
        port = 0
    }
}
