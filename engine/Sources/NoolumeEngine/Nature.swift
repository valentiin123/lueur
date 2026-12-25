import CNoolumeCore
import Foundation
import Metal

/// GPU side of the photoscanned kit (`scripts/cook_nature.py`). What to draw is
/// decided by the core: kit `i` arrives as species `Plants.species + i`.
final class Nature {
    private struct Header: Decodable {
        struct Span: Decodable { let offset, size: Int }
        struct Mesh: Decodable {
            let vertex, index, count, array: Int
            let wide: Bool
            let closed: Bool?   // absent from older cooks
            let low, size: [Float]
        }
        struct Lod: Decodable { let opaque, foliage, triangles, vertices: Int }
        struct Impostor: Decodable {
            let layer: Int
            let centre: [Float]
            let radius: Float
        }
        struct Kit: Decodable {
            let `class`: Int
            let lods: [Lod]
            let distances: [Float]
            let far, height, radius: Float
            let impostor: Impostor?
        }
        let textures: [String: Span]
        let meshes: [Mesh]
        let kits: [Kit]
        let vertices, indices: Span
    }

    struct Mesh {
        let vertexOffset, indexOffset, indexCount, array: Int
        let type: MTLIndexType
        let closed: Bool
        let box: [SIMD4<Float>]
    }
    struct Kit {
        /// (opaque, foliage) mesh of each level, -1 when absent.
        let lods: [(Int, Int)]
        /// Centre and radius, then layer, of the impostor.
        let impostor: [SIMD4<Float>]?
    }
    struct Arrays { let albedo, normal, orm: MTLTexture }

    let vertices, indices: MTLBuffer
    let meshes: [Mesh]
    let kits: [Kit]
    /// Opaque 1024, opaque 512, cut-out 1024, cut-out 512.
    let arrays: [Arrays]
    let ground: Arrays
    let impostorAlbedo, impostorNormal: MTLTexture
    /// What the core needs to know of each kit.
    let described: [NoolumeKit]

    init(device: MTLDevice, url: URL) throws {
        let data = try Data(contentsOf: url, options: .mappedIfSafe)
        guard data.count > 8, data.prefix(4).elementsEqual("NNAT".utf8) else { throw EngineError("nature illisible") }
        let length = data.withUnsafeBytes { Int($0.loadUnaligned(fromByteOffset: 4, as: UInt32.self)) }
        let header = try JSONDecoder().decode(Header.self, from: data.subdata(in: 8..<8 + length))
        let blob = (8 + length + 15) / 16 * 16

        func buffer(_ span: Header.Span) throws -> MTLBuffer {
            let made = data.withUnsafeBytes { device.makeBuffer(bytes: $0.baseAddress! + blob + span.offset, length: span.size) }
            guard let made else { throw EngineError("nature : mémoire") }
            return made
        }
        vertices = try buffer(header.vertices)
        indices = try buffer(header.indices)
        meshes = header.meshes.map {
            Mesh(vertexOffset: $0.vertex * Village.vertexStride, indexOffset: $0.index, indexCount: $0.count,
                 array: $0.array, type: $0.wide ? .uint32 : .uint16, closed: $0.closed ?? false,
                 box: [SIMD4($0.low[0], $0.low[1], $0.low[2], 0), SIMD4($0.size[0], $0.size[1], $0.size[2], 0)])
        }
        kits = header.kits.map { kit in
            Kit(lods: kit.lods.map { ($0.opaque, $0.foliage) },
                impostor: kit.impostor.map {
                    [SIMD4($0.centre[0], $0.centre[1], $0.centre[2], $0.radius), SIMD4(Float($0.layer), 0, 0, 0)]
                })
        }
        described = header.kits.map { kit in
            var k = NoolumeKit()
            k.cls = UInt32(kit.class)
            k.meshes = UInt32(kit.lods.count)
            k.impostor = kit.impostor == nil ? 0 : 1
            let t = kit.lods.map { UInt32($0.triangles) } + [0, 0, 0]
            k.triangles = (t[0], t[1], t[2])
            let v = kit.lods.map { UInt32($0.vertices) } + [0, 0, 0]
            k.vertices = (v[0], v[1], v[2])
            k.distances = (kit.distances[0], kit.distances[min(1, kit.distances.count - 1)])
            k.far_end = kit.far
            k.height = kit.height
            k.radius = kit.radius
            return k
        }

        // Copying the textures is what takes time: one core each.
        let names = ["opaque_1024", "opaque_512", "cutout_1024", "cutout_512", "ground_1024"]
            .flatMap { a in ["albedo", "normal", "orm"].map { "\(a)_\($0)" } } + ["impostor_albedo", "impostor_normal"]
        var made = [Result<MTLTexture, Error>?](repeating: nil, count: names.count)
        made.withUnsafeMutableBufferPointer { out in
            let out = out
            DispatchQueue.concurrentPerform(iterations: names.count) { i in
                out[i] = Result {
                    guard let span = header.textures[names[i]] else { throw EngineError("nature : \(names[i]) absent") }
                    return try astcArray(device, data, at: blob + span.offset, name: names[i])
                }
            }
        }
        let textures = try made.map { try $0!.get() }
        arrays = (0..<4).map { Arrays(albedo: textures[$0 * 3], normal: textures[$0 * 3 + 1], orm: textures[$0 * 3 + 2]) }
        ground = Arrays(albedo: textures[12], normal: textures[13], orm: textures[14])
        impostorAlbedo = textures[15]
        impostorNormal = textures[16]
    }
}
