// Pompli, the hero: geometry cooked by scripts/cook_pompli.py, pose by the core
// (`noolume_pompli`), shaders at the end of Scene.metal. docs/tech/pompli-moteur.md.
// Non compilé : écrit sans Mac ni CI.
import CNoolumeCore
import Foundation
import Metal
import simd

final class Pompli {
    private struct States {
        let skin, strand, face: MTLRenderPipelineState
        let skinFade, strandFade, faceFade: MTLRenderPipelineState
        let light, shadow: MTLRenderPipelineState
        /// Nil with a baseline library of the image test, which has no beads.
        let bead: MTLRenderPipelineState?
    }

    private var states: [Int: States] = [:]
    private let geometry: MTLBuffer
    private let skinVertices, skinIndices, strands, faceVertices, faceIndices, morphs: Int
    private let skinCount, skinFar, skinFarIndices, domeFar, domeFarIndices: Int
    /// Indices of each face group, in the order of the file (core `pompli::groups`).
    private let groups: [Int]
    private var strandCount: UInt32
    private var shapeSize: UInt32
    private var rig: [Float]
    /// This frame's pose then the previous one's, sent whole with each draw.
    private var pose = [NoolumePompli](repeating: NoolumePompli(), count: 2)

    /// nil when the asset or the shaders are missing (host tests, older builds).
    init?(device: MTLDevice, library: MTLLibrary, url: URL, sampleCounts: [Int]) throws {
        guard FileManager.default.fileExists(atPath: url.path),
              library.makeFunction(name: "pompli_skin_vertex") != nil else { return nil }
        let data = try Data(contentsOf: url)
        func word(_ at: Int) -> Int {
            data.withUnsafeBytes { Int($0.loadUnaligned(fromByteOffset: at, as: UInt32.self)) }
        }
        guard data.count > 72, data.prefix(4) == Data("NPOM".utf8), word(4) == 2 else {
            throw EngineError("Pompli : fichier illisible")
        }
        let (skin, skinIndex, strandTotal) = (word(8), word(12), word(16))
        let (face, faceIndex, shape, meta) = (word(20), word(24), word(28), word(32))
        (skinFar, domeFar) = (word(36), word(40))
        groups = (0..<7).map { word(44 + 4 * $0) }
        guard meta == 76, data.count > 72 + 4 * meta else { throw EngineError("Pompli : gréement illisible") }
        rig = data.withUnsafeBytes { raw in
            (0..<meta).map { raw.loadUnaligned(fromByteOffset: 72 + 4 * $0, as: Float.self) }
        }
        // Each part starts on 16 bytes: the file goes to the GPU as it is.
        var end = 72 + 4 * meta
        func part(_ bytes: Int) -> Int {
            let start = (end + 15) / 16 * 16
            end = start + bytes
            return start
        }
        skinVertices = part(24 * skin)
        skinIndices = part(2 * skinIndex)
        strands = part(32 * strandTotal)
        faceVertices = part(24 * face)
        faceIndices = part(2 * faceIndex)
        morphs = part(12 * 13 * shape)
        skinFarIndices = part(2 * skinFar)
        domeFarIndices = part(2 * domeFar)
        guard end <= data.count, let buffer = data.withUnsafeBytes({
            device.makeBuffer(bytes: $0.baseAddress!, length: $0.count, options: .storageModeShared)
        }) else { throw EngineError("Pompli : géométrie") }
        geometry = buffer
        skinCount = skinIndex
        (strandCount, shapeSize) = (UInt32(strandTotal), UInt32(shape))
        for samples in sampleCounts { states[samples] = try Pompli.make(device, library, samples: samples) }
    }

