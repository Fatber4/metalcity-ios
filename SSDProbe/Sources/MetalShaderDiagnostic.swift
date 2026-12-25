import Foundation
import Metal
import Darwin

enum MetalShaderDiagnostic {
    static func run() throws -> String {
        guard let device = MTLCreateSystemDefaultDevice() else {
            throw DiagnosticError.noMetalDevice
        }
        let source = """
        #include <metal_stdlib>
        using namespace metal;
        kernel void metalcityBaseline(device const uint *input [[buffer(0)]],
                                      device uint *output [[buffer(1)]],
                                      uint index [[thread_position_in_grid]]) {
            output[index] = input[index] * 2u + 1u;
        }
        """
        let compileStart = ContinuousClock.now
        let library: MTLLibrary
        do { library = try device.makeLibrary(source: source, options: nil) }
        catch { throw DiagnosticError.libraryCreation(error.localizedDescription) }
        guard let function = library.makeFunction(name: "metalcityBaseline") else {
            throw DiagnosticError.functionMissing
        }
        let pipeline: MTLComputePipelineState
        do { pipeline = try device.makeComputePipelineState(function: function) }
        catch { throw DiagnosticError.pipelineCreation(error.localizedDescription) }
        let compileTime = milliseconds(from: compileStart.duration(to: ContinuousClock.now))

        let values = (0..<64).map(UInt32.init)
        let byteCount = values.count * MemoryLayout<UInt32>.stride
        let input = values.withUnsafeBytes { bytes in
            guard let baseAddress = bytes.baseAddress else { return nil as MTLBuffer? }
            return device.makeBuffer(bytes: baseAddress, length: byteCount, options: .storageModeShared)
        }
        guard let input,
              let output = device.makeBuffer(length: byteCount, options: .storageModeShared),
              let queue = device.makeCommandQueue(),
              let command = queue.makeCommandBuffer(),
              let encoder = command.makeComputeCommandEncoder() else {
            throw DiagnosticError.resourcesUnavailable
        }

        encoder.setComputePipelineState(pipeline)
        encoder.setBuffer(input, offset: 0, index: 0)
        encoder.setBuffer(output, offset: 0, index: 1)
        let width = max(1, min(pipeline.threadExecutionWidth, values.count))
        encoder.dispatchThreads(MTLSize(width: values.count, height: 1, depth: 1),
                                threadsPerThreadgroup: MTLSize(width: width, height: 1, depth: 1))
        encoder.endEncoding()
        let dispatchStart = ContinuousClock.now
        command.commit()
        command.waitUntilCompleted()
        let dispatchTime = milliseconds(from: dispatchStart.duration(to: ContinuousClock.now))
        if let error = command.error { throw DiagnosticError.dispatch(error.localizedDescription) }

        let actual = output.contents().bindMemory(to: UInt32.self, capacity: values.count)
        for index in values.indices where actual[index] != values[index] * 2 + 1 {
            throw DiagnosticError.outputMismatch(index: index, expected: values[index] * 2 + 1, actual: actual[index])
        }

        let knownFamilies: [(String, MTLGPUFamily)] = [
            ("Apple1", .apple1), ("Apple2", .apple2), ("Apple3", .apple3),
            ("Apple4", .apple4), ("Apple5", .apple5), ("Apple6", .apple6),
            ("Apple7", .apple7), ("Apple8", .apple8), ("Apple9", .apple9)
        ]
        var families = knownFamilies.compactMap { name, family in device.supportsFamily(family) ? name : nil }
        if #available(iOS 26.0, *), device.supportsFamily(.apple10) {
            families.append("Apple10")
        }
        let workingSet = ByteCountFormatter.string(fromByteCount: Int64(device.recommendedMaxWorkingSetSize), countStyle: .memory)
        let memory = MemorySnapshot.current()
        let footprint = memory.footprintBytes.map { ByteCountFormatter.string(fromByteCount: Int64($0), countStyle: .memory) } ?? "unavailable"
        let headroom = ByteCountFormatter.string(fromByteCount: Int64(memory.availableBytes), countStyle: .memory)
        let argumentTier = device.argumentBuffersSupport == .tier2 ? "Tier 2" : "Tier 1"
        return "PASS — library load: PASS; pipeline create: PASS; dispatch: PASS; output validation: PASS (64/64 values). Device: \(hardwareIdentifier()); OS: \(ProcessInfo.processInfo.operatingSystemVersionString); GPU: \(device.name); reported Apple GPU families: \(families.isEmpty ? "none from queried range" : families.joined(separator: ", ")); argument buffers: \(argumentTier); unified memory: \(device.hasUnifiedMemory); max threads/group: \(pipeline.maxTotalThreadsPerThreadgroup); recommended working set: \(workingSet); app footprint: \(footprint); app-limit headroom: \(headroom); thermal state: \(thermalLabel()); library + pipeline: \(String(format: "%.2f", compileTime)) ms; dispatch + wait: \(String(format: "%.2f", dispatchTime)) ms. This is native MSL, not translated RDNA2."
    }

    private static func hardwareIdentifier() -> String {
        var size = 0
        guard sysctlbyname("hw.machine", nil, &size, nil, 0) == 0, size > 0 else { return "unknown iOS device" }
        var machine = [CChar](repeating: 0, count: size)
        guard sysctlbyname("hw.machine", &machine, &size, nil, 0) == 0 else { return "unknown iOS device" }
        return String(cString: machine)
    }

    private static func milliseconds(from duration: Duration) -> Double {
        Double(duration.components.seconds) * 1_000 + Double(duration.components.attoseconds) / 1e15
    }

    private static func thermalLabel() -> String {
        switch ProcessInfo.processInfo.thermalState {
        case .nominal: return "nominal"
        case .fair: return "fair"
        case .serious: return "serious"
        case .critical: return "critical"
        @unknown default: return "unknown"
        }
    }

    private enum DiagnosticError: LocalizedError {
        case noMetalDevice
        case functionMissing
        case resourcesUnavailable
        case libraryCreation(String)
        case pipelineCreation(String)
        case dispatch(String)
        case outputMismatch(index: Int, expected: UInt32, actual: UInt32)

        var errorDescription: String? {
            switch self {
            case .noMetalDevice: return "No Metal device is available."
            case .functionMissing: return "The baseline Metal function was not found in the compiled library."
            case .resourcesUnavailable: return "Metal could not allocate the baseline buffers or command resources."
            case let .libraryCreation(message): return "Metal library creation failed: \(message)"
            case let .pipelineCreation(message): return "Compute pipeline creation failed: \(message)"
            case let .dispatch(message): return "Compute dispatch failed: \(message)"
            case let .outputMismatch(index, expected, actual): return "GPU result mismatch at index \(index): expected \(expected), received \(actual)."
            }
        }
    }
}
