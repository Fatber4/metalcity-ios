import Foundation
import Metal

enum TranslatedRDNA2Diagnostic {
    private static let lanes = 64
    private static let guestPage: UInt32 = 0x10000
    private static let pageBytes = 65536
    private static let level1Words = 4096
    private static let blockWords = 8192
    private static let sentinel: UInt32 = 0xDEADBEEF
    private static let cases: [(input: UInt32, exponent: Int32, expected: UInt32)] = [
        (0x3fc00000, 3, 0x41400000),
        (0x40400000, -2, 0x3f400000),
        (0x3f800000, 127, 0x7f000000),
        (0x00800000, 200, 0x64800000),
        (0x71800000, -200, 0x0d800000),
        (0x3f800000, 1000, 0x7f800000),
        (0xbf800000, 1000, 0xff800000),
        (0x3f800000, -1000, 0x00000000),
    ]

    private static let maximumCacheBytes = 64 * 1024 * 1024
    private static let cacheSetup: Result<ShaderCache, Error> = Result {
        let directory = try FileManager.default.url(for: .cachesDirectory, in: .userDomainMask,
                                                     appropriateFor: nil, create: true)
        return try ShaderCache(rootURL: directory.appendingPathComponent("MetalCity/ShaderLabMetalLibraries", isDirectory: true),
                               maximumBytes: maximumCacheBytes, maximumArtifactBytes: 16 * 1024 * 1024)
    }

    static func clearCache() async -> String {
        do {
            let cache = try cacheSetup.get()
            try await cache.invalidateAll()
            return "Shader Lab disk cache cleared (0 bytes)"
        } catch {
            return "Shader Lab disk cache clear failed: \(error.localizedDescription)"
        }
    }

    static func runCached() async -> RDNA2CompilerDiagnostic.Report {
        await RDNA2CompilerDiagnostic.measured {
            #if targetEnvironment(simulator)
            return ["BLOCKED: Translated GPU execution requires the iOS device build."]
            #else
            return await runCachedOnDevice()
            #endif
        }
    }