    private static func make(_ device: MTLDevice, _ library: MTLLibrary, samples: Int) throws -> States {
        enum Blend { case opaque, add, multiply, over }
        func state(_ vertex: String, _ fragment: String, _ blend: Blend = .opaque) throws -> MTLRenderPipelineState {
            let d = MTLRenderPipelineDescriptor()
            d.vertexFunction = library.makeFunction(name: vertex)
            d.fragmentFunction = library.makeFunction(name: fragment)
            d.colorAttachments[0].pixelFormat = Renderer.sceneFormat
            d.colorAttachments[1].pixelFormat = .rg16Float
            d.depthAttachmentPixelFormat = .depth32Float
            d.rasterSampleCount = samples
            if blend != .opaque {
                let c = d.colorAttachments[0]!
                c.isBlendingEnabled = true
                c.sourceRGBBlendFactor = blend == .multiply ? .zero : .one
                c.destinationRGBBlendFactor = blend == .add ? .one : .oneMinusSourceAlpha
                c.sourceAlphaBlendFactor = .zero
                c.destinationAlphaBlendFactor = .one
                d.colorAttachments[1].writeMask = []
            }
            return try device.makeRenderPipelineState(descriptor: d)
        }
        return try States(
            skin: state("pompli_skin_vertex", "pompli_fragment"),
            strand: state("pompli_strand_vertex", "pompli_fragment"),
            face: state("pompli_face_vertex", "pompli_fragment"),
            skinFade: state("pompli_skin_vertex", "pompli_fade_fragment"),
            strandFade: state("pompli_strand_vertex", "pompli_fade_fragment"),
            faceFade: state("pompli_face_vertex", "pompli_fade_fragment"),
            light: state("pompli_quad_vertex", "pompli_light_fragment", .add),
            shadow: state("pompli_quad_vertex", "pompli_shadow_fragment", .multiply),
            bead: library.makeFunction(name: "pompli_bead_vertex") == nil ? nil
                : state("pompli_bead_vertex", "pompli_bead_fragment", .over))
    }

    /// This frame's water (`NoolumeFrame.water`), set by the renderer.
    var water = NoolumeWaterFx()

    /// Once per frame, after `noolume_frame` and before `noolume_cast` (which
    /// then leaves the stand-in out).
    func update(game: OpaquePointer, dt: Float, uniforms: NoolumeUniforms) {
        var eye = uniforms.eye
        withUnsafeBytes(of: &eye) { e in
            pose.withUnsafeMutableBufferPointer { out in
                noolume_pompli(game, dt, e.bindMemory(to: Float.self).baseAddress, strandCount, out.baseAddress)
            }
        }
    }

    /// The inhabitants are dry: only the hero has been in the water.
    private var dry = NoolumeWaterFx()

    /// `pair`: this frame's pose then the previous one's.
    private func bind(_ e: MTLRenderCommandEncoder, _ pair: UnsafePointer<NoolumePompli>, wet: Bool) {
        let bytes = 2 * MemoryLayout<NoolumePompli>.stride
        if wet {
            e.setVertexBytes(&water, length: MemoryLayout<NoolumeWaterFx>.stride, index: 9)
        } else {
            e.setVertexBytes(&dry, length: MemoryLayout<NoolumeWaterFx>.stride, index: 9)
        }
        e.setVertexBytes(pair, length: bytes, index: 10)
        e.setFragmentBytes(pair, length: bytes, index: 10)
    }

    /// With the scene's textures and uniforms bound, opaque depth state set.
    /// Returns the triangles drawn.
    func draw(_ e: MTLRenderCommandEncoder, samples: Int) -> Int {
        pose.withUnsafeBufferPointer { draw(e, samples: samples, $0.baseAddress!, wet: true) }
    }

    /// Village Pomplis, as `noolume_pompli_crowd` wrote them (pairs). Shared
    /// geometry and pipelines; per inhabitant, its pose and its draws.
    func drawCrowd(_ e: MTLRenderCommandEncoder, samples: Int, _ crowd: UnsafeBufferPointer<NoolumePompli>) -> Int {
        guard let base = crowd.baseAddress else { return 0 }
        var triangles = 0
        for i in stride(from: 0, to: crowd.count - 1, by: 2) {
            triangles += draw(e, samples: samples, base + i, wet: false)
        }
        return triangles
    }

