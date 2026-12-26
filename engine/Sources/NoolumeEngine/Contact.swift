import CNoolumeCore
import Foundation
import Metal
import simd

/// Contact occlusion and paths around the player (`core/src/contact.rs`), drawn
/// off the render thread each time the player has walked far enough.
final class ContactMap {
    private static let side: Float = 128, step: Float = 16, texels = 512
    private let device: MTLDevice
    private let queue = DispatchQueue(label: "noolume.contact", qos: .utility)
    private let lock = NSLock()
    private var ready: (MTLTexture, SIMD4<Float>)?
    private var wanted = SIMD2<Float>(.infinity, .infinity)
    private(set) var texture: MTLTexture?
    /// Corner of the square (x, z) and the inverse of its side.
    private(set) var rect = SIMD4<Float>(0, 0, 1 / ContactMap.side, 0)

    init(device: MTLDevice) { self.device = device }

    private static func make(_ origin: SIMD2<Float>, _ device: MTLDevice) -> (MTLTexture, SIMD4<Float>)? {
        var bytes = [UInt8](repeating: 0, count: texels * texels * 2)
        bytes.withUnsafeMutableBufferPointer {
            noolume_contact(UInt32(NOOLUME_SEED), origin.x, origin.y, side, UInt32(texels), $0.baseAddress)
        }
        let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rg8Unorm, width: texels, height: texels, mipmapped: false)
        d.usage = .shaderRead
        d.storageMode = .shared
        guard let t = device.makeTexture(descriptor: d) else { return nil }
        t.replace(region: MTLRegionMake2D(0, 0, texels, texels), mipmapLevel: 0, withBytes: bytes, bytesPerRow: texels * 2)
        return (t, SIMD4(origin.x, origin.y, 1 / side, 0))
    }

    func update(x: Float, z: Float, blocking: Bool) {
        let half = Self.side / 2 - Self.step / 2
        let origin = SIMD2((x / Self.step).rounded(.down) * Self.step - half, (z / Self.step).rounded(.down) * Self.step - half)
        if blocking || texture == nil {
            if origin != wanted || texture == nil, let made = Self.make(origin, device) {
                (texture, rect) = (made.0, made.1)
                wanted = origin
            }
            return
        }
        lock.lock()
        if let made = ready { (texture, rect) = (made.0, made.1) }
        ready = nil
        lock.unlock()
        if origin != wanted {
            wanted = origin
            queue.async { [weak self, device] in
                let made = Self.make(origin, device)
                guard let self else { return }
                self.lock.lock()
                self.ready = made
                self.lock.unlock()
            }
        }
    }
}

extension ContactMap {
    /// The map in use and the one waiting to replace it, for the memory report.
    var resources: [MTLResource?] {
        lock.lock()
        defer { lock.unlock() }
        return [texture, ready?.0]
    }
}
