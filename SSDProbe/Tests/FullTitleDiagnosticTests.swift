import Foundation
import XCTest
@testable import SSDProbe

final class FullTitleDiagnosticTests: XCTestCase {
    func testPreflightRequiresDeviceMachOAndKeepsExecutionGated() throws {
        let bundle = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: bundle) }
        let frameworks = bundle.appendingPathComponent("Frameworks")
        try FileManager.default.createDirectory(at: frameworks, withIntermediateDirectories: true)
        XCTAssertTrue(FullTitleDiagnostic.run(bundle: bundle).contains {
            $0.contains("No full-title preparation manifest")
        })
        let manifest: [String: Any] = [
            "schemaVersion": 1, "executionEnabled": false,
            "upstreamRevision": "e704259a1e9da89fb20d0daf8e182c8268bab8b3",
            "modules": [[
                "path": "game.exe", "stage": "linked", "entryRVA": "0x1000",
                "file": "libgame.exe.dylib", "lifted": 1, "stubbed": 0,
                "inputSHA256": String(repeating: "0", count: 64),
            ]],
            "binaries": [["file": "librt.dylib", "bytes": 56], ["file": "libgame.exe.dylib", "bytes": 56]],
            "startup": [
                "entry": "game.exe", "entryRVA": "0x1000", "reachableCount": 1, "importSlots": 0,
                "uniqueImports": 0, "staticCrossModuleCandidates": 0, "guestImageBytes": 4096,
                "graphTruncated": false, "attachOrder": [String](), "cycles": [String](),
                "tlsModules": [String](), "delayLoadModules": [String](), "exceptionModules": [String](),
            ],
        ]
        try JSONSerialization.data(withJSONObject: manifest)
            .write(to: bundle.appendingPathComponent("MetalCityFullTitle.json"))
        let runtime = frameworks.appendingPathComponent("librt.dylib")
        let module = frameworks.appendingPathComponent("libgame.exe.dylib")
        try header(platform: 2, name: "librt.dylib", linksRuntime: false).write(to: runtime)
        try header(platform: 7, name: "libgame.exe.dylib", linksRuntime: true).write(to: module)
        XCTAssertTrue(FullTitleDiagnostic.run(bundle: bundle).contains { $0.contains("preflight failed") })
        try header(platform: 2, name: "libgame.exe.dylib", linksRuntime: false).write(to: module)
        XCTAssertTrue(FullTitleDiagnostic.run(bundle: bundle).contains { $0.contains("preflight failed") })
        try header(platform: 2, name: "libgame.exe.dylib", linksRuntime: true).write(to: module)
        let lines = FullTitleDiagnostic.run(bundle: bundle)
        XCTAssertEqual(lines.filter { $0.contains("ARM64 header PASS") }.count, 2)
        XCTAssertTrue(lines.contains("Main executable entry is gated in the preparation diagnostic."),
                      lines.joined(separator: "\n"))
    }

    private func header(platform: UInt32, name: String, linksRuntime: Bool) -> Data {
        var commands = words([0x32, 24, platform, 17 << 16, 17 << 16, 0])
        commands.append(dylibCommand(0xd, "@rpath/" + name))
        commands.append(dylibCommand(0xc, "/usr/lib/libSystem.B.dylib"))
        if linksRuntime { commands.append(dylibCommand(0xc, "@rpath/librt.dylib")) }
        return words([0xfeedfacf, 0x0100000c, 0, 6, linksRuntime ? 4 : 3, UInt32(commands.count), 0, 0]) + commands
    }

    private func dylibCommand(_ command: UInt32, _ name: String) -> Data {
        let length = (24 + name.utf8.count + 8) & ~7
        return words([command, UInt32(length), 24, 0, 0, 0])
            + Data(name.utf8) + Data(repeating: 0, count: length - 24 - name.utf8.count)
    }

    private func words(_ words: [UInt32]) -> Data {
        var data = Data()
        for word in words {
            var value = word.littleEndian
            withUnsafeBytes(of: &value) { data.append(contentsOf: $0) }
        }
        return data
    }
}
