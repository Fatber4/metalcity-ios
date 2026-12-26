import Foundation

enum UpstreamRuntimeDiagnostic {
    private typealias Version = @convention(c) () -> UInt32
    private typealias Run = @convention(c) (UnsafeMutablePointer<MetalCityUpstreamReport>?) -> Int32

    private struct Manifest: Decodable {
        let fixture: String
        let abiVersion: UInt32
        let upstreamRevision: String
        let host: String
        let nativeExpected: [UInt32]
    }

    private enum EvidenceError: Error { case invalid }

    static func run() -> [String] {
        EmbeddedARM64Library.measure { lines in
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityUpstreamRuntime.framework/MetalCityUpstreamRuntime",
                missing: "Package the synthetic upstream runtime framework before signing.",
                lines: &lines,
                validate: { library, log in
                    let url = library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json")
                    let file = try FileHandle(forReadingFrom: url)
                    defer { try? file.close() }
                    let bytes = try file.read(upToCount: 32769) ?? Data()
                    guard bytes.count <= 32768 else { throw EvidenceError.invalid }
                    let manifest = try JSONDecoder().decode(Manifest.self, from: bytes)
                    guard manifest.fixture == "metalcity-upstream-runtime-v1", manifest.abiVersion == 1,
                          manifest.host == "win32", manifest.nativeExpected == [167, 177],
                          manifest.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3"
                    else { throw EvidenceError.invalid }
                    log.append("Pinned upstream provenance PASS")
                }
            ) { handle, log in
                guard let version = EmbeddedARM64Library.symbol("metalcity_upstream_runtime_version", in: handle, lines: &log),
                      let entry = EmbeddedARM64Library.symbol("metalcity_upstream_runtime_run", in: handle, lines: &log)
                else { return }
                let abi = unsafeBitCast(version, to: Version.self)()
                log.append("Upstream runtime diagnostic ABI \(abi)")
                guard abi == 1 else { return }
                let execute = unsafeBitCast(entry, to: Run.self)
                let started = ContinuousClock.now
                for pass in 1...2 {
                    var report = MetalCityUpstreamReport()
                    let status = execute(&report)
                    log.append("Run \(pass) status \(status), \(report.registered) images, \(report.relocations) DIR64, \(report.imports) imports")
                    log.append("Image ranges 0x\(String(report.gameBase, radix: 16)) + \(report.gameBytes), 0x\(String(report.engineBase, radix: 16)) + \(report.engineBytes)")
                    for (bit, label) in [(1, "Preferred-base relocation"), (2, "Duplicate and overflowing range rejection"),
                                         (4, "Guest context isolation and import restoration"), (8, "Invalid dispatch targets"),
                                         (16, "Malformed relocation rejection")] {
                        log.append("\(label) \(report.checks & UInt32(bit) != 0 ? "PASS" : "FAIL")")
                    }
                    log.append("Guest outputs \(report.outputs.0), \(report.outputs.1), native expected 167, 177")
                    log.append("Cleanup \(report.liveAllocations) live runtime allocations, \(report.liveHandles) guest handles")
                }
                log.append("Runtime execution elapsed \(EmbeddedARM64Library.elapsed(since: started))")
            }
        }
    }
}
