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
// Pompli up close, to hold against the validated renders: the camera turns
// round him, then he jumps, walks and runs. Narrow field of view as a zoom.
do {
    let r = try renderer("mode = msaa\nrender_scale = 1\nfov = 30")
    let folder = out.appendingPathComponent("pompli")
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    _ = try r.still(width: 422, height: 196, at: (-11, 33, 0.25, -0.42))
    func play(_ frames: Int, stick: SIMD2<Float> = .zero, look: Float = 0, jump: Int = 0,
              shots: [Int: String] = [:]) throws {
        for i in 1...frames {
            try autoreleasepool {
                var input = FrameInput()
                input.dt = 1.0 / 60
                input.stick = stick
                input.look = SIMD2(look, 0)
                input.jump = i <= jump
                let name = shots[i]
                let (image, _, _) = try r.render(width: name == nil ? 422 : 1688, height: name == nil ? 196 : 780, input: input)
                if let name { try image.writePNG(to: folder.appendingPathComponent("\(name).png")) }
            }
        }
    }
    let eighth = Float.pi / 4 / 30
    try play(90, shots: [90: "dos"])
    for name in ["trois-quarts-dos", "profil", "trois-quarts", "face"] {
        try play(30, look: eighth)
        try play(20, shots: [20: name])
    }
    try play(70, jump: 14, shots: [3: "saut-1", 10: "saut-2", 18: "saut-3", 28: "saut-4", 36: "saut-5", 44: "saut-6"])
    try play(60, stick: SIMD2(0.45, 0), shots: [36: "marche-1", 43: "marche-2", 50: "marche-3"])
    try play(60)
    try play(60, stick: SIMD2(-1, 0), shots: [36: "course-1", 41: "course-2", 46: "course-3"])
}
// Same picture as the phone would compute it, by mode and tier.
for (mode, name) in [("msaa", "msaa"), ("spatial", "spatial")] {
    try shot(try renderer("mode = \(mode)"), "mode-\(name)", 2532, 1170, "village")
}
for (tier, name) in [("0.5", "05"), ("1.5", "15")] {
    try shot(try renderer("triangles = \(tier)"), "tier-\(name)", 1688, 780, "village")
}

print(try renderer("mode = msaa\nrender_scale = 0.7").walk(frames: 900, width: 844, height: 390))
