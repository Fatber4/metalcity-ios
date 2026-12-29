import CryptoKit
import Foundation

enum FullTitleDiagnostic {
    private struct Manifest: Decodable {
        struct Module: Decodable {
            struct Readiness: Decodable {
                let reachable: Bool
                let ordinarySlots, boundedProviderCandidates, localExportCandidates: Int
                let dependencies, blockers: [String]
                let runtimeRequests: [String: Int]?
            }

            struct StartupAudit: Decodable {
                struct TLS: Decodable {
                    let templateBytes, zeroFillBytes, alignment: Int
                    let callbackRVAs: [UInt32]
                }
                struct GuardedUnits: Decodable {
                    let total, transformed, compiled, issues: Int
                }
                struct Service: Decodable {
                    let module, function: String
                }
                let tlsPlan: TLS?
                let tlsError, delayError: String?
                let delaySlots: Int
                let stackReserve, stackCommit: UInt64
                let guardedUnits: GuardedUnits?
                let services: [String: [Service]]
            }

            let path, stage, inputSHA256: String
            let entryRVA, file: String?
            let lifted, stubbed: Int?
            let localDependencies: [String]?
            let initializationReady, executionReady: Bool?
            let startupReadiness: Readiness?
            let startupAudit: StartupAudit?
        }

        struct Binary: Decodable {
            let file: String
            let bytes: UInt64
        }

        struct Startup: Decodable {
            let entry: String
            let entryRVA: String?
            let reachableCount, importSlots, uniqueImports, staticCrossModuleCandidates: Int
            let guestImageBytes: UInt64
            let graphTruncated: Bool
            let attachOrder, cycles, tlsModules, delayLoadModules, exceptionModules: [String]
            let cycleGroups: [[String]]?
        }

        struct RuntimeABI: Decodable {
            let mode, library, unitExport: String
            let liveRegistrationVerified: Bool
        }

        let schemaVersion: Int
        let executionEnabled: Bool
        let upstreamRevision: String
        let modules: [Module]
        let binaries: [Binary]
        let startup: Startup
        let runtimeABI: RuntimeABI?
    }

    private enum ValidationError: Error { case manifest, binary }