    private static func runCachedOnDevice() async -> [String] {
        let started = ContinuousClock.now
        guard let version = metalcity_msc_version() else {
            return ["BLOCKED: Install the converter-enabled Shader Subsystem CI IPA."]
        }
        guard let device = MTLCreateSystemDefaultDevice(), device.argumentBuffersSupport == .tier2 else {
            return ["BLOCKED: Metal Argument Buffers Tier 2 is required."]
        }

        let process = ProcessInfo.processInfo
        var lines = ["Shader Lab disk cache, process PID \(process.processIdentifier), converter \(version), GPU \(device.name)"]
        let cache: ShaderCache?
        switch cacheSetup {
        case .success(let instance):
            cache = instance
            if instance.startupDiscardedArtifacts > 0 {
                lines.append("Cache startup discarded \(instance.startupDiscardedArtifacts) untracked, incomplete or evicted artifacts")
            }
        case .failure(let error):
            cache = nil
            lines.append("Cache setup failed: \(error.localizedDescription)")
        }
        var compilerInvocations = 0
        var converterInvocations = 0
        var passed = false
        do {
            let input = try RDNA2CompilerDiagnostic.fixtureInput()
            // Update the options and ABI label when the converter bridge's fixture contract changes.
            var options = RDNA2CompilerDiagnostic.fixtureOptions
            options["rootSignature"] = "1.1:b0-space0-4dwords,t0-space2-srv,direct-cbv-srv-uav"
            options["compatibilityFlags"] = "bounds-check,disable-nan-inf-optimization"
            options["hostWave32"] = "true"
            options["deploymentTarget"] = "iOS 17.0.0"
            options["entryPoint"] = "main->metalcity_ldexp"
            let key = ShaderCacheKey(
                input: input, shaderStage: "compute", compilerVersion: RDNA2CompilerDiagnostic.revision,
                backendVersion: version, options: options,
                targetArchitecture: "iOS ARM64",
                targetGPUCompatibility: "\(device.name), tier2, \(process.operatingSystemVersionString)",
                metalLibraryFormatVersion: "MSC compute fixture binding ABI v1", schemaVersion: 2
            )
            let pipeline = try await CachedMetalLibrary.resolve(cache: cache, key: key, lines: &lines) { log in
                try autoreleasepool {
                    let converted = try convert(input: input, onCompilerInvoke: { compilerInvocations += 1 },
                                                onConverterInvoke: { converterInvocations += 1 }, lines: &log)
                    guard let bytes = metalcity_msc_copy_library(converted) else {
                        throw DiagnosticError(message: "Could not copy the converted Metal library.")
                    }
                    return bytes as Data
                }
            } prepare: { bytes, log in
                try autoreleasepool {
                    try preparePipeline(device: device, entryPoint: "metalcity_ldexp", lines: &log) {
                        var error: NSError?
                        let library = bytes.withUnsafeBytes { (buffer: UnsafeRawBufferPointer) in
                            metalcity_msc_load_library_bytes(buffer.baseAddress, buffer.count, device, &error)
                        }
                        guard let library else {
                            throw DiagnosticError(message: "Metal library load failed: \(describe(error))")
                        }
                        return library
                    }
                }
            }
            passed = autoreleasepool { dispatch(device: device, pipeline: pipeline, lines: &lines) }
        } catch {
            lines.append("Shader preparation failed: \(error.localizedDescription)")
        }
        lines.append("RDNA2 compiler invocations: \(compilerInvocations)")
        lines.append("Metal converter invocations: \(converterInvocations)")
        if let cache {
            let bytes = await cache.cacheSizeBytes()
            lines.append("Disk cache size: \(bytes) of \(maximumCacheBytes) artifact bytes")
        }
        lines.append("Cached shader diagnostic: \(passed ? "PASS" : "FAIL"), total elapsed \(elapsed(started))")
        return lines
    }

    static func run() async -> RDNA2CompilerDiagnostic.Report {
        await RDNA2CompilerDiagnostic.measured {
            #if targetEnvironment(simulator)
            return ["BLOCKED: Translated GPU execution requires the iOS device build."]
            #else
            return runOnDevice()
            #endif
        }
    }

    private static func runOnDevice() -> [String] {
        let started = ContinuousClock.now
        guard let version = metalcity_msc_version() else {
            return ["BLOCKED: Install the converter-enabled Shader Subsystem CI IPA."]
        }
        guard let device = MTLCreateSystemDefaultDevice(), device.argumentBuffersSupport == .tier2 else {
            return ["BLOCKED: Metal Argument Buffers Tier 2 is required."]
        }
        var lines = ["Converter SDK \(version) on iOS ARM64, output target iOS 17.0.0, GPU \(device.name)"]
        var passed = 0
        let iterations = 3
        for iteration in 1...iterations {
            lines.append("Iteration \(iteration)/\(iterations)")
            lines.append(memory("before translation"))
            let success = autoreleasepool { runIteration(device: device, lines: &lines) }
            lines.append(memory("after iteration \(iteration) cleanup"))
            guard success else { break }
            passed += 1
        }
        lines.append("Total elapsed \(elapsed(started)), \(passed)/\(iterations) iterations passed")
        return lines
    }

    private static func convert(input: Data? = nil, onCompilerInvoke: () -> Void = {},
                                onConverterInvoke: () -> Void = {}, lines: inout [String]) throws -> MCConvertedShader {
        try RDNA2CompilerDiagnostic.withCompiledFixture(input: input, onInvoke: onCompilerInvoke, lines: &lines) { dxil, log in
            log.append(memory("after DXIL generation"))
            let started = ContinuousClock.now
            var error: NSError?
            guard let base = dxil.baseAddress else { throw DiagnosticError(message: "Empty DXIL.") }
            onConverterInvoke()
            guard let converted = metalcity_msc_convert(base, dxil.count, &error) else {
                throw DiagnosticError(message: "DXIL to Metal conversion failed: \(describe(error))")
            }
            log.append("DXIL to Metal conversion: PASS, \(elapsed(started)), \(converted.byteCount) bytes")
            log.append(memory("after Metal conversion"))
            return converted
        }
    }

