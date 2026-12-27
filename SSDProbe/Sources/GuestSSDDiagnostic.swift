import Dispatch
import Foundation
import UIKit

enum GuestSSDDiagnostic {
    struct Result: Sendable {
        let passed: Bool
        let lines: [String]
        var cancelled = false
    }

    enum Fixture {
        case short, streaming

        var framework: String { self == .streaming ? "MetalCityLargeStream" : "MetalCityGuestSSD" }
        var frameworkID: String {
            self == .streaming ? "dev.metalcity.ssdprobe.large-stream" : "dev.metalcity.ssdprobe.guest-ssd"
        }
        var frameworkPath: String {
            self == .streaming ? "Frameworks/MetalCityLargeStream.framework/MetalCityLargeStream" :
                "Frameworks/MetalCityGuestSSD.framework/MetalCityGuestSSD"
        }
        var provenanceID: String { self == .streaming ? "metalcity-large-stream-v1" : "metalcity-guest-ssd-v1" }
        var entryPoint: String { self == .streaming ? "metalcity_guest_ssd_stream" : "metalcity_guest_ssd_run" }
        var assetFile: String { self == .streaming ? "metalcity-large-stream.bin" : "metalcity-ssd-test.bin" }
    }

    private typealias Version = @convention(c) () -> UInt32
    private typealias Run = @convention(c) (
        UnsafePointer<MetalCitySSDHost>?, UInt32, UnsafeMutablePointer<MetalCitySSDReport>?
    ) -> Int32
    private typealias Stream = @convention(c) (
        UnsafePointer<MetalCitySSDHost>?, UnsafePointer<MetalCityStreamConfig>?, UnsafeMutablePointer<MetalCityStreamReport>?
    ) -> Int32

    static func run(folder: URL, stream: MetalCityStreamConfig? = nil, externalConfirmed: Bool = false) -> [String] {
        execute(folder: folder, stream: stream, externalConfirmed: externalConfirmed).lines
    }

