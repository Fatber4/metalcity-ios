import Foundation

enum TitleBoundaryDiagnostic {
    private typealias Execute = @convention(c) (UnsafeMutablePointer<MetalCityBoundaryReport>) -> Int32

    private struct Manifest: Decodable {
        let fixture, upstreamRevision: String
        let abiVersion, windowsPassed, images: UInt32
        let checkedStack: Bool
    }

    private enum ManifestError: Error { case invalid }

    static func run(includeGroup: Bool = false, executable: Data? = nil, folder: URL? = nil) -> [String] {
        var boundaryVerified = false
        var result = EmbeddedARM64Library.measure { lines in
            lines.append("MetalCity controlled DLL initialization v4")
            lines.append("Runtime process \(ProcessInfo.processInfo.processName)")
            let headroom = MemorySnapshot.current().availableBytes
            let budget = RuntimeMemoryBudget.fixture(headroom: headroom, requestedBlocks: 0)
            lines.append("Synthetic execution headroom \(headroom) bytes, reserve \(budget.reserveBytes) bytes")
            if let blocker = budget.blocker {
                lines.append("Synthetic execution blocked. \(blocker.rawValue)")
                return
            }
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityTitleBoundary.framework/MetalCityTitleBoundary",
                missing: "Package the synthetic execution boundary framework before signing.",
                lines: &lines,
                validate: { library, log in
                    let url = library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json")
                    let file = try FileHandle(forReadingFrom: url)
                    defer { try? file.close() }
                    let data = try file.read(upToCount: 8193) ?? Data()
                    guard data.count <= 8192 else { throw ManifestError.invalid }
                    let value = try JSONDecoder().decode(Manifest.self, from: data)
                    guard value.fixture == "metalcity-lifted-execution-boundary-v2",
                          value.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
                          value.abiVersion == 2, value.windowsPassed == 9, value.images == 2, value.checkedStack
                    else { throw ManifestError.invalid }
                    log.append("Synthetic execution boundary provenance PASS, \(value.images) images, checked callback stack")
                }
            ) { handle, log in
                guard let entry = EmbeddedARM64Library.symbol(
                    "metalcity_title_boundary_run_v2", in: handle, lines: &log
                ) else { return }
                let execute = unsafeBitCast(entry, to: Execute.self)
                var report = MetalCityBoundaryReport()
                let started = ContinuousClock.now
                let status = execute(&report)
                let cases: [(String, MetalCityBoundaryCase, UInt32, UInt32, UInt32)] = [
                    ("Direct call", report.returned, 1, 41, 0),
                    ("Lifted loop", report.loop, 2, 0, 0),
                    ("Invalid indirect target", report.invalidTarget, 3, 0, 0),
                    ("Guest TerminateProcess", report.terminateProcess, 4, 42, 2),
                    ("Guest abort", report.abortCall, 5, 3, 1),
                    ("Guest terminate", report.terminateCall, 6, 3, 1),
                    ("Nested host import and loop", report.nestedLoop, 2, 0, 1),
                    ("Cross-module illegal instruction trap", report.runtimeTrap, 7, 1, 0),
                    ("Repeat direct call", report.repeated, 1, 41, 0),
                ]
                var passed: UInt32 = 0
                for (name, value, outcome, expected, imports) in cases {
                    let ok = value.outcome == outcome && value.status == expected &&
                        value.imports == imports && value.checks > 0 &&
                        (outcome != 2 || value.checks == 256)
                    if ok { passed += 1 }
                    log.append("\(name) \(ok ? "PASS" : "FAIL"), outcome \(value.outcome), status \(value.status), checks \(value.checks), imports \(value.imports)")
                }
                let ok = status == 0 && passed == UInt32(cases.count) && report.passed == passed &&
                    report.liveAllocations == 0 && report.liveHandles == 0 && report.reserved == 0
                boundaryVerified = ok
                log.append("Synthetic ARM64 execution boundary \(ok ? "PASS" : "FAIL"), \(passed)/\(cases.count), status \(status), \(EmbeddedARM64Library.elapsed(since: started))")
                log.append("Synthetic cleanup \(ok ? "PASS" : "CHECK"), \(report.liveAllocations) live allocations, \(report.liveHandles) live handles")
            }
        }
        result.append(contentsOf: TitleInspectionDiagnostic.run(checkInitialization: true, allowAttach: boundaryVerified,
                                                                 includeGroup: includeGroup, executable: executable,
                                                                 folder: folder))
        return result
    }
}
