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
        let cooked = try Cooked(url)
        let start = try cooked.read(0, 12)
        let sections = Int(start.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 8, as: UInt32.self) })
        let head = try cooked.read(0, 12 + 16 * sections)
        // The decoded file with holes: only the small sections are written, at
        // their places. The pages of the big ones are never touched.
        guard let image = calloc(cooked.length, 1) else { throw EngineError("village : mémoire") }
        let data = Data(bytesNoCopy: image, count: cooked.length, deallocator: .free)
        head.copyBytes(to: image.assumingMemoryBound(to: UInt8.self), count: head.count)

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

        // Geometry and textures go straight to Metal, the rest into the image.
        let big = ["VERT", "INDX", "TALB", "TNRM", "TFOL", "TORM"]
        var small: [Cooked.Piece] = []
        for i in 0..<sections {
            let at = 12 + i * 16
            if !big.contains(where: { Array($0.utf8) == Array(data[at..<at + 4]) }) {
                small.append(Cooked.Piece(offset: u32(at + 4), length: u32(at + 8), into: image + u32(at + 4)))
            }
        }
        var headers = [Data](repeating: Data(count: 24), count: 4)
        for k in 0..<4 {
            let at = try section(big[2 + k]).offset
            small.append(Cooked.Piece(offset: at, length: 24, into: image + at))
        }
        try cooked.decode(small)
        for k in 0..<4 {
            let at = try section(big[2 + k]).offset
            headers[k] = data.subdata(in: at..<at + 24)
        }
        let accepted = data.withUnsafeBytes {
            noolume_load_village($0.bindMemory(to: UInt8.self).baseAddress, $0.count)
        }
        guard accepted != 0 else { throw EngineError("village illisible") }
        lap("village : lecture et cœur")

        let v = try section("VERT"), n = try section("INDX")
        let (vertexBuffer, vertexPiece) = try cooked.buffer(device, at: v.offset, size: v.size)
        let (indexBuffer, indexPiece) = try cooked.buffer(device, at: n.offset, size: n.size)
        var arrays: [(MTLTexture, [Cooked.Piece])] = []
        for k in 0..<4 {
            arrays.append(try astcArray(device, header: headers[k], at: try section(big[2 + k]).offset, name: big[2 + k]))
        }
        try cooked.decode([vertexPiece, indexPiece] + arrays.flatMap { $0.1 })
        (vertices, indices) = (vertexBuffer, indexBuffer)
        (albedo, normal, foliage, orm) = (arrays[0].0, arrays[1].0, arrays[2].0, arrays[3].0)

        let table = try section("MESH")
        meshes = (0..<table.count).map { i in
            let at = table.offset + i * 48
            func f(_ k: Int) -> Float { Float(bitPattern: UInt32(u32(at + 24 + k * 4))) }
            let low = SIMD4(f(0), f(1), f(2), 0)
            return Mesh(vertexOffset: u32(at) * Village.vertexStride, indexOffset: u32(at + 8), indexCount: u32(at + 12),
                        type: u32(at + 16) == 2 ? .uint16 : .uint32, box: [low, SIMD4(f(3), f(4), f(5), 0) - low])
        }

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
