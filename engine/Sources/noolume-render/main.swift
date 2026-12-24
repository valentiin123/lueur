import Foundation
import Metal
import NoolumeEngine

// noolume-render <shaders.metallib> <output directory> [village.nvil] [nature.nnat]
let arguments = CommandLine.arguments
guard arguments.count >= 3, let device = MTLCreateSystemDefaultDevice() else {
    print("usage: noolume-render <metallib> <out> [village]  (needs a Metal device)")
    exit(1)
}
let out = URL(fileURLWithPath: arguments[2], isDirectory: true)
try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
let library = try device.makeLibrary(URL: URL(fileURLWithPath: arguments[1]))

func renderer(_ settings: String) throws -> Renderer {
    try Renderer(device: device, library: library, settings: settings,
                 village: arguments.count > 3 ? URL(fileURLWithPath: arguments[3]) : nil,
                 nature: arguments.count > 4 ? URL(fileURLWithPath: arguments[4]) : nil)
}

func shot(_ r: Renderer, _ name: String, _ width: Int, _ height: Int, _ view: String) throws {
    let start = Date()
    let (image, info, gpu) = try r.still(width: width, height: height, at: Renderer.views[view]!)
    print(String(format: "%@ %dx%d render=%dx%d triangles=%d wall_ms=%.1f gpu_ms=%.2f", name, width, height,
                 info.renderWidth, info.renderHeight, info.triangles, -start.timeIntervalSinceNow * 1000, gpu))
    try image.writePNG(to: out.appendingPathComponent("\(name).png"))
}

// The launch image is wider than any screen: aspect fill then crops the sides,
// exactly as the camera (fixed vertical field of view) does. Full resolution.
let best = try renderer("mode = msaa\nrender_scale = 1")
for (name, value) in best.setupPhases { print(String(format: "setup %@ %.1f ms", name, value)) }
try shot(best, "launch", 2532, 1170, "village")
try shot(best, "icon", 1024, 1024, "tree")
for view in Renderer.views.keys.sorted() { try shot(best, "view-\(view)", 1688, 780, view) }
try shot(best, "view-ipad", 1180, 820, "village")
// The curves side by side, on the same frames.
for curve in ToneCurve.allCases {
    best.tone = curve
    for view in ["square", "tree", "village", "inn"] {
        try shot(best, "tone-\(curve.rawValue)-\(view)", 844, 390, view)
    }
}
best.tone = .neutral
// Old and new nature on the same frames.
for view in ["square", "tree", "start", "grove", "close", "village"] {
    best.nature = false
    try shot(best, "old-\(view)", 844, 390, view)
    best.nature = true
    try shot(best, "new-\(view)", 844, 390, view)
}
print("passes: \(best.passReport)")
// Same picture as the phone would compute it, by mode and tier.
for (mode, name) in [("msaa", "msaa"), ("spatial", "spatial")] {
    try shot(try renderer("mode = \(mode)"), "mode-\(name)", 2532, 1170, "village")
}
for (tier, name) in [("0.5", "05"), ("1.5", "15")] {
    try shot(try renderer("triangles = \(tier)"), "tier-\(name)", 1688, 780, "village")
}

print(try renderer("mode = msaa\nrender_scale = 0.7").walk(frames: 900, width: 844, height: 390))
