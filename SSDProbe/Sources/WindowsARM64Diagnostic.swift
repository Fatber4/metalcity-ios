import CryptoKit
import Darwin
import Foundation

enum WindowsARM64Diagnostic {
    private typealias AddFunction = @convention(c) (Int32, Int32) -> Int32
    static func run() -> [String] {
        EmbeddedARM64Library.measure { lines in
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityTest.framework/MetalCityTest",
                missing: "Package the Windows-built test library into the IPA before signing.",
                lines: &lines
            ) { handle, log in
                guard let symbol = EmbeddedARM64Library.symbol("metalcity_test_add", in: handle, lines: &log) else {
                    return
                }
                let add = unsafeBitCast(symbol, to: AddFunction.self)
                let cases: [(Int32, Int32, Int32)] = [
                    (2, 3, 5), (-40, 2, -38), (0, 0, 0), (Int32.max, -7, Int32.max - 7), (Int32.min, 9, Int32.min + 9),
                ]
                let callStart = ContinuousClock.now
                let actual = cases.map { add($0.0, $0.1) }
                log.append("Native call elapsed: \(EmbeddedARM64Library.elapsed(since: callStart))")
                var matches = 0
                for ((a, b, expected), observed) in zip(cases, actual) {
                    log.append("add(\(a), \(b)) expected \(expected), actual \(observed)")
                    if expected == observed { matches += 1 }
                }
                log.append("Native output validation: \(matches == cases.count ? "PASS" : "FAIL"), \(matches)/\(cases.count)")
            }
        }
    }
}

enum EmbeddedARM64Library {
    private static let maximumLibraryBytes = 4 * 1024 * 1024

    static func measure(_ operation: (inout [String]) -> Void) -> [String] {
        let started = ContinuousClock.now
        let before = MemorySnapshot.current()
        var lines: [String] = []
        operation(&lines)
        let after = MemorySnapshot.current()
        lines.append("Footprint before/after: \(RDNA2CompilerDiagnostic.format(before.footprintBytes)) / \(RDNA2CompilerDiagnostic.format(after.footprintBytes))")
        lines.append("Process headroom before/after: \(RDNA2CompilerDiagnostic.format(before.availableBytes)) / \(RDNA2CompilerDiagnostic.format(after.availableBytes))")
        lines.append("Diagnostic elapsed: \(elapsed(since: started))")
        return lines
    }

    static func withLibrary(path: String, missing: String, lines: inout [String],
                            maximumBytes: Int = maximumLibraryBytes,
                            validate: (URL, inout [String]) throws -> Void = { _, _ in },
                            use: (UnsafeMutableRawPointer, inout [String]) -> Void) {
        let library = Bundle.main.bundleURL.appendingPathComponent(path)
        lines.append("Library path: \(library.path)")
        guard FileManager.default.fileExists(atPath: library.path) else {
            lines.append("ABSENT: \(missing)")
            return
        }
        #if targetEnvironment(simulator)
        lines.append("UNAVAILABLE: The ARM64 device library must run on a physical iPhone.")
        #else
        do {
            let values = try library.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey])
            guard values.isRegularFile == true, let size = values.fileSize, size > 0, size <= maximumBytes,
                  library.resolvingSymlinksInPath() == Bundle.main.bundleURL.resolvingSymlinksInPath()
                    .appendingPathComponent(path) else {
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
        do {
            try validate(library, &lines)
        } catch {
            lines.append("AOT provenance validation: FAIL, \(error.localizedDescription)")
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
        use(handle, &lines)
        #endif
    }

    static func symbol(_ name: String, in handle: UnsafeMutableRawPointer, lines: inout [String]) -> UnsafeMutableRawPointer? {
        _ = dlerror()
        let symbol = name.withCString { dlsym(handle, $0) }
        if let message = dlerror() {
            lines.append("SYMBOL FAIL (\(name)): \(String(cString: message))")
            return nil
        }
        guard let symbol else {
            lines.append("SYMBOL FAIL: \(name) returned a null address.")
            return nil
        }
        lines.append("Symbol resolution: PASS, \(name)")
        return symbol
    }

    private static func loaderError() -> String {
        dlerror().map { String(cString: $0) } ?? "No dyld error string was provided."
    }

    static func elapsed(since start: ContinuousClock.Instant) -> String {
        let parts = start.duration(to: .now).components
        return String(format: "%.3f ms", Double(parts.seconds) * 1_000 + Double(parts.attoseconds) / 1e15)
    }
}
