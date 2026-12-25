import Foundation
import os

/// Milliseconds since the kernel created this process.
func processAgeMs() -> Double {
    var info = kinfo_proc()
    var size = MemoryLayout<kinfo_proc>.stride
    var name: [Int32] = [CTL_KERN, KERN_PROC, KERN_PROC_PID, getpid()]
    guard sysctl(&name, 4, &info, &size, nil, 0) == 0 else { return -1 }
    let started = info.kp_proc.p_un.__p_starttime
    var now = timeval()
    gettimeofday(&now, nil)
    return Double(now.tv_sec - started.tv_sec) * 1000 + Double(now.tv_usec - started.tv_usec) / 1000
}

/// Files of the app, visible in the Files app: settings, journal, reports.
final class Journal {
    static let shared = Journal()

    let folder = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
    private(set) var phases: [(String, Double)] = []
    private let queue = DispatchQueue(label: "noolume.journal", qos: .utility)
    private var handle: FileHandle?

    private init() {
        let url = folder.appendingPathComponent("journal.txt")
        let size = (try? FileManager.default.attributesOfItem(atPath: url.path)[.size] as? Int) ?? 0
        if size > 1_000_000 || !FileManager.default.fileExists(atPath: url.path) {
            FileManager.default.createFile(atPath: url.path, contents: nil)
        }
        handle = try? FileHandle(forWritingTo: url)
        _ = try? handle?.seekToEnd()
        log("--- lancement \(ISO8601DateFormatter().string(from: Date()))")
    }

    func log(_ line: String) {
        queue.async { [handle] in try? handle?.write(contentsOf: Data((line + "\n").utf8)) }
    }

    /// A start-up step, dated from the creation of the process.
    func phase(_ name: String) {
        let age = processAgeMs()
        phases.append((name, age))
        log(String(format: "démarrage : %@ à %.0f ms", name, age))
    }

    /// One line per step: time reached and time spent since the previous one.
    var startupText: String {
        var last = 0.0
        return phases.map { name, at in
            defer { last = at }
            return String(format: "%@ %.0f (+%.0f)", name, at, at - last)
        }.joined(separator: " · ")
    }

    /// Same, on the journal queue: for files nobody reads back at once.
    func writeLater(_ text: String, to name: String) {
        queue.async { self.write(text, to: name) }
    }

    /// Returns once everything queued is on disk: called before the app leaves,
    /// since a suspended app can be killed with its queue still pending.
    func flush() { queue.sync {} }

    func write(_ text: String, to name: String) {
        try? text.write(to: folder.appendingPathComponent(name), atomically: true, encoding: .utf8)
    }

    /// Memory still available to the app, in megabytes.
    static var availableMB: Int { Int(os_proc_available_memory() / 1_048_576) }

    /// Memory the app uses, in megabytes.
    static var footprintMB: Int { Int((vmInfo()?.phys_footprint ?? 0) / 1_048_576) }

    /// Highest footprint since launch: the peak of loading stays visible.
    static var peakMB: Int { Int((vmInfo()?.ledger_phys_footprint_peak ?? 0) / 1_048_576) }

    private static func vmInfo() -> task_vm_info_data_t? {
        var info = task_vm_info_data_t()
        var count = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<natural_t>.size)
        let result = withUnsafeMutablePointer(to: &info) {
            $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) {
                task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), $0, &count)
            }
        }
        return result == KERN_SUCCESS ? info : nil
    }
}
