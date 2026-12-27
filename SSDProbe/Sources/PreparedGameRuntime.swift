import Foundation

enum PreparedGameRuntime {
    static let capabilities: Set<String> = ["embedded-arm64", "bounded-guest-memory", "guest-ssd-file-v1"]
    static let streamingCapabilities = capabilities.union(["file-offsets-64", "bounded-block-cache", "guest-streaming-v1"])
    static let streamingImport = "metalcity_guest_file.dll!metalcity_guest_file_call"
    static let minimumStreamingBytes: UInt64 = (1 << 32) + 4096

    struct Title: Decodable, Sendable {
        let id: String
        let name: String
        let version: String
        let platform: String
    }

    struct Manifest: Decodable, Sendable {
        struct Module: Decodable, Sendable {
            let name: String
            let bundleIdentifier: String
            let unsignedSHA256: String
        }

        let schemaVersion: Int
        let kind: String
        let gameID: String
        let game: Title
        let runtimeABI: UInt32
        let entryPoint: String
        let requiredCapabilities: [String]
        let assetFile: String
        let minimumAssetBytes: UInt64?
        let requiredImports: [String]?
        let modules: [Module]

        var fixture: GuestSSDDiagnostic.Fixture { schemaVersion == 3 ? .streaming : .short }
    }

    struct Validation: Sendable {
        let manifest: Manifest?
        let blockers: [String]
        var title: Title? { manifest?.game }
        var ready: Bool { manifest != nil && blockers.isEmpty }
    }

    private struct Header: Decodable { let schemaVersion: Int }
    private struct Provenance: Decodable {
        let fixture: String
        let abiVersion: UInt32
        let librarySHA256: String
        let upstreamRevision: String
        let host: String
        let fileImport: String?
        let importSignature: String?

        enum CodingKeys: String, CodingKey {
            case fixture, abiVersion, librarySHA256, upstreamRevision, host, importSignature
            case fileImport = "import"
        }
    }

    static func validate(bundleURL: URL = Bundle.main.bundleURL) -> Validation {
        let url = bundleURL.appendingPathComponent("MetalCityPreparation.json")
        guard FileManager.default.fileExists(atPath: url.path) else {
            return Validation(manifest: nil, blockers: ["Prepare a synthetic game IPA before launch."])
        }
        do {
            let data = try readRecord(url)
            let header = try JSONDecoder().decode(Header.self, from: data)
            guard [2, 3].contains(header.schemaVersion) else {
                let reason = header.schemaVersion == 1
                    ? "This IPA contains a legacy diagnostic. Repack it for prepared launch."
                    : "Unsupported preparation schema \(header.schemaVersion). Use a matching packager."
                return Validation(manifest: nil, blockers: [reason])
            }
            let manifest = try JSONDecoder().decode(Manifest.self, from: data)
            return Validation(manifest: manifest, blockers: blockers(for: manifest, in: bundleURL))
        } catch {
            return Validation(manifest: nil, blockers: ["Preparation manifest is invalid. Repack the IPA locally."])
        }
    }

