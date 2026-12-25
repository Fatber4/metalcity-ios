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

    private static func runIteration(device: MTLDevice, lines: inout [String]) -> Bool {
        var stage = "RDNA2 to DXIL"
        do {
            let converted = try RDNA2CompilerDiagnostic.withCompiledFixture(lines: &lines) { dxil, log in
                log.append(memory("after DXIL generation"))
                stage = "DXIL to Metal conversion"
                let start = ContinuousClock.now
                var error: NSError?
                guard let base = dxil.baseAddress else { throw DiagnosticError(message: "Empty DXIL.") }
                guard let converted = metalcity_msc_convert(base, dxil.count, &error) else {
                    throw DiagnosticError(message: describe(error))
                }
                log.append("DXIL to Metal conversion: PASS, \(elapsed(start)), \(converted.byteCount) bytes")
                log.append(memory("after Metal conversion"))
                return converted
            }

            stage = "Metal library load"
            let loadStart = ContinuousClock.now
            var error: NSError?
            guard let library = metalcity_msc_load(converted, device, &error) else {
                throw DiagnosticError(message: describe(error))
            }
            lines.append("Metal library load: PASS, \(elapsed(loadStart))")
            stage = "Compute entry point"
            guard let function = library.makeFunction(name: converted.entryPoint), function.functionType == .kernel else {
                throw DiagnosticError(message: "Expected compute function \(converted.entryPoint). Exports: \(library.functionNames)")
            }
            lines.append("Shader entry point: \(function.name)")
            stage = "Compute pipeline"
            let pipelineStart = ContinuousClock.now
            let pipeline = try device.makeComputePipelineState(function: function)
            guard pipeline.maxTotalThreadsPerThreadgroup >= lanes, pipeline.threadExecutionWidth == 32 else {
                throw DiagnosticError(message: "Unexpected pipeline size or SIMD width: \(pipeline.maxTotalThreadsPerThreadgroup), \(pipeline.threadExecutionWidth)")
            }
            lines.append("Compute pipeline: PASS, \(elapsed(pipelineStart)), SIMD width \(pipeline.threadExecutionWidth)")
            lines.append(memory("after pipeline creation"))

            stage = "Compute buffer allocation"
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
            guard let constantOffset = Int(exactly: converted.constantOffset), constantOffset == 0,
                  let pageTableOffset = Int(exactly: converted.pageTableOffset), pageTableOffset == constantBytes else {
                throw DiagnosticError(message: "Invalid fixture argument offsets: \(converted.constantOffset), \(converted.pageTableOffset).")
            }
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
