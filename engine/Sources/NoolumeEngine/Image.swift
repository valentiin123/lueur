import CoreGraphics
import Foundation
import ImageIO
import Metal

/// 8-bit BGRA pixels, rows top to bottom.
public struct Image {
    public let width: Int
    public let height: Int
    public var bgra: [UInt8]

    private static let info = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.noneSkipFirst.rawValue

    /// Appends a copy of `texture` to `commands`, runs them and returns the pixels.
    public static func readBack(_ texture: MTLTexture, device: MTLDevice, after commands: MTLCommandBuffer) throws -> Image {
        let row = texture.width * 4
        guard let buffer = device.makeBuffer(length: row * texture.height, options: .storageModeShared),
              let blit = commands.makeBlitCommandEncoder() else { throw EngineError("no readback buffer") }
        blit.copy(from: texture, sourceSlice: 0, sourceLevel: 0, sourceOrigin: MTLOrigin(),
                  sourceSize: MTLSize(width: texture.width, height: texture.height, depth: 1),
                  to: buffer, destinationOffset: 0, destinationBytesPerRow: row, destinationBytesPerImage: row * texture.height)
        blit.endEncoding()
        commands.commit()
        commands.waitUntilCompleted()
        if let error = commands.error { throw EngineError("GPU: \(error.localizedDescription)") }
        let bytes = buffer.contents().bindMemory(to: UInt8.self, capacity: buffer.length)
        return Image(width: texture.width, height: texture.height,
                     bgra: Array(UnsafeBufferPointer(start: bytes, count: buffer.length)))
    }

    public func writePNG(to url: URL) throws {
        let provider = CGDataProvider(data: Data(bgra) as CFData)!
        guard let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: width * 4,
                                  space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGBitmapInfo(rawValue: Image.info),
                                  provider: provider, decode: nil, shouldInterpolate: false, intent: .defaultIntent),
              let out = CGImageDestinationCreateWithURL(url as CFURL, "public.png" as CFString, 1, nil)
        else { throw EngineError("cannot write \(url.path)") }
        CGImageDestinationAddImage(out, image, nil)
        if !CGImageDestinationFinalize(out) { throw EngineError("cannot write \(url.path)") }
    }

    public static func readPNG(_ url: URL) throws -> Image {
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
              let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { throw EngineError("cannot read \(url.path)") }
        var bytes = [UInt8](repeating: 0, count: image.width * image.height * 4)
        bytes.withUnsafeMutableBytes { p in
            let context = CGContext(data: p.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8,
                                    bytesPerRow: image.width * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: info)!
            context.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        }
        return Image(width: image.width, height: image.height, bgra: bytes)
    }

    /// Mean absolute difference per channel (0...255) and share of pixels
    /// where some channel differs by more than 8.
    public func difference(from other: Image) -> (mean: Double, changed: Double) {
        guard width == other.width, height == other.height else { return (255, 1) }
        var total = 0
        var changed = 0
        for p in stride(from: 0, to: bgra.count, by: 4) {
            var worst = 0
            for c in 0..<3 {
                let d = abs(Int(bgra[p + c]) - Int(other.bgra[p + c]))
                total += d
                worst = max(worst, d)
            }
            if worst > 8 { changed += 1 }
        }
        let pixels = Double(width * height)
        return (Double(total) / (pixels * 3), Double(changed) / pixels)
    }
}
