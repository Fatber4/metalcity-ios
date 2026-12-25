import Foundation
import CryptoKit

enum ShaderFormat: String, Codable, Sendable {
    case xboxRDNA2GFX10
    case dxilContainer
    case dxbcContainerWithoutDXIL
    case unknown
}

enum ShaderInputFormatHint: Sendable {
    case autoDetect
    /// Only a verified container parser or compiler adapter may set this. A file extension is not enough.
    case xboxRDNA2GFX10
}

enum ShaderTranslationStatus: String, Codable, Sendable {
    case translated
    case invalidInput
    case unsupportedShader
    case translationFailure
    case backendFailure
    case backendUnavailable
}

struct ShaderInput: Sendable {
    let bytes: Data
    let sourceDescription: String
    let declaredShaderStage: String?
    let metadata: Data?
    let formatHint: ShaderInputFormatHint

    init(bytes: Data, sourceDescription: String, declaredShaderStage: String? = nil, metadata: Data? = nil, formatHint: ShaderInputFormatHint = .autoDetect) {
        self.bytes = bytes
        self.sourceDescription = sourceDescription
        self.declaredShaderStage = declaredShaderStage
        self.metadata = metadata
        self.formatHint = formatHint
    }

    /// Reads one bounded shader input from a URL already covered by the caller's security scope.
    /// It never scans sibling files or copies a containing game directory.
    static func read(from url: URL, maximumBytes: Int = 16 * 1_024 * 1_024, chunkBytes: Int = 64 * 1_024, progress: (@Sendable (Int64, Int64) -> Void)? = nil) async throws -> ShaderInput {
        try await Task.detached(priority: .userInitiated) {
            let attributes = try FileManager.default.attributesOfItem(atPath: url.path)
            let expected = (attributes[.size] as? NSNumber)?.int64Value ?? -1
            guard expected >= 0, expected <= Int64(maximumBytes) else {
                throw ShaderInputReadError.exceedsBound(limit: maximumBytes, actual: expected)
            }
            let handle = try FileHandle(forReadingFrom: url)
            defer { try? handle.close() }

            var bytes = Data()
            bytes.reserveCapacity(Int(expected))
            var completed: Int64 = 0
            while true {
                try Task.checkCancellation()
                let part = try handle.read(upToCount: max(1, chunkBytes)) ?? Data()
                if part.isEmpty { break }
                guard bytes.count <= maximumBytes - part.count else {
                    throw ShaderInputReadError.exceedsBound(limit: maximumBytes, actual: Int64(bytes.count + part.count))
                }
                bytes.append(part)
                completed += Int64(part.count)
                progress?(completed, expected)
            }
            guard Int64(bytes.count) == expected else {
                throw ShaderInputReadError.fileChangedDuringRead(expected: expected, actual: Int64(bytes.count))
            }
            return ShaderInput(bytes: bytes, sourceDescription: url.lastPathComponent)
        }.value
    }
}

enum ShaderInputReadError: LocalizedError {
    case exceedsBound(limit: Int, actual: Int64)
    case fileChangedDuringRead(expected: Int64, actual: Int64)

    var errorDescription: String? {
        switch self {
        case let .exceedsBound(limit, actual): return "Shader input exceeds the \(limit)-byte read bound (reported size: \(actual))."
        case let .fileChangedDuringRead(expected, actual): return "Shader input changed or ended early during the bounded read (expected \(expected), received \(actual))."
        }
    }
}

struct ShaderFormatDetection: Sendable {
    let format: ShaderFormat
    let diagnostic: String
}

