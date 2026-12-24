import Foundation
import Metal
import NoolumeEngine

// One test per process: an unsupported feature can abort instead of throwing.
if CommandLine.arguments.count < 2 {
    print(Probe.tests.map(\.0).joined(separator: " "))
} else if let device = MTLCreateSystemDefaultDevice() {
    print(Probe.run(CommandLine.arguments[1], on: device))
} else {
    print("PROBE \(CommandLine.arguments[1]) FAIL no Metal device")
    exit(1)
}
