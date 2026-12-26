import SwiftUI

struct GameLibraryView: View {
    @AppStorage("MetalCity.gameLibrary.v1") private var storedEntries = Data()
    @State private var showingFolderPicker = false
    @State private var replacingFolderFor: UUID?
    @State private var addingPreparedTitle: PreparedGameRuntime.Title?
    @State private var errorMessage: String?

    private var entries: [GameLibraryEntry] {
        (try? JSONDecoder().decode([GameLibraryEntry].self, from: storedEntries)) ?? []
    }

    var body: some View {
        let preparation = PreparedGameRuntime.validate()
        List {
            libraryContents(preparation)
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

    @ViewBuilder
    private func libraryContents(_ preparation: PreparedGameRuntime.Validation) -> some View {
        if let title = preparation.title, !entries.contains(where: { $0.preparedGameID == title.id }) {
            Section("Prepared package") {
                LabeledContent("Game", value: title.name)
                LabeledContent("Version", value: title.version)
                LabeledContent("Original platform", value: title.platform)
                if preparation.ready {
                    Button("Associate external folder") { selectFolder(for: nil, prepared: title) }
                        .disabled(showingFolderPicker)
                } else {
                    ForEach(preparation.blockers, id: \.self) { Text($0) }
                }
            }
        } else if entries.isEmpty {
            ContentUnavailableView("No games added", systemImage: "gamecontroller",
                                   description: Text("Add a folder from your external SSD to register its location."))
            ForEach(preparation.blockers, id: \.self) { Text($0).font(.footnote) }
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
                    Text(entry.preparedGameID == preparation.title?.id && preparation.ready
                         ? "Prepared synthetic test" : "Preparation required")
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
                addingPreparedTitle = nil
            },
            onLog: { _ in }
        )
        .frame(width: 1, height: 1)
    }

    private func selectFolder(for entry: UUID?, prepared: PreparedGameRuntime.Title? = nil) {
        guard !showingFolderPicker else { return }
        replacingFolderFor = entry
        addingPreparedTitle = prepared
        showingFolderPicker = true
    }

    private func registerFolder(_ url: URL) {
        showingFolderPicker = false
        let replacement = replacingFolderFor
        let title = addingPreparedTitle
        replacingFolderFor = nil
        addingPreparedTitle = nil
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
                let old = updated[index]
                updated[index] = GameLibraryEntry(id: replacement, name: old.name, folderName: url.lastPathComponent,
                                                  folderBookmark: bookmark, preparedGameID: old.preparedGameID)
            } else {
                updated.append(GameLibraryEntry(name: title?.name ?? url.lastPathComponent, folderName: url.lastPathComponent,
                                                folderBookmark: bookmark, preparedGameID: title?.id))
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
    @State private var isLaunching = false
    @State private var validation: PreparedGameRuntime.Validation?
    @State private var outcome: String?

    var body: some View {
        let preparation = validation ?? PreparedGameRuntime.validate()
        let associated = entry.preparedGameID != nil && entry.preparedGameID == preparation.title?.id
        List {
            if associated, let title = preparation.title {
                Section("Game Info") {
                    LabeledContent("Version", value: title.version)
                    LabeledContent("Original platform", value: title.platform)
                    LabeledContent("Preparation", value: preparation.ready ? "Synthetic test package" : "Blocked")
                }
            }
            Section("Asset folder") {
                LabeledContent("Selected folder", value: entry.folderName)
                Text(folderStatus.description)
                Button("Reselect folder", action: reauthorize)
                    .disabled(isChecking || isLaunching)
            }
            Section("Runtime validation") {
                Button(isChecking ? "Validating…" : (associated ? "Validate" : "Check folder access")) {
                    validate(associated: associated)
                }
                .disabled(isChecking || isLaunching)
                if associated || entry.preparedGameID != nil {
                    ForEach(preparation.blockers, id: \.self) { Text($0) }
                    if associated && preparation.ready {
                        Text(folderStatus == .available ? "Package and folder checks passed. The ABI and entry point are checked at launch."
                             : "Validate the external fixture folder to enable the launch test.")
                        Button(isLaunching ? "Running…" : "Launch Test", action: launch)
                            .disabled(isChecking || isLaunching || folderStatus != .available)
                    } else if !associated && preparation.blockers.isEmpty {
                        Text("This folder belongs to a different prepared title.")
                    }
                } else {
                    Text("Associate a folder from the prepared package entry to run a launch test.")
                }
                if let outcome {
                    Text(outcome)
                }
            }
        }
        .navigationTitle(entry.name)
    }

    private func validate(associated: Bool) {
        isChecking = true
        outcome = nil
        let bookmark = entry.folderBookmark
        Task {
            let result = await Task.detached(priority: .userInitiated) {
                let preparation = PreparedGameRuntime.validate()
                let folder = AssetFolderStatus.check(bookmark, assetFile: associated ? PreparedGameRuntime.assetFile : nil)
                return (preparation, folder)
            }.value
            validation = result.0
            folderStatus = result.1
            if associated || entry.preparedGameID != nil {
                DiagnosticLog.append(["Prepared validation: \(folderStatus.description)"] +
                    result.0.blockers.map { "Launch blocked: \($0)" })
            }
            isChecking = false
        }
    }

    private func launch() {
        isLaunching = true
        outcome = nil
        let selected = entry
        Task {
            let result = await Task.detached(priority: .userInitiated) {
                PreparedGameRuntime.launch(entry: selected)
            }.value
            DiagnosticLog.append(result.lines)
            outcome = result.passed ? "Synthetic launch passed. Six guest checksums matched."
                : "Synthetic launch failed. See the diagnostic log, then validate the folder again."
            if !result.passed { folderStatus = .unchecked }
            isLaunching = false
        }
    }
}
