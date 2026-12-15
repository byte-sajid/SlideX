package com.slidebeam.app.sensor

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
