import Foundation

struct GameLibraryEntry: Codable, Identifiable, Sendable {
    let id: UUID
    let name: String
    let folderName: String
    let folderBookmark: Data

    init(id: UUID = UUID(), name: String, folderName: String, folderBookmark: Data) {
        self.id = id
        let trimmedName = name.trimmingCharacters(in: .whitespacesAndNewlines)
        self.name = trimmedName.isEmpty ? folderName : trimmedName
        self.folderName = folderName
        self.folderBookmark = folderBookmark
    }
}

enum AssetFolderStatus: Equatable, Sendable {
    case unchecked, available, missing, permissionLost

    var description: String {
        switch self {
        case .unchecked: return "Access has yet to be checked."
        case .available: return "Folder is accessible."
        case .missing: return "Folder is unavailable. Reconnect the drive or select its new location."
        case .permissionLost: return "Saved access is unavailable. Reauthorize the folder."
        }
    }
}

struct GameLaunchReadiness {
    let folder: AssetFolderStatus

    var blockers: [String] {
        var result: [String] = []
        if folder != .available { result.append(folder.description) }
        result.append("A prepared runtime manifest and embedded game module are required before the game ABI can be checked.")
        result.append("Game graphics and system services are still in development.")
        return result
    }
}
