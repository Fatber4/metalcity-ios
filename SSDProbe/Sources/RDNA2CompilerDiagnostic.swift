import CryptoKit
import Foundation

/// Runs the linked compiler on the bundled synthetic GFX10 input. This stage
/// ends at DXIL and does not dispatch a Metal shader.
enum RDNA2CompilerDiagnostic {
    private static let fixtureSHA256 = "e5ae48fb87de34e163d8f89f0a42fe507e94bf3891c73157a48d45ef6db526f9"
    private static let referenceDXILSHA256 = "d974eaa44e33bd58db62878ef220b0981d19eab7c44571ebfa23b702cb035387"
    static let revision = "36930a80903423245552408fea77ebf63c233739"
    private static let userSGPRs: UInt32 = 5
    private static let rsrc2: UInt32 = 0
    private static let threadCount: UInt32 = 64
    private static let wave64: UInt8 = 1

    static var fixtureOptions: [String: String] {
        ["userSGPRs": String(userSGPRs), "rsrc2": String(rsrc2),
         "threadCountX": String(threadCount), "guestWave64": String(wave64)]
    }

    struct Report: Sendable {
        let lines: [String]
    }

    private struct Samples: Sendable {
        var maximumFootprint: UInt64?
        var minimumHeadroom: UInt64
        var count: Int

        mutating func record(_ snapshot: MemorySnapshot) {
            if let footprint = snapshot.footprintBytes {
                maximumFootprint = max(maximumFootprint ?? 0, footprint)
            }
            minimumHeadroom = min(minimumHeadroom, snapshot.availableBytes)
            count += 1
        }
    }

    static func run() async -> Report {
        await measured {
            var lines: [String] = []
            do {
                try withCompiledFixture(lines: &lines) { _, _ in }
                lines.append("Metal conversion and GPU output validation were not run")
            } catch {
                lines.append("FAIL: \(error.localizedDescription)")
            }
            return lines
        }
    }

    static func measured(_ operation: @escaping @Sendable () async -> [String]) async -> Report {
        let before = MemorySnapshot.current()
        let sampler = Task.detached(priority: .utility) {
            var samples = Samples(maximumFootprint: nil, minimumHeadroom: before.availableBytes, count: 0)
            samples.record(before)
            while !Task.isCancelled {
                samples.record(MemorySnapshot.current())
                try? await Task.sleep(for: .milliseconds(20))
            }
            return samples
        }
        let result = await Task.detached(priority: .userInitiated) { await operation() }.value
        let after = MemorySnapshot.current()
        sampler.cancel()
        let samples = await sampler.value
        var lines = result
        lines.append("Memory before: footprint \(format(before.footprintBytes)), process headroom \(format(before.availableBytes))")
        lines.append("Memory sampled peak: footprint \(format(samples.maximumFootprint)), minimum process headroom \(format(samples.minimumHeadroom)); \(samples.count) samples, 20 ms interval")
        lines.append("Memory after releasing temporary resources: footprint \(format(after.footprintBytes)), process headroom \(format(after.availableBytes))")
        return Report(lines: lines)
    }

    static func withCompiledFixture<T>(
        input fixture: Data? = nil,
        onInvoke: () -> Void = {},
        lines: inout [String],
        useDXIL: (UnsafeRawBufferPointer, inout [String]) throws -> T
    ) throws -> T {
        #if targetEnvironment(simulator)
        let environment = "iOS Simulator"
        #else
        let environment = "iOS device"
        #endif
        lines.append("RDNA2 to DXIL on \(environment), BareMetalVI @ \(revision)")
        let input = try fixture ?? fixtureInput()
        let inputHash = digest(input)
        lines.append("Input: \(input.count) bytes, SHA-256 \(inputHash)")
        guard inputHash == fixtureSHA256 else {
            throw FixtureError("Fixture hash differs from the pinned synthetic input.")
        }

        var output = MetalCityShaderBuffer(bytes: nil, length: 0, capacity: 0)
        defer { metalcity_shader_buffer_release(&output) }
        var error = [CChar](repeating: 0, count: 1024)
        let started = ContinuousClock.now
        onInvoke()
        let status = input.withUnsafeBytes { inputBytes in
            error.withUnsafeMutableBufferPointer { errorBytes in
                metalcity_translate_gfx10_compute(
                    inputBytes.bindMemory(to: UInt8.self).baseAddress, input.count,
                    userSGPRs, rsrc2, threadCount, wave64, &output, errorBytes.baseAddress, errorBytes.count
                )
            }
        }
        let duration = started.duration(to: .now)
        let milliseconds = Double(duration.components.seconds) * 1_000
            + Double(duration.components.attoseconds) / 1e15
        lines.append(String(format: "Compiler elapsed: %.2f ms, status %d", milliseconds, status))
        guard status == 0 else {
            throw FixtureError(String(cString: error))
        }
        lines.append("RDNA2 decode: PASS")
        lines.append("IR generation and control-flow/resource lowering: PASS")
        guard let bytes = output.bytes, output.length > 0 else {
            throw FixtureError("Compiler returned an empty output buffer.")
        }

        // The borrowed view ends before the Rust allocation is released.
        let validation: (ShaderFormatDetection, String) = {
            let view = Data(bytesNoCopy: UnsafeMutableRawPointer(bytes), count: output.length, deallocator: .none)
            return (ShaderFormatDetector.detect(view), digest(view))
        }()
        let outputLength = output.length
        lines.append("Output: \(outputLength) bytes, SHA-256 \(validation.1)")
        guard validation.0.format == .dxilContainer else {
            throw FixtureError(validation.0.diagnostic)
        }
        lines.append("DXIL emission and container check: PASS")
        guard validation.1 == referenceDXILSHA256 else {
            throw FixtureError("DXIL differs from the pinned host reference.")
        }
        lines.append("DXIL reference hash: PASS")
        lines.append("PASS: GFX10 decoded and emitted a structurally bounded DXIL container")
        return try useDXIL(UnsafeRawBufferPointer(start: bytes, count: outputLength), &lines)
    }

    static func fixtureInput() throws -> Data {
        guard let url = Bundle.main.url(forResource: "ShaderLabFixture", withExtension: "gfx10") else {
            throw FixtureError("Bundled synthetic GFX10 input is missing.")
        }
        let input = try Data(contentsOf: url, options: .mappedIfSafe)
        guard digest(input) == fixtureSHA256 else {
            throw FixtureError("Fixture hash differs from the pinned synthetic input.")
        }
        return input
    }

    private struct FixtureError: LocalizedError {
        let errorDescription: String?
        init(_ description: String) { errorDescription = description }
    }

    private static func digest(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    static func format(_ bytes: UInt64?) -> String {
        guard let bytes else { return "unavailable" }
        return ByteCountFormatter.string(fromByteCount: Int64(clamping: bytes), countStyle: .memory)
    }
}