    static func execute(folder: URL, stream: MetalCityStreamConfig? = nil, externalConfirmed: Bool = false,
                        expectedSize: UInt64? = nil, reserve: UInt64 = RuntimeMemoryBudget.defaultReserveBytes,
                        memoryPressure: Bool = false) -> Result {
        let large = stream != nil
        let name = large ? "Large-file guest streaming" : "Guest SSD I/O"
        let fixture: Fixture = large ? .streaming : .short
        var passed = false
        var cancelled = false
        let lines = EmbeddedARM64Library.measure { lines in
            var guestRan = false
            defer {
                if !guestRan { lines.append("\(name): NOT RUN") }
            }
            let requested = stream?.cacheBlocks ?? 2
            let preflight = RuntimeMemoryBudget.fixture(headroom: MemorySnapshot.headroom(),
                requestedBlocks: requested, pressure: memoryPressure, reserve: reserve)
            lines.append("Memory preflight headroom \(preflight.headroomBytes) bytes, reserve \(reserve) bytes")
            if let blocker = preflight.blocker {
                lines.append(blocker.rawValue)
                return
            }
            EmbeddedARM64Library.withLibrary(
                path: fixture.frameworkPath,
                missing: "Package the guest SSD framework into the IPA before signing.",
                lines: &lines,
                validate: { library, log in
                    let url = library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json")
                    let file = try FileHandle(forReadingFrom: url)
                    defer { try? file.close() }
                    let data = try file.read(upToCount: 32769) ?? Data()
                    guard data.count <= 32768,
                          let manifest = try JSONSerialization.jsonObject(with: data) as? [String: Any],
                          manifest["fixture"] as? String == fixture.provenanceID,
                          manifest["abiVersion"] as? Int == 1,
                          manifest["host"] as? String == "win32",
                          manifest["upstreamRevision"] as? String == "e704259a1e9da89fb20d0daf8e182c8268bab8b3"
                    else { throw CocoaError(.fileReadCorruptFile) }
                    log.append("Guest SSD framework provenance: PASS")
                }
            ) { library, log in
                guard let version = EmbeddedARM64Library.symbol("metalcity_guest_ssd_version", in: library, lines: &log),
                      let entry = EmbeddedARM64Library.symbol(fixture.entryPoint, in: library, lines: &log)
                else { return }
                let abi = unsafeBitCast(version, to: Version.self)()
                log.append("Guest SSD ABI: \(abi == 1 ? "PASS" : "FAIL"), version \(abi)")
                guard abi == 1 else { return }
                guard !Task.isCancelled else {
                    cancelled = true
                    log.append("Cancelled before folder access")
                    return
                }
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
                if large {
                    log.append("External SSD selection reported by user: \(externalConfirmed ? "yes" : "unconfirmed")")
                }
                let file = folder.appendingPathComponent(fixture.assetFile, isDirectory: false)
                var coordinationError: NSError?
                var fileLog: [String] = []
                var didCallGuest = false
                NSFileCoordinator(filePresenter: nil).coordinate(readingItemAt: file, options: [], error: &coordinationError) { coordinated in
                    guard coordinated.isFileURL, coordinated.standardizedFileURL.path == file.standardizedFileURL.path else {
                        fileLog.append("File coordination: FAIL, provider redirected the selected path")
                        return
                    }
                    guard !Task.isCancelled else {
                        cancelled = true
                        fileLog.append("Cancelled before guest execution")
                        return
                    }
                    let backend = Backend(reserve: reserve)
                    backend.sample()
                    let budget = RuntimeMemoryBudget.fixture(headroom: backend.minimumHeadroom,
                        requestedBlocks: requested, pressure: memoryPressure || backend.receivedWarning, reserve: reserve)
                    if let blocker = budget.blocker {
                        fileLog.append("Launch blocked: \(blocker.rawValue)")
                        return
                    }
                    let open = folder.withUnsafeFileSystemRepresentation { path in
                        path.map { metalcity_ssd_directory_open(&backend.file, $0) } ?? 9
                    }
                    guard open == 0 else {
                        fileLog.append("Directory open: FAIL, \(statusName(open)), errno \(backend.file.lastError)")
                        return
                    }
                    defer { metalcity_ssd_directory_close(&backend.file) }
                    backend.file.largeStream = large ? 1 : 0
                    fileLog.append("Directory open: PASS, read-only")
                    let blocks = budget.cacheBlocks
                    fileLog.append("Memory budget selected \(blocks) cache blocks, process headroom \(budget.headroomBytes) bytes")
                    var host = backend.callbacks()
                    didCallGuest = true
                    if var config = stream {
                        config.cacheBlocks = min(config.cacheBlocks, blocks)
                        var report = MetalCityStreamReport()
                        let before = ProcessInfo.processInfo.thermalState
                        let status = unsafeBitCast(entry, to: Stream.self)(&host, &config, &report)
                        fileLog.append("Thermal state before/after \(before.rawValue)/\(ProcessInfo.processInfo.thermalState.rawValue) (0 nominal, 1 fair, 2 serious, 3 critical)")
                        passed = appendStream(&report, config: config, status: status, to: &fileLog)
                        cancelled = report.io.terminalStatus == 11
                    } else {
                        var report = MetalCitySSDReport()
                        let status = unsafeBitCast(entry, to: Run.self)(&host, blocks, &report)
                        passed = appendReport(&report, status: status, blocks: blocks, to: &fileLog)
                        if let expectedSize, report.size != expectedSize {
                            passed = false
                            fileLog.append("Prepared asset size: FAIL, expected \(expectedSize), actual \(report.size)")
                        }
                    }
                    backend.sample()
                    if backend.stoppedForMemory {
                        fileLog.append("Memory pressure stopped guest streaming at a host callback. Recheck available memory before retrying.")
                    }
                    fileLog.append("Sampled peak footprint \(RDNA2CompilerDiagnostic.format(backend.peakFootprint)), minimum process headroom \(RDNA2CompilerDiagnostic.format(backend.minimumHeadroom)), \(backend.samples) samples")
                    if backend.file.lastError != 0 {
                        let error = backend.file.lastError
                        fileLog.append("Last file-system error: errno \(error), \(POSIXErrorCode(rawValue: error).map { POSIXError($0).localizedDescription } ?? "unknown")")
                    }
                }
                guestRan = didCallGuest
                log.append(contentsOf: fileLog)
                if let coordinationError {
                    passed = false
                    log.append("File coordination: FAIL, \(coordinationError.domain) \(coordinationError.code), \(coordinationError.localizedDescription)")
                }
            }
        }
        return Result(passed: passed, lines: lines, cancelled: cancelled)
    }

