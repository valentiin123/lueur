import Foundation
import Metal

/// Sum of `allocatedSize` by category, each resource counted once. Built only
/// when the panel writes its text, never per frame.
struct MemoryTally {
    private var seen: Set<ObjectIdentifier> = []
    private var parts: [String] = []
    private(set) var listed = 0

    mutating func add(_ name: String, _ resources: [MTLResource?]) {
        var sum = 0
        for case let resource? in resources where seen.insert(ObjectIdentifier(resource)).inserted {
            sum += resource.allocatedSize
        }
        add(name, bytes: sum)
    }

    mutating func add(_ name: String, bytes: Int) {
        listed += bytes
        parts.append("\(name) \(MemoryTally.megabytes(bytes))")
    }

    /// `total` is what the device says; the rest of it has no owner here
    /// (MetalFX internals, driver).
    func report(total: Int) -> String {
        "Metal par poste (Mo) : " + parts.joined(separator: " · ")
            + " · non attribué \(MemoryTally.megabytes(total - listed))"
    }

    private static func megabytes(_ bytes: Int) -> String {
        String(format: "%.1f", Double(bytes) / 1_048_576)
    }
}
