import Foundation

enum AOTRuntimeDiagnostic {
    private typealias Version = @convention(c) () -> UInt32
    private typealias Execute = @convention(c) (UInt32, UInt32, UnsafeMutablePointer<MetalCityAOTRuntimeReport>?) -> Int32
    private static let abi: UInt32 = 2
    private static let path = "Frameworks/MetalCityAOTRuntime.framework/MetalCityAOTRuntime"

    private struct Manifest: Decodable {
        let fixture: String
        let abiVersion: UInt32
        let upstreamRevision: String
        let host: String
        let guestSHA256: String
        let librarySHA256: String
        let libraryBytes: Int
        let guestImageBytes: UInt32
        let guestStackBytes: Int
        let cpuStateBytes: Int
        let reportBytes: Int
        let layout: [String: UInt64]
    }

    static func run() -> [String] {
        EmbeddedARM64Library.measure { lines in
            var provenance: Manifest?
            EmbeddedARM64Library.withLibrary(
                path: path,
                missing: "Package the AOT runtime framework into the IPA before signing.",
                lines: &lines,
                validate: { library, log in
                    let manifest = try readManifest(beside: library)
                    provenance = manifest
                    log.append("Provenance: PASS, \(manifest.fixture), BareMetalVI-iOS \(manifest.upstreamRevision)")
                    log.append("Original x86-64 PE SHA-256: \(manifest.guestSHA256)")
                    log.append("Unsigned ARM64 runtime: \(manifest.libraryBytes) bytes, SHA-256 \(manifest.librarySHA256)")
                }
            ) { handle, log in
                guard let manifest = provenance,
                      let symbol = EmbeddedARM64Library.symbol("metalcity_aot_runtime_version", in: handle, lines: &log)
                else { return }
                let version = unsafeBitCast(symbol, to: Version.self)()
                log.append("Runtime ABI: \(result(version == abi)), expected \(abi), actual \(version)")
                guard version == abi,
                      let entry = EmbeddedARM64Library.symbol("metalcity_aot_runtime_run", in: handle, lines: &log)
                else { return }
                validateCases(unsafeBitCast(entry, to: Execute.self), manifest: manifest, lines: &log)
            }
        }
    }

    private static func readManifest(beside library: URL) throws -> Manifest {
        let file = try FileHandle(forReadingFrom: library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json"))
        defer { try? file.close() }
        let data = try file.read(upToCount: 32769) ?? Data()
        guard !data.isEmpty, data.count <= 32768 else { throw ManifestError.invalid }
        let manifest = try JSONDecoder().decode(Manifest.self, from: data)
        guard manifest.fixture == "metalcity-pe-x64-runtime-v2", manifest.abiVersion == abi, manifest.host == "win32",
              manifest.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
              isSHA256(manifest.guestSHA256), isSHA256(manifest.librarySHA256), manifest.libraryBytes > 0,
              (1...65536).contains(manifest.guestImageBytes), manifest.guestStackBytes == 512,
              manifest.cpuStateBytes == 656, manifest.reportBytes == MemoryLayout<MetalCityAOTRuntimeReport>.size,
              manifest.reportBytes == 48,
              ["FIRST_RVA", "SECOND_RVA", "IAT_RVA", "DATA_RVA"].allSatisfy({
                  (1..<UInt64(manifest.guestImageBytes)).contains(manifest.layout[$0] ?? 0)
              })
        else { throw ManifestError.invalid }
        return manifest
    }

    private static func validateCases(_ run: Execute, manifest: Manifest, lines: inout [String]) {
        let started = ContinuousClock.now
        let cases: [(name: String, mode: UInt32, status: Int32, expected: UInt32, target: UInt64)] = [
            ("Relocated initialized data", 0, 0, 48, 0),
            ("Indirect guest target A", 1, 0, 67, manifest.layout["FIRST_RVA"] ?? 0),
            ("Indirect guest target B", 2, 0, 151, manifest.layout["SECOND_RVA"] ?? 0),
            ("Unknown in-image target rejected", 3, 4, 0, (manifest.layout["DATA_RVA"] ?? 0) + 24),
            ("Out-of-image target rejected", 4, 4, 0, 0),
            ("Typed import", 5, 0, 427, manifest.layout["IAT_RVA"] ?? 0),
            ("Missing import rejected", 6, 5, 0, manifest.layout["IAT_RVA"] ?? 0),
            ("Unsupported import signature rejected", 7, 6, 0, manifest.layout["IAT_RVA"] ?? 0),
        ]
        var matches = 0
        for test in cases {
            var report = MetalCityAOTRuntimeReport()
            let status = run(7, test.mode, &report)
            let mapped = report.mapped == 1 && report.imageBytes == manifest.guestImageBytes
            let relocated = mapped && report.relocationCount == 3 && report.relocationDelta != 0
            if test.mode == 0 {
                lines.append("Guest image mapping: \(result(mapped)), \(report.imageBytes) bytes")
                lines.append("Guest allocation: \(report.imageBytes) image bytes, \(manifest.guestStackBytes) stack bytes, \(manifest.cpuStateBytes) CPU state bytes")
                lines.append("Runtime metadata: \(report.runtimeMetadataBytes) bytes, \(manifest.reportBytes)-byte result ABI")
                lines.append("PE DIR64 relocations: \(result(relocated)), count \(report.relocationCount) (expected 3), delta \(report.relocationDelta) bytes")
            }
            let importOK = test.mode == 5
                ? (report.importCalls == 1 && report.importArgument == 48 && report.importReturn == 257)
                : report.importCalls == 0
            let passed = relocated && status == test.status && report.output == test.expected &&
                report.dispatchCount == (test.mode == 0 ? 0 : 1) && UInt64(report.targetRVA) == test.target && importOK
            if passed { matches += 1 }
            lines.append("\(test.name): \(result(passed)), status expected \(test.status) actual \(status), output expected \(test.expected) actual \(report.output), target RVA expected \(test.target) actual \(report.targetRVA), dispatches \(report.dispatchCount)")
            if test.mode == 5 {
                lines.append("Win64 ECX/EAX and return continuation: \(result(passed)), argument expected 48 actual \(report.importArgument), return expected 257 actual \(report.importReturn), calls \(report.importCalls)")
            }
        }
        lines.append("Runtime execution elapsed: \(EmbeddedARM64Library.elapsed(since: started))")
        lines.append("Runtime output validation: \(result(matches == cases.count)), \(matches)/\(cases.count)")
    }

    private static func result(_ passed: Bool) -> String { passed ? "PASS" : "FAIL" }

    private static func isSHA256(_ value: String) -> Bool {
        value.utf8.count == 64 && value.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    private enum ManifestError: LocalizedError {
        case invalid

        var errorDescription: String? { "Unexpected runtime fixture, provenance or ABI metadata." }
    }
}