    private func draw(_ e: MTLRenderCommandEncoder, samples: Int, _ pair: UnsafePointer<NoolumePompli>, wet: Bool) -> Int {
        let p = pair.pointee
        guard let set = states[samples], p.extra.0 > 0 else { return 0 }
        let near = p.extra.0 < 1
        e.setCullMode(.none)
        bind(e, pair, wet: wet)
        rig.withUnsafeBytes { e.setVertexBytes($0.baseAddress!, length: $0.count, index: 11) }

        // Folded all the way (`lod.x`), the short lists draw the same triangles.
        let far = p.lod.0 >= 1
        e.setRenderPipelineState(near ? set.skinFade : set.skin)
        e.setVertexBuffer(geometry, offset: skinVertices, index: 0)
        let skinDrawn = far ? skinFar : skinCount
        e.drawIndexedPrimitives(type: .triangle, indexCount: skinDrawn, indexType: .uint16,
                                indexBuffer: geometry, indexBufferOffset: far ? skinFarIndices : skinIndices)

        e.setRenderPipelineState(near ? set.faceFade : set.face)
        e.setVertexBuffer(geometry, offset: faceVertices, index: 0)
        e.setVertexBuffer(geometry, offset: morphs, index: 12)
        e.setVertexBytes(&shapeSize, length: 4, index: 13)
        // Neighbouring groups go in one draw; hidden ones are not sent.
        let mask = Int(p.lod.1)
        var first = 0, start = 0, count = 0, faceDrawn = 0
        func flush() {
            guard count > 0 else { return }
            e.drawIndexedPrimitives(type: .triangle, indexCount: count, indexType: .uint16,
                                    indexBuffer: geometry, indexBufferOffset: faceIndices + 2 * start)
            faceDrawn += count
            count = 0
        }
        for (group, length) in groups.enumerated() {
            if mask >> group & 1 == 0 {
                flush()
            } else if group == 1 && far {
                flush()
                e.drawIndexedPrimitives(type: .triangle, indexCount: domeFar, indexType: .uint16,
                                        indexBuffer: geometry, indexBufferOffset: domeFarIndices)
                faceDrawn += domeFar
            } else {
                if count == 0 { start = first }
                count += length
            }
            first += length
        }
        flush()

        // `turn.w`: strands kept at this distance (the shader thins the last ones).
        let kept = min(Int(p.turn.3.rounded(.up)), Int(strandCount))
        e.setRenderPipelineState(near ? set.strandFade : set.strand)
        e.setVertexBuffer(geometry, offset: strands, index: 0)
        // Flattened all the way (`lod.z`), three corners draw the same ribbon.
        let corners = p.lod.2 >= 1 ? 3 : 5
        e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: corners, instanceCount: max(kept, 1))
        return (skinDrawn + faceDrawn) / 3 + (corners - 2) * kept
    }

    /// Contact shadow, warm pool and halo, after every opaque surface.
    func drawGlow(_ e: MTLRenderCommandEncoder, samples: Int, depth: MTLDepthStencilState) {
        guard let set = states[samples], pose[0].extra.0 > 0 else { return }
        e.setDepthStencilState(depth)
        pose.withUnsafeBufferPointer { quads(e, set, $0.baseAddress!, wet: true) }
        // Drops at the tips of the strands: not even sent when he is dry.
        let beads = min(Int(pose[0].turn.3), Int(strandCount)) / 24
        if let bead = set.bead, water.flow.1 > 0 && beads > 0 {
            e.setCullMode(.none)
            rig.withUnsafeBytes { e.setVertexBytes($0.baseAddress!, length: $0.count, index: 11) }
            e.setVertexBuffer(geometry, offset: strands, index: 0)
            e.setRenderPipelineState(bead)
            e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: beads)
        }
    }

    /// Contact shadows, pools and halos of the village Pomplis, with `drawGlow`.
    func drawCrowdGlow(_ e: MTLRenderCommandEncoder, samples: Int, depth: MTLDepthStencilState,
                       _ crowd: UnsafeBufferPointer<NoolumePompli>) {
        guard let set = states[samples], let base = crowd.baseAddress else { return }
        e.setDepthStencilState(depth)
        for i in stride(from: 0, to: crowd.count - 1, by: 2) { quads(e, set, base + i, wet: false) }
    }

    private func quads(_ e: MTLRenderCommandEncoder, _ set: States, _ pair: UnsafePointer<NoolumePompli>, wet: Bool) {
        bind(e, pair, wet: wet)
        e.setRenderPipelineState(set.shadow)
        e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: 1, baseInstance: 2)
        e.setRenderPipelineState(set.light)
        e.drawPrimitives(type: .triangleStrip, vertexStart: 0, vertexCount: 4, instanceCount: 2)
    }
}

extension Pompli {
    /// For the memory report.
    var resources: [MTLResource?] { [geometry] }
}