    private static func checkBinary(_ name: String, directory: URL) throws -> UInt64 {
        guard name.range(of: #"^lib[a-z0-9._+\-]{1,125}\.dylib$"#, options: .regularExpression) != nil
        else { throw ValidationError.binary }
        let url = directory.appendingPathComponent(name)
        let values = try url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey])
        guard values.isRegularFile == true, values.isSymbolicLink != true,
              let size = values.fileSize, size >= 32, size <= (1 << 30)
        else { throw ValidationError.binary }
        let file = try FileHandle(forReadingFrom: url)
        defer { try? file.close() }
        let header = try file.read(upToCount: 32) ?? Data()
        guard header.count == 32 else { throw ValidationError.binary }
        func word(_ data: Data, _ index: Int) -> UInt32 {
            UInt32(data[index]) | UInt32(data[index + 1]) << 8 |
                UInt32(data[index + 2]) << 16 | UInt32(data[index + 3]) << 24
        }
        let commandBytes = Int(word(header, 20))
        let commandCount = Int(word(header, 16))
        guard word(header, 0) == 0xfeedfacf, word(header, 4) == 0x0100000c,
              word(header, 8) & 0x00ffffff <= 1, word(header, 12) == 6,
              commandBytes <= 4 * 1024 * 1024, commandBytes <= size - 32,
              commandCount <= commandBytes / 8
        else { throw ValidationError.binary }
        let commands = try file.read(upToCount: commandBytes) ?? Data()
        guard commands.count == commandBytes else { throw ValidationError.binary }
        var offset = 0
        var platform: UInt32?
        var installName: String?
        var dependencies: [String] = []
        for _ in 0..<commandCount {
            guard offset <= commands.count - 8 else { throw ValidationError.binary }
            let command = word(commands, offset)
            let length = Int(word(commands, offset + 4))
            guard length >= 8, length % 8 == 0, length <= commands.count - offset
            else { throw ValidationError.binary }
            if command == 0x32 {
                guard length >= 24, platform == nil else { throw ValidationError.binary }
                platform = word(commands, offset + 8)
            }
            if command == 0xd || command == 0xc {
                guard length >= 24 else { throw ValidationError.binary }
                let nameOffset = Int(word(commands, offset + 8))
                let end = offset + length
                guard (24..<length).contains(nameOffset) else { throw ValidationError.binary }
                let nameBytes = commands[(offset + nameOffset)..<end]
                guard let terminator = nameBytes.firstIndex(of: 0),
                      let value = String(bytes: nameBytes.prefix(upTo: terminator), encoding: .utf8)
                else { throw ValidationError.binary }
                if command == 0xd {
                    guard installName == nil else { throw ValidationError.binary }
                    installName = value
                } else {
                    dependencies.append(value)
                }
            }
            if [0x80000018, 0x8000001f, 0x20, 0x80000023].contains(command) {
                throw ValidationError.binary
            }
            offset += length
        }
        let expected = ["/usr/lib/libSystem.B.dylib"] + (name == "librt.dylib" ? [] : ["@rpath/librt.dylib"])
        guard platform == 2, offset == commandBytes, installName == "@rpath/" + name,
              dependencies.sorted() == expected.sorted()
        else { throw ValidationError.binary }
        return UInt64(size)
    }

    static func isPackaged(bundle: URL = Bundle.main.bundleURL) -> Bool {
        FileManager.default.fileExists(atPath: bundle.appendingPathComponent("MetalCityFullTitle.json").path)
    }

    private static func verifyInputs(_ modules: [Manifest.Module], folder: URL,
                                     executablePath: String? = nil,
                                     backingBytes: UInt64 = 0) -> (lines: [String], verified: Bool, executable: Data?) {
        guard folder.startAccessingSecurityScopedResource() else {
            return (["SSD PE identity blocked. Reauthorize the title folder."], false, nil)
        }
        defer { folder.stopAccessingSecurityScopedResource() }
        let root = folder.standardizedFileURL.resolvingSymlinksInPath().path
        var matches = 0
        var executable: Data?
        var executableMessage: String?
        let lines = modules.map { module in
            let pieces = module.path.replacingOccurrences(of: "\\", with: "/").split(separator: "/", omittingEmptySubsequences: false)
            let limit = 512 * 1024 * 1024
            guard !pieces.isEmpty, pieces.allSatisfy({ !$0.isEmpty && $0 != "." && $0 != ".." && !$0.contains(":") })
            else { return "SSD PE identity \(module.path) invalid relative path" }
            let url = pieces.reduce(folder) { $0.appendingPathComponent(String($1)) }
            do {
                let values = try url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey])
                guard url.standardizedFileURL.resolvingSymlinksInPath().path.hasPrefix(root + "/"),
                      values.isRegularFile == true, values.isSymbolicLink != true,
                      let size = values.fileSize, size > 0, size <= limit
                else { return "SSD PE identity \(module.path) invalid file" }
                let file = try FileHandle(forReadingFrom: url)
                defer { try? file.close() }
                var total = 0
                var checksum = SHA256()
                let capture = executablePath == module.path
                let budget = RuntimeMemoryBudget.plan(
                    headroom: MemorySnapshot.current().availableBytes,
                    workload: .init(cpuBytes: UInt64(size) + backingBytes, temporaryBytes: 128 * 1024 * 1024),
                    requestedBlocks: 0
                )
                var input: Data? = capture && budget.blocker == nil ? Data() : nil
                input?.reserveCapacity(size)
                if capture && input == nil {
                    executableMessage = "Executable mapping gated by memory headroom"
                }
                while true {
                    let count = try autoreleasepool {
                        let data = try file.read(upToCount: 1024 * 1024) ?? Data()
                        guard data.count <= size - total else { return -1 }
                        checksum.update(data: data)
                        input?.append(data)
                        return data.count
                    }
                    guard count >= 0 else { return "SSD PE identity \(module.path) size changed during read" }
                    if count == 0 { break }
                    total += count
                }
                let actual = checksum.finalize().map { String(format: "%02x", $0) }.joined()
                guard total == size, actual == module.inputSHA256 else {
                    return "SSD PE identity \(module.path) mismatch"
                }
                if capture { executable = input }
                matches += 1
                return "SSD PE identity \(module.path) PASS, \(size) bytes"
            } catch {
                return "SSD PE identity \(module.path) unavailable"
            }
        }
        var result = lines + ["Original SSD PE identity \(matches)/\(modules.count) matched"]
        if let executableMessage { result.append(executableMessage) }
        return (result, matches == modules.count, executable)
    }

    static func run(bundle: URL = Bundle.main.bundleURL, folder: URL? = nil, includePair: Bool = false) -> [String] {
        let started = ContinuousClock.now
        var log = ["MetalCity full title preparation v1"]
        if includePair { log.append("MetalCity combined startup diagnostic v1") }
        let url = bundle.appendingPathComponent("MetalCityFullTitle.json")
        guard FileManager.default.fileExists(atPath: url.path) else {
            return log + ["No full-title preparation manifest. Package the private Windows batch before signing."]
        }
        do {
            let file = try FileHandle(forReadingFrom: url)
            defer { try? file.close() }
            let data = try file.read(upToCount: (1 << 20) + 1) ?? Data()
            guard data.count <= 1 << 20 else { throw ValidationError.manifest }
            let manifest = try JSONDecoder().decode(Manifest.self, from: data)
            let startup = manifest.startup
            let moduleFiles = manifest.modules.compactMap(\.file)
            let binaryFiles = manifest.binaries.map(\.file)
            let paths = Set(manifest.modules.map(\.path))
            guard manifest.schemaVersion == 1, !manifest.executionEnabled,
                  manifest.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
                  (1...32).contains(manifest.modules.count), paths.count == manifest.modules.count,
                  (2...33).contains(binaryFiles.count), binaryFiles.count == Set(binaryFiles).count,
                  moduleFiles.count + 1 == binaryFiles.count,
                  Set(binaryFiles) == Set(moduleFiles + ["librt.dylib"]),
                  manifest.modules.allSatisfy({ $0.file == nil || ($0.stage == "linked" && $0.stubbed == 0) }),
                  manifest.modules.allSatisfy({ ($0.localDependencies ?? []).allSatisfy(paths.contains) }),
                  manifest.modules.allSatisfy({ $0.initializationReady != true && $0.executionReady != true }),
                  paths.contains(startup.entry), startup.attachOrder.allSatisfy(paths.contains)
            else { throw ValidationError.manifest }
            if let abi = manifest.runtimeABI {
                guard abi.mode == "RT_MULTI", abi.library == "librt.dylib", abi.unitExport == "_rt_unit",
                      !abi.liveRegistrationVerified
                else { throw ValidationError.manifest }
            }
            let frameworks = bundle.appendingPathComponent("Frameworks")
            var installedBytes: UInt64 = 0
            for binary in manifest.binaries {
                let bytes = try checkBinary(binary.file, directory: frameworks)
                installedBytes += bytes
                log.append("\(binary.file) iPhoneOS ARM64 header PASS, \(bytes) installed bytes, \(binary.bytes) unsigned bytes")
            }
            log.append("Shared runtime install names and native library dependencies PASS")
            let memory = MemorySnapshot.current()
            log.append("Title discovered, \(manifest.modules.count) modules, \(startup.reachableCount) statically reachable")
            log.append("Entry \(startup.entry), RVA \(startup.entryRVA ?? "unavailable")")
            log.append("AOT linked \(manifest.modules.filter { $0.stage == "linked" }.count)/\(manifest.modules.count), packaged \(moduleFiles.count), installed \(installedBytes) bytes")
            for module in manifest.modules {
                log.append("\(module.path) \(module.stage), \(module.lifted ?? 0) lifted, \(module.stubbed ?? 0) stubbed, \(module.file == nil ? "absent from IPA" : "packaged")")
                if let readiness = module.startupReadiness {
                    let scope = readiness.reachable ? "statically reachable" : "outside the static entry graph"
                    log.append("  \(scope), \(readiness.ordinarySlots) imports, \(readiness.boundedProviderCandidates) bounded provider candidates, \(readiness.localExportCandidates) local export candidates")
                    if !readiness.dependencies.isEmpty {
                        log.append("  Dependencies: \(readiness.dependencies.joined(separator: ", "))")
                    }
                    for (request, count) in (readiness.runtimeRequests ?? [:]).sorted(by: { $0.key < $1.key }) {
                        log.append("  \(request) import candidates \(count)")
                    }
                    for blocker in readiness.blockers {
                        log.append("  Startup blocked: \(blocker)")
                    }
                }
                if let audit = module.startupAudit {
                    if let units = audit.guardedUnits {
                        log.append("  Guarded source units \(units.transformed)/\(units.total), ARM64 objects \(units.compiled), issues \(units.issues)")
                    }
                    if let tls = audit.tlsPlan {
                        log.append("  Static TLS plan validated, template \(tls.templateBytes) bytes, zero fill \(tls.zeroFillBytes) bytes, alignment \(tls.alignment), \(tls.callbackRVAs.count) callbacks")
                    }
                    if let error = audit.tlsError { log.append("  Static TLS metadata blocked. \(error)") }
                    if let error = audit.delayError { log.append("  Delay import metadata blocked. \(error)") }
                    if audit.delaySlots > 0 { log.append("  Delay import slots \(audit.delaySlots)") }
                    if module.path == startup.entry {
                        log.append("  Requested initial stack reserve \(audit.stackReserve), commit \(audit.stackCommit) bytes")
                        for group in ["graphics", "storage", "threads", "dynamicLoading"] {
                            if let first = audit.services[group]?.first {
                                log.append("  Static \(group) import candidate \(first.module)!\(first.function)")
                            }
                        }
                    }
                }
            }
            log.append("Ordinary import slots \(startup.importSlots), unique pairs \(startup.uniqueImports), static export candidates \(startup.staticCrossModuleCandidates)")
            log.append("Static dependency order \(startup.attachOrder.joined(separator: " → "))")
            for cycle in startup.cycleGroups ?? [] {
                log.append("Dependency cycle \(cycle.joined(separator: ", "))")
            }
            log.append("TLS \(startup.tlsModules.count), delay loads \(startup.delayLoadModules.count), exception metadata \(startup.exceptionModules.count), dependency cycles \(startup.cycles.count), graph truncated \(startup.graphTruncated)")
            let budget = RuntimeMemoryBudget.plan(
                headroom: memory.availableBytes, workload: .init(cpuBytes: startup.guestImageBytes), requestedBlocks: 0
            )
            log.append("Reachable guest image lower bound \(startup.guestImageBytes) bytes, reserve \(budget.reserveBytes) bytes, process headroom \(memory.availableBytes) bytes")
            log.append("Process footprint \(memory.footprintBytes.map { String($0) } ?? "unavailable") bytes")
            if let blocker = budget.blocker { log.append(blocker.rawValue) }
            if let folder {
                let beforeIdentity = MemorySnapshot.current()
                let verification = verifyInputs(manifest.modules, folder: folder,
                                                executablePath: includePair ? startup.entry : nil,
                                                backingBytes: startup.guestImageBytes)
                log.append(contentsOf: verification.lines)
                if includePair && verification.verified {
                    let afterIdentity = MemorySnapshot.current()
                    log.append("SSD identity check footprint \(RDNA2CompilerDiagnostic.format(beforeIdentity.footprintBytes)) before, \(RDNA2CompilerDiagnostic.format(afterIdentity.footprintBytes)) after. Verified executable input \(verification.executable?.count ?? 0) bytes, planned guest image backing \(startup.guestImageBytes) bytes")
                    log.append(contentsOf: TitleBoundaryDiagnostic.run(includeGroup: true, executable: verification.executable,
                                                                        folder: folder))
                } else if includePair {
                    log.append("Paired initialization skipped after SSD identity failure")
                }
            }
            if !includePair { log.append("Main executable entry is gated in the preparation diagnostic.") }
        } catch {
            log.append("Full-title preflight failed. \(error.localizedDescription)")
        }
        if includePair {
            let after = MemorySnapshot.current()
            log.append("Combined elapsed \(EmbeddedARM64Library.elapsed(since: started)), final footprint \(RDNA2CompilerDiagnostic.format(after.footprintBytes)), process headroom \(after.availableBytes) bytes")
        }
        return log
    }
}