    private static func runIteration(device: MTLDevice, lines: inout [String]) -> Bool {
        do {
            let converted = try convert(lines: &lines)
            let pipeline = try preparePipeline(device: device, entryPoint: converted.entryPoint, lines: &lines) {
                var error: NSError?
                guard let library = metalcity_msc_load(converted, device, &error) else {
                    throw DiagnosticError(message: describe(error))
                }
                return library
            }
            return dispatch(device: device, pipeline: pipeline, lines: &lines)
        } catch {
            lines.append("Uncached shader preparation: FAIL, \(error.localizedDescription)")
            return false
        }
    }

    private static func preparePipeline(device: MTLDevice, entryPoint: String, lines: inout [String],
                                        load: () throws -> MTLLibrary) throws -> MTLComputePipelineState {
        let loadStart = ContinuousClock.now
        let library = try load()
        lines.append("Metal library load: PASS, \(elapsed(loadStart))")
        guard let function = library.makeFunction(name: entryPoint), function.functionType == .kernel else {
            throw DiagnosticError(message: "Expected compute function \(entryPoint). Exports: \(library.functionNames)")
        }
        lines.append("Shader entry point: \(function.name)")
        let pipelineStart = ContinuousClock.now
        let pipeline = try device.makeComputePipelineState(function: function)
        guard pipeline.maxTotalThreadsPerThreadgroup >= lanes, pipeline.threadExecutionWidth == 32 else {
            throw DiagnosticError(message: "Unexpected pipeline size or SIMD width: \(pipeline.maxTotalThreadsPerThreadgroup), \(pipeline.threadExecutionWidth)")
        }
        lines.append("Compute pipeline: PASS, \(elapsed(pipelineStart)), SIMD width \(pipeline.threadExecutionWidth)")
        lines.append(memory("after pipeline creation"))
        return pipeline
    }