enum ShaderFormatDetector {
    static func detect(_ data: Data) -> ShaderFormatDetection {
        guard !data.isEmpty else {
            return ShaderFormatDetection(format: .unknown, diagnostic: "Input is empty.")
        }
        guard data.count >= 32, data.prefix(4) == Data("DXBC".utf8) else {
            return ShaderFormatDetection(format: .unknown, diagnostic: "No verified DXBC/DXIL container signature; raw RDNA2 code requires a separate compiler input adapter.")
        }

        let declaredSize = readUInt32(data, at: 24)
        let partCount = readUInt32(data, at: 28)
        guard let declaredSize, let partCount,
              declaredSize == data.count,
              partCount <= 4096,
              32 + Int(partCount) * 4 <= data.count else {
            return ShaderFormatDetection(format: .unknown, diagnostic: "Malformed DXBC container header or part table.")
        }

        let tableEnd = 32 + Int(partCount) * 4
        var containsDXIL = false
        for index in 0..<Int(partCount) {
            guard let offset = readUInt32(data, at: 32 + index * 4) else {
                return ShaderFormatDetection(format: .unknown, diagnostic: "Truncated DXBC part offset table.")
            }
            let partStart = Int(offset)
            guard partStart >= tableEnd,
                  partStart <= data.count - 8,
                  let partSize = readUInt32(data, at: partStart + 4),
                  Int(partSize) <= data.count - partStart - 8 else {
                return ShaderFormatDetection(format: .unknown, diagnostic: "DXBC part offset or size is out of bounds.")
            }
            if data[partStart..<(partStart + 4)] == Data("DXIL".utf8) {
                containsDXIL = true
            }
        }
        if containsDXIL {
            return ShaderFormatDetection(format: .dxilContainer, diagnostic: "Structurally bounded DXIL container detected; this is not evidence of RDNA2 decoding.")
        }
        return ShaderFormatDetection(format: .dxbcContainerWithoutDXIL, diagnostic: "Valid DXBC container structure, but no DXIL part was found.")
    }

    private static func readUInt32(_ data: Data, at offset: Int) -> UInt32? {
        guard offset >= 0, offset <= data.count - 4 else { return nil }
        return data.withUnsafeBytes { rawBuffer in
            let bytes = rawBuffer.bindMemory(to: UInt8.self)
            return UInt32(bytes[offset])
                | (UInt32(bytes[offset + 1]) << 8)
                | (UInt32(bytes[offset + 2]) << 16)
                | (UInt32(bytes[offset + 3]) << 24)
        }
    }
}

struct ShaderCacheKey: Sendable {
    let inputSHA256: String
    let metadataSHA256: String
    let shaderStage: String
    let compilerVersion: String
    let backendVersion: String
    let options: [String: String]
    let targetArchitecture: String
    let targetGPUCompatibility: String
    let metalLibraryFormatVersion: String
    let schemaVersion: Int

    init(input: Data, metadata: Data? = nil, shaderStage: String = "unspecified", compilerVersion: String, backendVersion: String, options: [String: String], targetArchitecture: String, targetGPUCompatibility: String, metalLibraryFormatVersion: String, schemaVersion: Int = 1) {
        self.inputSHA256 = SHA256.hash(data: input).map { String(format: "%02x", $0) }.joined()
        self.metadataSHA256 = SHA256.hash(data: metadata ?? Data()).map { String(format: "%02x", $0) }.joined()
        self.shaderStage = shaderStage
        self.compilerVersion = compilerVersion
        self.backendVersion = backendVersion
        self.options = options
        self.targetArchitecture = targetArchitecture
        self.targetGPUCompatibility = targetGPUCompatibility
        self.metalLibraryFormatVersion = metalLibraryFormatVersion
        self.schemaVersion = schemaVersion
    }

    var identifier: String {
        let optionPairs = options.keys.sorted().map { optionKey in
            let optionValue = options[optionKey] ?? ""
            return "\(optionKey.utf8.count):\(optionKey)\(optionValue.utf8.count):\(optionValue)"
        }.joined()
        let fields = [inputSHA256, metadataSHA256, shaderStage, compilerVersion, backendVersion, optionPairs, targetArchitecture, targetGPUCompatibility, metalLibraryFormatVersion]
        // Preserve identifiers for existing schema-1 callers.
        let versionedFields = schemaVersion == 1 ? fields : fields + [String(schemaVersion)]
        let canonical = versionedFields.map { "\($0.utf8.count):\($0)" }.joined()
        return SHA256.hash(data: Data(canonical.utf8)).map { String(format: "%02x", $0) }.joined()
    }
}

enum ShaderCacheArtifactKind: String, Codable, CaseIterable, Sendable {
    case dxil
    case translatedMetalLibrary
    case pipelineMetadata
    case metalBinaryArchive

    var directoryName: String {
        switch self {
        case .dxil, .translatedMetalLibrary: return "translated"
        case .pipelineMetadata: return "pipelines"
        case .metalBinaryArchive: return "archives"
        }
    }

    var fileExtension: String {
        switch self {
        case .dxil: return "dxil"
        case .translatedMetalLibrary: return "metallib"
        case .pipelineMetadata: return "json"
        case .metalBinaryArchive: return "metalarc"
        }
    }
}

