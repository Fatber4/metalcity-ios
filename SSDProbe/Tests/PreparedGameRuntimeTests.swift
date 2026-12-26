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
            (["modules": [["name": "../other", "bundleIdentifier": PreparedGameRuntime.frameworkID,
                           "unsignedSHA256": digest]]], "Invalid framework identity"),
        ]
        for (changes, blocker) in cases {
            try writeManifest(to: root, overrides: changes)
            let validation = PreparedGameRuntime.validate(bundleURL: root)
            XCTAssertFalse(validation.ready)
            XCTAssertTrue(validation.blockers.contains { $0.contains(blocker) }, "\(validation.blockers)")
        }
    }

    private let digest = String(repeating: "a", count: 64)
    private var module: [String: String] {
        ["name": PreparedGameRuntime.framework, "bundleIdentifier": PreparedGameRuntime.frameworkID, "unsignedSHA256": digest]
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
            "runtimeABI": 1, "entryPoint": PreparedGameRuntime.entryPoint, "assetFile": PreparedGameRuntime.assetFile,
            "requiredCapabilities": PreparedGameRuntime.capabilities.sorted(), "modules": [module],
        ]
        let data = try JSONSerialization.data(withJSONObject: fields.merging(overrides) { _, override in override })
        try data.write(to: root.appendingPathComponent("MetalCityPreparation.json"))
    }

    private func writeFramework(to root: URL, digest alternateDigest: String? = nil) throws {
        let binary = root.appendingPathComponent(PreparedGameRuntime.frameworkPath)
        let directory = binary.deletingLastPathComponent()
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try Data([1, 2, 3]).write(to: binary)
        let info: [String: Any] = [
            "CFBundleIdentifier": PreparedGameRuntime.frameworkID, "CFBundleExecutable": PreparedGameRuntime.framework,
            "CFBundlePackageType": "FMWK", "CFBundleSupportedPlatforms": ["iPhoneOS"],
        ]
        try PropertyListSerialization.data(fromPropertyList: info, format: .xml, options: 0)
            .write(to: directory.appendingPathComponent("Info.plist"))
        let provenance: [String: Any] = [
            "fixture": "metalcity-guest-ssd-v1", "abiVersion": 1, "host": "win32",
            "upstreamRevision": "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
            "librarySHA256": alternateDigest ?? digest,
        ]
        try JSONSerialization.data(withJSONObject: provenance)
            .write(to: directory.appendingPathComponent("AOTManifest.json"))
    }
}
