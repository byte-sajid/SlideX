package com.slidex.app.sensor

import kotlin.math.abs
import kotlin.math.sqrt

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
     * Maps raw gyroscope rates to screen rates (PROTOCOL §3.4), independently
     * of how the phone is held.
     *
     * A gyroscope measures rotation, not translation. With the phone upright,
     * turning left/right is a rotation about the device Y axis; held flat
     * (screen up, top edge forward) the same motion happens about Z. Mapping
     * only Y made horizontal movement completely dead in the flat grip while
     * tilting up/down still worked — exactly the reported symptom.
     *
     * The fix is to take the yaw rate about the *true vertical* given by
     * gravity, and the pitch rate about the horizontal projection of the
     * device X axis:
     *
     *  - yaw   = dot(ω, up)
     *  - pitch = dot(ω, horizontal(device X))
     *
     * With the phone upright (up = +Y) this is identical to the previous
     * `(-ω_y, +ω_x)` mapping, so vertical aiming does not change.
     *
     * @param gravityX/Y/Z output of TYPE_GRAVITY (or a low-passed
     *   accelerometer); the vector points away from the ground.
     * @param hasGravity false when no gravity source is available, in which
     *   case an upright grip is assumed.
     */
    fun screenRates(
        wx: Float,
        wy: Float,
        wz: Float,
        gravityX: Float,
        gravityY: Float,
        gravityZ: Float,
        hasGravity: Boolean,
    ): Pair<Float, Float> {
        val norm = sqrt(gravityX * gravityX + gravityY * gravityY + gravityZ * gravityZ)
        if (!hasGravity || norm < 0.5f || !norm.isFinite()) {
            // Legacy upright mapping.
            return wy to wx
        }
        val ux = gravityX / norm
        val uy = gravityY / norm
        val uz = gravityZ / norm

        val yaw = wx * ux + wy * uy + wz * uz

        // Horizontal projection of the device X axis; h is the axis that
        // tilts the phone up/down on screen.
        val alongX = ux
        val hx = 1f - alongX * ux
        val hy = -alongX * uy
        val hz = -alongX * uz
        val hNorm = sqrt(hx * hx + hy * hy + hz * hz)
        val pitch = if (hNorm < 1e-3f) wx else (wx * hx + wy * hy + wz * hz) / hNorm
        return yaw to pitch
    }

    /**
     * Maps yaw/pitch rates to screen axes (PROTOCOL §3.4): yaw drives screen X
     * (negated so turning the phone right moves the dot right), pitch drives
     * screen Y, with optional inversion.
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
