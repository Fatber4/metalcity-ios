import Foundation
import XCTest
@testable import SSDProbe

final class ShaderSubsystemTests: XCTestCase {
    #if targetEnvironment(simulator)
    func testTranslatedGPUDiagnosticRequiresTheConverterDeviceBuild() async {
        let report = await TranslatedRDNA2Diagnostic.run()
        XCTAssertTrue(report.lines.contains { $0.hasPrefix("BLOCKED:") })
    }
    #endif

    func testLinkedCompilerEmitsDXILFromBundledGFX10() async {
        let report = await RDNA2CompilerDiagnostic.run()
        XCTAssertTrue(
            report.lines.contains { $0.hasPrefix("PASS: GFX10 decoded") },
            report.lines.joined(separator: "\n")
        )
    }

    func testDetectsBoundedDXILContainerWithoutClaimingRDNA2Translation() {
        let result = ShaderFormatDetector.detect(makeContainer(partFourCC: "DXIL"))
        XCTAssertEqual(result.format, .dxilContainer)
        XCTAssertTrue(result.diagnostic.contains("not evidence of RDNA2"))
    }

    func testRejectsOutOfBoundsContainerPart() {
        var fixture = makeContainer(partFourCC: "DXIL")
        fixture[32] = 0xff
        fixture[33] = 0xff
        fixture[34] = 0xff
        fixture[35] = 0x7f
        XCTAssertEqual(ShaderFormatDetector.detect(fixture).format, .unknown)
    }

    func testRejectsInvalidPartAfterDXIL() {
        var fixture = Data("DXBC".utf8)
        fixture.append(Data(repeating: 0, count: 16))
        appendLE(1, to: &fixture)
        appendLE(52, to: &fixture)
        appendLE(2, to: &fixture)
        appendLE(40, to: &fixture)
        appendLE(0xffff_ffff, to: &fixture)
        fixture.append(Data("DXIL".utf8))
        appendLE(4, to: &fixture)
        fixture.append(Data(repeating: 0, count: 4))
        XCTAssertEqual(ShaderFormatDetector.detect(fixture).format, .unknown)
    }

    func testEmptyInputIsInvalidAndUnknownNonemptyInputIsUnsupported() async throws {
        let service = ShaderTranslationService(backend: nil, cache: nil)
        let key = makeKey(Data())
        let empty = await service.translate(ShaderInput(bytes: Data(), sourceDescription: "empty"), key: key)
        XCTAssertEqual(empty.status, .invalidInput)

        let unknownBytes = Data([0x01, 0x02, 0x03, 0x04])
        let unknown = await service.translate(ShaderInput(bytes: unknownBytes, sourceDescription: "unknown"), key: makeKey(unknownBytes))
        XCTAssertEqual(unknown.status, .unsupportedShader)
    }

    func testRecognizedDXILInputReportsBackendUnavailableInsteadOfSuccess() async throws {
        let fixture = makeContainer(partFourCC: "DXIL")
        let service = ShaderTranslationService(backend: nil, cache: nil)
        let result = await service.translate(ShaderInput(bytes: fixture, sourceDescription: "synthetic-container"), key: makeKey(fixture))
        XCTAssertEqual(result.status, .backendUnavailable)
        XCTAssertNil(result.artifact)
    }

    func testExplicitGFX10InputRequiresMetadataAndStillDoesNotClaimTranslation() async throws {
        let service = ShaderTranslationService(backend: nil, cache: nil)
        let bytes = Data([0x00, 0x00, 0x81, 0xbf])
        let missingMetadata = await service.translate(
            ShaderInput(bytes: bytes, sourceDescription: "synthetic", formatHint: .xboxRDNA2GFX10),
            key: makeKey(bytes)
        )
        XCTAssertEqual(missingMetadata.status, .invalidInput)

        let described = await service.translate(
            ShaderInput(bytes: bytes, sourceDescription: "synthetic", declaredShaderStage: "compute", metadata: Data([1]), formatHint: .xboxRDNA2GFX10),
            key: makeKey(bytes, stage: "compute", metadata: Data([1]))
        )
        XCTAssertEqual(described.status, .backendUnavailable)
        XCTAssertNil(described.artifact)
    }

