import CNoolumeCore
import Foundation
import Metal

/// GPU side of the cooked village (`scripts/cook_village.py`): meshes and
/// textures. What to draw, and where, is decided by `core/src/village.rs`.
final class Village {
    struct Mesh {
        let vertexOffset, indexOffset, indexCount: Int
        let type: MTLIndexType
        /// Box of the mesh: positions are fractions of it (two float4).
        let box: [SIMD4<Float>]
    }
    static let vertexStride = 28

    let vertices, indices: MTLBuffer
    let meshes: [Mesh]
    let albedo, normal, foliage, orm: MTLTexture
    /// Baked indirect light: bounced sun (rgb) and sky visibility (a).
    let light: MTLTexture
    /// Chimneys in world space (xyz, unused).
    let smoke: MTLBuffer?
    let smokeCount: Int
    /// Glows around the lamps: position and size.
    let halos: MTLBuffer?
    let haloCount: Int
    /// The same glows, for the core.
    let glows: [SIMD4<Float>]
    /// Centre (x, z) and half side of the built square, in the world.
    let area: SIMD4<Float>

    /// Hands the file to the core (before the game is created) and uploads it.
    init(device: MTLDevice, url: URL, lap: (String) -> Void) throws {
        let data = try cookedData(url)
        let accepted = data.withUnsafeBytes {
            noolume_load_village($0.bindMemory(to: UInt8.self).baseAddress, $0.count)
        }
        guard accepted != 0 else { throw EngineError("village illisible") }
        lap("village : lecture et cœur")

        func u32(_ at: Int) -> Int {
            Int(data.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: at, as: UInt32.self) })
        }
        func section(_ tag: String) throws -> (offset: Int, size: Int, count: Int) {
            let wanted = Array(tag.utf8)
            for i in 0..<u32(8) {
                let at = 12 + i * 16
                if Array(data[at..<at + 4]) == wanted { return (u32(at + 4), u32(at + 8), u32(at + 12)) }
            }
            throw EngineError("village : section \(tag) absente")
        }
        func buffer(_ tag: String) throws -> MTLBuffer {
            let s = try section(tag)
            let made = data.withUnsafeBytes { device.makeBuffer(bytes: $0.baseAddress! + s.offset, length: s.size) }
            guard let made else { throw EngineError("village : mémoire") }
            return made
        }

        let table = try section("MESH")
        meshes = (0..<table.count).map { i in
            let at = table.offset + i * 48
            func f(_ k: Int) -> Float { Float(bitPattern: UInt32(u32(at + 24 + k * 4))) }
            let low = SIMD4(f(0), f(1), f(2), 0)
            return Mesh(vertexOffset: u32(at) * Village.vertexStride, indexOffset: u32(at + 8), indexCount: u32(at + 12),
                        type: u32(at + 16) == 2 ? .uint16 : .uint32, box: [low, SIMD4(f(3), f(4), f(5), 0) - low])
        }

        func texture(_ tag: String) throws -> MTLTexture {
            try astcArray(device, data, at: try section(tag).offset, name: tag)
        }
        // The copies are what takes time: one core each.
        var geometry: (Result<MTLBuffer, Error>, Result<MTLBuffer, Error>)?
        var textures = [Result<MTLTexture, Error>?](repeating: nil, count: 4)
        let lock = NSLock()
        DispatchQueue.concurrentPerform(iterations: 5) { task in
            if task == 4 {
                let made = (Result { try buffer("VERT") }, Result { try buffer("INDX") })
                lock.lock()
                geometry = made
                lock.unlock()
            } else {
                let made = Result { try texture(["TALB", "TNRM", "TFOL", "TORM"][task]) }
                lock.lock()
                textures[task] = made
                lock.unlock()
            }
        }
        (vertices, indices) = (try geometry!.0.get(), try geometry!.1.get())
        (albedo, normal, foliage) = (try textures[0]!.get(), try textures[1]!.get(), try textures[2]!.get())
        orm = try textures[3]!.get()
        let volume = try section("GIVL").offset
        let d = MTLTextureDescriptor()
        d.textureType = .type3D
        d.pixelFormat = .rgba8Unorm
        // Three slabs along z, on one grid: indirect light, then the irradiance
        // of the lamps and the direction it comes from (scripts/bake_light.py).
        let slab = u32(volume + 8)
        let lamp = try section("LAMP").offset
        (d.width, d.height, d.depth) = (u32(volume), u32(volume + 4), slab * 3)
        d.usage = .shaderRead
        d.storageMode = .shared
        guard let probes = device.makeTexture(descriptor: d) else { throw EngineError("village : lumière") }
        let slabBytes = d.width * d.height * slab * 4
        data.withUnsafeBytes {
            for (k, at) in [volume + 16, lamp + 16, lamp + 16 + slabBytes].enumerated() {
                probes.replace(region: MTLRegionMake3D(0, 0, k * slab, d.width, d.height, slab), mipmapLevel: 0, slice: 0,
                               withBytes: $0.baseAddress! + at, bytesPerRow: d.width * 4,
                               bytesPerImage: d.width * d.height * 4)
            }
        }
        light = probes
        lap("village : géométrie et textures")
        let chimneys = try section("SMOK")
        var anchor: [Float] = [0, 0, 0]
        anchor.withUnsafeMutableBufferPointer { noolume_village_anchor($0.baseAddress) }
        area = SIMD4(anchor[0], anchor[2], Float(bitPattern: UInt32(u32(try section("META").offset))), anchor[1])
        let points: [SIMD4<Float>] = (0..<chimneys.count).map { i in
            let at = chimneys.offset + i * 12
            func f(_ k: Int) -> Float { Float(bitPattern: UInt32(u32(at + k * 4))) }
            return SIMD4(f(0) + anchor[0], f(1) + anchor[1], f(2) + anchor[2], 0)
        }
        let glows = try section("HALO")
        let halo: [SIMD4<Float>] = (0..<glows.count).map { i in
            let at = glows.offset + i * 16
            func f(_ k: Int) -> Float { Float(bitPattern: UInt32(u32(at + k * 4))) }
            return SIMD4(f(0) + anchor[0], f(1) + anchor[1], f(2) + anchor[2], f(3))
        }
        haloCount = halo.count
        self.glows = halo
        halos = halo.isEmpty ? nil : device.makeBuffer(bytes: halo, length: halo.count * 16)
        smokeCount = points.count
        smoke = points.isEmpty ? nil : device.makeBuffer(bytes: points, length: points.count * 16)
    }
}

