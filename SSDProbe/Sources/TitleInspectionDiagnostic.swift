import Foundation

enum TitleInspectionDiagnostic {
    private typealias Inspect = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleInspection>) -> Int32

    private struct Manifest: Decodable {
        let schemaVersion, abiVersion: UInt32
        let identity, upstreamRevision: String
        let initializationEnabled, tls: Bool
        let imageBytes: UInt64
        let relocationCount, importCount, importsBound, functionCount, codeExportCount, exceptionBytes: UInt32
        let importStatuses: [String: UInt32]
    }

    private enum ManifestError: Error { case invalid }

    static func run() -> [String] {
        EmbeddedARM64Library.measure { lines in
            var manifest: Manifest?
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityTitleInspection.framework/MetalCityTitleInspection",
                missing: "Package the local title inspection framework before signing.",
                lines: &lines,
                validate: { library, log in
                    let url = library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json")
                    let file = try FileHandle(forReadingFrom: url)
                    defer { try? file.close() }
                    let data = try file.read(upToCount: 32769) ?? Data()
                    guard data.count <= 32768 else { throw ManifestError.invalid }
                    let value = try JSONDecoder().decode(Manifest.self, from: data)
                    guard value.schemaVersion == 1, value.abiVersion == 1, !value.initializationEnabled,
                          value.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
                          value.identity.utf8.count == 64,
                          value.identity.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }),
                          (1...8_388_608).contains(value.imageBytes), value.importsBound == 0,
                          value.importStatuses.values.reduce(UInt64(0), { $0 + UInt64($1) }) == UInt64(value.importCount)
                    else { throw ManifestError.invalid }
                    manifest = value
                    log.append("Inspection manifest ABI 1 PASS")
                }
            ) { handle, log in
                guard let manifest, let entry = EmbeddedARM64Library.symbol(
                    "metalcity_inspect_title", in: handle, lines: &log
                ) else { return }
                let inspect = unsafeBitCast(entry, to: Inspect.self)
                var report = MetalCityTitleInspection()
                let before = MemorySnapshot.current()
                let status = manifest.identity.withCString { inspect($0, &report) }
                let after = MemorySnapshot.current()
                log.append("Inspection status \(status)")
                log.append("Image registration \(report.registered)/1, \(report.imageBytes)/\(manifest.imageBytes) backing bytes, \(report.registrationNs) ns")
                log.append("DIR64 verification \(report.relocations)/\(manifest.relocationCount), \(report.relocationNs) ns")
                log.append("Import inspection \(report.imports)/\(manifest.importCount), \(report.importNs) ns")
                log.append("Actual import bindings \(report.bound)/\(manifest.importCount)")
                for (category, count) in manifest.importStatuses.sorted(by: { $0.key < $1.key }) {
                    log.append("Static import classification \(category) \(count)")
                }
                log.append("Function mapping \(report.functions)/\(manifest.functionCount), code exports \(report.exportsMapped)/\(manifest.codeExportCount), \(report.mappingNs) ns")
                log.append("Initialization disabled. TLS directory \(manifest.tls), exception metadata \(manifest.exceptionBytes) bytes")
                log.append("Cleanup \(report.liveAllocations) live runtime allocations, 0 guest handles acquired")
                let footprint = [before.footprintBytes, after.footprintBytes].compactMap { $0 }.max()
                let headroom = min(before.availableBytes, after.availableBytes)
                log.append("Before/after sample extrema \(RDNA2CompilerDiagnostic.format(footprint)) footprint, \(RDNA2CompilerDiagnostic.format(headroom)) minimum headroom")
            }
        }
    }
}
