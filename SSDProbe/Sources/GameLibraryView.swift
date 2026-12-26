import SwiftUI

struct GameLibraryView: View {
    @AppStorage("MetalCity.gameLibrary.v1") private var storedEntries = Data()
    @State private var showingFolderPicker = false
    @State private var replacingFolderFor: UUID?
    @State private var errorMessage: String?

    private var entries: [GameLibraryEntry] {
        (try? JSONDecoder().decode([GameLibraryEntry].self, from: storedEntries)) ?? []
    }

    var body: some View {
        List {
            if entries.isEmpty {
                ContentUnavailableView("No games added", systemImage: "gamecontroller",
                                       description: Text("Add a folder from your external SSD to register its location."))
            }
            ForEach(entries) { entry in
                NavigationLink {
                    if let current = entries.first(where: { $0.id == entry.id }) {
                        GameLibraryDetail(entry: current, reauthorize: { selectFolder(for: current.id) })
                            .id(current.folderBookmark)
                            .background { folderPicker(for: current.id) }
                    }
                } label: {
                    VStack(alignment: .leading) {
                        Text(entry.name)
                        Text("Preparation required")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }
            }
            .onDelete { offsets in
                var updated = entries
                updated.remove(atOffsets: offsets)
                save(updated)
            }
        }
        .navigationTitle("Game Library")
        .toolbar {
            Button("Add game", systemImage: "plus") { selectFolder(for: nil) }
                .disabled(showingFolderPicker)
        }
        .background { folderPicker(for: nil) }
        .alert("Could not save folder", isPresented: Binding(
            get: { errorMessage != nil },
            set: { if !$0 { errorMessage = nil } }
        )) {
            Button("OK", role: .cancel) { errorMessage = nil }
        } message: {
            Text(errorMessage ?? "")
        }
    }

    private func folderPicker(for entry: UUID?) -> some View {
        ExternalFolderPicker(
            isPresented: Binding(
                get: { showingFolderPicker && replacingFolderFor == entry },
                set: { showingFolderPicker = $0 }
            ),
            onPick: registerFolder,
            onCancel: {
                showingFolderPicker = false
                replacingFolderFor = nil
            },
            onLog: { _ in }
        )
        .frame(width: 1, height: 1)
    }

    private func selectFolder(for entry: UUID?) {
        guard !showingFolderPicker else { return }
        replacingFolderFor = entry
        showingFolderPicker = true
    }

    private func registerFolder(_ url: URL) {
        showingFolderPicker = false
        let replacement = replacingFolderFor
        replacingFolderFor = nil
        guard url.startAccessingSecurityScopedResource() else {
            errorMessage = "Folder permission could not be granted. Select the folder again."
            return
        }
        defer { url.stopAccessingSecurityScopedResource() }
        do {
            guard try url.resourceValues(forKeys: [.isDirectoryKey]).isDirectory == true else {
                errorMessage = "Select a folder."
                return
            }
            let bookmark = try url.bookmarkData(options: [], includingResourceValuesForKeys: nil, relativeTo: nil)
            var updated = entries
            if let replacement {
                guard let index = updated.firstIndex(where: { $0.id == replacement }) else { return }
                updated[index] = GameLibraryEntry(id: replacement, name: updated[index].name,
                                                  folderName: url.lastPathComponent, folderBookmark: bookmark)
            } else {
                updated.append(GameLibraryEntry(name: url.lastPathComponent, folderName: url.lastPathComponent,
                                                folderBookmark: bookmark))
            }
            save(updated)
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    private func save(_ updated: [GameLibraryEntry]) {
        do {
            storedEntries = try JSONEncoder().encode(updated)
        } catch {
            errorMessage = error.localizedDescription
        }
    }
}

private struct GameLibraryDetail: View {
    let entry: GameLibraryEntry
    let reauthorize: () -> Void
    @State private var folderStatus = AssetFolderStatus.unchecked
    @State private var isChecking = false

    var body: some View {
        List {
            Section("Asset folder") {
                LabeledContent("Selected folder", value: entry.folderName)
                Text(folderStatus.description)
                Button(isChecking ? "Checking folder…" : "Check folder access") {
                    isChecking = true
                    let bookmark = entry.folderBookmark
                    Task {
                        folderStatus = await Task.detached(priority: .userInitiated) {
                            Self.checkAccess(to: bookmark)
                        }.value
                        isChecking = false
                    }
                }
                .disabled(isChecking)
                Button("Reselect folder", action: reauthorize)
            }
            Section("Launch unavailable") {
                ForEach(GameLaunchReadiness(folder: folderStatus).blockers, id: \.self) { blocker in
                    Text(blocker)
                }
            }
        }
        .navigationTitle(entry.name)
    }

    nonisolated private static func checkAccess(to bookmark: Data) -> AssetFolderStatus {
        do {
            var stale = false
            let url = try URL(resolvingBookmarkData: bookmark, options: [], relativeTo: nil, bookmarkDataIsStale: &stale)
            guard !stale, url.startAccessingSecurityScopedResource() else { return .permissionLost }
            defer { url.stopAccessingSecurityScopedResource() }
            return try url.resourceValues(forKeys: [.isDirectoryKey]).isDirectory == true ? .available : .missing
        } catch let error as CocoaError where error.code == .fileNoSuchFile || error.code == .fileReadNoSuchFile {
            return .missing
        } catch {
            return .permissionLost
        }
    }
}