    private static func blockers(for manifest: Manifest, in bundleURL: URL) -> [String] {
        var result: [String] = []
        let fixture = manifest.fixture
        let streaming = fixture == .streaming
        let expectedKind = streaming ? "synthetic-guest-streaming" : "synthetic-guest-ssd"
        let available = streaming ? streamingCapabilities : capabilities
        if manifest.kind != expectedKind || manifest.gameID != "MetalCity.SyntheticXboxGame"
            || manifest.game.id != manifest.gameID || manifest.game.platform != "Xbox Series X|S"
            || manifest.game.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            || !isPackageVersion(manifest.game.version) {
            result.append("Unsupported synthetic title identity or invalid metadata.")
        }
        if manifest.runtimeABI != 1 { result.append("Unsupported guest SSD ABI \(manifest.runtimeABI).") }
        if manifest.entryPoint != fixture.entryPoint { result.append("Unsupported guest entry point.") }
        if manifest.assetFile != fixture.assetFile { result.append("Unsupported external asset filename.") }
        if streaming {
            if manifest.minimumAssetBytes != minimumStreamingBytes { result.append("Invalid streaming asset size requirement.") }
            if manifest.requiredImports != [streamingImport] { result.append("Unsupported named file import requirements.") }
        } else if manifest.minimumAssetBytes != nil || manifest.requiredImports != nil {
            result.append("Streaming requirements need the streaming preparation schema.")
        }
        let required = Set(manifest.requiredCapabilities)
        let unsupported = required.subtracting(available)
        if !unsupported.isEmpty { result.append("Unavailable capabilities: \(unsupported.sorted().joined(separator: ", ")).") }
        if !available.isSubset(of: required) || required.count != manifest.requiredCapabilities.count {
            result.append("Missing or repeated capability declarations.")
        }
        guard manifest.modules.count == 1, let module = manifest.modules.first,
              module.name == fixture.framework, module.bundleIdentifier == fixture.frameworkID,
              module.unsignedSHA256.utf8.count == 64,
              module.unsignedSHA256.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }) else {
            result.append("Invalid framework identity, build digest or module declarations.")
            return result
        }
        let binary = bundleURL.appendingPathComponent(fixture.frameworkPath)
        let directory = binary.deletingLastPathComponent()
        guard FileManager.default.fileExists(atPath: binary.path) else {
            result.append("Embedded Guest SSD framework is missing. Repack and reinstall the IPA.")
            return result
        }
        let plistURL = directory.appendingPathComponent("Info.plist")
        guard binary.resolvingSymlinksInPath() == bundleURL.resolvingSymlinksInPath().appendingPathComponent(fixture.frameworkPath),
              (try? binary.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true,
              let plist = try? PropertyListSerialization.propertyList(from: readRecord(plistURL), format: nil) as? [String: Any],
              plist["CFBundleIdentifier"] as? String == fixture.frameworkID,
              plist["CFBundleExecutable"] as? String == fixture.framework,
              plist["CFBundlePackageType"] as? String == "FMWK" else {
            result.append("Embedded framework identity or location is invalid.")
            return result
        }
        let provenanceURL = directory.appendingPathComponent("AOTManifest.json")
        guard let provenance = try? JSONDecoder().decode(Provenance.self, from: readRecord(provenanceURL)),
              provenance.fixture == fixture.provenanceID,
              provenance.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
              provenance.host == "win32",
              provenance.abiVersion == manifest.runtimeABI,
              provenance.librarySHA256 == module.unsignedSHA256,
              !streaming || (provenance.fileImport == streamingImport
                             && provenance.importSignature == "u64(u64,u64,u64,u64)") else {
            result.append("Embedded AOT provenance conflicts with the preparation manifest.")
            return result
        }
        return result
    }

    private static func isPackageVersion(_ version: String) -> Bool {
        let components = version.split(separator: ".", omittingEmptySubsequences: false)
        return components.count == 4 && components.allSatisfy {
            (1...5).contains($0.utf8.count) && $0.utf8.allSatisfy { (48...57).contains($0) } && UInt16($0) != nil
        }
    }

    private static func readRecord(_ url: URL) throws -> Data {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        let data = try handle.read(upToCount: 32769) ?? Data()
        guard (1...32768).contains(data.count) else { throw CocoaError(.fileReadCorruptFile) }
        return data
    }

    static func launch(entry: GameLibraryEntry, stream: MetalCityStreamConfig? = nil,
                       externalConfirmed: Bool = false,
                       reserve: UInt64 = RuntimeMemoryBudget.defaultReserveBytes,
                       memoryPressure: Bool = false) -> GuestSSDDiagnostic.Result {
        let validation = validate()
        guard let manifest = validation.manifest, validation.ready else {
            return .init(passed: false, lines: validation.blockers.map { "Launch blocked: \($0)" })
        }
        #if targetEnvironment(simulator)
        return .init(passed: false, lines: ["Launch blocked: The embedded ARM64 module requires a physical iPhone."])
        #else
        var lines = [
            "Prepared title: \(manifest.gameID), version \(manifest.game.version), schema \(manifest.schemaVersion), ABI \(manifest.runtimeABI)",
            "Required capabilities: \(manifest.requiredCapabilities.sorted().joined(separator: ", "))",
            "Framework identity: \(manifest.fixture.frameworkID), entry \(manifest.entryPoint)",
        ]
        guard entry.preparedGameID == manifest.gameID else {
            return .init(passed: false, lines: lines + ["Launch blocked: Associate the folder with the prepared title."])
        }
        guard (manifest.fixture == .streaming) == (stream != nil) else {
            return .init(passed: false, lines: lines + ["Launch blocked: Select a test supported by the prepared package."])
        }
        let budget = RuntimeMemoryBudget.fixture(headroom: MemorySnapshot.headroom(),
            requestedBlocks: stream?.cacheBlocks ?? 2, pressure: memoryPressure, reserve: reserve)
        if let blocker = budget.blocker {
            return .init(passed: false, lines: lines + [
                "Memory preflight headroom \(budget.headroomBytes) bytes, reserve \(budget.reserveBytes) bytes",
                "Launch blocked: \(blocker.rawValue)"
            ])
        }
        if let minimum = manifest.minimumAssetBytes {
            lines.append("Required file import: \(Self.streamingImport), minimum asset size \(minimum) bytes")
        }
        if Task.isCancelled {
            return .init(passed: false, lines: lines + ["Prepared streaming launch: CANCELLED before folder access"], cancelled: true)
        }
        switch AssetFolderStatus.resolve(entry.folderBookmark) {
        case .failure(let status):
            return .init(passed: false, lines: lines + ["Launch blocked: \(status.description)"])
        case .success(let folder):
            let access = AssetFolderStatus.check(folder, assetFile: manifest.assetFile,
                                                 minimumBytes: manifest.minimumAssetBytes)
            guard access == .available else {
                return .init(passed: false, lines: lines + ["Launch blocked: \(access.description)"])
            }
            let result = GuestSSDDiagnostic.execute(folder: folder, stream: stream,
                externalConfirmed: externalConfirmed, expectedSize: stream == nil ? 12296 : nil,
                reserve: reserve, memoryPressure: memoryPressure)
            lines += result.lines
            let test = stream == nil ? "Prepared synthetic launch" : "Prepared streaming launch"
            let outcome = result.passed ? "PASS" : (result.cancelled ? "CANCELLED" : "FAIL")
            lines.append("\(test): \(outcome)")
            return .init(passed: result.passed, lines: lines, cancelled: result.cancelled)
        }
        #endif
    }
}
