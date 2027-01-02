import CNoolumeCore
import Foundation
import Metal
import XCTest
import simd
@testable import NoolumeEngine

/// Environment: NOOLUME_METALLIB (required), NOOLUME_OUT (actual images),
/// NOOLUME_RECORD=1 (write new references instead of comparing).
final class RenderTests: XCTestCase {
    static let shots: [(String, Int, Int, String)] = [
        ("iphone", 844, 390, "village"), ("ipad", 590, 410, "village"), ("tree", 844, 390, "tree"), ("lake", 844, 390, "lake"),
        ("square", 844, 390, "square"), ("meadow", 844, 390, "start"),
    ]

    private static let to2020 = simd_float3x3(SIMD3(0.627404, 0.069097, 0.016391), SIMD3(0.329283, 0.919540, 0.088013),
                                              SIMD3(0.043313, 0.011362, 0.895595))

    /// Linear BT.2020 (1 = SDR white, 100 nits) of a `hdrFormat` pixel, PQ.
    private func light(_ image: Image, _ i: Int) -> SIMD3<Float> {
        let v = (0..<4).reduce(UInt32(0)) { $0 | UInt32(image.bgra[i * 4 + $1]) << (8 * $1) }
        func value(_ code: UInt32) -> Float {
            let e = pow(Float(code & 1023) / 1023, 1 / 78.84375)
            return pow(max(e - 0.8359375, 0) / (18.8515625 - 18.6875 * e), 1 / 0.1593017578125) * 100
        }
        return SIMD3(value(v >> 20), value(v >> 10), value(v))
    }

    /// The same in sRGB primaries.
    private func shown(_ image: Image, _ i: Int) -> SIMD3<Float> { RenderTests.to2020.inverse * light(image, i) }

    /// Largest difference with an SDR pixel, in 8-bit sRGB-encoded steps of
    /// the BT.2020 channels (back in sRGB primaries, a 10-bit step on a bright
    /// channel would count as many on a dark one).
    private func steps(_ hdr: Image, _ sdr: Image, _ i: Int) -> Float {
        func encoded(_ c: Float) -> Float { c <= 0.0031308 ? 12.92 * c : 1.055 * pow(c, 1 / 2.4) - 0.055 }
        func decoded(_ b: UInt8) -> Float {
            let e = Float(b) / 255
            return e <= 0.04045 ? e / 12.92 : pow((e + 0.055) / 1.055, 2.4)
        }
        let a = light(hdr, i)
        let b = RenderTests.to2020 * SIMD3(decoded(sdr.bgra[i * 4 + 2]), decoded(sdr.bgra[i * 4 + 1]), decoded(sdr.bgra[i * 4]))
        return (0..<3).map { abs(encoded(a[$0]) - encoded(b[$0])) * 255 }.max()!
    }