enum ShaderCacheWriteResult: Sendable, Equatable {
    case written
    case duplicate
}

enum ShaderCacheError: Error {
    case artifactExceedsCacheLimit
    case invalidArtifact
}

actor ShaderCache {
    private struct Entry: Codable {
        let identifier: String
        let kind: ShaderCacheArtifactKind
        let relativePath: String
        let byteCount: Int
        let artifactSHA256: String
        var lastAccess: Date
    }

    private struct Manifest: Codable {
        var schemaVersion = 1
        var entries: [String: Entry] = [:]
    }

    let rootURL: URL
    let maximumBytes: Int
    let startupDiscardedArtifacts: Int
    private let maximumArtifactBytes: Int
    private let fileManager: FileManager
    private var manifest = Manifest()
    private let encoder: JSONEncoder

    init(rootURL: URL? = nil, maximumBytes: Int = 512 * 1_024 * 1_024, maximumArtifactBytes: Int? = nil, fileManager: FileManager = .default) throws {
        self.fileManager = fileManager
        self.maximumBytes = max(0, maximumBytes)
        self.maximumArtifactBytes = max(0, min(maximumBytes, maximumArtifactBytes ?? maximumBytes))
        self.encoder = JSONEncoder()
        self.encoder.outputFormatting = [.sortedKeys]

        if let rootURL {
            self.rootURL = rootURL
        } else {
            let support = try fileManager.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
            self.rootURL = support.appendingPathComponent("MetalCity/ShaderCache", isDirectory: true)
        }

        try fileManager.createDirectory(at: self.rootURL, withIntermediateDirectories: true)
        for name in ["translated", "metadata", "pipelines", "archives"] {
            let directory = self.rootURL.appendingPathComponent(name, isDirectory: true)
            try fileManager.createDirectory(at: directory, withIntermediateDirectories: true)
            guard try directory.resourceValues(forKeys: [.isSymbolicLinkKey]).isSymbolicLink == false else {
                throw ShaderCacheError.invalidArtifact
            }
        }
        let manifestURL = self.rootURL.appendingPathComponent("manifest.json")
        let recovery = try Self.reconcile(root: self.rootURL, manifestURL: manifestURL,
                                         maximumBytes: self.maximumBytes, maximumArtifactBytes: self.maximumArtifactBytes,
                                         fileManager: fileManager)
        self.manifest = recovery.manifest
        self.startupDiscardedArtifacts = recovery.discarded
    }

    func lookup(key: ShaderCacheKey, kind: ShaderCacheArtifactKind, reportInvalidEntry: Bool = false) throws -> Data? {
        let recordID = Self.recordID(key.identifier, kind)
        guard var entry = manifest.entries[recordID] else { return nil }
        let url = rootURL.appendingPathComponent(entry.relativePath)
        let data: Data
        do {
            let values = try url.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey, .isSymbolicLinkKey])
            guard values.isRegularFile == true, values.isSymbolicLink == false, values.fileSize == entry.byteCount else {
                throw ShaderCacheError.invalidArtifact
            }
            data = try Data(contentsOf: url, options: .mappedIfSafe)
            let digest = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
            guard data.count == entry.byteCount, digest == entry.artifactSHA256 else {
                throw ShaderCacheError.invalidArtifact
            }
        } catch {
            try invalidate(recordID: recordID, entry: entry)
            if reportInvalidEntry { throw ShaderCacheError.invalidArtifact }
            return nil
        }
        entry.lastAccess = Date()
        manifest.entries[recordID] = entry
        try saveManifest()
        return data
    }

    @discardableResult
    func store(_ data: Data, key: ShaderCacheKey, kind: ShaderCacheArtifactKind) throws -> ShaderCacheWriteResult {
        guard !data.isEmpty, data.count <= maximumArtifactBytes else { throw ShaderCacheError.artifactExceedsCacheLimit }
        let recordID = Self.recordID(key.identifier, kind)
        let relativePath = "\(kind.directoryName)/\(key.identifier).\(kind.fileExtension)"
        let destination = rootURL.appendingPathComponent(relativePath)
        if try lookup(key: key, kind: kind) == data {
            return .duplicate
        }

        try evictToLimit(reserving: data.count, replacing: recordID)
        try fileManager.createDirectory(at: destination.deletingLastPathComponent(), withIntermediateDirectories: true)
        try data.write(to: destination, options: .atomic)
        let artifactHash = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        manifest.entries[recordID] = Entry(identifier: key.identifier, kind: kind, relativePath: relativePath, byteCount: data.count, artifactSHA256: artifactHash, lastAccess: Date())
        try saveManifest()
        return .written
    }

    func invalidateAll() throws {
        manifest = Manifest()
        for name in ["translated", "metadata", "pipelines", "archives"] {
            let directory = rootURL.appendingPathComponent(name, isDirectory: true)
            if fileManager.fileExists(atPath: directory.path) {
                try fileManager.removeItem(at: directory)
            }
            try fileManager.createDirectory(at: directory, withIntermediateDirectories: true)
        }
        try saveManifest()
    }

    func cacheSizeBytes() -> Int {
        manifest.entries.values.reduce(0) { $0 + $1.byteCount }
    }

    func invalidate(key: ShaderCacheKey, kind: ShaderCacheArtifactKind) throws {
        let recordID = Self.recordID(key.identifier, kind)
        if let entry = manifest.entries[recordID] { try invalidate(recordID: recordID, entry: entry) }
    }

    private static func recordID(_ identifier: String, _ kind: ShaderCacheArtifactKind) -> String {
        "\(kind.rawValue):\(identifier)"
    }

    private func invalidate(recordID: String, entry: Entry) throws {
        manifest.entries.removeValue(forKey: recordID)
        let url = rootURL.appendingPathComponent(entry.relativePath)
        if fileManager.fileExists(atPath: url.path) { try fileManager.removeItem(at: url) }
        try saveManifest()
    }

    private func evictToLimit(reserving bytes: Int, replacing replacement: String) throws {
        var total = cacheSizeBytes() - (manifest.entries[replacement]?.byteCount ?? 0)
        for (recordID, entry) in manifest.entries.sorted(by: { $0.value.lastAccess < $1.value.lastAccess })
        where recordID != replacement && (total > maximumBytes - bytes || manifest.entries.count >= 4096) {
            let url = rootURL.appendingPathComponent(entry.relativePath)
            if fileManager.fileExists(atPath: url.path) { try fileManager.removeItem(at: url) }
            manifest.entries.removeValue(forKey: recordID)
            total -= entry.byteCount
        }
    }

    private static func reconcile(root: URL, manifestURL: URL, maximumBytes: Int, maximumArtifactBytes: Int,
                                  fileManager: FileManager) throws -> (manifest: Manifest, discarded: Int) {
        var result = Manifest()
        var remaining = maximumBytes
        if let values = try? manifestURL.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey, .isSymbolicLinkKey]),
           values.isRegularFile == true, values.isSymbolicLink == false, let size = values.fileSize, size <= 8 * 1024 * 1024,
           let data = try? Data(contentsOf: manifestURL), let old = try? JSONDecoder().decode(Manifest.self, from: data),
           old.schemaVersion == result.schemaVersion {
            for (recordID, entry) in old.entries.sorted(by: { $0.value.lastAccess > $1.value.lastAccess }) {
                guard entry.identifier.utf8.count == 64,
                      entry.identifier.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }),
                      recordID == Self.recordID(entry.identifier, entry.kind),
                      entry.relativePath == "\(entry.kind.directoryName)/\(entry.identifier).\(entry.kind.fileExtension)",
                      entry.byteCount > 0, entry.byteCount <= min(remaining, maximumArtifactBytes),
                      result.entries.count < 4096 else { continue }
                let url = root.appendingPathComponent(entry.relativePath)
                guard let values = try? url.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey, .isSymbolicLinkKey]),
                      values.isRegularFile == true, values.isSymbolicLink == false,
                      values.fileSize == entry.byteCount else { continue }
                result.entries[recordID] = entry
                remaining -= entry.byteCount
            }
        }
        let retained = Set(result.entries.values.map(\.relativePath))
        var discarded = 0
        for name in Set(ShaderCacheArtifactKind.allCases.map(\.directoryName)) {
            let directory = root.appendingPathComponent(name, isDirectory: true)
            for url in try fileManager.contentsOfDirectory(at: directory, includingPropertiesForKeys: nil)
            where !retained.contains("\(name)/\(url.lastPathComponent)") {
                try fileManager.removeItem(at: url)
                discarded += 1
            }
        }
        return (result, discarded)
    }

    private func saveManifest() throws {
        let data = try encoder.encode(manifest)
        try data.write(to: rootURL.appendingPathComponent("manifest.json"), options: .atomic)
    }
}

