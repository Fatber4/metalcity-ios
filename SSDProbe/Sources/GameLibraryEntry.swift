import Foundation

struct GameLibraryEntry: Codable, Identifiable, Sendable {
    let id: UUID
    let name: String
    let folderName: String
    let folderBookmark: Data
    let preparedGameID: String?

    init(id: UUID = UUID(), name: String, folderName: String, folderBookmark: Data, preparedGameID: String? = nil) {
        self.id = id
        let trimmedName = name.trimmingCharacters(in: .whitespacesAndNewlines)
        self.name = trimmedName.isEmpty ? folderName : trimmedName
        self.folderName = folderName
        self.folderBookmark = folderBookmark
        self.preparedGameID = preparedGameID
    }
}

enum AssetFolderStatus: Error, Equatable, Sendable {
    case unchecked, available, missing, permissionLost, missingFixture

    var description: String {
        switch self {
        case .unchecked: return "Access has yet to be checked."
        case .available: return "Folder is accessible."
        case .missing: return "Folder is unavailable. Reconnect the drive or select its new location."
        case .permissionLost: return "Saved access is unavailable. Reauthorize the folder."
        case .missingFixture: return "Place metalcity-ssd-test.bin in the selected folder."
        }
    }

    static func resolve(_ bookmark: Data) -> Result<URL, AssetFolderStatus> {
        do {
            var stale = false
            let url = try URL(resolvingBookmarkData: bookmark, options: [], relativeTo: nil, bookmarkDataIsStale: &stale)
            return !stale && url.isFileURL ? .success(url) : .failure(.permissionLost)
        } catch let error as CocoaError where error.code == .fileNoSuchFile || error.code == .fileReadNoSuchFile {
            return .failure(.missing)
        } catch {
            return .failure(.permissionLost)
        }
    }

    static func check(_ bookmark: Data, assetFile: String? = nil) -> Self {
        switch resolve(bookmark) {
        case .failure(let status): return status
        case .success(let url):
            guard url.startAccessingSecurityScopedResource() else { return .permissionLost }
            defer { url.stopAccessingSecurityScopedResource() }
            do {
                guard try url.resourceValues(forKeys: [.isDirectoryKey]).isDirectory == true else { return .missing }
                if let assetFile {
                    let file = url.appendingPathComponent(assetFile)
                    let values = try? file.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey])
                    guard values?.isRegularFile == true, values?.isSymbolicLink != true else { return .missingFixture }
                }
                return .available
            } catch let error as CocoaError where error.code == .fileNoSuchFile || error.code == .fileReadNoSuchFile {
                return .missing
            } catch {
                return .permissionLost
            }
        }
    }
}