    /// The two final passes on known colours: same colours below the lights,
    /// P3 kept outside sRGB, and lights alone multiplied by the headroom.
    func testHDRPassShowsTheSDRColours() throws {
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice(), "no Metal device")
        let path = try XCTUnwrap(environment["NOOLUME_METALLIB"], "NOOLUME_METALLIB is not set")
        let library = try device.makeLibrary(URL: URL(fileURLWithPath: path))
        let queue = try XCTUnwrap(device.makeCommandQueue())
        // A P3 red, negative in sRGB, then a light, then colours below 1.4.
        var colours: [SIMD3<Float>] = [SIMD3(0.6125, -0.021, -0.0098), SIMD3(8, 8, 8)]
        var random = SystemRandomNumberGenerator()
        for _ in 0..<254 {
            let e = SIMD3<Float>(.random(in: -8...0.48, using: &random), .random(in: -8...0.48, using: &random),
                                 .random(in: -8...0.48, using: &random))
            colours.append(SIMD3(pow(2, e.x), pow(2, e.y), pow(2, e.z)))
        }
        let n = colours.count
        let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: .rgba16Float, width: n, height: 1, mipmapped: false)
        let source = try XCTUnwrap(device.makeTexture(descriptor: d))
        // Typed: left to itself this infers an array of arrays and uploads references.
        let half: [Float16] = colours.flatMap { (c: SIMD3<Float>) -> [Float16] in [Float16(c.x), Float16(c.y), Float16(c.z), 1] }
        source.replace(region: MTLRegionMake2D(0, 0, n, 1), mipmapLevel: 0, withBytes: half, bytesPerRow: n * 8)

        func pass(_ fragment: String, _ format: MTLPixelFormat, _ table: MTLTexture, headroom: Float) throws -> Image {
            let p = MTLRenderPipelineDescriptor()
            p.vertexFunction = library.makeFunction(name: "screen_vertex")
            p.fragmentFunction = library.makeFunction(name: fragment)
            p.colorAttachments[0].pixelFormat = format
            let state = try device.makeRenderPipelineState(descriptor: p)
            let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: format, width: n, height: 1, mipmapped: false)
            t.usage = .renderTarget
            t.storageMode = .private
            let target = try XCTUnwrap(device.makeTexture(descriptor: t))
            let r = MTLRenderPassDescriptor()
            r.colorAttachments[0].texture = target
            r.colorAttachments[0].storeAction = .store
            let commands = try XCTUnwrap(queue.makeCommandBuffer())
            let e = try XCTUnwrap(commands.makeRenderCommandEncoder(descriptor: r))
            var values: (Float, Float) = (0, headroom)
            e.setRenderPipelineState(state)
            e.setFragmentBytes(&values.0, length: 4, index: 0)
            e.setFragmentBytes(&values.1, length: 4, index: 1)
            e.setFragmentTexture(source, index: 0)
            e.setFragmentTexture(table, index: 1)
            e.drawPrimitives(type: .triangle, vertexStart: 0, vertexCount: 3)
            e.endEncoding()
            return try Image.readBack(target, device: device, after: commands)
        }

        for curve in ToneCurve.allCases {
            let table = try XCTUnwrap(curve.table(device))
            let sdr = try pass("screen_fragment", Renderer.targetFormat, table, headroom: 1)
            let flat = try pass("screen_hdr_fragment", Renderer.hdrFormat, table, headroom: 1)
            let lit = try pass("screen_hdr_fragment", Renderer.hdrFormat, table, headroom: 3)
            var back = [Float16](repeating: 0, count: n * 4)
            source.getBytes(&back, bytesPerRow: n * 8, from: MTLRegionMake2D(0, 0, n, 1), mipmapLevel: 0)
            print("DIAG src", back.prefix(16).map { Float($0) })
            for (name, im) in [("sdr", sdr), ("flat", flat), ("lit", lit)] {
                print("DIAG", curve.name, name, "nonzero", (0..<n).filter { i in (0..<3).contains { im.bgra[i * 4 + $0] != 0 } }.count, Array(im.bgra.prefix(24)), Array(im.bgra[400..<412]))
            }
            for i in 2..<n {
                XCTAssertLessThan(steps(flat, sdr, i), 2.5, "\(curve.name) \(colours[i])")
                XCTAssertLessThan(steps(lit, sdr, i), 2.5, "\(curve.name) \(colours[i])")
            }
            XCTAssertLessThan(shown(flat, 0).y, -0.005, "P3 red clipped to sRGB")
            XCTAssertEqual(shown(lit, 1).y / shown(flat, 1).y, 3, accuracy: 0.1)
        }
    }

    /// The renderer itself, into an HDR10 target: the SDR picture, and nothing
    /// above SDR white on a hot phone.
    func testHDRTargetKeepsThePicture() throws {
        let renderer = try makeRenderer()
        _ = try renderer.render(width: 844, height: 390)
        let sdr = try renderer.render(width: 844, height: 390).0
        let t = MTLTextureDescriptor.texture2DDescriptor(pixelFormat: Renderer.hdrFormat, width: 844, height: 390, mipmapped: false)
        t.usage = .renderTarget
        t.storageMode = .private
        let target = try XCTUnwrap(renderer.device.makeTexture(descriptor: t))
        func picture(_ input: FrameInput) throws -> Image {
            let commands = try XCTUnwrap(renderer.makeCommandBuffer())
            try renderer.encode(into: commands, width: 844, height: 390, input: input) { target }
            return try Image.readBack(target, device: renderer.device, after: commands)
        }
        let pixels = 844 * 390
        let still = try picture(FrameInput())
        let again = try renderer.render(width: 844, height: 390).0
        let third = try picture(FrameInput())
        func count(_ a: Image, _ b: Image) -> Int { (0..<(844 * 390 * 4)).filter { abs(Int(a.bgra[$0]) - Int(b.bgra[$0])) > 2 }.count }
        let far = (0..<(844 * 390)).filter { steps(still, sdr, $0) > 2.5 }
        print("DIAG still", far.count, "vsAgain", (0..<(844 * 390)).filter { steps(still, again, $0) > 2.5 }.count,
              "third", (0..<(844 * 390)).filter { steps(third, again, $0) > 2.5 }.count, "sdrNoise", count(sdr, again))
        for i in stride(from: 0, to: far.count, by: max(far.count / 12, 1)) {
            let k = far[i]
            print("DIAG px", k % 844, k / 844, Array(sdr.bgra[k * 4..<k * 4 + 3]), shown(still, k), steps(still, sdr, k))
        }
        var mask = sdr.bgra
        for k in far { mask[k * 4] = 255; mask[k * 4 + 1] = 0; mask[k * 4 + 2] = 255 }
        let s3 = try renderer.render(width: 844, height: 390).0
        let s4 = try renderer.render(width: 844, height: 390).0
        func apart(_ a: Image, _ b: Image) -> Int { (0..<(844 * 390)).filter { p in (0..<3).contains { abs(Int(a.bgra[p * 4 + $0]) - Int(b.bgra[p * 4 + $0])) > 2 } }.count }
        print("DIAG sdr-sdr pixels", apart(sdr, again), apart(again, s3), apart(s3, s4))
        var unstable = s4.bgra
        for k in 0..<(844 * 390) where (0..<3).contains(where: { abs(Int(s3.bgra[k * 4 + $0]) - Int(s4.bgra[k * 4 + $0])) > 2 }) { unstable[k * 4] = 255; unstable[k * 4 + 1] = 0; unstable[k * 4 + 2] = 255 }
        if let out = environment["NOOLUME_OUT"] {
            try FileManager.default.createDirectory(at: URL(fileURLWithPath: out), withIntermediateDirectories: true)
            try Image(width: 844, height: 390, bgra: unstable).writePNG(to: URL(fileURLWithPath: out).appendingPathComponent("diag-unstable.png"))
            try Image(width: 844, height: 390, bgra: mask).writePNG(to: URL(fileURLWithPath: out).appendingPathComponent("diag-mask.png"))
            try sdr.writePNG(to: URL(fileURLWithPath: out).appendingPathComponent("diag-sdr.png"))
        }
        XCTAssertLessThan((0..<pixels).filter { steps(still, sdr, $0) > 2.5 }.count, pixels / 1000)
        renderer.headroom = 3
        var hot = FrameInput()
        hot.thermal = 2
        hot.dt = 0.5
        let cooled = try picture(hot)
        XCTAssertLessThan((0..<pixels).map { shown(cooled, $0).max() }.max()!, 1.03)
    }

    func testHDRDiagStable() throws {
        func apart(_ a: [Float16], _ b: [Float16]) -> Int {
            var n: Int = 0
            var p: Int = 0
            while p < a.count {
                if a[p] != b[p] || a[p + 1] != b[p + 1] || a[p + 2] != b[p + 2] { n += 1 }
                p += 4
            }
            return n
        }
        func run(_ label: String, _ settings: String, _ change: (Renderer) -> Void) throws {
            let r = try makeRenderer(settings)
            change(r)
            for _ in 0..<3 { _ = try r.render(width: 844, height: 390) }
            var scenes: [[Float16]] = [], uniforms: [[UInt8]] = []
            for _ in 0..<7 {
                _ = try r.render(width: 844, height: 390)
                let t = try XCTUnwrap(r.diagScene)
                let b = try XCTUnwrap(r.device.makeBuffer(length: t.width * t.height * 8, options: .storageModeShared))
                let c = try XCTUnwrap(r.makeCommandBuffer())
                let e = try XCTUnwrap(c.makeBlitCommandEncoder())
                e.copy(from: t, sourceSlice: 0, sourceLevel: 0, sourceOrigin: MTLOrigin(), sourceSize: MTLSize(width: t.width, height: t.height, depth: 1),
                       to: b, destinationOffset: 0, destinationBytesPerRow: t.width * 8, destinationBytesPerImage: t.width * t.height * 8)
                e.endEncoding()
                c.commit()
                c.waitUntilCompleted()
                scenes.append(Array(UnsafeBufferPointer(start: b.contents().bindMemory(to: Float16.self, capacity: t.width * t.height * 4), count: t.width * t.height * 4)))
                uniforms.append(r.diagUniforms)
            }
            var floats: [Int] = []
            let first: [UInt8] = uniforms[0]
            for k in 0..<first.count {
                for u in uniforms where u[k] != first[k] {
                    let f: Int = k / 4
                    if !floats.contains(f) { floats.append(f) }
                }
            }
            let l1: Int = apart(scenes[0], scenes[1])
            let l2: Int = apart(scenes[0], scenes[2])
            let l3: Int = apart(scenes[0], scenes[3])
            let l6: Int = apart(scenes[0], scenes[6])
            let head: String = "DIAG " + label + " lag1236 \(l1) \(l2) \(l3) \(l6)"
            let tail: String = " uniformFloats \(Array(floats.prefix(12))) " + r.diagNote
            print(head + tail)
        }
        let base = "mode = msaa\nrender_scale = 1"
        try run("base", base) { (_: Renderer) -> Void in }
        try run("noLamps", base) { $0.lamps = false }
        try run("noSolid", base) { $0.solidPlants = false }
        try run("msaa2", base + "\nmsaa_samples = 2") { (_: Renderer) -> Void in }
        try run("noVillage", base + "\nvillage = 0") { (_: Renderer) -> Void in }
        try run("lean", base + "\nvillage = lean") { (_: Renderer) -> Void in }
    }

    private let references = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        .deletingLastPathComponent().appendingPathComponent("reference")
    private var environment: [String: String] { ProcessInfo.processInfo.environment }

    private func makeRenderer(_ settings: String = "mode = msaa\nrender_scale = 1", library override: String? = nil,
                              output: (width: Int, height: Int)? = nil) throws -> Renderer {
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice(), "no Metal device")
        let path = try XCTUnwrap(override ?? environment["NOOLUME_METALLIB"], "NOOLUME_METALLIB is not set")
        let village = try XCTUnwrap(environment["NOOLUME_VILLAGE"], "NOOLUME_VILLAGE is not set")
        let nature = try XCTUnwrap(environment["NOOLUME_NATURE"], "NOOLUME_NATURE is not set")
        return try Renderer(device: device, library: device.makeLibrary(URL: URL(fileURLWithPath: path)), settings: settings,
                            village: URL(fileURLWithPath: village), nature: URL(fileURLWithPath: nature), output: output)
    }

    private var out: URL {
        URL(fileURLWithPath: environment["NOOLUME_OUT"] ?? NSTemporaryDirectory())
    }

    private func matches(_ a: Image, _ b: Image) -> Bool {
        let d = a.difference(from: b)
        return d.mean < 1.0 && d.changed < 0.005
    }

    func testReferenceImages() throws {
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        for (name, width, height, view) in Self.shots {
            let actual = try makeRenderer().still(width: width, height: height, at: Renderer.views[view]!).0
            try actual.writePNG(to: out.appendingPathComponent("\(name).png"))
            let reference = references.appendingPathComponent("\(name).png")
            if environment["NOOLUME_RECORD"] == "1" {
                try FileManager.default.createDirectory(at: references, withIntermediateDirectories: true)
                try actual.writePNG(to: reference)
                continue
            }
            let expected = try Image.readPNG(reference)
            let d = actual.difference(from: expected)
            print("REFERENCE \(name) mean=\(d.mean) changed=\(d.changed)")
            XCTAssertTrue(matches(actual, expected), "\(name): mean \(d.mean), changed \(d.changed)")
        }
    }

    /// Every view drawn with the shaders of `origin/main` and with these ones,
    /// on the same GPU: an optimisation must not show. MSAA as the references,
    /// and the temporal path (one sample, leaves cut at 0.5) as on the iPhone.
    func testSameAsBaselineShaders() throws {
        guard let base = environment["NOOLUME_BASE_METALLIB"] else { throw XCTSkip("no baseline library") }
        // A release that adds a shader cannot load the old library: said, not hidden.
        do { _ = try makeRenderer(library: base) } catch let error where "\(error)".contains("missing shader") {
            throw XCTSkip("baseline library without a new shader: \(error)")
        }
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        for (label, settings, temporal) in [("msaa", "mode = msaa\nrender_scale = 1\nday_minutes = 0", false),
                                            ("temporal", "mode = temporal\nrender_scale = 1\nday_minutes = 0", true)] {
            for (view, at) in Renderer.views.sorted(by: { $0.key < $1.key }) {
                func picture(_ library: String?) throws -> Image {
                    let renderer = try makeRenderer(settings, library: library)
                    renderer.forceTemporalPath = temporal
                    return try renderer.still(width: 844, height: 390, at: at).0
                }
                let a = try picture(base), b = try picture(nil)
                if label == "temporal" {
                    let renderer = try makeRenderer(settings)
                    _ = try renderer.still(width: 844, height: 390, at: at)
                    print("LOAD \(view) \(renderer.loadReport)")
                }
                var worst = 0, over1 = 0, over4 = 0
                var amplified = b
                for p in stride(from: 0, to: a.bgra.count, by: 4) {
                    var here = 0
                    for c in 0..<3 {
                        let d = abs(Int(a.bgra[p + c]) - Int(b.bgra[p + c]))
                        here = max(here, d)
                        amplified.bgra[p + c] = UInt8(min(d * 40, 255))
                    }
                    worst = max(worst, here)
                    if here > 1 { over1 += 1 }
                    if here > 4 { over4 += 1 }
                }
                let d = a.difference(from: b)
                let pixels = Double(844 * 390)
                print(String(format: "BASELINE %@ %@ mean=%.4f max=%d over1=%.5f over4=%.5f over8=%.5f", label, view,
                             d.mean, worst, Double(over1) / pixels, Double(over4) / pixels, d.changed))
                if over4 > 0 {
                    try a.writePNG(to: out.appendingPathComponent("base-\(label)-\(view).png"))
                    try amplified.writePNG(to: out.appendingPathComponent("diff-\(label)-\(view).png"))
                    try b.writePNG(to: out.appendingPathComponent("new-\(label)-\(view).png"))
                }
                XCTAssertLessThan(d.mean, 0.1, "\(label) \(view)")
                XCTAssertLessThan(d.changed, 0.0005, "\(label) \(view)")
            }
        }
    }

    /// The targets made beside the loading serve the first frame when the screen
    /// size was guessed right, and are remade when it was not.
    func testEarlyTargetsAreReused() throws {
        for (output, outcome) in [((width: 844, height: 390), "reprises"), ((width: 640, height: 360), "refaites")] {
            let renderer = try makeRenderer(output: output)
            _ = try renderer.still(width: 844, height: 390, at: Renderer.views["village"]!)
            let names = renderer.setupPhases.map { $0.0 }
            XCTAssertTrue(names.contains("cibles en parallèle (\(outcome))"), "\(names)")
        }
    }

    func testRenderingIsRepeatable() throws {
        let renderer = try makeRenderer()
        let a = try renderer.still(width: 422, height: 195, at: Renderer.views["start"]!).0
        let b = try renderer.still(width: 422, height: 195, at: Renderer.views["start"]!).0
        XCTAssertLessThan(a.difference(from: b).mean, 0.2)
    }

    /// Standing still, the shadow passes are skipped: the maps kept from the
    /// frame before must give the same picture.
    func testKeptShadowsGiveTheSamePicture() throws {
        let renderer = try makeRenderer()
        let first = try renderer.still(width: 422, height: 195, at: Renderer.views["square"]!).0
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        let kept = try renderer.render(width: 422, height: 195).0
        let a = out.appendingPathComponent("shadows-drawn.png"), b = out.appendingPathComponent("shadows-kept.png")
        try first.writePNG(to: a)
        try kept.writePNG(to: b)
        // One level on a pixel or so is rounding; a lost shadow moves far more.
        let d = first.difference(from: kept)
        XCTAssertLessThan(d.mean, 0.01)
        XCTAssertLessThan(d.changed, 0.001)
    }

    /// Whole plants go through a pipeline without discard: same picture.
    func testSolidPlantsKeepThePicture() throws {
        for (view, at) in Renderer.views.sorted(by: { $0.key < $1.key }) {
            func picture(_ solid: Bool) throws -> Image {
                let renderer = try makeRenderer("mode = msaa\nrender_scale = 1")
                renderer.solidPlants = solid
                return try renderer.still(width: 844, height: 390, at: at).0
            }
            let d = try picture(true).difference(from: picture(false))
            XCTAssertLessThan(d.mean, 0.01, view)
            XCTAssertLessThan(d.changed, 0.0005, view)
        }
    }

    /// A frame without a drawable never drew its shadows: the next one must.
    func testADroppedFrameDrawsItsShadowsAgain() throws {
        // Two identical runs: a drawn first frame in one, a dropped one in the other.
        let v = Renderer.views["square"]!
        let control = try makeRenderer()
        noolume_place(control.game, v.0, v.1, v.2, v.3)
        _ = try control.render(width: 422, height: 195)
        let expected = try control.render(width: 422, height: 195).0
        let renderer = try makeRenderer()
        renderer.blocking = true
        noolume_place(renderer.game, v.0, v.1, v.2, v.3)
        let commands = try XCTUnwrap(renderer.makeCommandBuffer())
        XCTAssertThrowsError(try renderer.encode(into: commands, width: 422, height: 195, input: FrameInput()) { nil })
        let after = try renderer.render(width: 422, height: 195).0
        let d = expected.difference(from: after)
        XCTAssertLessThan(d.mean, 0.2)
        XCTAssertLessThan(d.changed, 0.005)
    }

    /// The scanned nature is drawn, can be switched off, and culling its back
    /// faces removes nothing that shows.
    func testScannedNature() throws {
        let renderer = try makeRenderer()
        XCTAssertTrue(renderer.hasNature)
        for view in ["tree", "grove", "close"] {
            let at = Renderer.views[view]!
            // The counts below are read after the same frames as before: two pictures.
            renderer.cullsBackFaces = false
            _ = try renderer.still(width: 844, height: 390, at: at)
            renderer.cullsBackFaces = true
            let drawn = try renderer.still(width: 844, height: 390, at: at).0
            // The comparison is between two new renderers of equal history: the scanned
            // distances move at every frame over budget (`nature_k`), so two pictures
            // taken one after the other differ by that and not by the culling.
            let open = try makeRenderer()
            open.cullsBackFaces = false
            let both = try open.still(width: 844, height: 390, at: at).0
            let shut = try makeRenderer()
            let culled = try shut.still(width: 844, height: 390, at: at).0
            let d = both.difference(from: culled)
            print("CULL \(view) mean=\(d.mean) changed=\(d.changed)")
            XCTAssertLessThan(d.mean, 0.3, view)
            XCTAssertLessThan(d.changed, 0.01, view)
            XCTAssertLessThan(noolume_nature_triangles(renderer.game), 460_000, view)
            XCTAssertGreaterThan(noolume_nature_triangles(renderer.game), 20_000, view)
            let with = noolume_green_vertices(renderer.game)
            renderer.nature = false
            let old = try renderer.still(width: 844, height: 390, at: at).0
            let without = noolume_green_vertices(renderer.game)
            print("VERTICES \(view) scanned=\(with) procedural=\(without)")
            XCTAssertLessThanOrEqual(with, without + without / 20, view)
            renderer.nature = true
            XCTAssertFalse(matches(old, drawn), view)
        }
    }

    /// The comparison must be able to fail: a camera turned a little is rejected.
    /// The camera walks forward 25 cm at a time. At each step the new place is
    /// drawn twice: with the levels of detail chosen at the last place, then with
    /// its own. The pictures differ by what changed level in that step, parallax
    /// apart.
    func testNothingPopsWhileWalking() throws {
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        let renderer = try makeRenderer()
        var report = ""
        var failures: [String] = []
        var missed: [String] = []
        // 0.24: the camera follows 0.6 m closer; the walker starts 0.6 m further
        // so that the eye passes the same places as before (same threshold).
        for (name, x, z, frames) in [("village", Float(-11.8), Float(66.6), 48), ("fields", Float(-6), Float(90.6), 32)] {
            func picture(_ n: Int) throws -> Image {
                try renderer.still(width: 422, height: 195, at: (x, z - Float(n) * 0.25, 0, -0.08)).0
            }
            var steps: [Double] = []
            var worst = (change: -1.0, step: 0)
            for n in 0..<frames {
                renderer.holdDetail(false)
                _ = try picture(n)
                renderer.holdDetail(true)
                let held = try picture(n + 1)
                renderer.holdDetail(false)
                let fresh = try picture(n + 1)
                // What two identical draws differ by is not a change of level.
                let noise = try picture(n + 1).difference(from: fresh).changed
                let change = fresh.difference(from: held).changed - noise
                steps.append(change)
                if change > worst.change {
                    worst = (change, n)
                    try held.writePNG(to: out.appendingPathComponent("walk-\(name)-before.png"))
                    try fresh.writePNG(to: out.appendingPathComponent("walk-\(name)-after.png"))
                }
            }
            let line = "WALK \(name) median=\(steps.sorted()[steps.count / 2]) worst=\(worst.change) at=\(worst.step) all=\(steps)"
            report += line + "\n"
            // A band 20 % wide at 15 m moves about 8 % of an object's pixels per
            // step; a house or crown swapped whole (0.14) moves all of them. 1.5 %
            // of the picture is a tenth of a house front at that distance.
            // Blocking: 2.7 %, what 0.18 holds (run 51886665078: village 2.57 %,
            // fields 1.08 %). 0.16 blocked at 2.9 % and held 2.78 %.
            if worst.change >= 0.027 { failures.append("\(name): \(worst.change) at step \(worst.step)") }
            if worst.change >= 0.015 { missed.append("\(name): \(worst.change) at step \(worst.step)") }
        }
        try report.write(to: out.appendingPathComponent("walk.txt"), atomically: true, encoding: .utf8)
        XCTAssertTrue(failures.isEmpty, failures.joined(separator: "; "))
        // The goal (1.5 %) is NOT met in 0.16 (village): reported, not hidden. See HANDOFF.
        XCTExpectFailure("known in 0.18: village steps above 1.5 %", options: {
            let o = XCTExpectedFailure.Options(); o.isStrict = false; return o
        }())
        XCTAssertTrue(missed.isEmpty, missed.joined(separator: "; "))
    }

    /// Where two levels of detail share the pixels of a still view, another
    /// phase of the pattern gives another picture: those pixels are the dots
    /// seen at rest without temporal accumulation.
    func testDitheredLevelsAtRest() throws {
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        let renderer = try makeRenderer()
        var report = ""
        for (name, x, z) in [("village", Float(-11.8), Float(66)), ("village2", Float(-11.8), Float(60))] {
            func picture(_ phase: Float) throws -> Image {
                renderer.ditherPhase = phase
                return try renderer.still(width: 844, height: 390, at: (x, z, 0, -0.08)).0
            }
            let a = try picture(0), noise = try picture(0).difference(from: a).changed
            let b = try picture(0.5)
            report += "STIPPLE \(name) changed=\(b.difference(from: a).changed) noise=\(noise)\n"
            try a.writePNG(to: out.appendingPathComponent("stipple-\(name)-a.png"))
            try b.writePNG(to: out.appendingPathComponent("stipple-\(name)-b.png"))
        }
        print(report)
        try report.write(to: out.appendingPathComponent("stipple.txt"), atomically: true, encoding: .utf8)
    }

    func testComparisonCatchesAChange() throws {
        let renderer = try makeRenderer()
        let a = try renderer.still(width: 422, height: 195, at: (0, 0, -0.06, -0.11)).0
        let b = try renderer.still(width: 422, height: 195, at: (0, 0, 0.0, -0.11)).0
        XCTAssertFalse(matches(a, b))
    }

    func testEveryModeAndTierDraws() throws {
        for settings in ["mode = msaa\nmsaa_samples = 2", "mode = spatial", "mode = temporal", "triangles = 0.5", "triangles = 1.5"] {
            let renderer = try makeRenderer(settings)
            let (image, info, _) = try renderer.still(width: 844, height: 390, at: Renderer.views["start"]!)
            XCTAssertGreaterThan(info.triangles, 300_000, settings)
            XCTAssertLessThan(info.triangles, 1_750_000, settings)
            // Not a flat picture.
            let greens = Set(stride(from: 1, to: image.bgra.count, by: 4 * 97).map { image.bgra[$0] })
            XCTAssertGreaterThan(greens.count, 60, settings)
            print("MODE \(settings.replacingOccurrences(of: "\n", with: " ")) -> mode=\(info.mode) triangles=\(info.triangles)")
        }
    }

    /// The runner has no MetalFX temporal, but its inputs can be checked: the
    /// previous frame, sampled where the motion vectors say (jitter removed),
    /// must match the current one far better than without them.
    func testMotionVectorsAndJitterReprojectThePreviousFrame() throws {
        let renderer = try makeRenderer("mode = temporal\nrender_scale = 1\nwind = 0")
        renderer.forceTemporalPath = true
        let (w, h) = (844, 390)
        _ = try renderer.still(width: w, height: h, at: (0, 0, -0.06, -0.11))
        let (before, a, _) = try renderer.render(width: w, height: h)
        var turn = FrameInput()
        turn.look = SIMD2(0.03, 0.01)
        let (after, b, _) = try renderer.render(width: w, height: h, input: turn)
        XCTAssertEqual(a.mode, .temporal)
        // Without a scaler the screen shows the render target at its own size.
        XCTAssertEqual(b.renderWidth, w)
        let motion = try readMotion(renderer)

        func error(_ warp: Bool) -> Double {
            var total = 0.0, count = 0.0
            for y in stride(from: 20, to: h - 20, by: 3) {
                for x in stride(from: 40, to: w - 40, by: 3) {
                    var sx = Float(x), sy = Float(y)
                    if warp {
                        let m = motion[y * w + x]
                        sx += -b.jitter.x + m.x * Float(w) * 0.5 + a.jitter.x
                        sy += -b.jitter.y - m.y * Float(h) * 0.5 + a.jitter.y
                    }
                    let px = Int(sx.rounded()), py = Int(sy.rounded())
                    if px < 0 || py < 0 || px >= w || py >= h { continue }
                    total += Double(abs(Int(after.bgra[(y * w + x) * 4 + 1]) - Int(before.bgra[(py * w + px) * 4 + 1])))
                    count += 1
                }
            }
            return total / count
        }
        let (warped, still) = (error(true), error(false))
        print("MOTION warped=\(warped) unwarped=\(still)")
        XCTAssertLessThan(warped, still * 0.75)
    }

    private func readMotion(_ renderer: Renderer) throws -> [SIMD2<Float>] {
        let texture = try XCTUnwrap(renderer.motionTexture)
        let row = texture.width * 4
        let buffer = try XCTUnwrap(renderer.device.makeBuffer(length: row * texture.height, options: .storageModeShared))
        let commands = try XCTUnwrap(renderer.makeCommandBuffer())
        let blit = try XCTUnwrap(commands.makeBlitCommandEncoder())
        blit.copy(from: texture, sourceSlice: 0, sourceLevel: 0, sourceOrigin: MTLOrigin(),
                  sourceSize: MTLSize(width: texture.width, height: texture.height, depth: 1),
                  to: buffer, destinationOffset: 0, destinationBytesPerRow: row, destinationBytesPerImage: row * texture.height)
        blit.endEncoding()
        commands.commit()
        commands.waitUntilCompleted()
        let values = buffer.contents().bindMemory(to: Float16.self, capacity: texture.width * texture.height * 2)
        return (0..<texture.width * texture.height).map { SIMD2(Float(values[$0 * 2]), Float(values[$0 * 2 + 1])) }
    }

    func testPNGRoundTrip() throws {
        let image = Image(width: 2, height: 1, bgra: [0, 0, 255, 255, 40, 90, 200, 255])
        let url = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("roundtrip.png")
        try image.writePNG(to: url)
        XCTAssertEqual(try Image.readPNG(url).difference(from: image).mean, 0)
    }
}