struct ShaderTranslationDiagnostic: Sendable {
    let code: String
    let message: String
}

enum CachedMetalLibrary {
    /// The caller validates Metal library loading, entry point and pipeline creation in prepare.
    static func resolve<Prepared>(
        cache: ShaderCache?, key: ShaderCacheKey, lines: inout [String],
        build: (inout [String]) throws -> Data,
        prepare: (Data, inout [String]) throws -> Prepared
    ) async throws -> Prepared {
        let kind = ShaderCacheArtifactKind.translatedMetalLibrary
        lines.append("Cache key: \(key.identifier)")
        if let cache {
            let started = ContinuousClock.now
            let bytes: Data?
            do {
                bytes = try await cache.lookup(key: key, kind: kind, reportInvalidEntry: true)
                lines.append("Disk cache \(bytes == nil ? "MISS" : "HIT"), read \(milliseconds(since: started))")
            } catch {
                bytes = nil
                lines.append("Disk cache MISS, read \(milliseconds(since: started)), invalid entry or read error: \(error)")
            }
            if let bytes {
                lines.append(libraryDescription(bytes))
                do {
                    let prepared = try prepare(bytes, &lines)
                    lines.append("Library write: skipped on hit")
                    return prepared
                } catch {
                    lines.append("Cached library rejected: \(error.localizedDescription). Retrying with one fresh translation.")
                    do {
                        try await cache.invalidate(key: key, kind: kind)
                        lines.append("Cache entry invalidated")
                    } catch {
                        lines.append("Cache invalidation failed: \(error.localizedDescription)")
                    }
                }
            }
        } else {
            lines.append("Disk cache unavailable, compiling without persistence")
        }

        let bytes = try build(&lines)
        lines.append(libraryDescription(bytes))
        let prepared = try prepare(bytes, &lines)
        if let cache {
            let started = ContinuousClock.now
            do {
                let result = try await cache.store(bytes, key: key, kind: kind)
                lines.append("Disk cache write: \(result), \(milliseconds(since: started))")
            } catch {
                lines.append("Disk cache write failed after \(milliseconds(since: started)): \(error)")
            }
        }
        return prepared
    }

