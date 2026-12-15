package com.slidex.app.sensor

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.os.Handler
import android.os.HandlerThread
import com.slidex.app.net.AppSettings

/**
 * Gyroscope -> integrated angular displacement, per PROTOCOL §3.3/§3.4.
 *
 * The gravity vector is used to make aiming work in any grip: yaw is taken
 * about the true vertical instead of a fixed device axis (see
 * [Smoothing.screenRates]). Pitch drives screen Y, yaw drives screen X.
 *
 * Callbacks run on a private looper thread, never on the main thread. The
 * desktop must keep receiving zero deltas while the phone is held still
 * (PROTOCOL §3.3), so there is no idle state, and no socket is ever touched
 * from the UI thread (Android throws NetworkOnMainThreadException there).
 */
class GyroStreamer(
    context: Context,
    private val onDelta: (dx: Float, dy: Float) -> Unit,
) : SensorEventListener {

    private val sensorManager = context.getSystemService(SensorManager::class.java)

    private val gyro: Sensor? =
        sensorManager?.getDefaultSensor(Sensor.TYPE_GYROSCOPE_UNCALIBRATED)
            ?: sensorManager?.getDefaultSensor(Sensor.TYPE_GYROSCOPE)
    private val gyroUncalibrated = gyro?.type == Sensor.TYPE_GYROSCOPE_UNCALIBRATED

    private val gravitySensor: Sensor? =
        sensorManager?.getDefaultSensor(Sensor.TYPE_GRAVITY)
            ?: sensorManager?.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
    private val gravityIsRawAccelerometer =
        gravitySensor?.type == Sensor.TYPE_ACCELEROMETER

    @Volatile
    private var running = false

    @Volatile
    private var settings = AppSettings()

    private var emaX = 0f
    private var emaY = 0f
    private var accX = 0f
    private var accY = 0f
    private var lastTimestamp = 0L
    private var lastFlush = 0L

    // Device coordinates; points away from the ground.
    private val gravity = floatArrayOf(0f, 9.81f, 0f)
    private var gravitySeen = false

    private val sensorThread = HandlerThread("slidex-gyro").apply { start() }
    private val sensorHandler = Handler(sensorThread.looper)

    val available: Boolean get() = gyro != null

    fun start(initial: AppSettings): Boolean {
        val activeSensor = gyro ?: return false
        if (running) stop()
        settings = initial.sanitized()
        reset()
        gravitySeen = false
        val registered = sensorManager?.registerListener(
            this,
            activeSensor,
            SensorManager.SENSOR_DELAY_GAME,
            sensorHandler,
        ) ?: false
        // Gravity is optional: without it the streamer falls back to the
        // upright-grip mapping instead of failing.
        gravitySensor?.let {
            sensorManager?.registerListener(
                this,
                it,
                SensorManager.SENSOR_DELAY_GAME,
                sensorHandler,
            )
        }
        running = registered
        return running
    }

    fun updateSettings(updated: AppSettings) {
        settings = updated.sanitized()
    }

    fun stop() {
        if (running) {
            sensorManager?.unregisterListener(this)
            running = false
        }
        reset()
    }

    private fun reset() {
        emaX = 0f
        emaY = 0f
        accX = 0f
        accY = 0f
        lastTimestamp = 0L
        lastFlush = 0L
    }

    override fun onSensorChanged(event: SensorEvent) {
        if (!running) return
        when (event.sensor.type) {
            Sensor.TYPE_GRAVITY -> {
                gravity[0] = event.values[0]
                gravity[1] = event.values[1]
                gravity[2] = event.values[2]
                gravitySeen = true
            }

            Sensor.TYPE_ACCELEROMETER -> {
                // Raw acceleration includes hand movement; a slow low-pass
                // leaves the gravity component. Used only when TYPE_GRAVITY
                // is unavailable.
                val alpha = 0.12f
                gravity[0] += alpha * (event.values[0] - gravity[0])
                gravity[1] += alpha * (event.values[1] - gravity[1])
                gravity[2] += alpha * (event.values[2] - gravity[2])
                gravitySeen = true
            }

            else -> onGyro(event)
        }
    }

    private fun onGyro(event: SensorEvent) {
        val timestamp = event.timestamp
        if (lastTimestamp == 0L) {
            lastTimestamp = timestamp
            lastFlush = timestamp
            return
        }
        val dt = Smoothing.dtSeconds(timestamp - lastTimestamp)
        lastTimestamp = timestamp
        if (dt == null) return

        val values = event.values
        val biasOffset = if (gyroUncalibrated) 3 else -1
        fun corrected(index: Int): Float =
            values[index] - if (biasOffset >= 0) values[index + biasOffset] else 0f

        val current = settings
        val (yawRate, pitchRate) = Smoothing.screenRates(
            wx = corrected(0),
            wy = corrected(1),
            wz = corrected(2),
            gravityX = gravity[0],
            gravityY = gravity[1],
            gravityZ = gravity[2],
            hasGravity = gravitySeen,
        )
        val (dxRate, dyRate) = Smoothing.gyroToScreen(
            yawRate = yawRate,
            pitchRate = pitchRate,
            invertX = current.invertX,
            invertY = current.invertY,
        )

        emaX = Smoothing.ema(emaX, Smoothing.applyDeadzone(dxRate, current.deadzone), Smoothing.DEFAULT_ALPHA)
        emaY = Smoothing.ema(emaY, Smoothing.applyDeadzone(dyRate, current.deadzone), Smoothing.DEFAULT_ALPHA)

        accX = Smoothing.integrate(accX, emaX, dt * current.sensitivity)
        accY = Smoothing.integrate(accY, emaY, dt * current.sensitivity)

        if (timestamp - lastFlush >= FLUSH_INTERVAL_NANOS) {
            lastFlush = timestamp
            // Zero deltas are sent on purpose: they keep the desktop dot alive
            // while the presenter holds the phone still (PROTOCOL §3.3).
            val dx = accX
            val dy = accY
            accX = 0f
            accY = 0f
            onDelta(dx, dy)
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit

    companion object {
        private const val FLUSH_INTERVAL_NANOS = 16_000_000L
    }
}
