package com.slidex.app.net

import android.os.SystemClock
import android.util.Log
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.channels.Channel
import java.io.BufferedWriter
import java.io.ByteArrayOutputStream
import java.io.IOException
import java.io.OutputStreamWriter
import java.net.ConnectException
import java.net.InetSocketAddress
import java.net.NoRouteToHostException
import java.net.Socket
import java.net.SocketException
import java.net.SocketTimeoutException
import java.net.UnknownHostException
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicLong

sealed interface ConnState {
    data object Idle : ConnState
    data class Connecting(val attempt: Int) : ConnState
    data object Handshaking : ConnState
    data class Connected(val rttMs: Long) : ConnState
    data class Disconnected(val message: String, val retryInMs: Long) : ConnState
    data class RePairRequired(val message: String) : ConnState
    data class DesktopClosed(val message: String) : ConnState
}

sealed interface SessionResult {
    data class Closed(val reason: String) : SessionResult
    data class AuthFailed(val code: String, val message: String) : SessionResult
    data object DesktopShutdown : SessionResult
}

/**
 * One TCP control session at a time. `runSession` blocks until the connection
 * ends and reports why; reconnection/backoff is owned by ConnectionManager.
 */
class TcpClient(
    private val deviceName: String,
    private val appVersion: String,
) {
    interface Listener {
        fun onState(state: ConnState)
        fun onWelcome(info: WelcomeInfo)
        fun onLaserState(state: LaserStateInfo)
        fun onRemoteSettings(actions: Map<String, String>, laser: Map<String, Any>)
        fun onAck(id: String, ok: Boolean, error: String?)
        fun onServerError(code: String, message: String)
    }

    var listener: Listener? = null

    @Volatile
    private var writer: BufferedWriter? = null

    @Volatile
    private var socket: Socket? = null

    @Volatile
    var connected: Boolean = false
        private set

    private val writeMutex = Mutex()
    private val commandCounter = AtomicInteger(0)
    private val lastRtt = AtomicLong(0L)

    suspend fun runSession(host: PairedHost, attempt: Int): SessionResult = withContext(Dispatchers.IO) {
        val sock = Socket()
        socket = sock
        try {
            listener?.onState(ConnState.Connecting(attempt))
            sock.tcpNoDelay = true
            sock.soTimeout = READ_POLL_MS
            sock.connect(InetSocketAddress(host.host, host.tcpPort), CONNECT_TIMEOUT_MS)

            val out = BufferedWriter(OutputStreamWriter(sock.getOutputStream(), Charsets.UTF_8))
            writer = out
            listener?.onState(ConnState.Handshaking)
            if (!writeLine(out, Protocol.helloFrame(host.token, deviceName, appVersion))) {
                return@withContext SessionResult.Closed("write_failed")
            }

            coroutineScope {
                val outcome = Channel<SessionResult>(1)
                val startedAt = SystemClock.elapsedRealtime()
                var lastPongAt = startedAt
                var heartbeatMs = DEFAULT_HEARTBEAT_MS
                var welcomed = false

                val heartbeat = launch {
                    Log.d("SlideX", "heartbeat started")
                    while (isActive) {
                        delay(heartbeatMs)
                        val now = SystemClock.elapsedRealtime()
                        if (!welcomed) {
                            if (now - startedAt > HELLO_TIMEOUT_MS) {
                                outcome.trySend(SessionResult.Closed("hello_timeout"))
                                closeQuietly(sock)
                                return@launch
                            }
                            continue
                        }
                        if (now - lastPongAt > PONG_TIMEOUT_MS) {
                            Log.w("SlideX", "pong watchdog fired (${now - lastPongAt} ms)")
                            outcome.trySend(SessionResult.Closed("heartbeat_timeout"))
                            closeQuietly(sock)
                            return@launch
                        }
                        if (!writeLine(out, Protocol.pingFrame(System.currentTimeMillis()))) {
                            Log.w("SlideX", "ping write failed")
                            outcome.trySend(SessionResult.Closed("write_failed"))
                            closeQuietly(sock)
                            return@launch
                        }
                    }
                }

                try {
                    readLines(sock) { line ->
                        when (val message = Protocol.parseServerMessage(line)) {
                            is ServerMessage.Welcome -> {
                                welcomed = true
                                heartbeatMs = message.info.heartbeatMs
                                Log.d("SlideX", "welcome: heartbeat=${message.info.heartbeatMs} ms")
                                lastPongAt = SystemClock.elapsedRealtime()
                                connected = true
                                listener?.onWelcome(message.info)
                                listener?.onState(ConnState.Connected(lastRtt.get()))
                            }

                            is ServerMessage.AuthError -> {
                                outcome.trySend(SessionResult.AuthFailed(message.code, message.message))
                                closeQuietly(sock)
                            }

                            is ServerMessage.Ack -> listener?.onAck(message.id, message.ok, message.error)

                            is ServerMessage.Pong -> {
                                lastPongAt = SystemClock.elapsedRealtime()
                                val rtt = (System.currentTimeMillis() - message.t).coerceIn(0L, 60_000L)
                                lastRtt.set(rtt)
                                if (welcomed) listener?.onState(ConnState.Connected(rtt))
                            }

                            is ServerMessage.LaserState -> listener?.onLaserState(message.info)
                            is ServerMessage.RemoteSettings -> listener?.onRemoteSettings(message.actions, message.laser)

                            is ServerMessage.ServerError ->
                                listener?.onServerError(message.code, message.message)

                            ServerMessage.Shutdown -> {
                                outcome.trySend(SessionResult.DesktopShutdown)
                                closeQuietly(sock)
                            }

                            is ServerMessage.Unknown -> Unit
                            null -> Unit
                        }
                    }
                } catch (_: SocketException) {
                    // Closed by the watchdog or by the desktop; the outcome tells the story.
                } catch (_: IOException) {
                    // Truncated stream; fall through to a normal disconnect.
                } finally {
                    heartbeat.cancel()
                }

                outcome.trySend(SessionResult.Closed("eof"))
                outcome.receive()
            }
        } catch (_: ConnectException) {
            SessionResult.Closed("connect_refused")
        } catch (_: NoRouteToHostException) {
            SessionResult.Closed("unreachable")
        } catch (_: SocketTimeoutException) {
            SessionResult.Closed("connect_timeout")
        } catch (_: UnknownHostException) {
            SessionResult.Closed("unknown_host")
        } catch (_: IOException) {
            SessionResult.Closed("io_error")
        } finally {
            connected = false
            writer = null
            closeQuietly(sock)
            if (socket === sock) socket = null
        }
    }

    /** Sends a command frame; false when the socket is gone (caller decides what to show). */
    suspend fun sendCommand(action: Action): Boolean {
        val out = writer ?: return false
        val id = "c-${commandCounter.incrementAndGet()}"
        return writeLine(out, Protocol.cmdFrame(action, id, ack = true))
    }

    suspend fun sendLaserSettings(settings: AppSettings): Boolean {
        val out = writer ?: return false
        return writeLine(out, Protocol.laserSettingsFrame(settings.sanitized()))
    }

    suspend fun sayGoodbye() {
        val out = writer ?: return
        writeLine(out, Protocol.byeFrame())
    }

    fun close() {
        closeQuietly(socket)
        socket = null
        writer = null
        connected = false
    }

    private suspend fun writeLine(out: BufferedWriter, line: String): Boolean = writeMutex.withLock {
        try {
            out.write(line)
            out.write("\n")
            out.flush()
            true
        } catch (_: IOException) {
            false
        }
    }

    /**
     * Reads LF-framed UTF-8 without losing partial frames when SO_TIMEOUT fires
     * between chunks (BufferedReader.readLine would).
     */
    private fun readLines(sock: Socket, onLine: (String) -> Unit) {
        val input = sock.getInputStream()
        val chunk = ByteArray(2048)
        val frame = ByteArrayOutputStream(256)
        while (true) {
            val read = try {
                input.read(chunk)
            } catch (_: SocketTimeoutException) {
                continue
            }
            if (read < 0) return
            var start = 0
            for (index in 0 until read) {
                if (chunk[index] == LF) {
                    frame.write(chunk, start, index - start)
                    val text = frame.toString("UTF-8")
                    frame.reset()
                    if (text.isNotEmpty()) onLine(text)
                    start = index + 1
                }
            }
            if (start < read) frame.write(chunk, start, read - start)
            if (frame.size() > Protocol.MAX_FRAME_BYTES) {
                throw IOException("frame exceeds ${Protocol.MAX_FRAME_BYTES} bytes")
            }
        }
    }

    private fun closeQuietly(target: Socket?) {
        try {
            target?.close()
        } catch (_: IOException) {
            // Already closed.
        }
    }

    companion object {
        private const val LF: Byte = 0x0A
        private const val CONNECT_TIMEOUT_MS = 4000
        private const val READ_POLL_MS = 1000
        private const val HELLO_TIMEOUT_MS = 6000L
        private const val PONG_TIMEOUT_MS = 6000L
        private const val DEFAULT_HEARTBEAT_MS = 2000L
    }
}
