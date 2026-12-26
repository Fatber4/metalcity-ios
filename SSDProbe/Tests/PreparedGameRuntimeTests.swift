import Foundation
import XCTest
@testable import SSDProbe

final class PreparedGameRuntimeTests: XCTestCase {
    func testGenericAndCorruptManifest() throws {
        let root = try makeBundle()
        XCTAssertFalse(PreparedGameRuntime.validate(bundleURL: root).ready)
        let result = PreparedGameRuntime.launch(entry: .init(name: "Test", folderName: "Fixture", folderBookmark: Data()))
        XCTAssertFalse(result.passed)
        XCTAssertTrue(result.lines.contains { $0.hasPrefix("Launch blocked:") })
        try Data("{".utf8).write(to: root.appendingPathComponent("MetalCityPreparation.json"))
        XCTAssertTrue(PreparedGameRuntime.validate(bundleURL: root).blockers.first?.contains("invalid") == true)
    }

    func testValidManifestRequiresEmbeddedFrameworkAndConsistentProvenance() throws {
        let root = try makeBundle()
        try writeManifest(to: root)
        XCTAssertTrue(PreparedGameRuntime.validate(bundleURL: root).blockers.contains { $0.contains("framework is missing") })
        try writeFramework(to: root)
        XCTAssertTrue(PreparedGameRuntime.validate(bundleURL: root).ready)
        try writeFramework(to: root, digest: String(repeating: "f", count: 64))
        XCTAssertTrue(PreparedGameRuntime.validate(bundleURL: root).blockers.contains { $0.contains("provenance conflicts") })
    }

    func testSchemaABIEntryCapabilityAndModuleRejections() throws {
        let root = try makeBundle()
        try writeFramework(to: root)
        let cases: [([String: Any], String)] = [
            (["schemaVersion": 99], "Unsupported preparation schema"),
            (["runtimeABI": 2], "Unsupported guest SSD ABI"),
            (["entryPoint": "other"], "Unsupported guest entry point"),
            (["requiredCapabilities": ["metal-graphics"]], "Unavailable capabilities"),
            (["assetFile": "../other"], "Unsupported external asset filename"),
            (["modules": [module, module]], "Invalid framework identity"),
            (["modules": [["name": "../other", "bundleIdentifier": GuestSSDDiagnostic.Fixture.short.frameworkID,
                           "unsignedSHA256": digest]]], "Invalid framework identity"),
        ]
        for (changes, blocker) in cases {
            try writeManifest(to: root, overrides: changes)
            let validation = PreparedGameRuntime.validate(bundleURL: root)
            XCTAssertFalse(validation.ready)
            XCTAssertTrue(validation.blockers.contains { $0.contains(blocker) }, "\(validation.blockers)")
        }
    }

    func testStreamingManifestRequiresExactCapabilitiesAndProvenance() throws {
        let root = try makeBundle()
        let fixture = GuestSSDDiagnostic.Fixture.streaming
        let fields: [String: Any] = [
            "schemaVersion": 3, "kind": "synthetic-guest-streaming",
            "entryPoint": fixture.entryPoint, "assetFile": fixture.assetFile,
            "requiredCapabilities": PreparedGameRuntime.streamingCapabilities.sorted(),
            "requiredImports": [PreparedGameRuntime.streamingImport],
            "minimumAssetBytes": PreparedGameRuntime.minimumStreamingBytes,
            "modules": [["name": fixture.framework, "bundleIdentifier": fixture.frameworkID, "unsignedSHA256": digest]],
        ]
        try writeManifest(to: root, overrides: fields)
        XCTAssertTrue(PreparedGameRuntime.validate(bundleURL: root).blockers.contains { $0.contains("framework is missing") })
        try writeFramework(to: root, fixture: fixture)
        let valid = PreparedGameRuntime.validate(bundleURL: root)
        XCTAssertTrue(valid.ready, "\(valid.blockers)")
        XCTAssertEqual(valid.manifest?.minimumAssetBytes, 4_294_971_392)

        let changes: [(String, Any, String)] = [
            ("minimumAssetBytes", 4096, "size requirement"),
            ("requiredImports", ["unknown!import"], "named file import"),
            ("requiredCapabilities", PreparedGameRuntime.capabilities.sorted(), "Missing or repeated"),
            ("entryPoint", GuestSSDDiagnostic.Fixture.short.entryPoint, "Unsupported guest entry point"),
        ]
        for (key, value, blocker) in changes {
            var invalid = fields
            invalid[key] = value
            try writeManifest(to: root, overrides: invalid)
            XCTAssertTrue(PreparedGameRuntime.validate(bundleURL: root).blockers.contains { $0.contains(blocker) })
        }
    }

    private let digest = String(repeating: "a", count: 64)
    private var module: [String: String] {
        ["name": GuestSSDDiagnostic.Fixture.short.framework, "bundleIdentifier": GuestSSDDiagnostic.Fixture.short.frameworkID, "unsignedSHA256": digest]
    }

    private func makeBundle() throws -> URL {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: false)
        addTeardownBlock { try FileManager.default.removeItem(at: root) }
        return root
    }

    private func writeManifest(to root: URL, overrides: [String: Any] = [:]) throws {
        let id = "MetalCity.SyntheticXboxGame"
        let fields: [String: Any] = [
            "schemaVersion": 2, "kind": "synthetic-guest-ssd", "gameID": id,
            "game": ["id": id, "name": "Synthetic", "version": "1.2.3.4", "platform": "Xbox Series X|S"],
            "runtimeABI": 1, "entryPoint": GuestSSDDiagnostic.Fixture.short.entryPoint, "assetFile": GuestSSDDiagnostic.Fixture.short.assetFile,
            "requiredCapabilities": PreparedGameRuntime.capabilities.sorted(), "modules": [module],
        ]
        let data = try JSONSerialization.data(withJSONObject: fields.merging(overrides) { _, override in override })
        try data.write(to: root.appendingPathComponent("MetalCityPreparation.json"))
    }

    private func writeFramework(to root: URL, digest alternateDigest: String? = nil,
                                fixture: GuestSSDDiagnostic.Fixture = .short) throws {
        let binary = root.appendingPathComponent(fixture.frameworkPath)
        let directory = binary.deletingLastPathComponent()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try Data([1, 2, 3]).write(to: binary)
        let info: [String: Any] = [
            "CFBundleIdentifier": fixture.frameworkID, "CFBundleExecutable": fixture.framework,
            "CFBundlePackageType": "FMWK", "CFBundleSupportedPlatforms": ["iPhoneOS"],
        ]
        try PropertyListSerialization.data(fromPropertyList: info, format: .xml, options: 0)
            .write(to: directory.appendingPathComponent("Info.plist"))
        let provenance: [String: Any] = [
            "fixture": fixture.provenanceID, "abiVersion": 1, "host": "win32",
            "upstreamRevision": "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
            "librarySHA256": alternateDigest ?? digest,
            "import": PreparedGameRuntime.streamingImport, "importSignature": "u64(u64,u64,u64,u64)",
        ]
        try JSONSerialization.data(withJSONObject: provenance)
            .write(to: directory.appendingPathComponent("AOTManifest.json"))
    }
}
