import Foundation
import CryptoKit
import Dispatch
import Metal

/// Temporary device harness for a packaged translated-library artifact.
/// Target architecture performs GFX10-to-DXIL and libmetalirconverter work
/// in-process on iPhone, then stores the resulting library in the target iPhone's internal app cache.
enum ShaderLabDiagnostic {
    private struct Manifest: Decodable {
        let schemaVersion: Int
        let compiler: String
        let compilerRevision: String
        let compilerVersion: String
        let intermediateRepresentation: String
        let dxilSHA256: String
        let buildLogSHA256: String
        let converterVersion: String
        let inputSHA256: String
        let shaderStage: String
        let entryPoint: String
        let elementCount: Int
        let multiplier: UInt32
        let addend: UInt32
        let metalLibrarySHA256: String
        let stages: [String: String]
    }

    struct Report {
        let lines: [String]
    }

    static func run() async -> Report {
        var lines = [
            "1 Native Metal baseline: control only; run the existing baseline button separately.",
            "2 RDNA2 decoding: pending fixture provenance.",
            "3 IR generation: pending fixture provenance.",
            "4 DXIL/backend generation: pending fixture provenance.",
            "5 Metal conversion: pending fixture provenance.",
            "6 Metal library loading: NOT RUN.",
            "7 GPU dispatch: NOT RUN.",
            "8 Output validation: NOT RUN.",
            "9 Persistent cache write: NOT RUN.",
            "10 Subsequent cache hit: NOT RUN."
        ]

        guard let manifestURL = Bundle.main.url(forResource: "ShaderLabFixture", withExtension: "json", subdirectory: "ShaderLab"),
              let inputURL = Bundle.main.url(forResource: "ShaderLabFixture", withExtension: "gfx10", subdirectory: "ShaderLab"),
              let dxilURL = Bundle.main.url(forResource: "ShaderLabFixture", withExtension: "dxil", subdirectory: "ShaderLab"),
              let buildLogURL = Bundle.main.url(forResource: "ShaderLabBuild", withExtension: "log", subdirectory: "ShaderLab"),
              let libraryURL = Bundle.main.url(forResource: "ShaderLabTranslated", withExtension: "metallib", subdirectory: "ShaderLab") else {
            lines[1] = "2 RDNA2 decoding: BLOCKED — no compiler-generated fixture is bundled."
            lines[2] = "3 IR generation: BLOCKED — no compiler-generated fixture is bundled."
            lines[3] = "4 DXIL/backend generation: BLOCKED — no compiler-generated fixture is bundled."
            lines[4] = "5 Metal conversion: BLOCKED — no converted fixture is bundled."
            return Report(lines: lines)
        }

        var currentStage = "manifest and artifact validation"
        do {
            let manifestData = try Data(contentsOf: manifestURL)
            let manifest = try JSONDecoder().decode(Manifest.self, from: manifestData)
            let inputData = try Data(contentsOf: inputURL, options: .mappedIfSafe)
            let dxilData = try Data(contentsOf: dxilURL, options: .mappedIfSafe)
            let buildLogData = try Data(contentsOf: buildLogURL, options: .mappedIfSafe)
            let buildLog = String(decoding: buildLogData, as: UTF8.self)
            guard manifest.schemaVersion == 1,
                  !manifest.compiler.isEmpty,
                  !manifest.compilerRevision.isEmpty,
                  !manifest.compilerVersion.isEmpty,
                  !manifest.intermediateRepresentation.isEmpty,
                  !manifest.dxilSHA256.isEmpty,
                  !manifest.buildLogSHA256.isEmpty,
                  !manifest.converterVersion.isEmpty,
                  manifest.shaderStage == "compute",
                  !manifest.entryPoint.isEmpty,
                  (1...4096).contains(manifest.elementCount),
                  manifest.stages["rdna2_decode"] == "PASS",
                  manifest.stages["ir_generation"] == "PASS",
                  manifest.stages["dxil_generation"] == "PASS",
                  manifest.stages["metal_conversion"] == "PASS",
                  manifest.compilerRevision.count == 40,
                  manifest.compilerRevision.allSatisfy(\.isHexDigit),
                  digest(buildLogData) == manifest.buildLogSHA256,
                  buildLog.contains("compiler_revision=\(manifest.compilerRevision)"),
                  buildLog.contains("input_sha256=\(manifest.inputSHA256)"),
                  buildLog.contains("dxil_sha256=\(manifest.dxilSHA256)"),
                  buildLog.contains("metallib_sha256=\(manifest.metalLibrarySHA256)"),
                  buildLog.contains("converter_version=\(manifest.converterVersion)"),
                  buildLog.contains("[rdna2_decode] PASS"),
                  buildLog.contains("[ir_generation] PASS"),
                  buildLog.contains("[dxil_generation] PASS"),
                  buildLog.contains("[metal_conversion] PASS") else {
                throw LabError.invalidManifest
            }
            let libraryData = try Data(contentsOf: libraryURL, options: .mappedIfSafe)
            let libraryHash = digest(libraryData)
            guard digest(inputData) == manifest.inputSHA256,
                  digest(dxilData) == manifest.dxilSHA256,
                  libraryHash == manifest.metalLibrarySHA256 else { throw LabError.artifactHashMismatch }

            lines[1] = "2 RDNA2 decoding: \(manifest.stages["rdna2_decode"]!) — \(manifest.compiler) @ \(manifest.compilerRevision)."
            lines[2] = "3 IR generation: \(manifest.stages["ir_generation"]!) — \(manifest.intermediateRepresentation)."
            lines[3] = "4 DXIL/backend generation: \(manifest.stages["dxil_generation"]!) — SHA-256 \(manifest.dxilSHA256)."
            lines[4] = "5 Metal conversion: \(manifest.stages["metal_conversion"]!) — Apple converter \(manifest.converterVersion); library hash verified."

            guard let device = MTLCreateSystemDefaultDevice() else { throw LabError.noDevice }
            let cache = try ShaderCache()
            let key = ShaderCacheKey(
                input: inputData,
                metadata: dxilData,
                shaderStage: manifest.shaderStage,
                compilerVersion: "\(manifest.compiler)@\(manifest.compilerRevision):\(manifest.compilerVersion)",
                backendVersion: "Apple-Metal-Shader-Converter@\(manifest.converterVersion)",
                options: ["ir": manifest.intermediateRepresentation, "entry": manifest.entryPoint],
                targetArchitecture: "arm64",
                targetGPUCompatibility: device.name,
                metalLibraryFormatVersion: "metallib-sha256:\(manifest.metalLibrarySHA256)"
            )

            currentStage = "Metal library loading"
            let cachedBefore = try await cache.lookup(key: key, kind: .translatedMetalLibrary)
            let dataToLoad = cachedBefore ?? libraryData
            let source = cachedBefore == nil ? "bundled compiler output" : "persistent cache hit"
            lines[5] = "6 Metal library loading: loading \(source), \(dataToLoad.count) bytes."
            let library = try makeLibrary(device: device, bytes: dataToLoad)
            guard let function = library.makeFunction(name: manifest.entryPoint) else { throw LabError.entryPointMissing(manifest.entryPoint) }
            let pipeline = try await device.makeComputePipelineState(function: function)
            lines[5] = "6 Metal library loading: PASS — library and \(manifest.entryPoint) pipeline loaded on \(device.name)."

            currentStage = "translated shader dispatch and output validation"
            let firstDispatch = try dispatch(device: device, pipeline: pipeline, count: manifest.elementCount, multiplier: manifest.multiplier, addend: manifest.addend)
            lines[6] = "7 GPU dispatch: PASS — bundled compiler output, \(manifest.elementCount) elements."
            lines[7] = "8 Output validation: PASS — \(manifest.elementCount)/\(manifest.elementCount) expected values (\(firstDispatch))."

            currentStage = "persistent cache write"
            if cachedBefore == nil {
                _ = try await cache.store(libraryData, key: key, kind: .translatedMetalLibrary)
                lines[8] = "9 Persistent cache write: PASS — \(libraryData.count) bytes stored under compiler/input/GPU-versioned key."
            } else {
                lines[8] = "9 Persistent cache write: SKIPPED — artifact was already cached before this run."
            }

            currentStage = "subsequent cache hit"
            guard let cachedAgain = try await cache.lookup(key: key, kind: .translatedMetalLibrary) else {
                throw LabError.cacheMissAfterWrite
            }
            let cachedLibrary = try makeLibrary(device: device, bytes: cachedAgain)
            guard let cachedFunction = cachedLibrary.makeFunction(name: manifest.entryPoint) else { throw LabError.entryPointMissing(manifest.entryPoint) }
            let cachedPipeline = try await device.makeComputePipelineState(function: cachedFunction)
            _ = try dispatch(device: device, pipeline: cachedPipeline, count: manifest.elementCount, multiplier: manifest.multiplier, addend: manifest.addend)
            lines[9] = "10 Subsequent cache hit: PASS — \(cachedAgain.count) bytes reloaded, dispatched, and validated again."
        } catch {
            lines.append("FAIL during \(currentStage): \(error.localizedDescription)")
        }
        return Report(lines: lines)
    }

