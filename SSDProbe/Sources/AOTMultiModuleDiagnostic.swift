import Foundation

enum AOTMultiModuleDiagnostic {
    private typealias Version = @convention(c) () -> UInt32
    private typealias Execute = @convention(c) (UInt32, UInt32, UnsafeMutablePointer<MetalCityAOTMultiModuleReport>?) -> Int32

    private struct Manifest: Decodable {
        struct Module: Decodable {
            let module: String
            let export: String
            let exportRVA: UInt64
            let preferredBase: UInt64
            let imageBytes: UInt32
            let peSHA256: String
        }

        let fixture: String
        let abiVersion: UInt32
        let upstreamRevision: String
        let host: String
        let librarySHA256: String
        let libraryBytes: Int
        let reportBytes: Int
        let modules: [Module]
    }

    static func run() -> [String] {
        EmbeddedARM64Library.measure { lines in
            var manifest: Manifest?
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityAOTMultiModule.framework/MetalCityAOTMultiModule",
                missing: "Package the multi-module AOT framework into the IPA before signing.",
                lines: &lines,
                validate: { library, log in
                    let metadata = try readManifest(beside: library)
                    manifest = metadata
                    log.append("Provenance: PASS, \(metadata.fixture), BareMetalVI-iOS \(metadata.upstreamRevision)")
                    for module in metadata.modules {
                        log.append("\(module.module) PE SHA-256: \(module.peSHA256)")
                    }
                    log.append("Unsigned ARM64 framework: \(metadata.libraryBytes) bytes, SHA-256 \(metadata.librarySHA256)")
                }
            ) { handle, log in
                guard let manifest,
                      let symbol = EmbeddedARM64Library.symbol("metalcity_aot_multimodule_version", in: handle, lines: &log)
                else { return }
                let version = unsafeBitCast(symbol, to: Version.self)()
                log.append("Multi-module ABI: \(result(version == 3)), expected 3, actual \(version)")
                guard version == 3,
                      let entry = EmbeddedARM64Library.symbol("metalcity_aot_multimodule_run", in: handle, lines: &log)
                else { return }
                validate(unsafeBitCast(entry, to: Execute.self), manifest: manifest, lines: &log)
            }
        }
    }

    private static func readManifest(beside library: URL) throws -> Manifest {
        let file = try FileHandle(forReadingFrom: library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json"))
        defer { try? file.close() }
        let data = try file.read(upToCount: 32769) ?? Data()
        guard !data.isEmpty, data.count <= 32768 else { throw ManifestError.invalid }
        let manifest = try JSONDecoder().decode(Manifest.self, from: data)
        guard manifest.fixture == "metalcity-pe-x64-multimodule-v3",
              manifest.abiVersion == 3, manifest.host == "win32",
              manifest.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
              isSHA256(manifest.librarySHA256), manifest.libraryBytes > 0,
              manifest.reportBytes == 88, manifest.reportBytes == MemoryLayout<MetalCityAOTMultiModuleReport>.size,
              manifest.modules.map(\.module) == ["game.exe", "engine.dll"],
              manifest.modules.map(\.export) == ["game_run", "engine_transform"],
              manifest.modules.allSatisfy({
                  isSHA256($0.peSHA256) && (1...65536).contains($0.imageBytes) &&
                      $0.exportRVA > 0 && $0.exportRVA < UInt64($0.imageBytes) && $0.preferredBase <= UInt64(Int64.max)
              })
        else { throw ManifestError.invalid }
        return manifest
    }

    private static func validate(_ run: Execute, manifest: Manifest, lines: inout [String]) {
        let started = ContinuousClock.now
        let game = manifest.modules[0]
        let engine = manifest.modules[1]
        var report = MetalCityAOTMultiModuleReport()
        let status = run(7, 0, &report)
        let registered = report.registered == 2
        let mapped = report.gameBase == 0x10000000 && report.engineBase == 0x20000000 &&
            report.gameBytes == game.imageBytes && report.engineBytes == engine.imageBytes
        let relocated = mapped && report.gameRelocations == 1 && report.engineRelocations == 1 &&
            report.gameDelta == Int64(report.gameBase) - Int64(game.preferredBase) &&
            report.engineDelta == Int64(report.engineBase) - Int64(engine.preferredBase) &&
            report.gameDelta != 0 && report.engineDelta != 0
        let resolved = mapped && report.exportAddress == report.engineBase + engine.exportRVA
        let executed = status == 0 && report.calls == 2 && report.returns == 2
        let ownedData = executed && report.engineReads == 2
        let output = executed && report.firstReturn == 38 && report.secondReturn == 131 && report.output == 167
        lines.append("Module registration: \(result(registered)), expected 2, actual \(report.registered)")
        lines.append("Distinct guest mappings: \(result(mapped)), game.exe \(hex(report.gameBase)), engine.dll \(hex(report.engineBase))")
        lines.append("Guest allocation: \(report.gameBytes) + \(report.engineBytes) image bytes, 512 stack bytes, 656 CPU state bytes")
        lines.append("Runtime metadata: \(report.runtimeBytes) bytes, 88-byte result ABI")
        lines.append("DIR64 relocations: \(result(relocated)), game count \(report.gameRelocations) delta \(report.gameDelta), engine count \(report.engineRelocations) delta \(report.engineDelta)")
        lines.append("Named import engine.dll!engine_transform: \(result(resolved)), guest export \(hex(report.exportAddress))")
        lines.append("Cross-module call and return: \(result(executed)), status \(status), calls \(report.calls), returns \(report.returns)")
        lines.append("DLL-owned data accesses: \(result(ownedData)), expected 2, actual \(report.engineReads)")
        lines.append("Guest outputs: \(result(output)), expected 38, 131, 167, actual \(report.firstReturn), \(report.secondReturn), \(report.output)")
        let negatives: [(name: String, status: Int32)] = [
            ("Missing DLL", 4), ("Missing export", 5), ("Module ABI mismatch", 6), ("Invalid guest target", 7),
            ("Overlapping mappings", 7), ("Duplicate normalized module name", 8), ("Malformed relocation", 3),
            ("Unsupported import signature", 9), ("Overflowing guest address range", 7),
        ]
        var passed = (registered && mapped && relocated && resolved && ownedData && output) ? 1 : 0
        for (index, test) in negatives.enumerated() {
            var rejected = MetalCityAOTMultiModuleReport()
            let actual = run(7, UInt32(index + 1), &rejected)
            let ok = actual == test.status && rejected.calls == 0 && rejected.returns == 0 &&
                rejected.output == 0 && rejected.engineReads == 0
            if ok { passed += 1 }
            lines.append("\(test.name) rejection: \(result(ok)), status expected \(test.status) actual \(actual)")
        }
        lines.append("Multi-module execution elapsed: \(EmbeddedARM64Library.elapsed(since: started))")
        lines.append("Multi-module validation: \(result(passed == 10)), \(passed)/10")
    }

    private static func hex(_ address: UInt64) -> String { "0x" + String(address, radix: 16) }
    private static func result(_ passed: Bool) -> String { passed ? "PASS" : "FAIL" }

    private static func isSHA256(_ value: String) -> Bool {
        value.utf8.count == 64 && value.utf8.allSatisfy { (48...57).contains($0) || (97...102).contains($0) }
    }

    private enum ManifestError: LocalizedError {
        case invalid

        var errorDescription: String? { "Unexpected multi-module fixture, provenance or ABI metadata." }
    }
}
