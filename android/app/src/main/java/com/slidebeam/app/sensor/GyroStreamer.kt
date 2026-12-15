package com.slidebeam.app.sensor

import android.content.Context
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import com.slidebeam.app.net.AppSettings
import kotlin.math.abs

/**
 * Gyroscope -> integrated angular displacement, per PROTOCOL §3.3/§3.4.
 *
 * yaw (gyro Y) drives screen X, pitch (gyro X) drives screen Y. Values are
 * deadzoned, low-passed, integrated over sensor dt and flushed at most every
 * 16 ms. Nothing is sent when the dot is not moving.
 */
class GyroStreamer(
    context: Context,
    private val onDelta: (dx: Float, dy: Float) -> Unit,
) : SensorEventListener {

    private val sensorManager = context.getSystemService(SensorManager::class.java)
    private val sensor: Sensor? =
        sensorManager?.getDefaultSensor(Sensor.TYPE_GYROSCOPE_UNCALIBRATED)
            ?: sensorManager?.getDefaultSensor(Sensor.TYPE_GYROSCOPE)
    private val uncalibrated = sensor?.type == Sensor.TYPE_GYROSCOPE_UNCALIBRATED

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

    val available: Boolean get() = sensor != null

    fun start(initial: AppSettings): Boolean {
        val activeSensor = sensor ?: return false
        if (running) stop()
        settings = initial.sanitized()
        reset()
        running = sensorManager.registerListener(this, activeSensor, SensorManager.SENSOR_DELAY_GAME)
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
        val biasOffset = if (uncalibrated) 3 else -1
        fun corrected(index: Int): Float =
            values[index] - if (biasOffset >= 0) values[index + biasOffset] else 0f

        val current = settings
        val (yawRate, pitchRate) = Smoothing.gyroToScreen(
            yawRate = corrected(1),
            pitchRate = corrected(0),
            invertX = current.invertX,
            invertY = current.invertY,
        )

        emaX = Smoothing.ema(emaX, Smoothing.applyDeadzone(yawRate, current.deadzone), Smoothing.DEFAULT_ALPHA)
        emaY = Smoothing.ema(emaY, Smoothing.applyDeadzone(pitchRate, current.deadzone), Smoothing.DEFAULT_ALPHA)

        accX = Smoothing.integrate(accX, emaX, dt * current.sensitivity)
        accY = Smoothing.integrate(accY, emaY, dt * current.sensitivity)

        if (timestamp - lastFlush >= FLUSH_INTERVAL_NANOS) {
            lastFlush = timestamp
            if (abs(accX) > FLUSH_EPSILON || abs(accY) > FLUSH_EPSILON) {
                val dx = accX
                val dy = accY
                accX = 0f
                accY = 0f
                onDelta(dx, dy)
            }
        }
    }

    override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit

    companion object {
        private const val FLUSH_INTERVAL_NANOS = 16_000_000L
        private const val FLUSH_EPSILON = 1e-5f
    }
}
