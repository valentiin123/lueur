import Metal
#if canImport(MetalFX) && !targetEnvironment(simulator)
import MetalFX
#endif

/// How the 3D image reaches the screen (same numbers as core `Mode`).
public enum DisplayMode: UInt32 {
    case temporal = 0, msaa = 1, spatial = 2
}

/// Render targets and MetalFX scaler of one mode and size.
final class Targets {
    let mode: DisplayMode
    let width, height, outputWidth, outputHeight, samples: Int
    let fixedExposure: Bool
    let color: MTLTexture          // what the 3D pass draws into (MSAA or not)
    let resolved: MTLTexture       // single sample, render size
    let motion, depth: MTLTexture
    /// Image handed to the screen pass.
    let image: MTLTexture
    private var encodeScaler: ((MTLCommandBuffer, SIMD2<Float>, Bool, MTLFence?) -> Void)?

    static func supportsTemporal(_ device: MTLDevice) -> Bool {
        #if canImport(MetalFX) && !targetEnvironment(simulator)
        return MTLFXTemporalScalerDescriptor.supportsDevice(device)
        #else
        return false
        #endif
    }

    static func supportsSpatial(_ device: MTLDevice) -> Bool {
        #if canImport(MetalFX) && !targetEnvironment(simulator)
        return MTLFXSpatialScalerDescriptor.supportsDevice(device)
        #else
        return false
        #endif
    }

    init(device: MTLDevice, mode: DisplayMode, width: Int, height: Int, outputWidth: Int, outputHeight: Int, samples: Int,
         fixedExposure: Bool = false) throws {
        self.mode = mode
        (self.width, self.height, self.outputWidth, self.outputHeight) = (width, height, outputWidth, outputHeight)
        self.samples = samples
        self.fixedExposure = fixedExposure
        let memoryless: MTLStorageMode = device.supportsFamily(.apple1) ? .memoryless : .private

        func texture(_ format: MTLPixelFormat, _ w: Int, _ h: Int, _ usage: MTLTextureUsage,
                     _ storage: MTLStorageMode = .private, samples: Int = 1) throws -> MTLTexture {
            let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: format, width: w, height: h, mipmapped: false)
            d.textureType = samples > 1 ? .type2DMultisample : .type2D
            d.sampleCount = samples
            d.usage = usage
            d.storageMode = storage
            guard let t = device.makeTexture(descriptor: d) else { throw EngineError("no \(w)×\(h) target") }
            return t
        }

        var colorUsage: MTLTextureUsage = [.renderTarget, .shaderRead]
        var depthUsage: MTLTextureUsage = [.renderTarget]
        var motionUsage: MTLTextureUsage = [.renderTarget, .shaderRead]
        var output: MTLTexture?
        var encode: ((MTLCommandBuffer, SIMD2<Float>, Bool, MTLFence?) -> Void)?
        var inputs: ((MTLTexture, MTLTexture, MTLTexture) -> Void)?

