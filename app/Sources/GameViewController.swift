import CNoolumeCore
import MetalKit
import UIKit

/// Milliseconds since the kernel created this process.
private func processAgeMs() -> Double {
    var info = kinfo_proc()
    var size = MemoryLayout<kinfo_proc>.stride
    var name: [Int32] = [CTL_KERN, KERN_PROC, KERN_PROC_PID, getpid()]
    guard sysctl(&name, 4, &info, &size, nil, 0) == 0 else { return -1 }
    let started = info.kp_proc.p_un.__p_starttime
    var now = timeval()
    gettimeofday(&now, nil)
    return Double(now.tv_sec - started.tv_sec) * 1000 + Double(now.tv_usec - started.tv_usec) / 1000
}

/// One full-screen Metal view. A tap shows or hides the measurements.
/// Launch arguments (simulator checks): `-stats` shows them at once,
/// `-probe` prints the GPU capabilities.
final class GameViewController: UIViewController, MTKViewDelegate {
    private var renderer: Renderer?
    private let stats = UILabel()
    private var failure: String?
    private var firstDraw: CFTimeInterval?
    private var lastDraw: CFTimeInterval = 0
    private var lastRefresh: CFTimeInterval = 0
    private var frameMs: [Float] = []
    private var gpuMs = 0.0
    private var startupMs = 0.0
    private var presented = false
    private var logged = false

    override var prefersStatusBarHidden: Bool { true }
    override var prefersHomeIndicatorAutoHidden: Bool { true }

    override func loadView() {
        let view = MTKView(frame: UIScreen.main.bounds, device: MTLCreateSystemDefaultDevice())
        view.colorPixelFormat = Renderer.colorFormat
        view.preferredFramesPerSecond = 60
        view.delegate = self
        self.view = view
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        do {
            guard let device = (view as? MTKView)?.device, let library = device.makeDefaultLibrary()
            else { throw EngineError("Metal indisponible") }
            renderer = try Renderer(device: device, library: library)
        } catch {
            failure = "\(error)"
        }

        stats.numberOfLines = 0
        stats.font = .monospacedSystemFont(ofSize: 13, weight: .medium)
        stats.textColor = .white
        stats.backgroundColor = UIColor(white: 0, alpha: 0.55)
        stats.translatesAutoresizingMaskIntoConstraints = false
        let arguments = ProcessInfo.processInfo.arguments
        stats.isHidden = !arguments.contains("-stats") && failure == nil
        stats.text = failure
        view.addSubview(stats)
        NSLayoutConstraint.activate([
            stats.leadingAnchor.constraint(equalTo: view.safeAreaLayoutGuide.leadingAnchor, constant: 8),
            stats.topAnchor.constraint(equalTo: view.safeAreaLayoutGuide.topAnchor, constant: 8),
        ])
        view.addGestureRecognizer(UITapGestureRecognizer(target: self, action: #selector(toggleStats)))

        if arguments.contains("-probe"), let device = (view as? MTKView)?.device {
            DispatchQueue.main.asyncAfter(deadline: .now() + 4) {
                for (name, _) in Probe.tests {
                    print("PROBE \(name) start")
                    print(Probe.run(name, on: device))
                    fflush(stdout)
                }
            }
        }
    }

    @objc private func toggleStats() {
        stats.isHidden.toggle()
    }

    func mtkView(_ view: MTKView, drawableSizeWillChange size: CGSize) {}

    func draw(in view: MTKView) {
        guard let renderer, let drawable = view.currentDrawable, let commands = renderer.makeCommandBuffer() else { return }
        let now = CACurrentMediaTime()
        if firstDraw == nil { firstDraw = now }
        if lastDraw > 0 {
            frameMs.append(Float((now - lastDraw) * 1000))
            if frameMs.count > 120 { frameMs.removeFirst() }
        }
        lastDraw = now

        renderer.encode(into: commands, target: drawable.texture, time: Float(now - firstDraw!))
        let first = !presented
        presented = true
        #if !targetEnvironment(simulator)
        if first {
            drawable.addPresentedHandler { [weak self] _ in
                let age = processAgeMs()
                DispatchQueue.main.async { self?.startupMs = age }
            }
        }
        #endif
        commands.addCompletedHandler { [weak self] done in
            let gpu = (done.gpuEndTime - done.gpuStartTime) * 1000
            #if targetEnvironment(simulator)
            // No presentation callback in the simulator: first GPU completion instead.
            let age = processAgeMs()
            #endif
            DispatchQueue.main.async {
                self?.gpuMs = gpu
                #if targetEnvironment(simulator)
                if first { self?.startupMs = age }
                #endif
            }
        }
        commands.present(drawable)
        commands.commit()

        if now - lastRefresh > 0.25 {
            lastRefresh = now
            refresh(size: drawable.texture)
        }
    }

    private func refresh(size texture: MTLTexture) {
        var fps: Float = 0
        var worst: Float = 0
        noolume_frame_stats(frameMs, UInt32(frameMs.count), &fps, &worst)
        let thermal: String
        switch ProcessInfo.processInfo.thermalState {
        case .nominal: thermal = "nominal"
        case .fair: thermal = "modéré"
        case .serious: thermal = "élevé"
        case .critical: thermal = "critique"
        @unknown default: thermal = "inconnu"
        }
        let text = String(format: "Noolume 0.4.0\nFPS %.0f (pire %.1f ms)\nGPU %.2f ms\nRendu %d × %d\nÉtat thermique : %@\nDémarrage %.0f ms\nTriangles %d",
                          fps, worst, gpuMs, texture.width, texture.height, thermal, startupMs, renderer?.triangleCount ?? 0)
        stats.text = text
        if !logged, startupMs > 0, frameMs.count >= 100 {
            logged = true
            print("NOOLUME " + text.replacingOccurrences(of: "\n", with: " | "))
            fflush(stdout)
        }
    }
}
