import Foundation

enum BareMetalAOTDiagnostic {
    private typealias Version = @convention(c) () -> UInt32
    private typealias Execute = @convention(c) (UInt32, UInt32, UnsafeMutablePointer<UInt32>?) -> Int32
    private static let expectedABI: UInt32 = 1
    private static let fixture = "metalcity-pe-x64-loop-v1"
    private static let revision = "e704259a1e9da89fb20d0daf8e182c8268bab8b3"

    private struct Manifest: Decodable {
        let fixture: String
        let abiVersion: UInt32
        let upstreamRevision: String
        let host: String
        let guestSHA256: String
        let librarySHA256: String
        let libraryBytes: Int
        let generatedSourceBytes: Int
        let guestImageBytes: Int
        let guestStackBytes: Int
        let cpuStateBytes: Int
    }

    static func run() -> [String] {
        EmbeddedARM64Library.measure { lines in
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityAOT.framework/MetalCityAOT",
                missing: "Package the BareMetalVI AOT framework into the IPA before signing.",
                lines: &lines,
                validate: { library, log in try validateManifest(beside: library, lines: &log) }
            ) { handle, log in
                guard let versionSymbol = EmbeddedARM64Library.symbol("metalcity_aot_abi_version", in: handle, lines: &log) else {
                    return
                }
                let version = unsafeBitCast(versionSymbol, to: Version.self)()
                guard version == expectedABI else {
                    log.append("AOT ABI: FAIL, expected \(expectedABI), got \(version)")
                    return
                }
                log.append("AOT ABI: PASS, v\(version)")
                guard let entry = EmbeddedARM64Library.symbol("metalcity_aot_run", in: handle, lines: &log) else {
                    return
                }
                let execute = unsafeBitCast(entry, to: Execute.self)
                validateOutput(execute, lines: &log)
            }
        }
    }

    private static func validateManifest(beside library: URL, lines: inout [String]) throws {
        let url = library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json")
        let file = try FileHandle(forReadingFrom: url)
        defer { try? file.close() }
        let data = try file.read(upToCount: 32769) ?? Data()
        guard !data.isEmpty, data.count <= 32768 else { throw ManifestError.invalid }
        let manifest = try JSONDecoder().decode(Manifest.self, from: data)
        guard manifest.fixture == fixture, manifest.upstreamRevision == revision, manifest.host == "win32",
              manifest.abiVersion == expectedABI, isSHA256(manifest.guestSHA256), isSHA256(manifest.librarySHA256),
              (1...65536).contains(manifest.guestImageBytes), manifest.guestStackBytes == 512,
              manifest.cpuStateBytes == 656, manifest.libraryBytes > 0, manifest.generatedSourceBytes > 0 else {
            throw ManifestError.invalid
        }
        lines.append("Fixture: \(manifest.fixture), BareMetalVI-iOS \(manifest.upstreamRevision)")
        lines.append("Original x86-64 PE SHA-256: \(manifest.guestSHA256)")
        lines.append("Unsigned ARM64 module: \(manifest.libraryBytes) bytes, SHA-256 \(manifest.librarySHA256)")
        lines.append("Generated C/headers: \(manifest.generatedSourceBytes) bytes, provenance JSON: \(data.count) bytes")
        lines.append("Guest image address anchor: \(manifest.guestImageBytes) bytes, guest stack: \(manifest.guestStackBytes) bytes, CPU state: \(manifest.cpuStateBytes) bytes")
    }

    private static func isSHA256(_ value: String) -> Bool {
        value.utf8.count == 64 && value.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    private static func validateOutput(_ execute: Execute, lines: inout [String]) {
        // Independent expected values from the original PE and arithmetic reference on Windows.
        let cases: [(seed: UInt32, count: UInt32, expected: UInt32)] = [
            (0, 0, 7), (1, 1, 268), (7, 2, 292), (42, 3, 145),
            (.max, 4, 16), (0x80000000, 32, 2147485767),
        ]
        let started = ContinuousClock.now
        var matches = 0
        for test in cases {
            var actual: UInt32 = 0
            let status = execute(test.seed, test.count, &actual)
            if status != 0 {
                let reasons = [1: "invalid input", 2: "bridge busy", 3: "image or entry mismatch",
                               4: "guest runtime trap", 5: "stack guard, stack pointer or register check"]
                lines.append("AOT runtime error for seed \(test.seed), count \(test.count): \(reasons[Int(status)] ?? "unknown"), status \(status)")
                break
            }
            lines.append("Guest seed \(test.seed), count \(test.count), expected \(test.expected), actual \(actual)")
            if actual == test.expected { matches += 1 }
        }
        lines.append("AOT execution elapsed: \(EmbeddedARM64Library.elapsed(since: started))")
        lines.append("AOT output validation: \(matches == cases.count ? "PASS" : "FAIL"), \(matches)/\(cases.count)")
    }

    private enum ManifestError: LocalizedError {
        case invalid

        var errorDescription: String? { "Unexpected fixture, provenance or runtime ABI metadata." }
    }
}
