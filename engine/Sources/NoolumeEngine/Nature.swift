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
            let name: String
            let `class`: Int
            let lods: [Lod]
            let distances: [Float]
            let far, height, radius, reach: Float
            let impostor: Impostor?
        }
        let textures: [String: Span]
        /// Orm layer of each layer, for the arrays that share some (scripts/pack_assets.py).
        let ormLayers: [String: [UInt16]]?
        let meshes: [Mesh]
        let kits: [Kit]
        let vertices, indices: Span
    }

    struct Mesh {
        let vertexOffset, indexOffset, indexCount, array: Int
        let type: MTLIndexType
        let closed: Bool
        var box: [SIMD4<Float>]
    }
    struct Kit {
        /// (opaque, foliage) mesh of each level, -1 when absent.
        let lods: [(Int, Int)]
        /// Centre and radius, then layer, of the impostor.
        let impostor: [SIMD4<Float>]?
    }
    struct Arrays {
        let albedo, normal, orm: MTLTexture
        /// Layer of `orm` for each layer of the others.
        var ormLayers: [UInt16] = []
    }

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
        let cooked = try Cooked(url)
        let start = try cooked.read(0, 8)
        guard start.prefix(4).elementsEqual("NNAT".utf8) else { throw EngineError("nature illisible") }
        let length = start.withUnsafeBytes { Int($0.loadUnaligned(fromByteOffset: 4, as: UInt32.self)) }
        let header = try JSONDecoder().decode(Header.self, from: try cooked.read(8, length))
        let blob = (8 + length + 15) / 16 * 16

        let (vertexBuffer, vertexPiece) = try cooked.buffer(device, at: blob + header.vertices.offset,
                                                            size: header.vertices.size)
        let (indexBuffer, indexPiece) = try cooked.buffer(device, at: blob + header.indices.offset,
                                                          size: header.indices.size)
        vertices = vertexBuffer
        indices = indexBuffer
        var read = header.meshes.map {
            Mesh(vertexOffset: $0.vertex * Village.vertexStride, indexOffset: $0.index, indexCount: $0.count,
                 array: $0.array, type: $0.wide ? .uint32 : .uint16, closed: $0.closed ?? false,
                 box: [SIMD4($0.low[0], $0.low[1], $0.low[2], 0), SIMD4($0.size[0], $0.size[1], $0.size[2], 0)])
        }
        // Kits in bloom: `low.w` of their boxes asks the leaf shader for purer petals.
        for kit in header.kits where kit.name.hasPrefix("celandine") || kit.name.hasPrefix("dandelion") {
            for lod in kit.lods where lod.foliage >= 0 { read[lod.foliage].box[0].w = 1 }
        }
        meshes = read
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
            k.reach = kit.reach
            let parts = kit.lods.flatMap { [$0.opaque, $0.foliage] }.filter { $0 >= 0 }.map { header.meshes[$0] }
            let low = (0..<3).map { a in parts.map { $0.low[a] }.min() ?? 0 }
            let high = (0..<3).map { a in parts.map { $0.low[a] + $0.size[a] }.max() ?? 0 }
            k.low = (low[0], low[1], low[2])
            k.high = (high[0], high[1], high[2])
            return k
        }

        let names = ["opaque_1024", "opaque_512", "cutout_1024", "cutout_512", "ground_1024"]
            .flatMap { a in ["albedo", "normal", "orm"].map { "\(a)_\($0)" } } + ["impostor_albedo", "impostor_normal"]
        let starts = try names.map { name -> Int in
            guard let span = header.textures[name] else { throw EngineError("nature : \(name) absent") }
            return blob + span.offset
        }
        var headers = [Data](repeating: Data(), count: names.count)
        var raw = [UInt8](repeating: 0, count: 24 * names.count)
        try raw.withUnsafeMutableBytes { out in
            try cooked.decode(starts.enumerated().map {
                Cooked.Piece(offset: $0.element, length: 24, into: out.baseAddress! + 24 * $0.offset)
            })
        }
        for i in names.indices { headers[i] = Data(raw[24 * i..<24 * i + 24]) }
        let made = try names.indices.map { try astcArray(device, header: headers[$0], at: starts[$0], name: names[$0]) }
        try cooked.decode([vertexPiece, indexPiece] + made.flatMap { $0.1 })
        let textures = made.map { $0.0 }
        // One statement at a time: as a single expression the type checker gives up.
        let groups: [String] = ["opaque_1024", "opaque_512", "cutout_1024", "cutout_512"]
        arrays = groups.enumerated().map { (index: Int, group: String) -> Arrays in
            let albedo: MTLTexture = textures[index * 3]
            let plain: [UInt16] = (0..<albedo.arrayLength).map { UInt16($0) }
            let layers: [UInt16] = header.ormLayers?[group] ?? plain
            return Arrays(albedo: albedo, normal: textures[index * 3 + 1], orm: textures[index * 3 + 2],
                          ormLayers: layers)
        }
        ground = Arrays(albedo: textures[12], normal: textures[13], orm: textures[14])
        impostorAlbedo = textures[15]
        impostorNormal = textures[16]
    }
}