    private static func milliseconds(since start: ContinuousClock.Instant) -> String {
        let parts = start.duration(to: .now).components
        return String(format: "%.2f ms", Double(parts.seconds) * 1_000 + Double(parts.attoseconds) / 1e15)
    }

    private static func libraryDescription(_ data: Data) -> String {
        let hash = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        return "Metal library: \(data.count) bytes, SHA-256 \(hash)"
    }
}

struct ShaderTranslationResult: Sendable {
    let status: ShaderTranslationStatus
    let diagnostics: [ShaderTranslationDiagnostic]
    let elapsedMilliseconds: Double
    let artifact: Data?
    let cacheHit: Bool
}

enum ShaderBackendArtifactKind: Sendable, Equatable {
    case dxil
    case metalLibrary
}

struct ShaderBackendOutput: Sendable {
    let kind: ShaderBackendArtifactKind
    let artifact: Data
    let unsupportedInstructions: [String]
    let diagnostics: [ShaderTranslationDiagnostic]
}

protocol ShaderTranslationBackend: Sendable {
    var compilerVersion: String { get }
    var backendVersion: String { get }
    func translate(_ input: ShaderInput, detection: ShaderFormatDetection) async throws -> ShaderBackendOutput
}

struct ShaderTranslationService: Sendable {
    let backend: (any ShaderTranslationBackend)?
    let cache: ShaderCache?

