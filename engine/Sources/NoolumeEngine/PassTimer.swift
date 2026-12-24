import Foundation
import Metal

/// GPU time of each pass, from timestamps at the pass boundaries. Apple GPUs of
/// iPhone support it; the virtual GPU of the CI runner does not, so nothing
/// here is proven before a device runs it.
final class PassTimer {
    enum Pass: Int, CaseIterable { case shadowNear, shadowFar, scene, final }
    private static let names = ["ombre proche", "ombre lointaine", "scène", "finale"]
    /// Start of vertex, end of vertex, start of fragment, end of fragment.
    private static let stride = 4

    private let buffers: [MTLCounterSampleBuffer]
    private var used: [Set<Int>]
    private let lock = NSLock()
    private var sums: [String: (Double, Int)] = [:]
    /// Frames read: a shadow pass that was skipped costs them nothing.
    private var frames = 0

    init?(device: MTLDevice, slots: Int) {
        guard device.supportsCounterSampling(.atStageBoundary),
              let set = device.counterSets?.first(where: { $0.name == MTLCommonCounterSet.timestamp.rawValue })
        else { return nil }
        let d = MTLCounterSampleBufferDescriptor()
        d.counterSet = set
        d.storageMode = .shared
        d.sampleCount = Pass.allCases.count * PassTimer.stride
        let made = (0..<slots).compactMap { _ in try? device.makeCounterSampleBuffer(descriptor: d) }
        guard made.count == slots else { return nil }
        buffers = made
        used = Array(repeating: [], count: slots)
    }

    func begin(slot: Int) { used[slot] = [] }

    func attach(_ descriptor: MTLRenderPassDescriptor, _ pass: Pass, slot: Int) {
        guard let a = descriptor.sampleBufferAttachments[0] else { return }
        let first = pass.rawValue * PassTimer.stride
        a.sampleBuffer = buffers[slot]
        a.startOfVertexSampleIndex = first
        a.endOfVertexSampleIndex = first + 1
        a.startOfFragmentSampleIndex = first + 2
        a.endOfFragmentSampleIndex = first + 3
        used[slot].insert(pass.rawValue)
    }

    /// Call from the completion handler of the frame, before its slot is reused.
    func collect(slot: Int, passes: Set<Int>) {
        let count = Pass.allCases.count * PassTimer.stride
        guard let data = try? buffers[slot].resolveCounterRange(0..<count) else { return }
        data.withUnsafeBytes { raw in
            let t = raw.bindMemory(to: MTLCounterResultTimestamp.self)
            func at(_ pass: Pass, _ k: Int) -> UInt64? {
                guard passes.contains(pass.rawValue) else { return nil }
                let v = t[pass.rawValue * PassTimer.stride + k].timestamp
                return v == 0 || v == MTLCounterErrorValue ? nil : v
            }
            // Timestamps of Apple GPUs are in nanoseconds.
            func add(_ name: String, _ from: UInt64?, _ to: UInt64?) {
                guard let from, let to, to >= from, to - from < 1_000_000_000 else { return }
                let old = sums[name] ?? (0, 0)
                sums[name] = (old.0 + Double(to - from) / 1e6, old.1 + 1)
            }
            lock.lock()
            frames += 1
            for pass in Pass.allCases {
                let name = PassTimer.names[pass.rawValue]
                add(name + " (sommets)", at(pass, 0), at(pass, 1))
                add(name + " (pixels)", at(pass, 2), at(pass, 3))
            }
            add("MetalFX et attente", at(.scene, 3), at(.final, 2))
            lock.unlock()
        }
    }

    var slots: [Set<Int>] { used }

    func reset() {
        lock.lock()
        sums = [:]
        frames = 0
        lock.unlock()
    }

    var report: String {
        lock.lock()
        defer { lock.unlock() }
        // Time of the pass when it runs, then how often it ran.
        return sums.keys.sorted().map { k in
            let (total, count) = sums[k]!
            return String(format: "%@ %.2f ms (%d/%d, moyenne %.2f)", k, total / Double(count), count, frames,
                          total / Double(max(frames, 1)))
        }.joined(separator: " · ")
    }
}