    private static func dispatch(device: MTLDevice, pipeline: MTLComputePipelineState, lines: inout [String]) -> Bool {
        var stage = "Compute buffer allocation"
        do {
            let wordBytes = MemoryLayout<UInt32>.stride
            let tableCount = level1Words + 2 * blockWords
            let reportedHeapSize = metalcity_msc_heap_size()
            guard let heapSize = Int(exactly: reportedHeapSize), heapSize > 0,
                  heapSize <= device.maxBufferLength else {
                throw DiagnosticError(message: "Invalid descriptor heap size \(reportedHeapSize); Metal buffer limit is \(device.maxBufferLength) bytes.")
            }
            // The bridge validates the reflected layout: four DWORDs followed by a GPU address.
            let constantCount = 4
            let constantBytes = constantCount * wordBytes
            // The converter admits only this reflected layout. The cache key versions that ABI.
            let constantOffset = 0
            let pageTableOffset = constantBytes
            let argumentBytes = constantBytes + MemoryLayout<UInt64>.stride
            guard let table = device.makeBuffer(length: tableCount * wordBytes, options: .storageModeShared),
                  let heap = device.makeBuffer(length: heapSize, options: .storageModeShared),
                  let arguments = device.makeBuffer(length: argumentBytes, options: .storageModeShared),
                  let output = device.makeBuffer(length: pageBytes, options: .storageModeShared),
                  let queue = device.makeCommandQueue() else {
                throw DiagnosticError(message: "Could not allocate the fixture's Metal resources.")
            }
            let tableWords = table.contents().bindMemory(to: UInt32.self, capacity: tableCount)
            tableWords.initialize(repeating: 0, count: tableCount)
            // Region zero points to block one. Its page at 0x10000 maps descriptor pair 2/3.
            tableWords[0] = 1
            let pageEntry = level1Words + blockWords + 2 * Int(guestPage >> 16)
            tableWords[pageEntry] = 2
            tableWords[pageEntry + 1] = guestPage
            arguments.contents().storeBytes(of: table.gpuAddress, toByteOffset: pageTableOffset, as: UInt64.self)

            let outputWordCount = pageBytes / wordBytes
            let words = output.contents().bindMemory(to: UInt32.self, capacity: outputWordCount)
            var summaries: [String] = []
            var dispatchTime: Duration = .zero
            for test in cases {
                stage = "GPU dispatch/completion (exponent \(test.exponent))"
                for index in 0..<outputWordCount { words[index] = sentinel }
                let args = arguments.contents().advanced(by: constantOffset)
                    .bindMemory(to: UInt32.self, capacity: constantCount)
                args[0] = test.input
                args[1] = UInt32(bitPattern: test.exponent)
                args[2] = guestPage
                args[3] = 0
                guard let command = queue.makeCommandBuffer(), let encoder = command.makeComputeCommandEncoder() else {
                    throw DiagnosticError(message: "Could not create the command buffer or compute encoder.")
                }
                let caseStart = ContinuousClock.now
                encoder.setComputePipelineState(pipeline)
                metalcity_msc_bind(encoder, arguments, heap, table, output)
                encoder.dispatchThreadgroups(MTLSize(width: 1, height: 1, depth: 1),
                                              threadsPerThreadgroup: MTLSize(width: lanes, height: 1, depth: 1))
                encoder.endEncoding()
                command.commit()
                command.waitUntilCompleted()
                let caseTime = caseStart.duration(to: .now)
                dispatchTime += caseTime
                guard command.status == .completed else {
                    throw DiagnosticError(message: "Metal status \(command.status.rawValue), \(describe(command.error as NSError?))")
                }
                stage = "GPU readback (exponent \(test.exponent))"
                if let lane = (0..<lanes).first(where: { words[$0] != test.expected }) {
                    throw DiagnosticError(message: "lane \(lane) expected \(hex(test.expected)), got \(hex(words[lane]))")
                }
                if let word = (lanes..<outputWordCount).first(where: { words[$0] != sentinel }) {
                    throw DiagnosticError(message: "Output guard at word \(word) changed to \(hex(words[word]))")
                }
                summaries.append("x=\(hex(test.input)) e=\(test.exponent): \(hex(test.expected))/\(hex(words[0])) (\(milliseconds(caseTime)))")
            }
            lines.append("GPU dispatch and completion: PASS, \(milliseconds(dispatchTime)) across \(cases.count) dispatches")
            lines.append(memory("after GPU execution"))
            lines.append("Readback validation: PASS, \(cases.count * lanes) values matched and output guards intact")
            lines.append("Expected/actual float bits: " + summaries.joined(separator: ", "))
            return true
        } catch {
            lines.append("\(stage): FAIL, \(error.localizedDescription)")
            return false
        }
    }

    private static func memory(_ stage: String) -> String {
        let snapshot = MemorySnapshot.current()
        return "Memory \(stage): footprint \(RDNA2CompilerDiagnostic.format(snapshot.footprintBytes)), headroom \(RDNA2CompilerDiagnostic.format(snapshot.availableBytes))"
    }

    private static func elapsed(_ start: ContinuousClock.Instant) -> String {
        milliseconds(start.duration(to: .now))
    }

    private static func milliseconds(_ duration: Duration) -> String {
        let parts = duration.components
        return String(format: "%.2f ms", Double(parts.seconds) * 1000 + Double(parts.attoseconds) / 1e15)
    }

    private static func hex(_ value: UInt32) -> String { String(format: "%08x", value) }

    private static func describe(_ error: NSError?) -> String {
        guard let error else { return "No error details were returned." }
        return "\(error.domain) (\(error.code)): \(error.localizedDescription)"
    }

    private struct DiagnosticError: LocalizedError {
        let message: String
        var errorDescription: String? { message }
    }
}