    private static func dispatch(device: MTLDevice, pipeline: MTLComputePipelineState, count: Int, multiplier: UInt32, addend: UInt32) throws -> String {
        let values = (0..<count).map(UInt32.init)
        let byteCount = count * MemoryLayout<UInt32>.stride
        let input = values.withUnsafeBytes { bytes -> MTLBuffer? in
            guard let base = bytes.baseAddress else { return nil }
            return device.makeBuffer(bytes: base, length: byteCount, options: .storageModeShared)
        }
        guard let input,
              let output = device.makeBuffer(length: byteCount, options: .storageModeShared),
              let queue = device.makeCommandQueue(),
              let command = queue.makeCommandBuffer(),
              let encoder = command.makeComputeCommandEncoder() else { throw LabError.resourcesUnavailable }
        encoder.setComputePipelineState(pipeline)
        encoder.setBuffer(input, offset: 0, index: 0)
        encoder.setBuffer(output, offset: 0, index: 1)
        let width = max(1, min(pipeline.threadExecutionWidth, count))
        encoder.dispatchThreads(MTLSize(width: count, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: width, height: 1, depth: 1))
        encoder.endEncoding()
        command.commit()
        command.waitUntilCompleted()
        if let error = command.error { throw LabError.dispatch(error.localizedDescription) }
        let actual = output.contents().bindMemory(to: UInt32.self, capacity: count)
        for index in values.indices {
            let expected = values[index] &* multiplier &+ addend
            guard actual[index] == expected else { throw LabError.outputMismatch(index, expected, actual[index]) }
        }
        return "y = x × \(multiplier) + \(addend)"
    }

