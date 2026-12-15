package com.slidebeam.app.sensor

import kotlin.math.abs

/** Pure motion math, kept free of Android types so it is unit-testable on the JVM. */
object Smoothing {
    const val DEFAULT_DEADZONE = 0.035f
    const val DEFAULT_ALPHA = 0.35f
    const val MAX_DT_NANOS = 100_000_000L
    const val EPSILON = 1e-4f

    /** Values inside the deadzone become exactly zero; larger values pass through untouched. */
    fun applyDeadzone(rate: Float, deadzone: Float): Float {
        if (deadzone <= 0f) return rate
        return if (abs(rate) < deadzone) 0f else rate
    }

    /** First-order low-pass: `prev + alpha * (sample - prev)`. */
    fun ema(previous: Float, sample: Float, alpha: Float): Float {
        val clamped = alpha.coerceIn(0f, 1f)
        val next = previous + clamped * (sample - previous)
        return if (abs(next) < EPSILON) 0f else next
    }

    /**
     * Maps raw gyroscope rates to screen axes (PROTOCOL §3.4): yaw (gyro Y)
     * drives screen X, pitch (gyro X) drives screen Y, with optional inversion.
     */
    fun gyroToScreen(
        yawRate: Float,
        pitchRate: Float,
        invertX: Boolean,
        invertY: Boolean,
    ): Pair<Float, Float> {
        var dx = -yawRate
        var dy = pitchRate
        if (invertX) dx = -dx
        if (invertY) dy = -dy
        return dx to dy
    }

    /** Accumulates angular displacement (radians) from a rate sample. */
    fun integrate(accumulated: Float, rate: Float, dtSeconds: Float): Float =
        accumulated + rate * dtSeconds

    /**
     * Converts a sensor timestamp delta to seconds.
     * Returns null for non-positive or absurdly large gaps (sensor stalls, screen-off).
     */
    fun dtSeconds(deltaNanos: Long, maxNanos: Long = MAX_DT_NANOS): Float? {
        if (deltaNanos <= 0L || deltaNanos > maxNanos) return null
        return deltaNanos / 1_000_000_000f
    }
}