    func translate(_ input: ShaderInput, key: ShaderCacheKey) async -> ShaderTranslationResult {
        let start = ContinuousClock.now
        guard !input.bytes.isEmpty else {
            return result(.invalidInput, "empty_input", "Shader input is empty.", start: start)
        }
        guard input.bytes.count <= 16 * 1_024 * 1_024 else {
            return result(.invalidInput, "input_too_large", "Shader input exceeds the 16 MiB per-request bound.", start: start)
        }
        let inputHash = SHA256.hash(data: input.bytes).map { String(format: "%02x", $0) }.joined()
        guard key.inputSHA256 == inputHash else {
            return result(.invalidInput, "cache_key_input_mismatch", "Cache key does not identify these shader bytes.", start: start)
        }

        let detection: ShaderFormatDetection
        switch input.formatHint {
        case .autoDetect:
            detection = ShaderFormatDetector.detect(input.bytes)
        case .xboxRDNA2GFX10:
            guard input.metadata?.isEmpty == false, input.declaredShaderStage?.isEmpty == false else {
                return result(.invalidInput, "missing_gfx10_metadata", "A GFX10 input requires verified stage metadata; the decoder still must validate the instruction stream.", start: start)
            }
            detection = ShaderFormatDetection(format: .xboxRDNA2GFX10, diagnostic: "Explicit GFX10 format hint with stage metadata; instruction validity must be established by the decoder.")
        }
        guard detection.format == .dxilContainer || detection.format == .xboxRDNA2GFX10 else {
            return result(.unsupportedShader, "unverified_shader_format", detection.diagnostic, start: start)
        }
        if let backend {
            guard key.compilerVersion == backend.compilerVersion, key.backendVersion == backend.backendVersion else {
                return result(.translationFailure, "cache_key_version_mismatch", "Cache key compiler/backend versions do not match the selected backend.", start: start)
            }
        }
        var cacheDiagnostics: [ShaderTranslationDiagnostic] = []
        if let cache {
            do {
                if let cached = try await cache.lookup(key: key, kind: .translatedMetalLibrary) {
                    return ShaderTranslationResult(status: .translated, diagnostics: [ShaderTranslationDiagnostic(code: "cache_hit", message: "Loaded a cached Metal library.")], elapsedMilliseconds: elapsedMilliseconds(since: start), artifact: cached, cacheHit: true)
                }
            } catch {
                // A cache read failure is a miss. Translation may continue and replace the cache entry.
                cacheDiagnostics.append(ShaderTranslationDiagnostic(code: "cache_read_failed", message: error.localizedDescription))
            }
        }

        guard let backend else {
            return result(.backendUnavailable, "rdna2_backend_not_integrated", "No verified GFX10-to-DXIL and DXIL-to-Metal backend is linked. Input was not translated.", start: start)
        }

        do {
            try Task.checkCancellation()
            let output = try await backend.translate(input, detection: detection)
            guard output.unsupportedInstructions.isEmpty else {
                let names = output.unsupportedInstructions.joined(separator: ", ")
                return ShaderTranslationResult(status: .unsupportedShader, diagnostics: output.diagnostics + [ShaderTranslationDiagnostic(code: "unsupported_instructions", message: names)], elapsedMilliseconds: elapsedMilliseconds(since: start), artifact: nil, cacheHit: false)
            }
            guard output.kind == .metalLibrary else {
                return result(.translationFailure, "incomplete_pipeline", "Backend returned an intermediate artifact without a Metal library; translation is not complete.", start: start)
            }
            guard !output.artifact.isEmpty else {
                return result(.translationFailure, "empty_backend_output", "Backend returned no artifact; translation is not considered successful.", start: start)
            }
            try Task.checkCancellation()
            if let cache {
                do { _ = try await cache.store(output.artifact, key: key, kind: .translatedMetalLibrary) }
                catch { cacheDiagnostics.append(ShaderTranslationDiagnostic(code: "cache_write_failed", message: error.localizedDescription)) }
            }
            let diagnostics = output.diagnostics + cacheDiagnostics + [ShaderTranslationDiagnostic(code: "translated", message: "Backend returned a Metal library. GPU correctness still requires dispatch and output validation.")]
            return ShaderTranslationResult(status: .translated, diagnostics: diagnostics, elapsedMilliseconds: elapsedMilliseconds(since: start), artifact: output.artifact, cacheHit: false)
        } catch is CancellationError {
            return result(.translationFailure, "cancelled", "Translation was cancelled.", start: start)
        } catch {
            return result(.backendFailure, "backend_error", error.localizedDescription, start: start)
        }
    }

    private func result(_ status: ShaderTranslationStatus, _ code: String, _ message: String, start: ContinuousClock.Instant) -> ShaderTranslationResult {
        ShaderTranslationResult(status: status, diagnostics: [ShaderTranslationDiagnostic(code: code, message: message)], elapsedMilliseconds: elapsedMilliseconds(since: start), artifact: nil, cacheHit: false)
    }

    private func elapsedMilliseconds(since start: ContinuousClock.Instant) -> Double {
        let duration = start.duration(to: ContinuousClock.now)
        return Double(duration.components.seconds) * 1_000 + Double(duration.components.attoseconds) / 1e15
    }
}