/// The bytes of a cooked file. A packed one (`core/src/pack.rs`) is decoded
/// into one block, given back when loading drops it; others stay mapped.
func cookedData(_ url: URL) throws -> Data {
    let file = try Data(contentsOf: url, options: .mappedIfSafe)
    let length = file.withUnsafeBytes { noolume_unpacked_length($0.bindMemory(to: UInt8.self).baseAddress, $0.count) }
    if length == 0 { return file }
    guard let out = malloc(length) else { throw EngineError("\(url.lastPathComponent) : mémoire") }
    let decoded = file.withUnsafeBytes {
        noolume_unpack($0.bindMemory(to: UInt8.self).baseAddress, $0.count, out.assumingMemoryBound(to: UInt8.self), length)
    }
    guard decoded != 0 else {
        free(out)
        throw EngineError("\(url.lastPathComponent) : paquet abîmé")
    }
    return Data(bytesNoCopy: out, count: length, deallocator: .free)
}

/// A texture array as `scripts/cook_village.py` writes it: width, height,
/// layers, levels, block, sRGB, then every mip of each layer in turn.
func astcArray(_ device: MTLDevice, _ data: Data, at start: Int, name: String) throws -> MTLTexture {
    var at = start
    let (width, height, layers, levels, block, srgb) = data.withUnsafeBytes { b -> (Int, Int, Int, Int, Int, Bool) in
        func u(_ k: Int) -> Int { Int(b.loadUnaligned(fromByteOffset: start + k * 4, as: UInt32.self)) }
        return (u(0), u(1), u(2), u(3), u(4), u(5) != 0)
    }
    at += 24
    let format: MTLPixelFormat
    switch (block, srgb) {
    case (5, true): format = .astc_5x5_srgb
    case (5, false): format = .astc_5x5_ldr
    case (6, true): format = .astc_6x6_srgb
    case (6, false): format = .astc_6x6_ldr
    default: throw EngineError("\(name) : bloc ASTC \(block)")
    }
    let d = MTLTextureDescriptor()
    d.textureType = .type2DArray
    d.pixelFormat = format
    (d.width, d.height, d.arrayLength, d.mipmapLevelCount) = (width, height, layers, levels)
    d.usage = .shaderRead
    d.storageMode = .shared
    guard let t = device.makeTexture(descriptor: d) else { throw EngineError("texture \(name)") }
    for layer in 0..<layers {
        for level in 0..<levels {
            let (w, h) = (max(width >> level, 1), max(height >> level, 1))
            let row = (w + block - 1) / block * 16
            data.withUnsafeBytes {
                t.replace(region: MTLRegionMake2D(0, 0, w, h), mipmapLevel: level, slice: layer,
                          withBytes: $0.baseAddress! + at, bytesPerRow: row, bytesPerImage: 0)
            }
            at += row * ((h + block - 1) / block)
        }
    }
    return t
}
