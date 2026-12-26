import Foundation
import XCTest
@testable import SSDProbe

final class GameLibraryTests: XCTestCase {
    func testLibraryEntryRoundTripPreservesFolderAuthorizationMetadata() throws {
        let entry = GameLibraryEntry(name: "  ", folderName: "Synthetic Assets", folderBookmark: Data([1, 2, 3]))
        let decoded = try JSONDecoder().decode(GameLibraryEntry.self, from: JSONEncoder().encode(entry))
        XCTAssertEqual(decoded.id, entry.id)
        XCTAssertEqual(decoded.name, "Synthetic Assets")
        XCTAssertEqual(decoded.folderName, entry.folderName)
        XCTAssertEqual(decoded.folderBookmark, entry.folderBookmark)
    }

    func testAccessibleFolderStillRequiresPreparedRuntime() {
        let available = GameLaunchReadiness(folder: .available)
        XCTAssertEqual(available.blockers.count, 2)
        XCTAssertTrue(available.blockers[0].contains("embedded game module"))
        for status in [AssetFolderStatus.unchecked, .missing, .permissionLost] {
            XCTAssertEqual(GameLaunchReadiness(folder: status).blockers.first, status.description)
        }
    }
}
