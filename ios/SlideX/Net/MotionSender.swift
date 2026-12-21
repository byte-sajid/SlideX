import Foundation

/// Fire-and-forget UDP motion sender (PROTOCOL §3.3).
///
/// Uses a plain BSD socket on a dedicated serial queue: 20-byte datagrams at
/// 60 Hz are cheaper here than an `NWConnection`, and the sequence counter
/// stays in order because every send runs on the same queue.
final class MotionSender {
    private let queue = DispatchQueue(label: "com.slidex.udp")
    private var socketFD: Int32 = -1
    private var destination = sockaddr_in()
    private var token = ""
    private var sequence: Int32 = 0xFFFF

    private(set) var packetsSent = 0
    private(set) var sendErrors = 0

    @discardableResult
    func open(host: String, port: Int, token: String) -> Bool {
        queue.sync {
            closeLocked()
            var address = sockaddr_in()
            address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
            address.sin_family = sa_family_t(AF_INET)
            address.sin_port = in_port_t(UInt16(port)).bigEndian
            guard inet_pton(AF_INET, host, &address.sin_addr) == 1 else { return false }

            let fd = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP)
            guard fd >= 0 else { return false }
            var buffer: Int32 = 8192
            setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &buffer, socklen_t(MemoryLayout<Int32>.size))

            socketFD = fd
            destination = address
            self.token = token
            sequence = 0xFFFF // first packet is seq 0, as the protocol requires
            packetsSent = 0
            sendErrors = 0
            return true
        }
    }

    /// Queues one displacement packet. `center` asks the desktop to re-center the dot.
    func send(dx: Float, dy: Float, center: Bool = false) {
        queue.async { [weak self] in
            guard let self, self.socketFD >= 0 else { return }
            self.sequence = (self.sequence + 1) & 0xFFFF
            var flags = Wire.flagLaserActive
            if center { flags |= Wire.flagCenter }
            let payload = Wire.encodeMotion(
                token: self.token,
                seq: Int(self.sequence),
                dx: center ? 0 : dx,
                dy: center ? 0 : dy,
                flags: flags
            )
            var address = self.destination
            let written = payload.withUnsafeBufferPointer { buffer -> Int in
                withUnsafePointer(to: &address) { pointer in
                    pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { sockPointer in
                        sendto(
                            self.socketFD,
                            buffer.baseAddress,
                            buffer.count,
                            0,
                            sockPointer,
                            socklen_t(MemoryLayout<sockaddr_in>.size)
                        )
                    }
                }
            }
            if written > 0 {
                self.packetsSent += 1
            } else {
                self.sendErrors += 1
            }
        }
    }

    func close() {
        queue.sync { closeLocked() }
    }

    private func closeLocked() {
        if socketFD >= 0 {
            Darwin.close(socketFD)
            socketFD = -1
        }
        destination = sockaddr_in()
        token = ""
    }
}
