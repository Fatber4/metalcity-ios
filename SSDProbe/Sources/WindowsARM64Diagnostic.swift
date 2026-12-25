import CryptoKit
import Darwin
import Foundation

enum WindowsARM64Diagnostic {
    private typealias AddFunction = @convention(c) (Int32, Int32) -> Int32
    private static let maximumLibraryBytes = 4 * 1024 * 1024
    private static let embeddedPath = "Frameworks/MetalCityTest.framework/MetalCityTest"

    static func run() -> [String] {
        let started = ContinuousClock.now
        let before = MemorySnapshot.current()
        var lines: [String] = []
        withEmbeddedLibrary(lines: &lines)
        let after = MemorySnapshot.current()
        lines.append("Footprint before/after: \(RDNA2CompilerDiagnostic.format(before.footprintBytes)) / \(RDNA2CompilerDiagnostic.format(after.footprintBytes))")
        lines.append("Process headroom before/after: \(RDNA2CompilerDiagnostic.format(before.availableBytes)) / \(RDNA2CompilerDiagnostic.format(after.availableBytes))")
        lines.append("Diagnostic elapsed: \(elapsed(since: started))")
        return lines
    }

    private static func withEmbeddedLibrary(lines: inout [String]) {
        let library = Bundle.main.bundleURL.appendingPathComponent(embeddedPath)
        lines.append("Library path: \(library.path)")
        guard FileManager.default.fileExists(atPath: library.path) else {
            lines.append("ABSENT: Package the Windows-built test library into the IPA before signing.")
            return
        }
        #if targetEnvironment(simulator)
        lines.append("UNAVAILABLE: The ARM64 device library must run on a physical iPhone.")
        #else
        do {
            let values = try library.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
            guard values.isRegularFile == true, let size = values.fileSize, size > 0, size <= maximumLibraryBytes,
                  library.resolvingSymlinksInPath() == Bundle.main.bundleURL.resolvingSymlinksInPath()
                    .appendingPathComponent(embeddedPath) else {
                lines.append("INVALID: Expected a small regular library at the fixed in-bundle path.")
                return
            }
            let data = try Data(contentsOf: library, options: .mappedIfSafe)
            let digest = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
            lines.append("Installed library: \(data.count) bytes, SHA-256 \(digest)")
        } catch {
            lines.append("INVALID: Could not read the embedded library. \(error.localizedDescription)")
            return
        }

        _ = dlerror()
        let loadStart = ContinuousClock.now
        let handle = library.path.withCString { dlopen($0, RTLD_NOW | RTLD_LOCAL | RTLD_FIRST) }
        guard let handle else {
            lines.append("LOAD FAIL: \(loaderError())")
            return
        }
        defer { dlclose(handle) }
        lines.append("Library load: PASS, \(elapsed(since: loadStart))")

        _ = dlerror()
        let symbol = dlsym(handle, "metalcity_test_add")
        if let message = dlerror() {
            lines.append("SYMBOL FAIL: \(String(cString: message))")
            return
        }
        guard let symbol else {
            lines.append("SYMBOL FAIL: metalcity_test_add returned a null address.")
            return
        }
        lines.append("Symbol resolution: PASS, metalcity_test_add")
        let add = unsafeBitCast(symbol, to: AddFunction.self)
        let cases: [(Int32, Int32, Int32)] = [
            (2, 3, 5), (-40, 2, -38), (0, 0, 0), (Int32.max, -7, Int32.max - 7), (Int32.min, 9, Int32.min + 9),
        ]
        let callStart = ContinuousClock.now
        let actual = cases.map { add($0.0, $0.1) }
        lines.append("Native call elapsed: \(elapsed(since: callStart))")
        var matches = 0
        for ((a, b, expected), observed) in zip(cases, actual) {
            lines.append("add(\(a), \(b)) expected \(expected), actual \(observed)")
            if expected == observed { matches += 1 }
        }
        lines.append("Native output validation: \(matches == cases.count ? "PASS" : "FAIL"), \(matches)/\(cases.count)")
        #endif
    }

    private static func loaderError() -> String {
        dlerror().map { String(cString: $0) } ?? "No dyld error string was provided."
    }

    private static func elapsed(since start: ContinuousClock.Instant) -> String {
        let parts = start.duration(to: .now).components
        return String(format: "%.3f ms", Double(parts.seconds) * 1_000 + Double(parts.attoseconds) / 1e15)
    }
}
