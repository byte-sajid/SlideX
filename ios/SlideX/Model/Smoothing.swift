import Foundation

/// Pure motion math, ported from `android/.../sensor/Smoothing.kt`
/// (PROTOCOL §3.4). No UIKit/CoreMotion types so it stays unit-testable.
enum Smoothing {
    static let defaultDeadzone = 0.035
    static let defaultAlpha = 0.35
    static let maxDeltaSeconds = 0.1
    static let epsilon = 1e-4

    /// Values inside the deadzone become exactly zero; larger values pass through untouched.
    static func applyDeadzone(_ rate: Double, deadzone: Double) -> Double {
        guard deadzone > 0 else { return rate }
        return abs(rate) < deadzone ? 0 : rate
    }

    /// First-order low-pass: `prev + alpha * (sample - prev)`.
    static func ema(_ previous: Double, _ sample: Double, alpha: Double = defaultAlpha) -> Double {
        let clamped = min(max(alpha, 0), 1)
        let next = previous + clamped * (sample - previous)
        return abs(next) < epsilon ? 0 : next
    }

    /// Maps raw gyroscope rates to screen rates, independently of how the phone
    /// is held: yaw is taken about the true vertical (gravity), pitch about the
    /// horizontal projection of the device X axis.
    static func screenRates(
        wx: Double,
        wy: Double,
        wz: Double,
        gravity: (x: Double, y: Double, z: Double),
        hasGravity: Bool
    ) -> (yaw: Double, pitch: Double) {
        let norm = (gravity.x * gravity.x + gravity.y * gravity.y + gravity.z * gravity.z).squareRoot()
        guard hasGravity, norm > 0.5, norm.isFinite else {
            // Legacy upright-grip mapping.
            return (wy, wx)
        }
        let ux = gravity.x / norm
        let uy = gravity.y / norm
        let uz = gravity.z / norm

        let yaw = wx * ux + wy * uy + wz * uz

        let alongX = ux
        let hx = 1 - alongX * ux
        let hy = -alongX * uy
        let hz = -alongX * uz
        let hNorm = (hx * hx + hy * hy + hz * hz).squareRoot()
        let pitch = hNorm < 1e-3 ? wx : (wx * hx + wy * hy + wz * hz) / hNorm
        return (yaw, pitch)
    }

    /// Yaw drives screen X (negated so turning right moves the dot right),
    /// pitch drives screen Y, each optionally inverted.
    static func gyroToScreen(yaw: Double, pitch: Double, invertX: Bool, invertY: Bool) -> (dx: Double, dy: Double) {
        var dx = -yaw
        var dy = pitch
        if invertX { dx = -dx }
        if invertY { dy = -dy }
        return (dx, dy)
    }

    static func integrate(_ accumulated: Double, rate: Double, dt: Double) -> Double {
        accumulated + rate * dt
    }

    /// `nil` for non-positive or absurdly large gaps (sensor stalls, screen off).
    static func deltaSeconds(_ interval: TimeInterval, maxSeconds: Double = maxDeltaSeconds) -> Double? {
        guard interval > 0, interval <= maxSeconds, interval.isFinite else { return nil }
        return interval
    }
}
