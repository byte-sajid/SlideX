import CoreMotion
import Foundation

/// CoreMotion → integrated angular displacement, following PROTOCOL §3.4.
///
/// Only runs while the laser is on and only while the app is in the
/// foreground: iOS suspends background apps, so this is the documented
/// "remote works while visible" design rather than a background service.
final class MotionEngine {
    private let manager = CMMotionManager()
    private let queue: OperationQueue = {
        let queue = OperationQueue()
        queue.name = "com.slidex.motion"
        queue.qualityOfService = .userInteractive
        queue.maxConcurrentOperationCount = 1
        return queue
    }()

    private var settings = AppSettings()
    private var onDelta: ((Float, Float) -> Void)?

    private var emaX = 0.0
    private var emaY = 0.0
    private var accX = 0.0
    private var accY = 0.0
    private var lastSample: TimeInterval = 0
    private var lastFlush: TimeInterval = 0
    private var gravity = (x: 0.0, y: 9.81, z: 0.0)
    private var hasGravity = false

    var available: Bool { manager.isDeviceMotionAvailable }
    var running: Bool { manager.isDeviceMotionActive }

    @discardableResult
    func start(settings: AppSettings, onDelta: @escaping (Float, Float) -> Void) -> Bool {
        guard manager.isDeviceMotionAvailable else { return false }
        stop()
        self.settings = settings.sanitized()
        self.onDelta = onDelta
        reset()
        manager.deviceMotionUpdateInterval = 1.0 / 60.0
        manager.startDeviceMotionUpdates(to: queue) { [weak self] motion, _ in
            self?.handle(motion)
        }
        return true
    }

    func update(settings: AppSettings) {
        queue.addOperation { [weak self] in
            self?.settings = settings.sanitized()
        }
    }

    func stop() {
        if manager.isDeviceMotionActive {
            manager.stopDeviceMotionUpdates()
        }
        onDelta = nil
        reset()
    }

    private func reset() {
        emaX = 0
        emaY = 0
        accX = 0
        accY = 0
        lastSample = 0
        lastFlush = 0
    }

    private func handle(_ motion: CMDeviceMotion?) {
        guard let motion else { return }
        let now = motion.timestamp
        guard lastSample > 0 else {
            lastSample = now
            lastFlush = now
            return
        }
        guard let dt = Smoothing.deltaSeconds(now - lastSample) else {
            lastSample = now
            return
        }
        lastSample = now

        gravity = (motion.gravity.x, motion.gravity.y, motion.gravity.z)
        hasGravity = true

        let rate = motion.rotationRate
        let (yaw, pitch) = Smoothing.screenRates(
            wx: rate.x,
            wy: rate.y,
            wz: rate.z,
            gravity: gravity,
            hasGravity: hasGravity
        )
        let current = settings
        let (dxRate, dyRate) = Smoothing.gyroToScreen(
            yaw: yaw,
            pitch: pitch,
            invertX: current.invertX,
            invertY: current.invertY
        )

        emaX = Smoothing.ema(emaX, Smoothing.applyDeadzone(dxRate, deadzone: current.deadzone))
        emaY = Smoothing.ema(emaY, Smoothing.applyDeadzone(dyRate, deadzone: current.deadzone))
        accX = Smoothing.integrate(accX, rate: emaX, dt: dt * current.sensitivity)
        accY = Smoothing.integrate(accY, rate: emaY, dt: dt * current.sensitivity)

        if now - lastFlush >= 0.016 {
            lastFlush = now
            let dx = accX
            let dy = accY
            accX = 0
            accY = 0
            // Zero deltas are sent on purpose: they keep the desktop dot alive
            // while the presenter holds the phone still.
            onDelta?(Float(dx), Float(dy))
        }
    }
}
