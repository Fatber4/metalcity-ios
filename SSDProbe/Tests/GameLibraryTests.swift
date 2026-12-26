import Foundation
import XCTest
@testable import SSDProbe

final class GameLibraryTests: XCTestCase {
    func testLibraryEntryRoundTripPreservesFolderAuthorizationMetadata() throws {
        let entry = GameLibraryEntry(name: "  ", folderName: "Synthetic Assets", folderBookmark: Data([1, 2, 3]),
                                     preparedGameID: "MetalCity.SyntheticXboxGame")
        let decoded = try JSONDecoder().decode(GameLibraryEntry.self, from: JSONEncoder().encode(entry))
        XCTAssertEqual(decoded.id, entry.id)
        XCTAssertEqual(decoded.name, "Synthetic Assets")
        XCTAssertEqual(decoded.folderName, entry.folderName)
        XCTAssertEqual(decoded.folderBookmark, entry.folderBookmark)
        XCTAssertEqual(decoded.preparedGameID, entry.preparedGameID)
    }

    func testLegacyEntryAndInvalidBookmark() throws {
        let data = Data(#"{"id":"4B01005D-0A59-4CF1-B37D-40DFDEBD7468","name":"Old","folderName":"SSD","folderBookmark":"AQID"}"#.utf8)
        let entry = try JSONDecoder().decode(GameLibraryEntry.self, from: data)
        XCTAssertNil(entry.preparedGameID)
        XCTAssertNotEqual(AssetFolderStatus.check(entry.folderBookmark), .available)
    }

    func testStreamingAssetSizeAndRetryWithSparseFile() throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
        addTeardownBlock { try FileManager.default.removeItem(at: folder) }
        let filename = GuestSSDDiagnostic.Fixture.streaming.assetFile
        let file = folder.appendingPathComponent(filename)
        let minimum = PreparedGameRuntime.minimumStreamingBytes

        XCTAssertEqual(AssetFolderStatus.checkAsset(in: folder, filename: filename, minimumBytes: minimum),
                       .missingFixture(filename))
        try Data([0, 0, 0, 0]).write(to: file)
        XCTAssertEqual(AssetFolderStatus.checkAsset(in: folder, filename: filename, minimumBytes: minimum),
                       .insufficientSize(actual: 4, minimum: minimum))

        let writer = try FileHandle(forWritingTo: file)
        defer { try? writer.close() }
        try writer.truncate(atOffset: minimum + 1)
        XCTAssertEqual(AssetFolderStatus.checkAsset(in: folder, filename: filename, minimumBytes: minimum),
                       .unalignedSize(minimum + 1))
        try writer.truncate(atOffset: minimum)
        XCTAssertEqual(AssetFolderStatus.checkAsset(in: folder, filename: filename, minimumBytes: minimum), .available)
    }
}
