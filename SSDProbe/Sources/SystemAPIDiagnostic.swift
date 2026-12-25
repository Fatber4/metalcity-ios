import Foundation

enum SystemAPIDiagnostic {
    private typealias Version = @convention(c) () -> UInt32
    private typealias Run = @convention(c) (UnsafeMutablePointer<MetalCitySystemReport>?) -> Int32

    static func run() -> [String] {
        EmbeddedARM64Library.measure { lines in
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCitySystemProbe.framework/MetalCitySystemProbe",
                missing: "Package the synthetic system API framework before signing.",
                lines: &lines,
                validate: { library, log in
                    let url = library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json")
                    let file = try FileHandle(forReadingFrom: url)
                    defer { try? file.close() }
                    let data = try file.read(upToCount: 32769) ?? Data()
                    guard data.count <= 32768,
                          let manifest = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                          manifest["fixture"] as? String == "metalcity-system-test-v1",
                          manifest["abiVersion"] as? Int == 1,
                          manifest["host"] as? String == "win32",
                          manifest["upstreamRevision"] as? String == "e704259a1e9da89fb20d0daf8e182c8268bab8b3"
                    else { throw CocoaError(.fileReadCorruptFile) }
                    log.append("System probe provenance: PASS, metalcity-system-test-v1")
                }
            ) { handle, log in
                guard let version = EmbeddedARM64Library.symbol("metalcity_system_probe_version", in: handle, lines: &log),
                      let entry = EmbeddedARM64Library.symbol("metalcity_system_probe_run", in: handle, lines: &log)
                else { return }
                let abi = unsafeBitCast(version, to: Version.self)()
                log.append("System ABI: \(abi == 1 ? "PASS" : "FAIL"), version \(abi)")
                guard abi == 1 else { return }
                var report = MetalCitySystemReport()
                let start = ContinuousClock.now
                let status = unsafeBitCast(entry, to: Run.self)(&report)
                log.append("Import metalcity_system.dll!metalcity_system_call: \(status == 0 ? "PASS" : "FAIL"), calls \(report.calls)")
                log.append("Allocations: \(report.allocated), released \(report.released), live \(report.liveAllocations)")
                log.append("Handles opened \(report.opened), closed \(report.closed), live \(report.liveHandles)")
                log.append("Bytes read \(report.readBytes), copied \(report.copiedBytes)")
                log.append("Checksum: expected 394, actual \(report.checksum)")
                let passed = status == 0 && report.negativePasses == 11 && report.checksum == 394 && report.calls == 10 &&
                    report.allocated == 2 && report.released == 2 && report.opened == 1 && report.closed == 1 &&
                    report.readBytes == 8 && report.copiedBytes == 8 && report.liveAllocations == 0 && report.liveHandles == 0
                log.append("Guest system sequence: \(passed ? "PASS" : "FAIL"), status \(status)")
                log.append("Host service rejection checks: \(report.negativePasses == 11 ? "PASS" : "FAIL"), \(report.negativePasses)/11")
                log.append("Runtime execution elapsed: \(EmbeddedARM64Library.elapsed(since: start))")
            }
        }
    }
}
