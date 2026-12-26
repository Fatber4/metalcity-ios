import Foundation

enum PreparedGameRuntime {
    static let framework = "MetalCityGuestSSD"
    static let frameworkID = "dev.metalcity.ssdprobe.guest-ssd"
    static let frameworkPath = "Frameworks/MetalCityGuestSSD.framework/MetalCityGuestSSD"
    static let entryPoint = "metalcity_guest_ssd_run"
    static let assetFile = "metalcity-ssd-test.bin"
    static let capabilities: Set<String> = ["embedded-arm64", "bounded-guest-memory", "guest-ssd-file-v1"]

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
        let modules: [Module]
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
    }

    static func validate(bundleURL: URL = Bundle.main.bundleURL) -> Validation {
        let url = bundleURL.appendingPathComponent("MetalCityPreparation.json")
        guard FileManager.default.fileExists(atPath: url.path) else {
            return Validation(manifest: nil, blockers: ["Prepare a synthetic game IPA before launch."])
        }
        do {
            let data = try readRecord(url)
            let header = try JSONDecoder().decode(Header.self, from: data)
            guard header.schemaVersion == 2 else {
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
        if manifest.kind != "synthetic-guest-ssd" || manifest.gameID != "MetalCity.SyntheticXboxGame"
            || manifest.game.id != manifest.gameID || manifest.game.platform != "Xbox Series X|S"
            || manifest.game.name.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
            || !isPackageVersion(manifest.game.version) {
            result.append("Unsupported synthetic title identity or invalid metadata.")
        }
        if manifest.runtimeABI != 1 { result.append("Unsupported guest SSD ABI \(manifest.runtimeABI).") }
        if manifest.entryPoint != entryPoint { result.append("Unsupported guest entry point.") }
        if manifest.assetFile != assetFile { result.append("Unsupported external asset filename.") }
        let required = Set(manifest.requiredCapabilities)
        let unsupported = required.subtracting(capabilities)
        if !unsupported.isEmpty { result.append("Unavailable capabilities: \(unsupported.sorted().joined(separator: ", ")).") }
        if !capabilities.isSubset(of: required) || required.count != manifest.requiredCapabilities.count {
            result.append("Missing or repeated capability declarations.")
        }
        guard manifest.modules.count == 1, let module = manifest.modules.first,
              module.name == framework, module.bundleIdentifier == frameworkID,
              module.unsignedSHA256.utf8.count == 64,
              module.unsignedSHA256.utf8.allSatisfy({ (48...57).contains($0) || (97...102).contains($0) }) else {
            result.append("Invalid framework identity, build digest or module declarations.")
            return result
        }
        let binary = bundleURL.appendingPathComponent(frameworkPath)
        let directory = binary.deletingLastPathComponent()
        guard FileManager.default.fileExists(atPath: binary.path) else {
            result.append("Embedded Guest SSD framework is missing. Repack and reinstall the IPA.")
            return result
        }
        let plistURL = directory.appendingPathComponent("Info.plist")
        guard binary.resolvingSymlinksInPath() == bundleURL.resolvingSymlinksInPath().appendingPathComponent(frameworkPath),
              (try? binary.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true,
              let plist = try? PropertyListSerialization.propertyList(from: readRecord(plistURL), format: nil) as? [String: Any],
              plist["CFBundleIdentifier"] as? String == frameworkID,
              plist["CFBundleExecutable"] as? String == framework,
              plist["CFBundlePackageType"] as? String == "FMWK" else {
            result.append("Embedded framework identity or location is invalid.")
            return result
        }
        let provenanceURL = directory.appendingPathComponent("AOTManifest.json")
        guard let provenance = try? JSONDecoder().decode(Provenance.self, from: readRecord(provenanceURL)),
              provenance.fixture == "metalcity-guest-ssd-v1",
              provenance.upstreamRevision == "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
              provenance.host == "win32",
              provenance.abiVersion == manifest.runtimeABI,
              provenance.librarySHA256 == module.unsignedSHA256 else {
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

    static func launch(entry: GameLibraryEntry) -> GuestSSDDiagnostic.Result {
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
            "Available fixture capabilities: \(capabilities.sorted().joined(separator: ", "))",
            "Framework identity: \(frameworkID), entry \(entryPoint)",
        ]
        guard entry.preparedGameID == manifest.gameID else {
            return .init(passed: false, lines: lines + ["Launch blocked: Associate the folder with the prepared title."])
        }
        switch AssetFolderStatus.resolve(entry.folderBookmark) {
        case .failure(let status):
            return .init(passed: false, lines: lines + ["Launch blocked: \(status.description)"])
        case .success(let folder):
            let result = GuestSSDDiagnostic.execute(folder: folder, expectedSize: 12296)
            lines += result.lines
            lines.append("Prepared synthetic launch: \(result.passed ? "PASS" : "FAIL")")
            return .init(passed: result.passed, lines: lines)
        }
        #endif
    }
}
