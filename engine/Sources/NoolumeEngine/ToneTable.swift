import Foundation
import Metal
import simd

/// The curve from linear light to the screen.
public enum ToneCurve: Int, CaseIterable {
    /// The one of 0.8.0: ACES fit, exposure 1.55, 8 % towards grey.
    case aces = 0
    /// Khronos PBR Neutral with a softened toe.
    case neutral = 1
    /// AgX (B. Wrensch's polynomial fit) with a slight contrast.
    case agx = 2

    public var name: String { ["0.8.0 (ACES)", "neutre", "AgX"][rawValue] }

    /// Linear scene colour to linear display colour, 0…1.
    public func map(_ x: SIMD3<Float>) -> SIMD3<Float> {
        let luma = SIMD3<Float>(0.2126, 0.7152, 0.0722)
        func clip(_ v: SIMD3<Float>) -> SIMD3<Float> { simd_clamp(v, .zero, .one) }
        switch self {
        case .aces:
            var c = SIMD3(simd_dot(x, SIMD3(0.59719, 0.35458, 0.04823)), simd_dot(x, SIMD3(0.07600, 0.90834, 0.01566)),
                          simd_dot(x, SIMD3(0.02840, 0.13383, 0.83777))) * 1.55
            c = (c * (c + 0.0245786) - 0.000090537) / (c * (0.983729 * c + 0.4329510) + 0.238081)
            c = clip(SIMD3(simd_dot(c, SIMD3(1.60475, -0.53108, -0.07367)), simd_dot(c, SIMD3(-0.10208, 1.10813, -0.00605)),
                           simd_dot(c, SIMD3(-0.00327, -0.07276, 1.07602))))
            return clip(simd_mix(SIMD3(repeating: simd_dot(c, luma)), c, SIMD3(repeating: 0.92)))
        case .neutral:
            // Three fifths of the toe of the specification: the whole of it
            // closed the shadows, none of it left them milky.
            let low = x.min()
            var c = (x - SIMD3(repeating: 0.6 * (low < 0.08 ? low - 6.25 * low * low : 0.04))) * 1.05
            let start: Float = 0.76, d: Float = 1 - 0.76
            let peak = c.max()
            if peak < start { return clip(c) }
            let new = 1 - d * d / (peak + d - start)
            c *= new / peak
            let g = 1 - 1 / (0.15 * (peak - new) + 1)
            return clip(simd_mix(c, SIMD3(repeating: new), SIMD3(repeating: g)))
        case .agx:
            // Same white point as the other two on screen.
            var c = SIMD3(simd_dot(x, SIMD3(0.842479, 0.0784336, 0.0792237)), simd_dot(x, SIMD3(0.0423282, 0.878468, 0.0791661)),
                          simd_dot(x, SIMD3(0.0423756, 0.0784336, 0.879142))) * 1.35
            for i in 0..<3 { c[i] = min(max((log2(max(c[i], 1e-10)) + 12.47393) / 16.5, 0), 1) }
            let c2 = c * c
            let c4 = c2 * c2
            var p = 15.5 * c4 * c2 - 40.14 * c4 * c + 31.96 * c4 - 6.868 * c2 * c
            p += 0.4298 * c2 + 0.1191 * c - 0.00232
            // Slight contrast and saturation, in the display encoding.
            for i in 0..<3 { p[i] = pow(max(p[i], 0), 1.12) }
            p = simd_mix(SIMD3(repeating: simd_dot(p, luma)), p, SIMD3(repeating: 1.15))
            var o = SIMD3(simd_dot(p, SIMD3(1.19687, -0.0980209, -0.0990297)), simd_dot(p, SIMD3(-0.0528968, 1.15190, -0.0989612)),
                          simd_dot(p, SIMD3(-0.0529716, -0.0980434, 1.15107)))
            o = clip(o)
            return SIMD3(pow(o.x, 2.2), pow(o.y, 2.2), pow(o.z, 2.2))
        }
    }

    static let size = 48

    // Linear, D65. Columns.
    static let srgbToP3 = simd_float3x3(SIMD3(0.822462, 0.033194, 0.017083), SIMD3(0.177538, 0.966806, 0.072397),
                                        SIMD3(0, 0, 0.910520))

    /// Linear P3 scene colour to linear P3 display colour, 0…1. Inside sRGB it
    /// is `map`, converted: the same colour on screen. Nothing is saturated.
    public func wide(_ p: SIMD3<Float>) -> SIMD3<Float> {
        let inside = simd_max(ToneCurve.srgbToP3.inverse * p, .zero)
        let v = map(inside)
        // What sRGB cannot hold follows the curve in the same proportion.
        let excess = p - ToneCurve.srgbToP3 * inside
        let kept = ToneCurve.srgbToP3 * v + excess * (v.max() / Swift.max(inside.max(), 1e-6))
        return simd_clamp(kept, .zero, .one)
    }

    /// The table read by `develop` in the shaders: log2 axes from -12 to 4,
    /// square root of the result in 10 bits.
    func table(_ device: MTLDevice, wide: Bool = false) -> MTLTexture? {
        let n = ToneCurve.size
        let d = MTLTextureDescriptor()
        d.textureType = .type3D
        d.pixelFormat = .rgb10a2Unorm
        (d.width, d.height, d.depth) = (n, n, n)
        d.usage = .shaderRead
        d.storageMode = .shared
        guard let t = device.makeTexture(descriptor: d) else { return nil }
        let axis = (0..<n).map { pow(2, Float($0) / Float(n - 1) * 16 - 12) }
        var texels = [UInt32](repeating: 0, count: n * n * n)
        texels.withUnsafeMutableBufferPointer { out in
            DispatchQueue.concurrentPerform(iterations: n) { b in
                for g in 0..<n {
                    for r in 0..<n {
                        let at = SIMD3(axis[r], axis[g], axis[b])
                        let v = wide ? self.wide(at) : self.map(at)
                        let q = SIMD3<UInt32>(SIMD3(sqrt(v.x), sqrt(v.y), sqrt(v.z)) * 1023 + 0.5)
                        out[(b * n + g) * n + r] = q.x | q.y << 10 | q.z << 20 | 3 << 30
                    }
                }
            }
        }
        t.replace(region: MTLRegionMake3D(0, 0, 0, n, n, n), mipmapLevel: 0, slice: 0, withBytes: texels,
                  bytesPerRow: n * 4, bytesPerImage: n * n * 4)
        return t
    }
}
