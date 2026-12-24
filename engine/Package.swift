// swift-tools-version:5.10
// The engine built for the macOS host, for off-screen tests. The iOS app
// compiles the same sources through app/project.yml.
import PackageDescription

let core = "\(Context.packageDirectory)/../core/ffi/target/aarch64-apple-darwin/release"

let package = Package(
    name: "NoolumeEngine",
    platforms: [.macOS(.v13)],
    targets: [
        .systemLibrary(name: "CNoolumeCore"),
        .target(name: "NoolumeEngine", dependencies: ["CNoolumeCore"],
                linkerSettings: [.unsafeFlags(["-L", core]), .linkedLibrary("noolume_core_ffi")]),
        .executableTarget(name: "noolume-render", dependencies: ["NoolumeEngine"]),
        .executableTarget(name: "noolume-probe", dependencies: ["NoolumeEngine"]),
        .testTarget(name: "NoolumeEngineTests", dependencies: ["NoolumeEngine"]),
    ]
)
