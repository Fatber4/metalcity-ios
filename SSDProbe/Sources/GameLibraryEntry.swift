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
    case unchecked, available, missing, permissionLost
    case missingFixture(String)
    case insufficientSize(actual: UInt64, minimum: UInt64)
    case unalignedSize(UInt64)

    var description: String {
        switch self {
        case .unchecked: return "Access has yet to be checked."
        case .available: return "Folder is accessible."
        case .missing: return "Folder is unavailable. Reconnect the drive or select its new location."
        case .permissionLost: return "Saved access is unavailable. Reauthorize the folder."
        case .missingFixture(let filename): return "Place \(filename) in the selected folder."
        case .insufficientSize(let actual, let minimum):
            return "Asset is \(actual) bytes. Generate a fixture of at least \(minimum) bytes."
        case .unalignedSize(let actual):
            return "Asset size \(actual) is invalid. Generate a fixture with a size divisible by four."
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

    static func check(_ bookmark: Data, assetFile: String? = nil, minimumBytes: UInt64? = nil) -> Self {
        switch resolve(bookmark) {
        case .failure(let status): return status
        case .success(let url): return check(url, assetFile: assetFile, minimumBytes: minimumBytes)
        }
    }

    static func check(_ url: URL, assetFile: String?, minimumBytes: UInt64?) -> Self {
        guard url.startAccessingSecurityScopedResource() else { return .permissionLost }
        defer { url.stopAccessingSecurityScopedResource() }
        do {
            guard try url.resourceValues(forKeys: [.isDirectoryKey]).isDirectory == true else { return .missing }
            guard let assetFile else { return .available }
            return checkAsset(in: url, filename: assetFile, minimumBytes: minimumBytes)
        } catch let error as CocoaError where error.code == .fileNoSuchFile || error.code == .fileReadNoSuchFile {
            return .missing
        } catch {
            return .permissionLost
        }
    }

    // The caller holds the folder's security scope.
    static func checkAsset(in folder: URL, filename: String, minimumBytes: UInt64?) -> Self {
        let file = folder.appendingPathComponent(filename, isDirectory: false)
        do {
            let values = try file.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .fileSizeKey])
            guard values.isRegularFile == true, values.isSymbolicLink != true else { return .missingFixture(filename) }
            if let minimumBytes {
                guard let size = values.fileSize, size >= 0 else { return .missingFixture(filename) }
                let actual = UInt64(size)
                guard actual >= minimumBytes else { return .insufficientSize(actual: actual, minimum: minimumBytes) }
                guard actual.isMultiple(of: 4) else { return .unalignedSize(actual) }
            }
            return .available
        } catch let error as CocoaError where error.code == .fileNoSuchFile || error.code == .fileReadNoSuchFile {
            return .missingFixture(filename)
        } catch {
            return .permissionLost
        }
    }
}
