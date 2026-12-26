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
}