        #if canImport(MetalFX) && !targetEnvironment(simulator)
        if mode == .temporal && Targets.supportsTemporal(device) {
            let d = MTLFXTemporalScalerDescriptor()
            (d.inputWidth, d.inputHeight, d.outputWidth, d.outputHeight) = (width, height, outputWidth, outputHeight)
            d.colorTextureFormat = Renderer.sceneFormat
            d.depthTextureFormat = .depth32Float
            d.motionTextureFormat = .rg16Float
            d.outputTextureFormat = Renderer.sceneFormat
            // Linear HDR, toned after the upscaler. A fixed exposure of 1 is a
            // trial (docs/tech/optim-gpu-028.md); automatic stays the default.
            d.isAutoExposureEnabled = !fixedExposure
            guard let scaler = d.makeTemporalScaler(device: device) else { throw EngineError("no temporal scaler") }
            colorUsage.formUnion(scaler.colorTextureUsage)
            depthUsage.formUnion(scaler.depthTextureUsage)
            motionUsage.formUnion(scaler.motionTextureUsage)
            let out = try texture(Renderer.sceneFormat, outputWidth, outputHeight, scaler.outputTextureUsage.union([.shaderRead]))
            output = out
            var exposure: MTLTexture?
            if fixedExposure {
                let one = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .r16Float, width: 1, height: 1, mipmapped: false)
                one.usage = .shaderRead
                guard let t = device.makeTexture(descriptor: one) else { throw EngineError("no exposure texture") }
                var value: UInt16 = 0x3C00   // 1.0 as a half float
                t.replace(region: MTLRegionMake2D(0, 0, 1, 1), mipmapLevel: 0, withBytes: &value, bytesPerRow: 2)
                exposure = t
            }
            inputs = { color, depth, motion in
                scaler.exposureTexture = exposure
                scaler.colorTexture = color
                scaler.depthTexture = depth
                scaler.motionTexture = motion
                scaler.outputTexture = out
                scaler.inputContentWidth = width
                scaler.inputContentHeight = height
                scaler.isDepthReversed = true
                // Motion is stored as a difference in clip space (y up), in
                // render pixels for MetalFX (y down).
                scaler.motionVectorScaleX = Float(width) * 0.5
                scaler.motionVectorScaleY = Float(height) * -0.5
            }
            encode = { commands, jitter, reset, fence in
                scaler.fence = fence
                scaler.jitterOffsetX = jitter.x
                scaler.jitterOffsetY = jitter.y
                scaler.reset = reset
                scaler.encode(commandBuffer: commands)
            }
        }
        if mode == .spatial && Targets.supportsSpatial(device) {
            let d = MTLFXSpatialScalerDescriptor()
            (d.inputWidth, d.inputHeight, d.outputWidth, d.outputHeight) = (width, height, outputWidth, outputHeight)
            d.colorTextureFormat = Renderer.sceneFormat
            d.outputTextureFormat = Renderer.sceneFormat
            d.colorProcessingMode = .linear
            guard let scaler = d.makeSpatialScaler(device: device) else { throw EngineError("no spatial scaler") }
            colorUsage.formUnion(scaler.colorTextureUsage)
            let out = try texture(Renderer.sceneFormat, outputWidth, outputHeight, scaler.outputTextureUsage.union([.shaderRead]))
            output = out
            inputs = { color, _, _ in
                scaler.colorTexture = color
                scaler.outputTexture = out
                scaler.inputContentWidth = width
                scaler.inputContentHeight = height
            }
            encode = { commands, _, _, fence in
                scaler.fence = fence
                scaler.encode(commandBuffer: commands)
            }
        }
        #endif

        resolved = try texture(Renderer.sceneFormat, width, height, colorUsage)
        if samples > 1 {
            color = try texture(Renderer.sceneFormat, width, height, .renderTarget, memoryless, samples: samples)
            motion = try texture(.rg16Float, width, height, .renderTarget, memoryless, samples: samples)
            depth = try texture(.depth32Float, width, height, .renderTarget, memoryless, samples: samples)
        } else {
            color = resolved
            motion = try texture(.rg16Float, width, height, motionUsage)
            depth = try texture(.depth32Float, width, height, depthUsage)
        }
        inputs?(resolved, depth, motion)
        image = output ?? resolved
        encodeScaler = encode
    }

    func pass() -> MTLRenderPassDescriptor {
        let pass = MTLRenderPassDescriptor()
        pass.colorAttachments[0].texture = color
        pass.colorAttachments[0].loadAction = .dontCare
        pass.colorAttachments[1].texture = motion
        pass.colorAttachments[1].loadAction = .clear
        pass.depthAttachment.texture = depth
        pass.depthAttachment.loadAction = .clear
        pass.depthAttachment.clearDepth = 0 // reversed depth
        if samples > 1 {
            pass.colorAttachments[0].resolveTexture = resolved
            pass.colorAttachments[0].storeAction = .multisampleResolve
            pass.colorAttachments[1].storeAction = .dontCare
            pass.depthAttachment.storeAction = .dontCare
        } else {
            pass.colorAttachments[0].storeAction = .store
            pass.colorAttachments[1].storeAction = mode == .temporal ? .store : .dontCare
            pass.depthAttachment.storeAction = mode == .temporal ? .store : .dontCare
        }
        return pass
    }

    var upscales: Bool { encodeScaler != nil }

    func upscale(_ commands: MTLCommandBuffer, jitter: SIMD2<Float>, reset: Bool, fence: MTLFence?) {
        encodeScaler?(commands, jitter, reset, fence)
    }
}
