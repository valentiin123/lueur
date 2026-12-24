import Foundation
import Metal
import NoolumeEngine

// noolume-render <shaders.metallib> <output directory>
let arguments = CommandLine.arguments
guard arguments.count == 3, let device = MTLCreateSystemDefaultDevice() else {
    print("usage: noolume-render <metallib> <out>  (needs a Metal device)")
    exit(1)
}
let out = URL(fileURLWithPath: arguments[2], isDirectory: true)
try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)

var start = Date()
let library = try device.makeLibrary(URL: URL(fileURLWithPath: arguments[1]))
let renderer = try Renderer(device: device, library: library)
print(String(format: "setup_ms=%.1f triangles=%d", -start.timeIntervalSinceNow * 1000, renderer.triangleCount))

// The launch image is wider than any screen: aspect fill then crops the sides,
// exactly as the camera (fixed vertical field of view) does.
let shots: [(String, Int, Int, Float)] = [("launch", 2532, 1170, 0), ("ipad", 1024, 768, 0), ("icon", 1024, 1024, 0)]
for (name, width, height, time) in shots {
    start = Date()
    let (image, gpu) = try renderer.image(width: width, height: height, time: time)
    print(String(format: "%@ %dx%d wall_ms=%.1f gpu_ms=%.2f", name, width, height, -start.timeIntervalSinceNow * 1000, gpu))
    try image.writePNG(to: out.appendingPathComponent("\(name).png"))
}
