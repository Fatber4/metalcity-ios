import Dispatch
import Foundation

enum GuestSSDDiagnostic {
    private typealias Version = @convention(c) () -> UInt32
    private typealias Run = @convention(c) (
        UnsafePointer<MetalCitySSDHost>?, UInt32, UnsafeMutablePointer<MetalCitySSDReport>?
    ) -> Int32

    static func run(folder: URL) -> [String] {
        EmbeddedARM64Library.measure { lines in
            var guestRan = false
            defer {
                if !guestRan { lines.append("Guest SSD I/O: NOT RUN") }
            }
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityGuestSSD.framework/MetalCityGuestSSD",
                missing: "Package the guest SSD framework into the IPA before signing.",
                lines: &lines,
                validate: { library, log in
                    let url = library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json")
                    let file = try FileHandle(forReadingFrom: url)
                    defer { try? file.close() }
                    let data = try file.read(upToCount: 32769) ?? Data()
                    guard data.count <= 32768,
                          let manifest = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                          manifest["fixture"] as? String == "metalcity-guest-ssd-v1",
                          manifest["abiVersion"] as? Int == 1,
                          manifest["host"] as? String == "win32",
                          manifest["upstreamRevision"] as? String == "e704259a1e9da89fb20d0daf8e182c8268bab8b3"
                    else { throw CocoaError(.fileReadCorruptFile) }
                    log.append("Guest SSD framework provenance: PASS")
                }
            ) { library, log in
                guard let version = EmbeddedARM64Library.symbol("metalcity_guest_ssd_version", in: library, lines: &log),
                      let entry = EmbeddedARM64Library.symbol("metalcity_guest_ssd_run", in: library, lines: &log)
                else { return }
                let abi = unsafeBitCast(version, to: Version.self)()
                log.append("Guest SSD ABI: \(abi == 1 ? "PASS" : "FAIL"), version \(abi)")
                guard abi == 1 else { return }
                guard !Task.isCancelled else { log.append("Cancelled before folder access"); return }
                guard folder.startAccessingSecurityScopedResource() else {
                    log.append("Selected folder access: FAIL, iOS denied security scope")
                    return
                }
                log.append("Selected folder access: PASS, \(folder.lastPathComponent)")
                defer {
                    folder.stopAccessingSecurityScopedResource()
                    log.append("Security scope released")
                }
                log.append("The app opens the selected file in place. Verify that the selected location is the external SSD. File providers may materialize their own data.")
                let file = folder.appendingPathComponent("metalcity-ssd-test.bin", isDirectory: false)
                var coordinationError: NSError?
                var fileLog: [String] = []
                var didCallGuest = false
                NSFileCoordinator(filePresenter: nil).coordinate(readingItemAt: file, options: [], error: &coordinationError) { coordinated in
                    guard coordinated.isFileURL, coordinated.standardizedFileURL.path == file.standardizedFileURL.path else {
                        fileLog.append("File coordination: FAIL, provider redirected the selected path")
                        return
                    }
                    guard !Task.isCancelled else { fileLog.append("Cancelled before guest execution"); return }
                    let backend = Backend()
                    let open = folder.withUnsafeFileSystemRepresentation { path in
                        path.map { metalcity_ssd_directory_open(&backend.file, $0) } ?? 9
                    }
                    guard open == 0 else {
                        fileLog.append("Directory open: FAIL, \(statusName(open)), errno \(backend.file.lastError)")
                        return
                    }
                    defer { metalcity_ssd_directory_close(&backend.file) }
                    fileLog.append("Directory open: PASS, read-only")
                    let blocks: UInt32 = MemorySnapshot.current().availableBytes >= 32 * 1024 * 1024 ? 2 : 1
                    var host = backend.callbacks()
                    var report = MetalCitySSDReport()
                    didCallGuest = true
                    let status = unsafeBitCast(entry, to: Run.self)(&host, blocks, &report)
                    appendReport(&report, status: status, blocks: blocks, to: &fileLog)
                    backend.sample()
                    fileLog.append("Sampled peak footprint \(RDNA2CompilerDiagnostic.format(backend.peakFootprint)), minimum process headroom \(RDNA2CompilerDiagnostic.format(backend.minimumHeadroom)), \(backend.samples) samples")
                    if backend.file.lastError != 0 {
                        let error = backend.file.lastError
                        fileLog.append("Last file-system error: errno \(error), \(POSIXErrorCode(rawValue: error).map { POSIXError($0).localizedDescription } ?? "unknown")")
                    }
                }
                guestRan = didCallGuest
                log.append(contentsOf: fileLog)
                if let coordinationError {
                    log.append("File coordination: FAIL, \(coordinationError.domain) \(coordinationError.code), \(coordinationError.localizedDescription)")
                }
            }
        }
    }

    private static let offsets: [UInt64] = [0, 4094, 0, 8192, 12292, 4294967313, 0, .max, 0, 0, 0]
    private static let counts: [UInt32] = [8, 8, 8, 8, 4, 0, 0, 0, 0, 0, 0]
    private static let statuses: [UInt32] = [0, 0, 0, 0, 0, 0, 3, 12, 2, 3, 4]

    static func expectedChecksum(offset: UInt64, count: UInt32) -> UInt32 {
        var sum: UInt32 = 0
        for index in 0..<UInt64(count) {
            let position = offset + index
            let blockTerm: UInt64 = (position >> 12) * 29
            let pattern: UInt64 = position * 13 + blockTerm + 7
            sum += UInt32(UInt8(truncatingIfNeeded: pattern))
        }
        return sum
    }

    private static func appendReport(_ report: inout MetalCitySSDReport, status: Int32,
                                     blocks: UInt32, to log: inout [String]) {
        log.append("Guest open: \(report.opened == 1 ? "PASS" : "FAIL"), size \(report.size) bytes, service status \(statusName(report.terminalStatus))")
        var matches = 0
        var negatives = 0
        for i in 0..<min(Int(report.readCount), Int(MC_SSD_TRACE_COUNT)) {
            let read = metalcity_ssd_read_at(&report, UInt32(i))
            let ms = String(format: "%.3f ms", Double(read.elapsedNs) / 1e6)
            let recognized = offsets.indices.contains(i)
            let good = recognized && read.offset == offsets[i] && read.requested == (i == 6 ? 257 : 8) &&
                read.actual == counts[i] && read.status == statuses[i]
            if i < 6 {
                let expected = expectedChecksum(offset: offsets[i], count: counts[i])
                let computed = i < Int(report.checksumCount)
                let pass = good && computed && read.checksum == expected
                if pass { matches += 1 }
                log.append("Read \(i + 1): \(pass ? "PASS" : "FAIL"), offset \(read.offset), requested \(read.requested), actual \(read.actual), checksum expected \(expected), actual \(computed ? String(read.checksum) : "NOT RUN"), \(statusName(read.status)), \(ms)")
            } else {
                if good { negatives += 1 }
                log.append("Rejection \(i - 5): \(good ? "PASS" : "FAIL"), offset \(read.offset), requested \(read.requested), actual \(read.actual), \(statusName(read.status)), \(ms)")
            }
        }
        let checksumStage = report.readCount == 0 ? "NOT RUN" : (matches == 6 ? "PASS" : "FAIL")
        log.append("Guest checksums: \(checksumStage), \(matches)/6")
        let rejectionStage = report.readCount <= 6 ? "NOT RUN" : (negatives == 5 && report.guestResult == 0 ? "PASS" : "FAIL")
        log.append("Guest rejection checks: \(rejectionStage), \(negatives)/5 read errors, double close checked by guest result")
        let cacheOK = report.hits == (blocks == 2 ? 2 : 1) && report.misses == (blocks == 2 ? 4 : 5) &&
            report.evictions == (blocks == 2 ? 2 : 4) &&
            report.diskBytes == (blocks == 2 ? 12296 : 16392) && report.cacheBytes == (blocks == 2 ? 10 : 2) &&
            report.peakCacheBytes == blocks * 4096
        log.append("Block cache: \(report.misses == 0 ? "NOT RUN" : (cacheOK ? "PASS" : "FAIL")), \(report.hits) hits, \(report.misses) misses, \(report.evictions) evictions, \(report.diskBytes) bytes read, \(report.cacheBytes) hit bytes")
        log.append("Memory limits: cache payload peak \(report.peakCacheBytes) bytes, active limit \(blocks * 4096), fixed storage 8192, staging \(report.temporaryBytes), guest allocation \(report.guestAllocBytes) within 4096-byte arena")
        let closed = report.opened == report.closed && report.liveHandles == 0 && report.liveAllocations == 0 &&
            report.residentCacheBytes == 0 && report.cleanupStatus == 0
        log.append("Cleanup: \(closed ? "PASS" : "FAIL"), \(report.opened) opened, \(report.closed) closed, \(report.liveHandles) live handles, \(report.liveAllocations) live allocations, \(report.residentCacheBytes) resident cache bytes, \(statusName(report.cleanupStatus))")
        let elapsed = Double(report.elapsedNs) / 1e9
        let throughput = elapsed > 0 ? Double(report.diskBytes) / elapsed / 1_048_576 : 0
        log.append(String(format: "Guest elapsed %.3f ms, effective file read rate %.3f MiB/s across the diagnostic", elapsed * 1000, throughput))
        let passed = status == 0 && report.guestResult == 0 && report.reportedFixtureComplete &&
            matches == 6 && negatives == 5 && cacheOK && closed
        log.append("Guest SSD I/O: \(passed ? "PASS" : "FAIL"), runtime \(status), guest \(report.guestResult), \(report.calls) imports")
    }

    private static func statusName(_ status: UInt32) -> String {
        let names = ["OK", "invalid argument", "invalid guest address", "guest bounds", "invalid handle",
                     "not found", "exhausted", "unsupported", "I/O unavailable", "permission denied",
                     "file changed or truncated", "cancelled", "offset overflow"]
        return names.indices.contains(Int(status)) ? "\(names[Int(status)]) (\(status))" : "unknown (\(status))"
    }

    private final class Backend {
        var file = MetalCitySSDFile()
        var peakFootprint: UInt64?
        var minimumHeadroom = UInt64.max
        var samples = 0

        func sample() {
            let memory = MemorySnapshot.current()
            if let footprint = memory.footprintBytes { peakFootprint = max(peakFootprint ?? 0, footprint) }
            minimumHeadroom = min(minimumHeadroom, memory.availableBytes)
            samples += 1
        }

        func callbacks() -> MetalCitySSDHost {
            var host = MetalCitySSDHost()
            host.context = Unmanaged.passUnretained(self).toOpaque()
            host.open = { context, size in
                guard let context, let size else { return 1 }
                if Task.isCancelled { return 11 }
                let owner = Unmanaged<Backend>.fromOpaque(context).takeUnretainedValue()
                owner.sample()
                return metalcity_ssd_file_open(&owner.file, size)
            }
            host.validate = { context in
                guard let context else { return 1 }
                if Task.isCancelled { return 11 }
                let owner = Unmanaged<Backend>.fromOpaque(context).takeUnretainedValue()
                return metalcity_ssd_file_validate(&owner.file)
            }
            host.read = { context, offset, buffer, length, actual in
                guard let context, let buffer, let actual else { return 1 }
                if Task.isCancelled { return 11 }
                let owner = Unmanaged<Backend>.fromOpaque(context).takeUnretainedValue()
                let result = metalcity_ssd_file_read(&owner.file, offset, buffer, length, actual)
                owner.sample()
                return result
            }
            host.close = { context in
                guard let context else { return 1 }
                let owner = Unmanaged<Backend>.fromOpaque(context).takeUnretainedValue()
                return metalcity_ssd_file_close(&owner.file)
            }
            host.now = { _ in DispatchTime.now().uptimeNanoseconds }
            return host
        }
    }
}

private extension MetalCitySSDReport {
    var reportedFixtureComplete: Bool {
        opened == 1 && readCount == 11 && checksumCount == 6 && size == 12296
    }
}