    func testServiceRefusesBackendOutputWithUnsupportedInstructions() async throws {
        let fixture = makeContainer(partFourCC: "DXIL")
        let backend = TestBackend(output: ShaderBackendOutput(kind: .metalLibrary, artifact: Data([1]), unsupportedInstructions: ["v_fake_opcode"], diagnostics: []))
        let service = ShaderTranslationService(backend: backend, cache: nil)
        let result = await service.translate(ShaderInput(bytes: fixture, sourceDescription: "test"), key: makeKey(fixture))
        XCTAssertEqual(result.status, .unsupportedShader)
        XCTAssertNil(result.artifact)
    }

    func testServiceDoesNotCallDXILAnEndToEndTranslation() async throws {
        let fixture = makeContainer(partFourCC: "DXIL")
        let backend = TestBackend(output: ShaderBackendOutput(kind: .dxil, artifact: Data([1]), unsupportedInstructions: [], diagnostics: []))
        let service = ShaderTranslationService(backend: backend, cache: nil)
        let result = await service.translate(ShaderInput(bytes: fixture, sourceDescription: "test"), key: makeKey(fixture))
        XCTAssertEqual(result.status, .translationFailure)
        XCTAssertNil(result.artifact)
    }

    func testCacheWritesReadsAndSeparatesKeys() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let cache = try ShaderCache(rootURL: root, maximumBytes: 1024)
        let input = makeContainer(partFourCC: "DXIL")
        let key = makeKey(input)
        let artifact = Data([0x4d, 0x54, 0x4c, 0x42])
        let writeResult = try await cache.store(artifact, key: key, kind: .translatedMetalLibrary)
        let cachedArtifact = try await cache.lookup(key: key, kind: .translatedMetalLibrary)
        let mismatchedGPU = try await cache.lookup(key: makeKey(input, gpu: "other-device"), kind: .translatedMetalLibrary)
        let byteCount = await cache.cacheSizeBytes()
        XCTAssertEqual(writeResult, .written)
        XCTAssertEqual(cachedArtifact, artifact)
        XCTAssertNil(mismatchedGPU)
        XCTAssertEqual(byteCount, artifact.count)
        let duplicate = try await cache.store(artifact, key: key, kind: .translatedMetalLibrary)
        XCTAssertEqual(duplicate, .duplicate)
    }

    func testCacheEvictsOldestEntryToConfiguredLimit() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let cache = try ShaderCache(rootURL: root, maximumBytes: 8)
        let input = makeContainer(partFourCC: "DXIL")
        let key = makeKey(input)
        _ = try await cache.store(Data(repeating: 1, count: 6), key: key, kind: .dxil)
        try await Task.sleep(nanoseconds: 20_000_000)
        let otherKey = makeKey(Data(input.reversed()))
        _ = try await cache.store(Data(repeating: 2, count: 6), key: otherKey, kind: .dxil)
        let byteCount = await cache.cacheSizeBytes()
        let evicted = try await cache.lookup(key: key, kind: .dxil)
        let retained = try await cache.lookup(key: otherKey, kind: .dxil)
        XCTAssertLessThanOrEqual(byteCount, 8)
        XCTAssertNil(evicted)
        XCTAssertEqual(retained?.count, 6)
    }

    func testCacheCanBeClearedWithoutTouchingOtherApplicationData() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let cache = try ShaderCache(rootURL: root, maximumBytes: 1024)
        let input = makeContainer(partFourCC: "DXIL")
        let key = makeKey(input)
        _ = try await cache.store(Data([1, 2, 3]), key: key, kind: .translatedMetalLibrary)
        try await cache.invalidateAll()
        let byteCount = await cache.cacheSizeBytes()
        let cached = try await cache.lookup(key: key, kind: .translatedMetalLibrary)
        XCTAssertEqual(byteCount, 0)
        XCTAssertNil(cached)
    }

    func testCacheKeyIsCanonicalAndVersionsInvalidate() {
        let input = Data([1, 2, 3])
        func key(compiler: String = "commit-a", converter: String = "4.0.1",
                 options: [String: String], schema: Int = 2) -> String {
            ShaderCacheKey(input: input, shaderStage: "compute", compilerVersion: compiler,
                           backendVersion: converter, options: options, targetArchitecture: "iOS ARM64",
                           targetGPUCompatibility: "test GPU", metalLibraryFormatVersion: "test ABI",
                           schemaVersion: schema).identifier
        }
        let options = ["bounds": "on", "wave": "32"]
        let original = key(options: options)
        XCTAssertEqual(original, key(options: ["wave": "32", "bounds": "on"]))
        XCTAssertNotEqual(original, key(compiler: "commit-b", options: options))
        XCTAssertNotEqual(original, key(converter: "4.0.2", options: options))
        XCTAssertNotEqual(original, key(options: ["bounds": "off", "wave": "32"]))
        XCTAssertNotEqual(original, key(options: options, schema: 3))
    }

    func testReopenedDiskCacheBypassesBuildAndRecoversRejectedLibrary() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let key = makeKey(Data([7]))
        let original = Data([1, 2, 3])
        let replacement = Data([4, 5, 6])
        do {
            let writer = try ShaderCache(rootURL: root, maximumBytes: 64)
            _ = try await writer.store(original, key: key, kind: .translatedMetalLibrary)
        }
        let reader = try ShaderCache(rootURL: root, maximumBytes: 64)
        var buildCalls = 0
        var lines: [String] = []
        let cached = try await CachedMetalLibrary.resolve(cache: reader, key: key, lines: &lines) { _ in
            buildCalls += 1
            return replacement
        } prepare: { bytes, _ in bytes }
        XCTAssertEqual(cached, original)
        XCTAssertEqual(buildCalls, 0)
        XCTAssertTrue(lines.contains { $0.contains("Disk cache HIT") })

        var prepared: [Data] = []
        let recovered = try await CachedMetalLibrary.resolve(cache: reader, key: key, lines: &lines) { _ in
            buildCalls += 1
            return replacement
        } prepare: { bytes, _ in
            prepared.append(bytes)
            guard bytes == replacement else { throw ShaderCacheError.invalidArtifact }
            return bytes
        }
        XCTAssertEqual(recovered, replacement)
        XCTAssertEqual(prepared, [original, replacement])
        XCTAssertEqual(buildCalls, 1)
        XCTAssertTrue(lines.contains("Cache entry invalidated"))
        let saved = try await reader.lookup(key: key, kind: .translatedMetalLibrary)
        XCTAssertEqual(saved, replacement)
    }

    func testCacheRecoversInterruptedWritesAndRejectsSameSizeCorruption() async throws {
        let fileManager = FileManager.default
        let root = fileManager.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? fileManager.removeItem(at: root) }
        let key = makeKey(Data([7]))
        let missingKey = makeKey(Data([8]))
        let orphanKey = makeKey(Data([9]))
        let artifact = Data([1, 2, 3])
        do {
            let writer = try ShaderCache(rootURL: root, maximumBytes: 64)
            _ = try await writer.store(artifact, key: key, kind: .translatedMetalLibrary)
            _ = try await writer.store(artifact, key: missingKey, kind: .translatedMetalLibrary)
        }
        func url(for key: ShaderCacheKey) -> URL {
            root.appendingPathComponent("translated/\(key.identifier).metallib")
        }
        try Data([0, 0, 0]).write(to: url(for: key))
        try fileManager.removeItem(at: url(for: missingKey))
        try artifact.write(to: url(for: orphanKey))
        let reader = try ShaderCache(rootURL: root, maximumBytes: 64)
        XCTAssertFalse(fileManager.fileExists(atPath: url(for: orphanKey).path))
        let missing = try await reader.lookup(key: missingKey, kind: .translatedMetalLibrary)
        XCTAssertNil(missing)
        let corrupt = try await reader.lookup(key: key, kind: .translatedMetalLibrary)
        XCTAssertNil(corrupt)
        XCTAssertFalse(fileManager.fileExists(atPath: url(for: key).path))
        let size = await reader.cacheSizeBytes()
        XCTAssertEqual(size, 0)
    }

    func testCacheReopensWithinLowerLimitAndRecoversMalformedManifest() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let first = makeKey(Data([1]))
        let second = makeKey(Data([2]))
        let artifact = Data(repeating: 3, count: 6)
        do {
            let writer = try ShaderCache(rootURL: root, maximumBytes: 16)
            _ = try await writer.store(artifact, key: first, kind: .translatedMetalLibrary)
            try await Task.sleep(nanoseconds: 20_000_000)
            _ = try await writer.store(artifact, key: second, kind: .translatedMetalLibrary)
        }
        do {
            let bounded = try ShaderCache(rootURL: root, maximumBytes: 8)
            let evicted = try await bounded.lookup(key: first, kind: .translatedMetalLibrary)
            let retained = try await bounded.lookup(key: second, kind: .translatedMetalLibrary)
            XCTAssertNil(evicted)
            XCTAssertEqual(retained, artifact)
        }
        try Data("{".utf8).write(to: root.appendingPathComponent("manifest.json"), options: .atomic)
        let recovered = try ShaderCache(rootURL: root, maximumBytes: 8)
        let removed = try await recovered.lookup(key: second, kind: .translatedMetalLibrary)
        XCTAssertNil(removed)
        let discardedArtifacts = await recovered.startupDiscardedArtifacts
        XCTAssertEqual(discardedArtifacts, 1)
        let write = try await recovered.store(artifact, key: second, kind: .translatedMetalLibrary)
        XCTAssertEqual(write, .written)
    }

    func testInputReadIsBoundedAndReadsOnlyTheSelectedFile() async throws {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        let bytes = makeContainer(partFourCC: "DXIL")
        try bytes.write(to: url)
        defer { try? FileManager.default.removeItem(at: url) }
        let input = try await ShaderInput.read(from: url, maximumBytes: 64, chunkBytes: 7)
        XCTAssertEqual(input.bytes, bytes)
        XCTAssertEqual(input.sourceDescription, url.lastPathComponent)
    }

    func testInputReadRejectsFileAboveMemoryBound() async throws {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try Data(repeating: 0, count: 16).write(to: url)
        defer { try? FileManager.default.removeItem(at: url) }
        do {
            _ = try await ShaderInput.read(from: url, maximumBytes: 8, chunkBytes: 4)
            XCTFail("Expected the bounded read to reject this file.")
        } catch is ShaderInputReadError {
            // Expected: the whole file is not buffered.
        }
    }

    private func makeKey(_ input: Data, gpu: String = "test-gpu", stage: String = "unspecified", metadata: Data? = nil) -> ShaderCacheKey {
        ShaderCacheKey(input: input, metadata: metadata, shaderStage: stage, compilerVersion: "test-compiler", backendVersion: "test-backend", options: ["mode": "strict"], targetArchitecture: "arm64", targetGPUCompatibility: gpu, metalLibraryFormatVersion: "test-format")
    }

    private func makeContainer(partFourCC: String) -> Data {
        let partPayload = Data([0x01, 0x02, 0x03, 0x04])
        let partOffset: UInt32 = 36
        let totalSize = UInt32(36 + 8 + partPayload.count)
        var bytes = Data("DXBC".utf8)
        bytes.append(Data(repeating: 0, count: 16))
        appendLE(1, to: &bytes)
        appendLE(totalSize, to: &bytes)
        appendLE(1, to: &bytes)
        appendLE(partOffset, to: &bytes)
        bytes.append(Data(partFourCC.utf8))
        appendLE(UInt32(partPayload.count), to: &bytes)
        bytes.append(partPayload)
        return bytes
    }

    private func appendLE(_ value: UInt32, to data: inout Data) {
        data.append(UInt8(value & 0xff))
        data.append(UInt8((value >> 8) & 0xff))
        data.append(UInt8((value >> 16) & 0xff))
        data.append(UInt8((value >> 24) & 0xff))
    }
}

private struct TestBackend: ShaderTranslationBackend {
    let compilerVersion = "test-compiler"
    let backendVersion = "test-backend"
    let output: ShaderBackendOutput

    func translate(_ input: ShaderInput, detection: ShaderFormatDetection) async throws -> ShaderBackendOutput {
        output
    }
}