    private static func digest(_ data: Data) -> String {
        SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
    }

    private static func makeLibrary(device: MTLDevice, bytes: Data) throws -> MTLLibrary {
        let dispatchData = bytes.withUnsafeBytes { DispatchData(bytes: $0) }
        return try device.makeLibrary(data: dispatchData)
    }

    private enum LabError: LocalizedError {
        case invalidManifest, artifactHashMismatch, noDevice, entryPointMissing(String), resourcesUnavailable
        case dispatch(String), outputMismatch(Int, UInt32, UInt32), cacheMissAfterWrite
        var errorDescription: String? {
            switch self {
            case .invalidManifest: return "Fixture manifest is incomplete or does not show PASS for every compiler stage."
            case .artifactHashMismatch: return "A bundled GFX10 input, compiler DXIL output, or Metal library does not match the manifest SHA-256."
            case .noDevice: return "No Metal device is available."
            case let .entryPointMissing(name): return "Translated compute entry point \(name) was not found."
            case .resourcesUnavailable: return "Metal could not allocate Shader Lab buffers or command resources."
            case let .dispatch(message): return "Translated shader dispatch failed: \(message)"
            case let .outputMismatch(index, expected, actual): return "Translated shader output mismatch at \(index): expected \(expected), received \(actual)."
            case .cacheMissAfterWrite: return "Persistent cache lookup missed after the write stage."
            }
        }
    }
}
