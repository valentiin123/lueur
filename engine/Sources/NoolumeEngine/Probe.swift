import Metal
#if canImport(MetalFX) && !targetEnvironment(simulator)
import MetalFX
#endif

/// What the GPU claims, and what it actually executes. Every feature test
/// renders or computes something and reads the result back.
public enum Probe {
    public static let tests: [(String, (MTLDevice) throws -> String)] = [
        ("claims", claims), ("compute", compute), ("msaa4_memoryless", memoryless), ("indirect_command_buffer", indirect),
        ("mesh_shader", mesh), ("tile_shader", tile), ("raytracing", raytracing),
        ("metalfx_spatial", spatial), ("metalfx_temporal", temporal), ("gpu_timestamps", timestamps), ("astc", astc),
    ]

    static func claims(_ d: MTLDevice) -> String {
        let families: [(String, Int)] = (1...10).map { ("apple\($0)", 1000 + $0) }
            + [("mac2", 2002), ("common1", 3001), ("common2", 3002), ("common3", 3003), ("metal3", 5001), ("metal4", 5002)]
        let yes = families.filter { MTLGPUFamily(rawValue: $0.1).map(d.supportsFamily) ?? false }.map(\.0)
        let msaa = [2, 4, 8].filter { d.supportsTextureSampleCount($0) }
        var lines = [
            "device=\(d.name)", "families=\(yes)", "unifiedMemory=\(d.hasUnifiedMemory)",
            "argumentBuffersTier=\(d.argumentBuffersSupport.rawValue + 1)", "readWriteTextureTier=\(d.readWriteTextureSupport.rawValue)",
            "maxThreadsPerThreadgroup=\(d.maxThreadsPerThreadgroup.width)", "maxThreadgroupMemory=\(d.maxThreadgroupMemoryLength)",
            "maxBufferLength=\(d.maxBufferLength)", "recommendedWorkingSet=\(workingSet(d))",
            "msaa=\(msaa)", "raytracing=\(d.supportsRaytracing)", "functionPointers=\(d.supportsFunctionPointers)",
            "rasterOrderGroups=\(d.areRasterOrderGroupsSupported)",
            "rasterizationRateMap=\(d.supportsRasterizationRateMap(layerCount: 1))",
            "counterSets=\((d.counterSets ?? []).map(\.name))",
            "counterSamplingAtStage=\(d.supportsCounterSampling(.atStageBoundary))",
            "counterSamplingAtDraw=\(d.supportsCounterSampling(.atDrawBoundary))",
        ]
        #if canImport(MetalFX) && !targetEnvironment(simulator)
        lines.append("metalfxSpatialClaim=\(MTLFXSpatialScalerDescriptor.supportsDevice(d))")
        lines.append("metalfxTemporalClaim=\(MTLFXTemporalScalerDescriptor.supportsDevice(d))")
        #else
        lines.append("metalfx=not in this SDK")
        #endif
        return lines.joined(separator: "\n")
    }

    private static func workingSet(_ d: MTLDevice) -> String {
        #if os(macOS)
        return String(d.recommendedMaxWorkingSetSize)
        #else
        if #available(iOS 16.0, *) { return String(d.recommendedMaxWorkingSetSize) }
        return "n/a"
        #endif
    }

    // MARK: helpers

    private static func library(_ d: MTLDevice, _ source: String) throws -> MTLLibrary {
        try d.makeLibrary(source: "#include <metal_stdlib>\nusing namespace metal;\n" + source, options: nil)
    }

    private static func commands(_ d: MTLDevice) throws -> MTLCommandBuffer {
        guard let c = d.makeCommandQueue()?.makeCommandBuffer() else { throw EngineError("no command buffer") }
        return c
    }

