package com.slidex.app.net

import android.util.Log
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException

/**
 * Fire-and-forget UDP motion sender.
 *
 * Every datagram is written from one dedicated background thread. This is not
 * just tidiness: on Android a socket send from the main thread throws
 * ``NetworkOnMainThreadException``, and sensor callbacks are delivered on the
 * main thread by default. Sending directly from the gyro callback silently
 * failed on a Xiaomi device and the desktop dot never moved.
 *
 * A single thread also keeps ``seq`` values in order. A send that loses a race
 * with [close] is skipped instead of being counted as an error.
 */
class UdpMotionSender {
    private val lock = Any()
    private var socket: DatagramSocket? = null
    private var address: InetAddress? = null
    private var port: Int = 0
    private var token: String = ""
    private var sequence: Int = 0

    private val sender = Executors.newSingleThreadExecutor { runnable ->
        Thread(runnable, "slidex-udp").apply { isDaemon = true }
    }

    @Volatile
    private var sent: Long = 0

    @Volatile
    private var failed: Long = 0

    val packetsSent: Long get() = sent
    val sendErrors: Long get() = failed

    fun open(host: String, udpPort: Int, token: String): Boolean {
        val resolved = try {
            InetAddress.getByName(host)
        } catch (exc: Exception) {
            Log.w(TAG, "cannot resolve $host: $exc")
            return false
        }
        return synchronized(lock) {
            closeLocked()
            try {
                val created = DatagramSocket()
                created.sendBufferSize = SEND_BUFFER_BYTES
                address = resolved
                port = udpPort
                this.token = token
                sequence = 0xFFFF // first packet is seq 0, as PROTOCOL §3.3 requires
                socket = created
                true
            } catch (exc: Exception) {
                Log.w(TAG, "open failed: $exc")
                false
            }
        }
    }

    /** Queues one displacement packet. `center` asks the desktop to re-center the dot. */
    fun send(dx: Float, dy: Float, center: Boolean = false): Boolean {
        val created: DatagramSocket
        val resolved: InetAddress
        val destinationPort: Int
        val payload: ByteArray
        synchronized(lock) {
            created = socket ?: return false
            resolved = address ?: return false
            destinationPort = port
            sequence = (sequence + 1) and 0xFFFF
            val flags = Protocol.FLAG_LASER_ACTIVE or if (center) Protocol.FLAG_CENTER else 0
            payload = Protocol.encodeMotion(
                token = token,
                seq = sequence,
                dx = if (center) 0f else dx,
                dy = if (center) 0f else dy,
                flags = flags,
            )
        }
        try {
            sender.execute {
                synchronized(lock) {
                    // A close() after the send() call above must not be reported
                    // as a network failure.
                    if (socket !== created) return@synchronized
                    try {
                        created.send(DatagramPacket(payload, payload.size, resolved, destinationPort))
                        sent += 1
                    } catch (exc: Exception) {
                        failed += 1
                        if (failed == 1L || failed % 100L == 0L) {
                            Log.w(TAG, "send failed ($failed): $exc")
                        }
                    }
                }
            }
        } catch (_: RejectedExecutionException) {
            return false
        }
        return true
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

    private companion object {
        const val TAG = "SlideX-udp"
        const val SEND_BUFFER_BYTES = 8192
    }
}
