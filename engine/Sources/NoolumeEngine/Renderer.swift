import CNoolumeCore
import Metal
import simd

public struct EngineError: Error, CustomStringConvertible {
    public let description: String
    public init(_ description: String) { self.description = description }
}

private struct Uniforms {
    var viewProjection: simd_float4x4
    var inverseViewProjection: simd_float4x4
    var lightViewProjection: simd_float4x4
    var eye: SIMD4<Float>
    var sun: SIMD4<Float>
}

/// Draws the scene into any colour texture: the screen in the app, an
/// off-screen texture in tests.
public final class Renderer {
    public static let colorFormat = MTLPixelFormat.bgra8Unorm_srgb
    public static let seed: UInt32 = 7

    public let device: MTLDevice
    public private(set) var triangleCount = 0
    private let queue: MTLCommandQueue
    private let shadowPipeline, scenePipeline, skyPipeline: MTLRenderPipelineState
    private let writeDepth, skyDepth: MTLDepthStencilState
    private let vertices, indices: MTLBuffer
    private let indexCount: Int
    private let samples: Int
    private let shadowMap: MTLTexture
    private var msaaColor: MTLTexture?
    private var msaaDepth: MTLTexture?

    public init(device: MTLDevice, library: MTLLibrary, resolution: UInt32 = 320) throws {
        self.device = device
        samples = device.supportsTextureSampleCount(4) ? 4 : 1
        guard let queue = device.makeCommandQueue() else { throw EngineError("no command queue") }
        self.queue = queue

        func function(_ name: String) throws -> MTLFunction {
            guard let f = library.makeFunction(name: name) else { throw EngineError("missing shader \(name)") }
            return f
        }
        let d = MTLRenderPipelineDescriptor()
        d.vertexFunction = try function("shadow_vertex")
        d.depthAttachmentPixelFormat = .depth32Float
        shadowPipeline = try device.makeRenderPipelineState(descriptor: d)
        d.vertexFunction = try function("scene_vertex")
        d.fragmentFunction = try function("scene_fragment")
        d.colorAttachments[0].pixelFormat = Renderer.colorFormat
        d.rasterSampleCount = samples
        scenePipeline = try device.makeRenderPipelineState(descriptor: d)
        d.vertexFunction = try function("sky_vertex")
        d.fragmentFunction = try function("sky_fragment")
        skyPipeline = try device.makeRenderPipelineState(descriptor: d)

        let depth = MTLDepthStencilDescriptor()
        depth.depthCompareFunction = .less
        depth.isDepthWriteEnabled = true
        writeDepth = device.makeDepthStencilState(descriptor: depth)!
        depth.depthCompareFunction = .lessEqual
        depth.isDepthWriteEnabled = false
        skyDepth = device.makeDepthStencilState(descriptor: depth)!

        let scene = noolume_scene_new(Renderer.seed, resolution)
        defer { noolume_scene_free(scene) }
        var vertexCount: UInt32 = 0
        var count: UInt32 = 0
        let v = noolume_scene_vertices(scene, &vertexCount)!
        let i = noolume_scene_indices(scene, &count)!
        indexCount = Int(count)
        triangleCount = indexCount / 3
        guard let vb = device.makeBuffer(bytes: v, length: Int(vertexCount) * MemoryLayout<NoolumeVertex>.stride),
              let ib = device.makeBuffer(bytes: i, length: indexCount * 4) else { throw EngineError("no buffers") }
        vertices = vb
        indices = ib

        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .depth32Float, width: 2048, height: 2048, mipmapped: false)
        t.usage = [.renderTarget, .shaderRead]
        t.storageMode = .private
        guard let shadow = device.makeTexture(descriptor: t) else { throw EngineError("no shadow map") }
        shadowMap = shadow
    }

    public func makeCommandBuffer() -> MTLCommandBuffer? { queue.makeCommandBuffer() }

    private func transient(_ format: MTLPixelFormat, _ width: Int, _ height: Int) -> MTLTexture? {
        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: format, width: width, height: height, mipmapped: false)
        t.textureType = samples > 1 ? .type2DMultisample : .type2D
        t.sampleCount = samples
        t.usage = .renderTarget
        t.storageMode = device.supportsFamily(.apple1) ? .memoryless : .private
        return device.makeTexture(descriptor: t)
    }

    public func encode(into commands: MTLCommandBuffer, target: MTLTexture, time: Float) {
        let (width, height) = (target.width, target.height)
        if msaaDepth?.width != width || msaaDepth?.height != height {
            msaaColor = samples > 1 ? transient(Renderer.colorFormat, width, height) : nil
            msaaDepth = transient(.depth32Float, width, height)
        }
        let c = noolume_camera(Renderer.seed, time, Float(width) / Float(height))
        var u = Uniforms(viewProjection: matrix(c.view_projection),
                         inverseViewProjection: matrix(c.inverse_view_projection),
                         lightViewProjection: matrix(c.light_view_projection),
                         eye: SIMD4(c.eye.0, c.eye.1, c.eye.2, 1),
                         sun: SIMD4(c.sun_direction.0, c.sun_direction.1, c.sun_direction.2, 0))

        let shadowPass = MTLRenderPassDescriptor()
        shadowPass.depthAttachment.texture = shadowMap
        shadowPass.depthAttachment.loadAction = .clear
        shadowPass.depthAttachment.storeAction = .store
        if let e = commands.makeRenderCommandEncoder(descriptor: shadowPass) {
            e.setRenderPipelineState(shadowPipeline)
            e.setDepthStencilState(writeDepth)
            draw(e, &u)
            e.endEncoding()
        }

        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].loadAction = .dontCare
        if samples > 1 {
            pass.colorAttachments[0].texture = msaaColor
            pass.colorAttachments[0].resolveTexture = target
            pass.colorAttachments[0].storeAction = .multisampleResolve
        } else {
            pass.colorAttachments[0].texture = target
            pass.colorAttachments[0].storeAction = .store
        }
        pass.depthAttachment.texture = msaaDepth
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.storeAction = .dontCare
        if let e = commands.makeRenderCommandEncoder(descriptor: pass) {
            e.setRenderPipelineState(scenePipeline)
            e.setDepthStencilState(writeDepth)
            e.setFragmentTexture(shadowMap, index: 0)
            draw(e, &u)
            e.setRenderPipelineState(skyPipeline)
            e.setDepthStencilState(skyDepth)
            e.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
            e.endEncoding()
        }
    }

    private func draw(_ e: MTLRenderCommandEncoder, _ u: inout Uniforms) {
        e.setVertexBuffer(vertices, offset: 0, index: 0)
        e.setVertexBytes(&u, length: MemoryLayout<Uniforms>.stride, index: 1)
        e.setFragmentBytes(&u, length: MemoryLayout<Uniforms>.stride, index: 1)
        e.drawIndexedPrimitives(type: .triangle, indexCount: indexCount, indexType: .uint32,
                                indexBuffer: indices, indexBufferOffset: 0)
    }

    /// Renders one frame off screen and reads it back.
    public func image(width: Int, height: Int, time: Float) throws -> (Image, gpuMs: Double) {
        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: Renderer.colorFormat, width: width, height: height, mipmapped: false)
        t.usage = [.renderTarget, .shaderRead]
        t.storageMode = .private
        guard let target = device.makeTexture(descriptor: t), let commands = makeCommandBuffer()
        else { throw EngineError("no off-screen target") }
        encode(into: commands, target: target, time: time)
        let image = try Image.readBack(target, device: device, after: commands)
        return (image, (commands.gpuEndTime - commands.gpuStartTime) * 1000)
    }
}

private func matrix<T>(_ tuple: T) -> simd_float4x4 {
    precondition(MemoryLayout<T>.size == MemoryLayout<simd_float4x4>.size)
    return withUnsafeBytes(of: tuple) { $0.loadUnaligned(as: simd_float4x4.self) }
}