    private static func appendStream(_ report: inout MetalCityStreamReport, config: MetalCityStreamConfig,
                                     status: Int32, to log: inout [String]) -> Bool {
        let io = report.io
        log.append("Stream seed \(config.seed), request \(config.readBytes) bytes, byte cap \(config.maxBytes), time cap \(config.durationNs / 1_000_000_000) s")
        log.append("Guest open: \(io.opened == 1 ? "PASS" : "FAIL"), size \(io.size) bytes")
        for index in 0..<min(io.readCount, UInt32(MC_SSD_TRACE_COUNT)) {
            let read = metalcity_ssd_read_at(&report.io, index)
            let expected = metalcity_stream_expected_at(&report, index)
            let matched = index < report.verified && read.checksum == expected
            log.append("Read \(index + 1): \(matched ? "PASS" : "FAIL"), offset \(read.offset), requested \(read.requested), returned \(read.actual), checksum \(read.checksum)/\(expected), \(statusName(read.status))")
        }
        let crossed = report.crossings > 0 && report.verified > 5
        let checksums = report.verified > 0 && report.completed == report.verified
        let cleanup = io.opened == io.closed && io.liveHandles == 0 && io.liveAllocations == 0 &&
            io.residentCacheBytes == 0 && io.cleanupStatus == 0
        let cacheOK = io.peakCacheBytes <= config.cacheBlocks * 4096
        log.append("4 GiB crossing: \(crossed ? "PASS" : "NOT RUN"), \(report.above4GiB) bytes at or above 4 GiB")
        let checksumResult = report.completed == 0 ? "NOT RUN" : (checksums ? "PASS" : "FAIL")
        log.append("Guest checksums: \(checksumResult), \(report.verified)/\(report.completed), last \(report.actual)/\(report.expected)")
        log.append("Guest rejection checks: \(status == 0 ? "PASS" : "NOT RUN"), invalid address, overflow, oversized read, invalid handle and double close")
        log.append("Bytes requested \(report.requested), returned \(report.returned), provider \(io.diskBytes), cache hits served \(io.cacheBytes)")
        log.append("Cache: \(cacheOK ? "PASS" : "FAIL"), \(io.hits) hits, \(io.misses) misses, \(io.evictions) evictions, \(io.peakCacheBytes) bytes peak")
        log.append("Cache payload limit \(config.cacheBlocks * 4096) bytes, staging \(io.temporaryBytes) bytes, guest allocation \(io.guestAllocBytes) bytes within a 4096-byte arena")
        let guestSeconds = Double(io.elapsedNs) / 1e9
        let rate = guestSeconds > 0 ? Double(report.returned) / guestSeconds / 1_048_576 : 0
        let providerSeconds = Double(report.providerNs) / 1e9
        let providerRate = providerSeconds > 0 ? Double(io.diskBytes) / providerSeconds / 1_048_576 : 0
        log.append(String(format: "Guest %.3f s, provider reads %.3f s, lookup %.3f s",
                          guestSeconds, providerSeconds, Double(report.lookupNs) / 1e9))
        log.append(String(format: "Logical rate %.3f MiB/s, provider rate %.3f MiB/s", rate, providerRate))
        let mean = report.completed == 0 ? 0 : Double(report.readNsTotal) / Double(report.completed)
        log.append(String(format: "Read latency min/mean/max %.3f/%.3f/%.3f ms",
                          Double(report.readNsMin) / 1e6, mean / 1e6, Double(report.readNsMax) / 1e6))
        log.append("Cleanup: \(cleanup ? "PASS" : "FAIL"), \(io.opened) opened, \(io.closed) closed, \(io.liveHandles) live handles, \(io.liveAllocations) live allocations, \(io.residentCacheBytes) resident cache bytes")
        let passed = status == 0 && crossed && report.above4GiB > 0 && report.verified >= 12 && checksums && cacheOK && cleanup && io.hits > 0 && io.evictions > 0
        let outcome = io.terminalStatus == 11 ? "CANCELLED" : (passed ? "PASS" : "FAIL")
        let stop = report.stop == 1 ? "byte cap" : (report.stop == 2 ? "time cap" : "early exit")
        log.append("Large-file guest streaming: \(outcome), runtime \(status), guest \(io.guestResult), service \(statusName(io.terminalStatus)), \(stop), last offset \(report.failedOffset), \(io.calls) imports")
        return passed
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
                                     blocks: UInt32, to log: inout [String]) -> Bool {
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
        return passed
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
        var lastSample: UInt64 = 0
        let reserve: UInt64
        private let warningLock = NSLock()
        private var warned = false
        private var observer: NSObjectProtocol?
        private(set) var stoppedForMemory = false

        init(reserve: UInt64) {
            self.reserve = reserve
            observer = NotificationCenter.default.addObserver(forName: UIApplication.didReceiveMemoryWarningNotification,
                object: nil, queue: nil) { [weak self] _ in
                    guard let self else { return }
                    self.warningLock.lock()
                    self.warned = true
                    self.warningLock.unlock()
                }
        }

        deinit {
            if let observer { NotificationCenter.default.removeObserver(observer) }
        }

        var receivedWarning: Bool {
            warningLock.lock()
            defer { warningLock.unlock() }
            return warned
        }

        func mayRead() -> Bool {
            if DispatchTime.now().uptimeNanoseconds - lastSample >= 250_000_000 { sample() }
            if receivedWarning || minimumHeadroom < reserve { stoppedForMemory = true }
            return !stoppedForMemory
        }

        func sample() {
            let memory = MemorySnapshot.current()
            if let footprint = memory.footprintBytes { peakFootprint = max(peakFootprint ?? 0, footprint) }
            minimumHeadroom = min(minimumHeadroom, memory.availableBytes)
            samples += 1
            lastSample = DispatchTime.now().uptimeNanoseconds
        }

        func callbacks() -> MetalCitySSDHost {
            var host = MetalCitySSDHost()
            host.context = Unmanaged.passUnretained(self).toOpaque()
            host.open = { context, size in
                guard let context, let size else { return 1 }
                if Task.isCancelled { return 11 }
                let owner = Unmanaged<Backend>.fromOpaque(context).takeUnretainedValue()
                guard owner.mayRead() else { return 6 }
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
                guard owner.mayRead() else {
                    actual.pointee = 0
                    return 6
                }
                let result = metalcity_ssd_file_read(&owner.file, offset, buffer, length, actual)
                if DispatchTime.now().uptimeNanoseconds - owner.lastSample >= 250_000_000 { owner.sample() }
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
