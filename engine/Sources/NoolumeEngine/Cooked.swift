import CNoolumeCore
import Foundation
import Metal

/// A cooked file, mapped. Only the wanted pieces of it are decoded, each
/// straight where it goes (`core/src/pack.rs`, `scatter`): the whole decoded
/// file is never in memory.
struct Cooked {
    private let file: Data
    /// Length of the decoded file.
    let length: Int
    private let name: String

    init(_ url: URL) throws {
        file = try Data(contentsOf: url, options: .mappedIfSafe)
        name = url.lastPathComponent
        let packed = file.withUnsafeBytes { noolume_unpacked_length($0.bindMemory(to: UInt8.self).baseAddress, $0.count) }
        length = packed == 0 ? file.count : packed
    }

    /// A span of the decoded file: written to `into`, or else given to `use`,
    /// from any thread.
    struct Piece {
        var offset: Int
        var length: Int
        var into: UnsafeMutableRawPointer? = nil
        var use: ((UnsafeRawPointer) -> Void)? = nil
    }

    private final class Sinks {
        let uses: [((UnsafeRawPointer) -> Void)?]
        init(_ uses: [((UnsafeRawPointer) -> Void)?]) { self.uses = uses }
    }

    func decode(_ pieces: [Piece]) throws {
        let sorted = pieces.sorted { $0.offset < $1.offset }
        let wanted = sorted.map {
            NoolumePiece(offset: $0.offset, length: $0.length, into: $0.into?.assumingMemoryBound(to: UInt8.self))
        }
        let sinks = Sinks(sorted.map { $0.use })
        let done = withExtendedLifetime(sinks) {
            file.withUnsafeBytes { bytes in
                wanted.withUnsafeBufferPointer { list in
                    noolume_unpack_pieces(bytes.bindMemory(to: UInt8.self).baseAddress, bytes.count, list.baseAddress,
                                          list.count, { context, index, bytes, _ in
                        let sinks = Unmanaged<Sinks>.fromOpaque(context!).takeUnretainedValue()
                        autoreleasepool { sinks.uses[index]?(UnsafeRawPointer(bytes!)) }
                    }, Unmanaged.passUnretained(sinks).toOpaque())
                }
            }
        }
        guard done != 0 else { throw EngineError("\(name) : paquet abîmé") }
    }

    /// A copy of one span, for the headers read before the rest.
    func read(_ offset: Int, _ count: Int) throws -> Data {
        // A damaged header must not ask for all memory.
        guard offset >= 0, count >= 0, count <= length, offset <= length - count else {
            throw EngineError("\(name) : fichier tronqué")
        }
        var out = Data(count: count)
        try out.withUnsafeMutableBytes { try decode([Piece(offset: offset, length: count, into: $0.baseAddress)]) }
        return out
    }

    /// A buffer and the piece that fills it.
    func buffer(_ device: MTLDevice, at offset: Int, size: Int) throws -> (MTLBuffer, Piece) {
        guard let made = device.makeBuffer(length: size, options: .storageModeShared) else {
            throw EngineError("\(name) : mémoire")
        }
        return (made, Piece(offset: offset, length: size, into: made.contents()))
    }
}

/// A texture array as `scripts/cook_village.py` writes it: width, height,
/// layers, levels, block, sRGB (`header`, 24 bytes at `start`), then every mip
/// of each layer in turn. The texture and the pieces that fill it; distinct
/// pieces may be decoded on several threads.
func astcArray(_ device: MTLDevice, header: Data, at start: Int, name: String) throws -> (MTLTexture, [Cooked.Piece]) {
    let (width, height, layers, levels, block, srgb) = header.withUnsafeBytes { b -> (Int, Int, Int, Int, Int, Bool) in
        func u(_ k: Int) -> Int { Int(b.loadUnaligned(fromByteOffset: k * 4, as: UInt32.self)) }
        return (u(0), u(1), u(2), u(3), u(4), u(5) != 0)
    }
    guard (1...8192).contains(width), (1...8192).contains(height), (1...2048).contains(layers),
          levels >= 1, levels <= Int.bitWidth - max(width, height).leadingZeroBitCount else {
        throw EngineError("\(name) : en-tête de texture abîmé")
    }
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
    var pieces: [Cooked.Piece] = []
    pieces.reserveCapacity(layers * levels)
    // Apple does not say that `replace` may be called on one texture from
    // several threads at once: one lock a texture, the textures stay parallel.
    let lock = NSLock()
    var at = start + 24
    for layer in 0..<layers {
        for level in 0..<levels {
            let (w, h) = (max(width >> level, 1), max(height >> level, 1))
            let row = (w + block - 1) / block * 16
            let size = row * ((h + block - 1) / block)
            pieces.append(Cooked.Piece(offset: at, length: size, use: { bytes in
                lock.lock()
                defer { lock.unlock() }
                t.replace(region: MTLRegionMake2D(0, 0, w, h), mipmapLevel: level, slice: layer,
                          withBytes: bytes, bytesPerRow: row, bytesPerImage: 0)
            }))
            at += size
        }
    }
    return (t, pieces)
}

/// The same texture array, from a file already whole in memory.
func astcArray(_ device: MTLDevice, _ data: Data, at start: Int, name: String) throws -> MTLTexture {
    guard start >= 0, start <= data.count - 24 else { throw EngineError("\(name) : fichier tronqué") }
    let (t, pieces) = try astcArray(device, header: data.subdata(in: start..<start + 24), at: start, name: name)
    guard pieces.allSatisfy({ $0.offset + $0.length <= data.count }) else {
        throw EngineError("\(name) : fichier tronqué")
    }
    data.withUnsafeBytes { bytes in
        for piece in pieces { piece.use?(bytes.baseAddress! + piece.offset) }
    }
    return t
}
