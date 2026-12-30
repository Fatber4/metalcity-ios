import CryptoKit
import Foundation

enum TitleInspectionDiagnostic {
    private typealias Inspect = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleInspection>) -> Int32
    private typealias InspectPair = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleInspection>, UnsafeMutablePointer<MetalCityTitleInspection>) -> Int32
    private typealias InspectPairDetails = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleInspection>, UnsafeMutablePointer<MetalCityTitleInspection>, UnsafeMutablePointer<MetalCityTitlePairDetails>) -> Int32
    private typealias AttemptAttach = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleInspection>, UnsafeMutablePointer<MetalCityTitleInspection>, UnsafeMutablePointer<MetalCityTitlePairDetails>, UnsafeMutablePointer<MetalCityTitleAttachReport>) -> Int32
    private typealias AttemptGroup = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleGroupReport>,
                                                      UnsafeMutablePointer<MetalCityTitleGroupModule>, UInt32) -> Int32
    private typealias AttemptProcess = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleProcessReport>,
                                                        UnsafeMutablePointer<MetalCityTitleGroupModule>, UInt32,
                                                        UnsafePointer<UInt8>, Int) -> Int32
    private typealias AttemptStorageProcess = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleStorageReport>,
                                                               UnsafeMutablePointer<MetalCityTitleGroupModule>, UInt32,
                                                               UnsafePointer<UInt8>, Int,
                                                               UnsafePointer<MetalCityTitleFileHost>) -> Int32
    private static let maximumStartupLibrary = 128 * 1024 * 1024
    private typealias AttemptWritableProcess = @convention(c) (UnsafePointer<CChar>, UnsafeMutablePointer<MetalCityTitleWritableReport>,
                                                               UnsafeMutablePointer<MetalCityTitleGroupModule>, UInt32,
                                                               UnsafePointer<UInt8>, Int, UnsafePointer<MetalCityTitleFileHost>,
                                                               UnsafePointer<MetalCityTitleScratchHost>) -> Int32

    private struct StartupModule: Decodable {
        struct AllocationHooks: Decodable {
            let present: Bool
            let targets: [Int]?
            let checkedTargets, checkedDirectCallees, targetsWithDynamicDispatch, directTargetsOutsideSlice: Int?
            let blocker: String?
        }

        let name: String
        let imports, staticUnresolved: UInt32
        let imageBytes: UInt64
        let firstUnresolved: String?
        let isExecutable: Bool?
        let inputSHA256: String
        let externalFileBytes, selectedFunctions, liftedFunctions: Int?
        let expectedRelocations: UInt32?
        let directTargetsOutsideSlice: Int?
        let allocationHooks: AllocationHooks?
    }

    private struct Dependency: Decodable {
        let imageBytes: UInt64
        let relocationCount, importCount, importsSupported, functionCount, codeExportCount: UInt32
        let crossBindings, exceptionBytes: UInt32?
        let tls: Bool?

        var isValid: Bool {
            (1...8_388_608).contains(imageBytes) && importsSupported <= importCount &&
                (crossBindings.map { $0 <= importsSupported } ?? true)
        }

        func matches(_ report: MetalCityTitleInspection) -> Bool {
            report.registered == 1 && report.imageBytes == imageBytes &&
                report.relocations == relocationCount && report.imports == importCount &&
                report.functions == functionCount && report.exportsMapped == codeExportCount &&
                report.supported == importsSupported && report.bound == importsSupported &&
                report.unresolved == importCount - importsSupported && report.invalidBindings == 0 &&
                report.liveAllocations == 0 && report.liveHandles == 0
        }
    }

    private struct Manifest: Decodable {
        let schemaVersion, abiVersion: UInt32
        let identity, upstreamRevision: String
        let initializationEnabled, tls: Bool
        let imageBytes: UInt64
        let relocationCount, importCount, importsBound, functionCount, codeExportCount, exceptionBytes: UInt32
        let importsSupported: UInt32?
        let importStatuses: [String: UInt32]
        let bindingStatuses: [String: UInt32]?
        let dependency: Dependency?
        let pairDetailsVersion, crossBindings: UInt32?
        let initializationPlan: InitializationPlan?
        let runtimeAdapterChecks: UInt32?
        let exceptionDispatchChecks: UInt32?
        let memoryRollbackChecks, controlledAttachVersion: UInt32?
        let staticTLSFixtureVersion: UInt32?
        let supervisedWorkerProbe: Bool?
        let workerCleanupProbe: Bool?
        let attachModuleNames: [String: String]?
        let startupModules: [StartupModule]?
        let libraryBytes: UInt64?
        let startupProcessVersion: UInt32?
        let startupBinaryStreamProbe: Bool?
        let startupInteropProbe: Bool?
    }

    private struct InitializationPlan: Decodable {
        struct Module: Decodable {
            let entryPointPresent, entryPointLifted, tls, delayImportsPresent: Bool
            let exceptionBytes: UInt32
        }

        let order: [String]
        let cycle: Bool
        let modules: [String: Module]

        var isValid: Bool {
            let roles: Set<String> = ["primary", "dependency"]
            return Set(modules.keys) == roles &&
                (cycle ? order.isEmpty : order.count == roles.count && Set(order) == roles) &&
                modules.values.allSatisfy { !$0.entryPointLifted || $0.entryPointPresent }
        }

        func appendReadiness(to log: inout [String]) {
            log.append(cycle ? "Load order blocked by a dependency cycle" : "Planned attach order \(order.joined(separator: " → "))")
            for role in ["primary", "dependency"] {
                guard let module = modules[role] else { continue }
                let entry = module.entryPointPresent ? (module.entryPointLifted ? "lifted" : "missing from lift") : "absent"
                log.append("\(role) PE entry \(entry), TLS directory \(module.tls), delay imports \(module.delayImportsPresent), exception metadata \(module.exceptionBytes) bytes")
                if module.tls { log.append("\(role) requires a verified TLS setup and callback path") }
                if module.delayImportsPresent { log.append("\(role) requires delay-import support") }
                if module.exceptionBytes > 0 { log.append("\(role) title-specific exception handler execution unverified") }
            }
        }
    }

    private enum ManifestError: Error { case invalid }

    static func run(checkInitialization: Bool = false, allowAttach: Bool = false, includeGroup: Bool = false,
                    executable: Data? = nil, folder: URL? = nil) -> [String] {
        EmbeddedARM64Library.measure { lines in
            lines.append("MetalCity runtime binding report v1")
            if checkInitialization {
                lines.append("MetalCity DLL initialization readiness v1")
                lines.append("MetalCity initialization memory report v1")
                let memory = MemorySnapshot.current()
                let budget = RuntimeMemoryBudget.plan(headroom: memory.availableBytes, workload: nil, requestedBlocks: 0)
                lines.append("Initialization memory headroom \(budget.headroomBytes) bytes, footprint \(RDNA2CompilerDiagnostic.format(memory.footprintBytes)), default reserve \(budget.reserveBytes) bytes")
            }
            let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "unknown"
            let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "unknown"
            lines.append("App build \(version) (\(build))")
            var manifest: Manifest?
            EmbeddedARM64Library.withLibrary(
                path: "Frameworks/MetalCityTitleInspection.framework/MetalCityTitleInspection",
                missing: "Package the local title inspection framework before signing.",
                lines: &lines,
                maximumBytes: maximumStartupLibrary,
                validate: { library, log in
                    let url = library.deletingLastPathComponent().appendingPathComponent("AOTManifest.json")
                    let file = try FileHandle(forReadingFrom: url)
                    defer { try? file.close() }
                    let data = try file.read(upToCount: 32769) ?? Data()
                    guard data.count <= 32768 else { throw ManifestError.invalid }
                    let value = try JSONDecoder().decode(Manifest.self, from: data)
                    guard value.schemaVersion == 1, [1, 2].contains(value.abiVersion), !value.initializationEnabled,
                          value.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
                          value.identity.utf8.count == 64,
                          value.identity.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }),
                          (1...8_388_608).contains(value.imageBytes), value.importsBound == 0,
                          (value.abiVersion == 1 || (value.importsSupported.map { $0 <= value.importCount } ?? false)),
                          value.importStatuses.values.reduce(UInt64(0), { $0 + UInt64($1) }) == UInt64(value.importCount),
                          value.bindingStatuses.map({ counts in
                              counts.values.reduce(UInt64(0), { $0 + UInt64($1) }) == UInt64(value.importCount)
                          }) ?? true,
                          value.dependency.map({ value.abiVersion == 2 && $0.isValid }) ?? true,
                          value.runtimeAdapterChecks.map({ $0 == 1 && value.abiVersion == 2 }) ?? true,
                          value.exceptionDispatchChecks.map({ $0 == 1 && value.runtimeAdapterChecks == 1 }) ?? true,
                          value.memoryRollbackChecks.map({ $0 == 9 && value.exceptionDispatchChecks == 1 }) ?? true,
                          value.staticTLSFixtureVersion.map({ $0 == 1 && value.memoryRollbackChecks == 9 }) ?? true,
                          value.controlledAttachVersion.map({ $0 == 1 && value.memoryRollbackChecks == 9 &&
                              value.pairDetailsVersion == 2 && value.initializationPlan?.order == ["dependency", "primary"]
                          }) ?? true,
                          value.pairDetailsVersion.map({ version in
                              version == 2 && value.dependency?.crossBindings != nil &&
                                  value.crossBindings.map { $0 <= (value.importsSupported ?? 0) } == true
                          }) ?? true
                    else { throw ManifestError.invalid }
                    if checkInitialization {
                        guard value.pairDetailsVersion == 2, let dependency = value.dependency,
                              let plan = value.initializationPlan, plan.isValid,
                              plan.modules["primary"]?.tls == value.tls,
                              plan.modules["primary"]?.exceptionBytes == value.exceptionBytes,
                              plan.modules["dependency"]?.tls == dependency.tls,
                              plan.modules["dependency"]?.exceptionBytes == dependency.exceptionBytes
                        else {
                            log.append("Initialization readiness requires a freshly prepared paired framework")
                            throw ManifestError.invalid
                        }
                    }
                    if let modules = value.startupModules {
                        let processes = modules.filter { $0.isExecutable == true }
                        guard (1...31).contains(modules.count),
                              Set(modules.map(\.name)).count == modules.count,
                              modules.allSatisfy({ (1...($0.isExecutable == true ? 536_870_912 : 8_388_608)).contains($0.imageBytes) &&
                                  $0.staticUnresolved <= $0.imports &&
                                  $0.name.range(of: #"^[a-zA-Z0-9._+\-]{1,125}\.(dll|exe)$"#,
                                                options: .regularExpression) != nil }),
                              ([1, 2, 3].contains(value.startupProcessVersion ?? 0)
                                ? processes.count == 1 && modules.last?.isExecutable == true
                                : value.startupProcessVersion == nil && processes.isEmpty),
                              let bytes = value.libraryBytes, bytes <= UInt64(maximumStartupLibrary),
                              MemorySnapshot.current().availableBytes >= bytes * 2 + RuntimeMemoryBudget.defaultReserveBytes
                        else { throw ManifestError.invalid }
                    }
                    manifest = value
                    log.append("Inspection manifest ABI \(value.abiVersion) PASS")
                    log.append("Diagnostic build identity \(value.identity)")
                }
            ) { handle, log in
                guard let manifest else { return }
                let before = MemorySnapshot.current()
                let pairBytes = manifest.imageBytes + (manifest.dependency?.imageBytes ?? 0)
                // Include one extra image copy for fixture rollback and room for runtime bookkeeping.
                let budget = RuntimeMemoryBudget.plan(headroom: before.availableBytes,
                    workload: .init(cpuBytes: pairBytes * 2 + RuntimeMemoryBudget.fixtureWorkingBytes),
                    requestedBlocks: 0)
                let attempt = checkInitialization && allowAttach && manifest.controlledAttachVersion == 1 &&
                    budget.blocker == nil
                let symbol: String
                if attempt {
                    symbol = "metalcity_attempt_title_attach_v1"
                } else if manifest.pairDetailsVersion == 2 {
                    symbol = "metalcity_verify_title_dependency_v2"
                } else if manifest.dependency != nil {
                    symbol = "metalcity_verify_title_dependency_v1"
                } else {
                    symbol = manifest.abiVersion == 2 ? "metalcity_verify_title_imports_v2" : "metalcity_inspect_title"
                }
                guard let entry = EmbeddedARM64Library.symbol(symbol, in: handle, lines: &log) else { return }
                var report = MetalCityTitleInspection()
                var dependencyReport = MetalCityTitleInspection()
                var details = MetalCityTitlePairDetails()
                var attach = MetalCityTitleAttachReport()
                let status = manifest.identity.withCString { identity in
                    if attempt {
                        let execute = unsafeBitCast(entry, to: AttemptAttach.self)
                        return execute(identity, &report, &dependencyReport, &details, &attach)
                    }
                    if manifest.pairDetailsVersion == 2 {
                        let inspect = unsafeBitCast(entry, to: InspectPairDetails.self)
                        return inspect(identity, &report, &dependencyReport, &details)
                    } else if manifest.dependency != nil {
                        let inspect = unsafeBitCast(entry, to: InspectPair.self)
                        return inspect(identity, &report, &dependencyReport)
                    }
                    let inspect = unsafeBitCast(entry, to: Inspect.self)
                    return inspect(identity, &report)
                }
                let after = MemorySnapshot.current()
                log.append("Inspection status \(status)")
                if manifest.runtimeAdapterChecks == 1 {
                    let result = status == 0 || status >= 10 ? "PASS" : (status == 9 ? "FAIL" : "NOT RUN")
                    log.append("Synthetic runtime adapter checks \(result) (secure formatting, DLL filter, guest termination and checked frame unwind)")
                }
                if manifest.exceptionDispatchChecks == 1 {
                    if status == 0 || status >= 31 {
                        log.append("Synthetic lifted exception dispatch PASS, 11/11")
                    } else if status == 10 {
                        log.append("Synthetic lifted exception dispatch FAIL during fixture registration")
                    } else if status >= 12 {
                        log.append("Synthetic lifted exception dispatch FAIL, case \(status - 11)/11")
                    } else {
                        log.append("Synthetic lifted exception dispatch NOT RUN")
                    }
                }
                if manifest.memoryRollbackChecks == 9 {
                    if status == 0 || status >= 40 {
                        log.append("Checked lifted memory and CRT rollback PASS, 9/9")
                    } else if (31...39).contains(status) {
                        log.append("Checked lifted memory and CRT rollback FAIL, case \(status - 30)/9")
                    } else {
                        log.append("Checked lifted memory and CRT rollback NOT RUN")
                    }
                }
                if manifest.staticTLSFixtureVersion == 1 {
                    let result = status == 0 || status > 40 ? "PASS" : (status == 40 ? "FAIL" : "NOT RUN")
                    log.append("Synthetic static TLS setup, notifications, thread isolation and rollback \(result)")
                }
                if manifest.supervisedWorkerProbe == true {
                    if status == 0 {
                        log.append("Supervised synthetic workers PASS (TLS, wait/resume, exit, budget, cancellation and join)")
                        if manifest.workerCleanupProbe == true {
                            log.append("Worker FLS cleanup and image pinning PASS")
                        }
                    } else if (41...46).contains(status) {
                        log.append("Supervised synthetic workers FAIL, case \(status - 40)/6")
                    } else {
                        log.append("Supervised synthetic workers NOT RUN")
                    }
                }
                log.append("Primary DLL")
                if manifest.pairDetailsVersion == 2 {
                    log.append("Primary guest base 0x\(String(details.primaryGuestBase, radix: 16))")
                }
                log.append("Image registration \(report.registered)/1, \(report.imageBytes)/\(manifest.imageBytes) backing bytes, \(report.registrationNs) ns")
                log.append("DIR64 verification \(report.relocations)/\(manifest.relocationCount), \(report.relocationNs) ns")
                log.append("Import inspection \(report.imports)/\(manifest.importCount), \(report.importNs) ns")
                log.append("Actual import bindings \(report.bound)/\(manifest.importCount)")
                if manifest.abiVersion == 2 {
                    let valid = status == 0 && report.supported == manifest.importsSupported &&
                        report.registered == 1 && report.imageBytes == manifest.imageBytes &&
                        report.relocations == manifest.relocationCount && report.imports == manifest.importCount &&
                        report.functions == manifest.functionCount && report.exportsMapped == manifest.codeExportCount &&
                        report.supported == report.bound && report.bound <= manifest.importCount &&
                        report.unresolved == manifest.importCount - report.bound && report.invalidBindings == 0 &&
                        report.liveAllocations == 0 && report.liveHandles == 0
                    log.append("Binding verification \(valid ? "PASS" : "FAIL"): supported \(report.supported), unresolved \(report.unresolved), invalid \(report.invalidBindings), \(report.bindingNs) ns")
                }
                let classifications = manifest.bindingStatuses ?? manifest.importStatuses
                for (category, count) in classifications.sorted(by: { $0.key < $1.key }) {
                    log.append("Import classification \(category) \(count)")
                }
                log.append("Function mapping \(report.functions)/\(manifest.functionCount), code exports \(report.exportsMapped)/\(manifest.codeExportCount), \(report.mappingNs) ns")
                log.append("Primary TLS directory \(manifest.tls), exception metadata \(manifest.exceptionBytes) bytes")
                log.append("Primary cleanup \(report.liveAllocations) live runtime allocations, \(report.liveHandles) live guest handles")
                if let dependency = manifest.dependency {
                    let valid = status == 0 && dependency.matches(dependencyReport)
                    log.append("Dependency DLL")
                    if manifest.pairDetailsVersion == 2 {
                        log.append("Dependency guest base 0x\(String(details.dependencyGuestBase, radix: 16))")
                    }
                    log.append("Dependency verification \(valid ? "PASS" : "FAIL"): image \(dependencyReport.registered)/1, DIR64 \(dependencyReport.relocations)/\(dependency.relocationCount), functions \(dependencyReport.functions)/\(dependency.functionCount), exports \(dependencyReport.exportsMapped)/\(dependency.codeExportCount)")
                    log.append("Dependency backing \(dependencyReport.imageBytes)/\(dependency.imageBytes) bytes, registration \(dependencyReport.registrationNs) ns, DIR64 \(dependencyReport.relocationNs) ns, mapping \(dependencyReport.mappingNs) ns")
                    log.append("Dependency imports: inspected \(dependencyReport.imports)/\(dependency.importCount), supported \(dependencyReport.supported), bound \(dependencyReport.bound), unresolved \(dependencyReport.unresolved), invalid \(dependencyReport.invalidBindings), \(dependencyReport.bindingNs) ns")
                    if let tls = dependency.tls, let exceptionBytes = dependency.exceptionBytes {
                        log.append("Dependency TLS directory \(tls), exception metadata \(exceptionBytes) bytes")
                    }
                    log.append("Dependency cleanup \(dependencyReport.liveAllocations) live runtime allocations, \(dependencyReport.liveHandles) live guest handles")
                    log.append("Combined binding state")
                    let bound = UInt64(report.bound) + UInt64(dependencyReport.bound)
                    let total = UInt64(manifest.importCount) + UInt64(dependency.importCount)
                    let unresolved = UInt64(report.unresolved) + UInt64(dependencyReport.unresolved)
                    let invalid = UInt64(report.invalidBindings) + UInt64(dependencyReport.invalidBindings)
                    log.append("Combined imports \(bound)/\(total) bound, \(unresolved) unresolved, \(invalid) invalid")
                    log.append("Combined binding duration \(report.bindingNs + dependencyReport.bindingNs) ns")
                    let liveAllocations = UInt64(report.liveAllocations) + UInt64(dependencyReport.liveAllocations)
                    let liveHandles = UInt64(report.liveHandles) + UInt64(dependencyReport.liveHandles)
                    let cleanupOK = status == 0 && liveAllocations == 0 && liveHandles == 0
                    log.append("Combined cleanup \(cleanupOK ? "PASS" : "FAIL"), \(liveAllocations) live runtime allocations and \(liveHandles) live guest handles")
                    if manifest.pairDetailsVersion == 2 {
                        let crossOK = status == 0 && details.primaryGuestBase != 0 && details.dependencyGuestBase != 0 &&
                            details.primaryCrossBindings == manifest.crossBindings &&
                            details.dependencyCrossBindings == dependency.crossBindings
                        log.append("Cross-module binding \(crossOK ? "PASS" : "FAIL"): primary \(details.primaryCrossBindings)/\(manifest.crossBindings ?? 0), dependency \(details.dependencyCrossBindings)/\(dependency.crossBindings ?? 0)")
                    }
                    if checkInitialization, let plan = manifest.initializationPlan {
                        plan.appendReadiness(to: &log)
                        if !cleanupOK || invalid != 0 { log.append("Binding or cleanup verification failed") }
                        if unresolved != 0 { log.append("Unresolved imports block attach: \(unresolved)") }
                        if attempt {
                            appendAttach(attach, names: manifest.attachModuleNames, to: &log)
                        } else {
                            log.append("Both real DLL initializers NOT RUN")
                            if !allowAttach { log.append("Synthetic execution boundary must pass before attach") }
                            if manifest.controlledAttachVersion != 1 { log.append("Paired framework lacks controlled attach support") }
                            if let blocker = budget.blocker { log.append(blocker.rawValue) }
                        }
                    }
                    if includeGroup {
                        if attempt && cleanupOK, let modules = manifest.startupModules {
                            runGroup(modules, identity: manifest.identity, handle: handle,
                                     executable: executable, processVersion: manifest.startupProcessVersion,
                                     binaryStreamProbe: manifest.startupBinaryStreamProbe == true,
                                     interopProbe: manifest.startupInteropProbe == true,
                                     folder: folder, log: &log)
                        } else {
                            log.append("Shared DLL startup unavailable for this package or closed by the execution prerequisites")
                        }
                    }
                }
                let footprint = [before.footprintBytes, after.footprintBytes].compactMap { $0 }.max()
                let headroom = min(before.availableBytes, after.availableBytes)
                log.append("Before/after sample extrema \(RDNA2CompilerDiagnostic.format(footprint)) footprint, \(RDNA2CompilerDiagnostic.format(headroom)) minimum headroom")
            }
        }
    }

    private static func runGroup(_ modules: [StartupModule], identity: String,
                                 handle: UnsafeMutableRawPointer, executable: Data?,
                                 processVersion: UInt32?, binaryStreamProbe: Bool,
                                 interopProbe: Bool,
                                 folder: URL?, log: inout [String]) {
        var report = MetalCityTitleGroupReport()
        var rows = Array(repeating: MetalCityTitleGroupModule(), count: modules.count)
        let status: Int32
        let budget = RuntimeMemoryBudget.plan(headroom: MemorySnapshot.current().availableBytes,
            workload: .init(cpuBytes: modules.reduce(0) { $0 + $1.imageBytes },
                            temporaryBytes: 128 * RuntimeMemoryBudget.mebibyte),
            requestedBlocks: 0)
        if let blocker = budget.blocker {
            log.append("Shared startup gated. \(blocker.rawValue)")
            return
        }
        if let main = modules.last, main.isExecutable == true {
            guard let executable, executable.count > 0, executable.count == main.externalFileBytes,
                  SHA256.hash(data: executable).map({ String(format: "%02x", $0) }).joined() == main.inputSHA256
            else {
                log.append("Executable process preflight requires verified PE bytes from the selected SSD")
                return
            }
            let symbol = processVersion == 3 ? "metalcity_attempt_title_process_v3" :
                processVersion == 2 ? "metalcity_attempt_title_process_v2" : "metalcity_attempt_title_process_v1"
            guard let entry = EmbeddedARM64Library.symbol(symbol, in: handle, lines: &log)
            else { return }
            var process = MetalCityTitleProcessReport()
            if processVersion == 2 || processVersion == 3 {
                guard let folder, folder.startAccessingSecurityScopedResource() else {
                    log.append("Shared startup gated because the selected SSD folder could not be reopened.")
                    return
                }
                defer { folder.stopAccessingSecurityScopedResource() }
                let storage = TitleSSDStorage(folder: folder)
                var callbacks = storage.callbacks()
                var result = MetalCityTitleStorageReport()
                if processVersion == 3 {
                    guard let scratch = try? TitleScratchStorage() else {
                        log.append("Shared startup gated because private scratch storage could not be created.")
                        return
                    }
                    var scratchCallbacks = scratch.callbacks()
                    var writable = MetalCityTitleWritableReport()
                    let start = unsafeBitCast(entry, to: AttemptWritableProcess.self)
                    status = withExtendedLifetime((storage, scratch)) {
                        executable.withUnsafeBytes { bytes in
                            guard let source = bytes.bindMemory(to: UInt8.self).baseAddress else { return 1 }
                            return identity.withCString { input in
                                rows.withUnsafeMutableBufferPointer { buffer in
                                    start(input, &writable, buffer.baseAddress!, UInt32(buffer.count), source,
                                          bytes.count, &callbacks, &scratchCallbacks)
                                }
                            }
                        }
                    }
                    result = writable.storage
                    log.append("Private CRT scratch probe \(writable.scratchProbePassed == 1 ? "PASS" : "FAIL"), CRT error \(writable.scratchProbeError)")
                } else {
                    let start = unsafeBitCast(entry, to: AttemptStorageProcess.self)
                    status = withExtendedLifetime(storage) {
                        executable.withUnsafeBytes { bytes in
                            guard let source = bytes.bindMemory(to: UInt8.self).baseAddress else { return 1 }
                            return identity.withCString { input in
                                rows.withUnsafeMutableBufferPointer { buffer in
                                    start(input, &result, buffer.baseAddress!, UInt32(buffer.count), source,
                                          bytes.count, &callbacks)
                                }
                            }
                        }
                    }
                }
                process = result.process
                let probe = binaryStreamProbe ? "Shared SSD Win32 and CRT binary stream probe" : "Shared SSD path probe"
                log.append("\(probe) \(result.storageProbePassed == 1 ? "PASS" : "FAIL"), Win32 error \(result.storageProbeError)")
                log.append("Shared SSD opened \(result.filesOpened), closed \(result.filesClosed), read calls \(result.fileReads), last Win32 error \(result.fileError)")
            } else {
                let start = unsafeBitCast(entry, to: AttemptProcess.self)
                status = executable.withUnsafeBytes { bytes in
                    guard let source = bytes.bindMemory(to: UInt8.self).baseAddress else { return 1 }
                    return identity.withCString { input in
                        rows.withUnsafeMutableBufferPointer { buffer in
                            start(input, &process, buffer.baseAddress!, UInt32(buffer.count), source, bytes.count)
                        }
                    }
                }
            }
            report = process.group
            if interopProbe {
                log.append("MetalCity checked runtime interoperability v1")
                log.append("Checked CRT formatting probe \(process.reserved & 2 != 0 ? "PASS" : "FAIL")")
                log.append("Checked root-signature blob probe \(process.reserved & 4 != 0 ? "PASS" : "FAIL")")
                log.append("Guest XMem region query probe \(process.reserved & 8 != 0 ? "PASS" : "FAIL")")
                if (main.allocationHooks?.checkedTargets ?? 0) > 0 {
                    log.append("Rebased XMem hook table verification \(process.reserved & 1 != 0 ? "PASS" : "FAIL")")
                }
            }
            let mapping = rows[rows.count - 1].inspection
            let mapped = mapping.registered == 1 && mapping.relocations == main.expectedRelocations &&
                Int(mapping.functions) == main.selectedFunctions
            log.append("Executable PE mapping \(mapped ? "PASS" : "CHECK"), \(mapping.relocations) DIR64 relocations")
            log.append("Executable process context \(process.processContextReady == 1 ? "ready" : "unavailable"), checked functions \(main.selectedFunctions ?? 0)/\(main.liftedFunctions ?? 0)")
            if let count = main.directTargetsOutsideSlice {
                log.append("Executable checked roots reference \(count) direct targets outside the compiled slice")
            }
            if let hooks = main.allocationHooks, hooks.present {
                if let blocker = hooks.blocker {
                    log.append("Title XMem hook audit blocked. \(blocker)")
                } else {
                    log.append("Title XMem hook audit \(hooks.checkedTargets ?? 0)/\(hooks.targets?.count ?? 0) exported targets in the checked slice, \(hooks.checkedDirectCallees ?? 0) included direct callees, \(hooks.targetsWithDynamicDispatch ?? 0) functions with dynamic dispatch, \(hooks.directTargetsOutsideSlice ?? 0) further direct targets outside the slice")
                }
            }
            log.append("Executable entry attempted \(process.entryAttempted == 1), readiness blocker \(process.entryBlocker)")
        } else {
            guard let entry = EmbeddedARM64Library.symbol("metalcity_attempt_title_group_v1", in: handle, lines: &log)
            else { return }
            let start = unsafeBitCast(entry, to: AttemptGroup.self)
            status = identity.withCString { input in
                rows.withUnsafeMutableBufferPointer { buffer in
                    start(input, &report, buffer.baseAddress!, UInt32(buffer.count))
                }
            }
        }
        log.append("Shared startup status \(status), registered \(report.registered)/\(modules.count), bound \(report.bound), TLS blocks \(report.tlsBlocks), DLLs attached \(report.attached), detached \(report.detached)")
        let bindingsMatch = status == 0 && zip(modules, rows).allSatisfy { pair in
            let (module, row) = pair
            return row.inspection.registered == 1 && row.inspection.imports == module.imports &&
                row.inspection.invalidBindings == 0 && row.inspection.bound == module.imports - module.staticUnresolved
        }
        log.append("Shared binding plan \(bindingsMatch ? "PASS" : "CHECK")")
        for (module, row) in zip(modules, rows) {
            log.append("\(module.name) live shared registry \(row.inspection.registered), \(row.inspection.bound)/\(module.imports) imports, \(row.crossBindings) cross-module, \(row.inspection.invalidBindings) invalid")
            if row.tlsIndex != UInt32.max && row.inspection.registered == 1 && status == 0 {
                log.append("\(module.name) TLS index \(row.tlsIndex), callbacks executed \(row.tlsCallbacks)")
            }
            if row.blocker == 1, let first = module.firstUnresolved {
                log.append("\(module.name) attach gated by unresolved imports, first static slot \(first)")
            } else if row.blocker != 0 {
                let blocker = [2: "dependency", 3: "loader metadata", 4: "TLS setup",
                               5: "partial executable slice", 6: "process state"][Int(row.blocker)] ?? "unknown"
                log.append("\(module.name) attach gated by \(blocker)")
            }
            for (name, stage) in [("attach", row.attach), ("detach", row.detach)] where stage.outcome != 0 {
                log.append("\(module.name) \(name) outcome \(stage.outcome), status \(stage.status), entry RVA 0x\(String(stage.entryRVA, radix: 16)), \(stage.imports) guest imports, \(stage.checkpoints) checkpoints, \(stage.memoryChecks) memory checks, \(stage.elapsedNs) ns")
                if stage.faultAccess != 0 {
                    log.append("Memory violation in generated unit \(stage.sourceUnit) line \(stage.sourceLine), access \(stage.faultAccess), width \(stage.faultWidth)")
                }
            }
        }
        let clean = report.liveAllocations == 0 && report.liveSlots == 0
        log.append("Shared startup cleanup \(clean && status == 0 ? "PASS" : "CHECK"), \(report.liveAllocations) allocations and \(report.liveSlots) slots live, \(report.imageBytes) guest image bytes, \(report.elapsedNs) ns")
    }

    private static func appendAttach(_ report: MetalCityTitleAttachReport, names: [String: String]?,
                                     to log: inout [String]) {
        log.append("MetalCity controlled real attach v1")
        if report.benchmarkReads != 0 {
            log.append("Registered header read benchmark, \(report.benchmarkReads) reads, reference \(report.benchmarkRawNs) ns, checked \(report.benchmarkCheckedNs) ns")
        }
        if report.eligibility == 0 { log.append("Native prerequisites blocked real DLL attach") }
        let dependency = names?["dependency"] ?? "VCRuntime"
        let primary = names?["primary"] ?? "FidelityFX"
        let stages = [("\(dependency) attach", report.dependencyAttach), ("\(primary) attach", report.primaryAttach),
                      ("\(primary) detach", report.primaryDetach), ("\(dependency) detach", report.dependencyDetach)]
        for (name, stage) in stages {
            guard stage.outcome != 0 else {
                log.append("\(name) NOT RUN")
                continue
            }
            let result = stage.outcome == 1 ? "returned \(stage.status)" : "stopped, outcome \(stage.outcome), status 0x\(String(stage.status, radix: 16))"
            log.append("\(name) \(result), entry RVA 0x\(String(stage.entryRVA, radix: 16)), \(stage.imports) imports, \(stage.checkpoints) checkpoints, \(stage.memoryChecks) memory checks, \(stage.elapsedNs) ns")
            if stage.faultAccess != 0 {
                log.append("Memory violation at generated unit \(stage.sourceUnit) line \(stage.sourceLine), access \(stage.faultAccess), address 0x\(String(stage.faultAddress, radix: 16)), width \(stage.faultWidth)")
            }
        }
        let clean = report.liveAllocations == 0 && report.liveSlots == 0
        log.append("Pair attached \(report.attached == 1), detached \(report.detached == 1)")
        log.append("Attach cleanup \(clean ? "PASS" : "FAIL"), released \(report.releasedAllocations) allocations and \(report.releasedSlots) runtime slots, live \(report.liveAllocations) allocations and \(report.liveSlots) slots")
    }
}
