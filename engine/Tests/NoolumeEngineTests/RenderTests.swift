import Foundation
import Metal
import XCTest
@testable import NoolumeEngine

/// Environment: NOOLUME_METALLIB (required), NOOLUME_OUT (actual images),
/// NOOLUME_RECORD=1 (write new references instead of comparing).
final class RenderTests: XCTestCase {
    static let shots: [(String, Int, Int, Float)] = [("iphone", 844, 390, 0), ("ipad", 512, 384, 0), ("iphone_t20", 844, 390, 20)]

    private let references = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        .deletingLastPathComponent().appendingPathComponent("reference")
    private var environment: [String: String] { ProcessInfo.processInfo.environment }

    private func makeRenderer() throws -> Renderer {
        let device = try XCTUnwrap(MTLCreateSystemDefaultDevice(), "no Metal device")
        let path = try XCTUnwrap(environment["NOOLUME_METALLIB"], "NOOLUME_METALLIB is not set")
        return try Renderer(device: device, library: device.makeLibrary(URL: URL(fileURLWithPath: path)))
    }

    private func matches(_ a: Image, _ b: Image) -> Bool {
        let d = a.difference(from: b)
        return d.mean < 1.0 && d.changed < 0.005
    }

    func testReferenceImages() throws {
        let renderer = try makeRenderer()
        let out = URL(fileURLWithPath: environment["NOOLUME_OUT"] ?? NSTemporaryDirectory())
        try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
        for (name, width, height, time) in Self.shots {
            let actual = try renderer.image(width: width, height: height, time: time).0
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

    func testRenderingIsRepeatable() throws {
        let renderer = try makeRenderer()
        let a = try renderer.image(width: 320, height: 200, time: 0).0
        let b = try renderer.image(width: 320, height: 200, time: 0).0
        XCTAssertEqual(a.difference(from: b).mean, 0)
    }

    /// The comparison must be able to fail: a slightly later camera is rejected.
    func testComparisonCatchesAChange() throws {
        let renderer = try makeRenderer()
        let a = try renderer.image(width: 320, height: 200, time: 0).0
        let b = try renderer.image(width: 320, height: 200, time: 0.5).0
        XCTAssertFalse(matches(a, b))
    }

    func testPNGRoundTrip() throws {
        let image = Image(width: 2, height: 1, bgra: [0, 0, 255, 255, 40, 90, 200, 255])
        let url = URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("roundtrip.png")
        try image.writePNG(to: url)
        XCTAssertEqual(try Image.readPNG(url).difference(from: image).mean, 0)
    }
}