    private static func target(_ d: MTLDevice, _ format: MTLPixelFormat, _ size: Int, _ usage: MTLTextureUsage) throws -> MTLTexture {
        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: format, width: size, height: size, mipmapped: false)
        t.usage = usage
        t.storageMode = .private
        guard let texture = d.makeTexture(descriptor: t) else { throw EngineError("no texture") }
        return texture
    }

    private static func clearPass(_ texture: MTLTexture) -> MTLRenderPassDescriptor {
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = texture
        pass.colorAttachments[0].loadAction = .clear
        pass.colorAttachments[0].storeAction = .store
        return pass
    }

    private static func expectRed(_ texture: MTLTexture, _ d: MTLDevice, _ c: MTLCommandBuffer) throws -> String {
        let image = try Image.readBack(texture, device: d, after: c)
        let middle = (image.height / 2 * image.width + image.width / 2) * 4
        let bgr = Array(image.bgra[middle..<middle + 3])
        if bgr != [0, 0, 255] { throw EngineError("wrong pixel \(bgr)") }
        return "drawn and read back"
    }

    private static let triangle = """
    vertex float4 v(uint i [[vertex_id]]) { return float4(float2((i << 1) & 2, i & 2) * 2 - 1, 0, 1); }
    fragment float4 f() { return float4(1, 0, 0, 1); }
    """

    private static func trianglePipeline(_ d: MTLDevice, samples: Int = 1, indirect: Bool = false) throws -> MTLRenderPipelineState {
        let l = try library(d, triangle)
        let p = MTLRenderPipelineDescriptor()
        p.vertexFunction = l.makeFunction(name: "v")
        p.fragmentFunction = l.makeFunction(name: "f")
        p.colorAttachments[0].pixelFormat = .bgra8Unorm
        p.rasterSampleCount = samples
        p.supportIndirectCommandBuffers = indirect
        return try d.makeRenderPipelineState(descriptor: p)
    }

    // MARK: features

    static func compute(_ d: MTLDevice) throws -> String {
        let l = try library(d, """
        kernel void k(device uint *out [[buffer(0)]], threadgroup uint *t [[threadgroup(0)]],
                      uint i [[thread_position_in_grid]], uint j [[thread_position_in_threadgroup]]) {
            t[j] = i * 3;
            threadgroup_barrier(mem_flags::mem_threadgroup);
            out[i] = t[j] + 1;
        }
        """)
        let pipeline = try d.makeComputePipelineState(function: l.makeFunction(name: "k")!)
        let count = 4096
        let buffer = d.makeBuffer(length: count * 4, options: .storageModeShared)!
        let c = try commands(d)
        let e = c.makeComputeCommandEncoder()!
        e.setComputePipelineState(pipeline)
        e.setBuffer(buffer, offset: 0, index: 0)
        e.setThreadgroupMemoryLength(256, index: 0)
        e.dispatchThreadgroups(MTLSize(width: count / 64, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: 64, height: 1, depth: 1))
        e.endEncoding()
        c.commit()
        c.waitUntilCompleted()
        let out = buffer.contents().bindMemory(to: UInt32.self, capacity: count)
        for i in 0..<count where out[i] != UInt32(i * 3 + 1) { throw EngineError("wrong value at \(i)") }
        return "4096 values with threadgroup memory verified"
    }

    static func memoryless(_ d: MTLDevice) throws -> String {
        let pipeline = try trianglePipeline(d, samples: 4)
        let resolve = try target(d, .bgra8Unorm, 64, [.renderTarget, .shaderRead])
        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .bgra8Unorm, width: 64, height: 64, mipmapped: false)
        t.textureType = .type2DMultisample
        t.sampleCount = 4
        t.usage = .renderTarget
        t.storageMode = .memoryless
        guard d.supportsFamily(.apple1), let ms = d.makeTexture(descriptor: t) else { throw EngineError("memoryless unavailable") }
        let pass = clearPass(ms)
        pass.colorAttachments[0].resolveTexture = resolve
        pass.colorAttachments[0].storeAction = .multisampleResolve
        let c = try commands(d)
        let e = c.makeRenderCommandEncoder(descriptor: pass)!
        e.setRenderPipelineState(pipeline)
        e.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
        e.endEncoding()
        return try expectRed(resolve, d, c)
    }

    static func indirect(_ d: MTLDevice) throws -> String {
        guard d.supportsFamily(.common2) else { throw EngineError("unsupported family") }
        let pipeline = try trianglePipeline(d, indirect: true)
        let descriptor = MTLIndirectCommandBufferDescriptor()
        descriptor.commandTypes = .draw
        descriptor.inheritBuffers = true
        descriptor.inheritPipelineState = true
        guard let icb = d.makeIndirectCommandBuffer(descriptor: descriptor, maxCommandCount: 1, options: .storageModeShared)
        else { throw EngineError("no indirect command buffer") }
        icb.indirectRenderCommandAt(0).drawPrimitives(.triangle, vertexStart: 0, vertexCount: 3, instanceCount: 1, baseInstance: 0)
        let color = try target(d, .bgra8Unorm, 64, [.renderTarget])
        let c = try commands(d)
        let e = c.makeRenderCommandEncoder(descriptor: clearPass(color))!
        e.setRenderPipelineState(pipeline)
        e.executeCommandsInBuffer(icb, range: 0..<1)
        e.endEncoding()
        return try expectRed(color, d, c)
    }

    static func mesh(_ d: MTLDevice) throws -> String {
        guard d.supportsFamily(.apple7) || d.supportsFamily(.mac2) else { throw EngineError("unsupported family") }
        let l = try library(d, """
        struct V { float4 p [[position]]; };
        using M = metal::mesh<V, void, 3, 1, topology::triangle>;
        [[mesh]] void m(M out, uint3 g [[threadgroup_position_in_grid]]) {
            out.set_vertex(0, V{float4(-1, -1, 0, 1)});
            out.set_vertex(1, V{float4(3, -1, 0, 1)});
            out.set_vertex(2, V{float4(-1, 3, 0, 1)});
            out.set_index(0, 0); out.set_index(1, 1); out.set_index(2, 2);
            out.set_primitive_count(1);
        }
        fragment float4 f() { return float4(1, 0, 0, 1); }
        """)
        let p = MTLMeshRenderPipelineDescriptor()
        p.meshFunction = l.makeFunction(name: "m")
        p.fragmentFunction = l.makeFunction(name: "f")
        p.colorAttachments[0].pixelFormat = .bgra8Unorm
        let pipeline = try d.makeRenderPipelineState(descriptor: p, options: []).0
        let color = try target(d, .bgra8Unorm, 64, [.renderTarget])
        let c = try commands(d)
        let e = c.makeRenderCommandEncoder(descriptor: clearPass(color))!
        e.setRenderPipelineState(pipeline)
        let one = MTLSize(width: 1, height: 1, depth: 1)
        e.drawMeshThreadgroups(one, threadsPerObjectThreadgroup: one, threadsPerMeshThreadgroup: one)
        e.endEncoding()
        return try expectRed(color, d, c)
    }

    static func tile(_ d: MTLDevice) throws -> String {
        guard d.supportsFamily(.apple4) else { throw EngineError("unsupported family") }
        let l = try library(d, """
        struct P { float4 c [[color(0)]]; };
        kernel void t(imageblock<P> block, ushort2 i [[thread_position_in_threadgroup]]) {
            P p; p.c = float4(1, 0, 0, 1); block.write(p, i);
        }
        """)
        let p = MTLTileRenderPipelineDescriptor()
        p.tileFunction = l.makeFunction(name: "t")!
        p.colorAttachments[0].pixelFormat = .bgra8Unorm
        p.threadgroupSizeMatchesTileSize = true
        let pipeline = try d.makeRenderPipelineState(tileDescriptor: p, options: [], reflection: nil)
        let color = try target(d, .bgra8Unorm, 64, [.renderTarget])
        let c = try commands(d)
        let e = c.makeRenderCommandEncoder(descriptor: clearPass(color))!
        e.setRenderPipelineState(pipeline)
        e.dispatchThreadsPerTile(MTLSize(width: e.tileWidth, height: e.tileHeight, depth: 1))
        e.endEncoding()
        return try expectRed(color, d, c)
    }

    static func raytracing(_ d: MTLDevice) throws -> String {
        guard d.supportsRaytracing else { throw EngineError("device.supportsRaytracing is false") }
        let points: [Float] = [-1, -1, 1, 1, -1, 1, 0, 1, 1]
        let vertices = d.makeBuffer(bytes: points, length: points.count * 4)!
        let geometry = MTLAccelerationStructureTriangleGeometryDescriptor()
        geometry.vertexBuffer = vertices
        geometry.vertexStride = 12
        geometry.triangleCount = 1
        let descriptor = MTLPrimitiveAccelerationStructureDescriptor()
        descriptor.geometryDescriptors = [geometry]
        let sizes = d.accelerationStructureSizes(descriptor: descriptor)
        guard let structure = d.makeAccelerationStructure(size: sizes.accelerationStructureSize),
              let scratch = d.makeBuffer(length: max(sizes.buildScratchBufferSize, 16), options: .storageModePrivate)
        else { throw EngineError("no acceleration structure") }
        let l = try library(d, """
        using namespace raytracing;
        kernel void k(primitive_acceleration_structure s [[buffer(0)]], device float *out [[buffer(1)]]) {
            ray r; r.origin = float3(0); r.direction = float3(0, 0, 1); r.min_distance = 0; r.max_distance = 10;
            intersector<triangle_data> i;
            auto hit = i.intersect(r, s);
            out[0] = hit.type == intersection_type::triangle ? hit.distance : -1;
        }
        """)
        let pipeline = try d.makeComputePipelineState(function: l.makeFunction(name: "k")!)
        let out = d.makeBuffer(length: 4, options: .storageModeShared)!
        let c = try commands(d)
        let build = c.makeAccelerationStructureCommandEncoder()!
        build.build(accelerationStructure: structure, descriptor: descriptor, scratchBuffer: scratch, scratchBufferOffset: 0)
        build.endEncoding()
        let e = c.makeComputeCommandEncoder()!
        e.setComputePipelineState(pipeline)
        e.setAccelerationStructure(structure, bufferIndex: 0)
        e.setBuffer(out, offset: 0, index: 1)
        let one = MTLSize(width: 1, height: 1, depth: 1)
        e.dispatchThreadgroups(one, threadsPerThreadgroup: one)
        e.endEncoding()
        c.commit()
        c.waitUntilCompleted()
        let distance = out.contents().load(as: Float.self)
        if abs(distance - 1) > 0.001 { throw EngineError("wrong distance \(distance)") }
        return "one ray hit at distance 1"
    }

    static func spatial(_ d: MTLDevice) throws -> String {
        #if canImport(MetalFX) && !targetEnvironment(simulator)
        guard MTLFXSpatialScalerDescriptor.supportsDevice(d) else { throw EngineError("supportsDevice is false") }
        let s = MTLFXSpatialScalerDescriptor()
        (s.inputWidth, s.inputHeight, s.outputWidth, s.outputHeight) = (64, 64, 128, 128)
        s.colorTextureFormat = .bgra8Unorm
        s.outputTextureFormat = .bgra8Unorm
        s.colorProcessingMode = .perceptual
        guard let scaler = s.makeSpatialScaler(device: d) else { throw EngineError("makeSpatialScaler returned nil") }
        let input = try target(d, .bgra8Unorm, 64, [.renderTarget, scaler.colorTextureUsage])
        let output = try target(d, .bgra8Unorm, 128, [.renderTarget, scaler.outputTextureUsage])
        let c = try commands(d)
        let pass = clearPass(input)
        pass.colorAttachments[0].clearColor = MTLClearColor(red: 1, green: 0, blue: 0, alpha: 1)
        c.makeRenderCommandEncoder(descriptor: pass)!.endEncoding()
        scaler.colorTexture = input
        scaler.outputTexture = output
        scaler.encode(commandBuffer: c)
        return "64 -> 128, " + (try expectRed(output, d, c))
        #else
        throw EngineError("MetalFX is not in this SDK")
        #endif
    }

    static func temporal(_ d: MTLDevice) throws -> String {
        #if canImport(MetalFX) && !targetEnvironment(simulator)
        guard MTLFXTemporalScalerDescriptor.supportsDevice(d) else { throw EngineError("supportsDevice is false") }
        let s = MTLFXTemporalScalerDescriptor()
        (s.inputWidth, s.inputHeight, s.outputWidth, s.outputHeight) = (64, 64, 128, 128)
        s.colorTextureFormat = .bgra8Unorm
        s.depthTextureFormat = .depth32Float
        s.motionTextureFormat = .rg16Float
        s.outputTextureFormat = .bgra8Unorm
        guard let scaler = s.makeTemporalScaler(device: d) else { throw EngineError("makeTemporalScaler returned nil") }
        let color = try target(d, .bgra8Unorm, 64, [.renderTarget, scaler.colorTextureUsage])
        let depth = try target(d, .depth32Float, 64, [.renderTarget, scaler.depthTextureUsage])
        let motion = try target(d, .rg16Float, 64, [.renderTarget, scaler.motionTextureUsage])
        let output = try target(d, .bgra8Unorm, 128, [.renderTarget, scaler.outputTextureUsage])
        let c = try commands(d)
        let pass = clearPass(color)
        pass.colorAttachments[0].clearColor = MTLClearColor(red: 1, green: 0, blue: 0, alpha: 1)
        pass.colorAttachments[1].texture = motion
        pass.colorAttachments[1].loadAction = .clear
        pass.colorAttachments[1].storeAction = .store
        pass.depthAttachment.texture = depth
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.storeAction = .store
        c.makeRenderCommandEncoder(descriptor: pass)!.endEncoding()
        scaler.colorTexture = color
        scaler.depthTexture = depth
        scaler.motionTexture = motion
        scaler.outputTexture = output
        scaler.reset = true
        scaler.encode(commandBuffer: c)
        let image = try Image.readBack(output, device: d, after: c)
        let middle = (64 * 128 + 64) * 4
        let bgr = Array(image.bgra[middle..<middle + 3])
        if bgr[2] < 200 || bgr[0] > 40 || bgr[1] > 40 { throw EngineError("wrong pixel \(bgr)") }
        return "64 -> 128 on a flat colour, pixel \(bgr) (quality not tested)"
        #else
        throw EngineError("MetalFX is not in this SDK")
        #endif
    }

    static func timestamps(_ d: MTLDevice) throws -> String {
        let color = try target(d, .bgra8Unorm, 1024, [.renderTarget])
        let c = try commands(d)
        c.makeRenderCommandEncoder(descriptor: clearPass(color))!.endEncoding()
        c.commit()
        c.waitUntilCompleted()
        let ms = (c.gpuEndTime - c.gpuStartTime) * 1000
        if !(ms > 0) { throw EngineError("gpuEndTime - gpuStartTime = \(ms)") }
        return "gpuStartTime/gpuEndTime non zero (\(ms) ms for one clear; meaning on a virtual GPU unknown)"
    }

    static func astc(_ d: MTLDevice) throws -> String {
        guard d.supportsFamily(.apple2) else { throw EngineError("unsupported family") }
        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .astc_4x4_ldr, width: 4, height: 4, mipmapped: false)
        t.usage = .shaderRead
        t.storageMode = .shared
        guard let texture = d.makeTexture(descriptor: t) else { throw EngineError("no ASTC texture") }
        // One "void extent" block: a constant opaque red.
        let block: [UInt8] = [0xFC, 0xFD, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0, 0, 0, 0, 0xFF, 0xFF]
        texture.replace(region: MTLRegionMake2D(0, 0, 4, 4), mipmapLevel: 0, withBytes: block, bytesPerRow: 16)
        let l = try library(d, """
        kernel void k(texture2d<float> t [[texture(0)]], device float4 *out [[buffer(0)]]) { out[0] = t.read(uint2(1, 1)); }
        """)
        let pipeline = try d.makeComputePipelineState(function: l.makeFunction(name: "k")!)
        let out = d.makeBuffer(length: 16, options: .storageModeShared)!
        let c = try commands(d)
        let e = c.makeComputeCommandEncoder()!
        e.setComputePipelineState(pipeline)
        e.setTexture(texture, index: 0)
        e.setBuffer(out, offset: 0, index: 0)
        let one = MTLSize(width: 1, height: 1, depth: 1)
        e.dispatchThreadgroups(one, threadsPerThreadgroup: one)
        e.endEncoding()
        c.commit()
        c.waitUntilCompleted()
        let color = out.contents().load(as: SIMD4<Float>.self)
        if color != SIMD4(1, 0, 0, 1) { throw EngineError("wrong colour \(color)") }
        return "4x4 block decoded to red"
    }

    public static func run(_ name: String, on device: MTLDevice) -> String {
        guard let test = tests.first(where: { $0.0 == name }) else { return "PROBE \(name) UNKNOWN" }
        do { return "PROBE \(name) OK \(try test.1(device))" } catch { return "PROBE \(name) FAIL \(error)" }
    }
}
