package com.slidex.app.sensor

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SmoothingTest {

    @Test
    fun deadzoneZerosSmallRatesOnly() {
        assertEquals(0f, Smoothing.applyDeadzone(0.02f, 0.035f), 0f)
        assertEquals(0f, Smoothing.applyDeadzone(-0.02f, 0.035f), 0f)
        assertEquals(0.05f, Smoothing.applyDeadzone(0.05f, 0.035f), 0f)
        assertEquals(-0.05f, Smoothing.applyDeadzone(-0.05f, 0.035f), 0f)
        // Boundary is inclusive: the documented rule is |rate| < dz.
        assertEquals(0.035f, Smoothing.applyDeadzone(0.035f, 0.035f), 1e-7f)
        assertEquals(0.42f, Smoothing.applyDeadzone(0.42f, 0f), 0f)
    }

    @Test
    fun emaMovesTowardsSampleAndConverges() {
        assertEquals(0.35f, Smoothing.ema(0f, 1f, 0.35f), 1e-6f)
        var value = 0f
        repeat(60) { value = Smoothing.ema(value, 1f, 0.35f) }
        assertTrue("EMA should converge to 1, was $value", value > 0.999f)

        assertEquals(1f, Smoothing.ema(0.5f, 1f, 1f), 0f)
        assertEquals(0.5f, Smoothing.ema(0.5f, 1f, 0f), 0f)
    }

    @Test
    fun emaSnapsToZeroBelowEpsilon() {
        assertEquals(0f, Smoothing.ema(0f, 1e-5f, 1f), 0f)
        assertEquals(0f, Smoothing.ema(1e-5f, 0f, 1f), 0f)
    }

    @Test
    fun integrationAccumulatesRateTimesDt() {
        var delta = 0f
        repeat(10) { delta = Smoothing.integrate(delta, 0.5f, 0.02f) }
        assertEquals(0.1f, delta, 1e-6f)
        assertEquals(-0.02f, Smoothing.integrate(0f, -1f, 0.02f), 1e-7f)
        assertEquals(1f, Smoothing.integrate(1f, 0f, 0.5f), 0f)
    }

    @Test
    fun screenRatesMatchLegacyMappingWhenPhoneIsUpright() {
        // Upright: world up is +Y, so yaw = gyro Y and pitch = gyro X.
        val (yaw, pitch) = Smoothing.screenRates(
            wx = 0.2f,
            wy = -0.4f,
            wz = 0.9f,
            gravityX = 0f,
            gravityY = 9.81f,
            gravityZ = 0f,
            hasGravity = true,
        )
        assertEquals(-0.4f, yaw, 1e-5f)
        assertEquals(0.2f, pitch, 1e-5f)
    }

    @Test
    fun screenRatesUseVerticalAxisWhenPhoneIsFlat() {
        // Flat, screen up: world up is +Z, so left/right is gyro Z, not Y.
        val (yaw, pitch) = Smoothing.screenRates(
            wx = 0.2f,
            wy = 5f,
            wz = -0.4f,
            gravityX = 0f,
            gravityY = 0f,
            gravityZ = 9.81f,
            hasGravity = true,
        )
        assertEquals(-0.4f, yaw, 1e-5f)
        assertEquals(0.2f, pitch, 1e-5f)

        // Turning the phone to the right is negative yaw about the vertical;
        // gyroToScreen negates it so the dot follows the phone.
        val (dx, dy) = Smoothing.gyroToScreen(yaw, pitch, invertX = false, invertY = false)
        assertEquals(0.4f, dx, 1e-5f)
        assertEquals(0.2f, dy, 1e-5f)
    }

    @Test
    fun screenRatesNormaliseGravityAndHandleTilt() {
        // Gravity magnitude must not change the result.
        val (scaledYaw, scaledPitch) = Smoothing.screenRates(
            wx = 0.1f,
            wy = 0.25f,
            wz = -0.5f,
            gravityX = 0f,
            gravityY = 19.62f,
            gravityZ = 0f,
            hasGravity = true,
        )
        assertEquals(0.25f, scaledYaw, 1e-4f)
        assertEquals(0.1f, scaledPitch, 1e-4f)

        // 45 degrees back: the vertical is a blend of Y and Z, so yaw must pick
        // up part of both instead of dropping horizontal input entirely.
        val (blendYaw, blendPitch) = Smoothing.screenRates(
            wx = 0f,
            wy = 0.6f,
            wz = 0.6f,
            gravityX = 0f,
            gravityY = 9.81f,
            gravityZ = 9.81f,
            hasGravity = true,
        )
        assertTrue("blended yaw should be positive, was $blendYaw", blendYaw > 0.6f)
        assertEquals(0f, blendPitch, 1e-5f)
    }

    @Test
    fun screenRatesFallBackToUprightWithoutGravity() {
        val (yaw, pitch) = Smoothing.screenRates(
            wx = 0.3f,
            wy = -0.7f,
            wz = 0.9f,
            gravityX = 0f,
            gravityY = 0f,
            gravityZ = 0f,
            hasGravity = false,
        )
        assertEquals(-0.7f, yaw, 1e-5f)
        assertEquals(0.3f, pitch, 1e-5f)
    }

    @Test
    fun gyroMappingFollowsProtocolAndInverts() {
        // yaw drives X (negated), pitch drives Y (as-is).
        val (dx, dy) = Smoothing.gyroToScreen(yawRate = 0.4f, pitchRate = 0.2f, invertX = false, invertY = false)
        assertEquals(-0.4f, dx, 1e-6f)
        assertEquals(0.2f, dy, 1e-6f)

        val (ix, iy) = Smoothing.gyroToScreen(0.4f, 0.2f, invertX = true, invertY = true)
        assertEquals(0.4f, ix, 1e-6f)
        assertEquals(-0.2f, iy, 1e-6f)

        val (partialX, partialY) = Smoothing.gyroToScreen(0.4f, 0.2f, invertX = true, invertY = false)
        assertEquals(0.4f, partialX, 1e-6f)
        assertEquals(0.2f, partialY, 1e-6f)

        val (zeroX, zeroY) = Smoothing.gyroToScreen(0f, 0f, invertX = true, invertY = true)
        assertEquals(0f, zeroX, 0f)
        assertEquals(0f, zeroY, 0f)
    }

    @Test
    fun dtRejectsStallsAndNegativeDeltas() {
        assertEquals(0.016f, Smoothing.dtSeconds(16_000_000L) ?: 0f, 1e-6f)
        assertEquals(0.1f, Smoothing.dtSeconds(100_000_000L) ?: 0f, 1e-7f)
        assertNull(Smoothing.dtSeconds(0L))
        assertNull(Smoothing.dtSeconds(-5L))
        assertNull(Smoothing.dtSeconds(100_000_001L))
        assertNull(Smoothing.dtSeconds(5_000_000_000L))
    }
}
