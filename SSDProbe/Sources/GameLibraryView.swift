import Combine
import SwiftUI
import UIKit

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
    @State private var launchWorker: Task<GuestSSDDiagnostic.Result, Never>?
    @State private var cancelRequested = false
    @State private var sustained = false
    @State private var readBytes: UInt32 = 2048
    @State private var cacheBlocks: UInt32 = 2
    @State private var duration: UInt64 = 30
    @State private var limitMiB: UInt64 = 128
    @State private var externalConfirmed = false
    @State private var launchLog: [String] = []
    @AppStorage("MetalCity.launch.memoryReserveMiB") private var memoryReserveMiB = 32
    @State private var launchMemory: MemorySnapshot?
    @State private var memoryPressure = false

    @State private var validation: PreparedGameRuntime.Validation?
    @State private var outcome: String?

    private var isLaunching: Bool { launchWorker != nil }
    private var memoryReserve: UInt64 {
        UInt64(min(256, max(16, memoryReserveMiB))) * RuntimeMemoryBudget.mebibyte
    }

    @ViewBuilder
    private func memoryReadiness(prepared: Bool, streaming: Bool) -> some View {
        Section("Launch memory") {
            if let memory = launchMemory {
                let workload = prepared ? RuntimeMemoryBudget.Workload(cpuBytes: RuntimeMemoryBudget.fixtureWorkingBytes) : nil
                let plan = RuntimeMemoryBudget.plan(headroom: memory.availableBytes, workload: workload,
                    requestedBlocks: streaming ? cacheBlocks : 2, reserve: memoryReserve, pressure: memoryPressure)
                LabeledContent("Process footprint", value: RDNA2CompilerDiagnostic.format(memory.footprintBytes))
                LabeledContent("Process headroom", value: RDNA2CompilerDiagnostic.format(plan.headroomBytes))
                if let workloadBytes = plan.workloadBytes {
                    LabeledContent("Fixture allocation estimate", value: RDNA2CompilerDiagnostic.format(workloadBytes))
                    LabeledContent("Planned cache", value: RDNA2CompilerDiagnostic.format(UInt64(plan.cacheBlocks) * RuntimeMemoryBudget.cacheBlockBytes))
                }
                if let blocker = plan.blocker {
                    Label(blocker.rawValue, systemImage: "exclamationmark.triangle")
                        .foregroundStyle(.orange)
                } else if memoryPressure {
                    Text("iOS reported memory pressure. The next test will use a smaller cache.")
                }
            }
            Stepper("Safety reserve \(memoryReserveMiB) MiB", value: $memoryReserveMiB, in: 16...256, step: 16)
                .disabled(isLaunching)
            Button("Recheck available memory") { launchMemory = MemorySnapshot.current() }
                .disabled(isLaunching)
        }
    }

    var body: some View {
        let preparation = validation ?? PreparedGameRuntime.validate()
        let associated = entry.preparedGameID != nil && entry.preparedGameID == preparation.title?.id
        let streaming = preparation.manifest?.fixture == .streaming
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
            memoryReadiness(prepared: associated && preparation.ready, streaming: streaming)
            Section("Runtime validation") {
                Button(isChecking ? "Validating…" : (associated ? (streaming ? "Validate runtime" : "Validate") : "Check folder access")) {
                    validate(associated: associated)
                }
                .disabled(isChecking || isLaunching)
                if associated || entry.preparedGameID != nil {
                    ForEach(preparation.blockers, id: \.self) { Text($0) }
                    if associated && preparation.ready {
                        Text(folderStatus == .available ? "Package and folder checks passed. The ABI and entry point are checked at launch."
                             : "Validate the external fixture folder to enable the launch test.")
                        if streaming {
                            streamingControls
                        } else {
                            Button(isLaunching ? "Running..." : "Launch Test") { launch() }
                                .disabled(isChecking || isLaunching || folderStatus != .available)
                        }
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
            if !launchLog.isEmpty {
                Section("Results") {
                    NavigationLink("View results") {
                        ScrollView {
                            Text(launchLog.joined(separator: "\n"))
                                .font(.caption.monospaced())
                                .textSelection(.enabled)
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .padding()
                        }
                        .navigationTitle("Launch Results")
                    }
                }
            }
        }
        .navigationTitle(entry.name)
        .navigationBarBackButtonHidden(isLaunching)
        .task { launchMemory = MemorySnapshot.current() }
        .onReceive(NotificationCenter.default.publisher(for: UIApplication.didReceiveMemoryWarningNotification)) { _ in
            memoryPressure = true
            launchMemory = MemorySnapshot.current()
        }
    }

    private func validate(associated: Bool) {
        isChecking = true
        outcome = nil
        let bookmark = entry.folderBookmark
        Task {
            let result = await Task.detached(priority: .userInitiated) {
                let preparation = PreparedGameRuntime.validate()
                let manifest = associated && preparation.ready ? preparation.manifest : nil
                let folder = AssetFolderStatus.check(bookmark, assetFile: manifest?.assetFile,
                                                    minimumBytes: manifest?.minimumAssetBytes)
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

    @ViewBuilder
    private var streamingControls: some View {
        Group {
            Picker("Streaming profile", selection: $sustained) {
                Text("Quick").tag(false)
                Text("Sustained").tag(true)
            }
            Picker("Request size", selection: $readBytes) {
                ForEach([UInt32(512), 1024, 2048], id: \.self) { Text("\($0) bytes").tag($0) }
            }
            Picker("Cache limit", selection: $cacheBlocks) {
                Text("4 KiB").tag(UInt32(1))
                Text("8 KiB").tag(UInt32(2))
            }
            if sustained {
                Stepper("Time cap \(duration) s", value: $duration, in: 10...60, step: 5)
                Stepper("Request cap \(limitMiB) MiB", value: $limitMiB, in: 32...256, step: 32)
            }
            Toggle("Test folder is on the external SSD", isOn: $externalConfirmed)
        }
        .disabled(isLaunching || isChecking)
        Button(sustained ? "Run sustained streaming test" : "Run quick streaming test") {
            var config = MetalCityStreamConfig()
            config.readBytes = readBytes
            config.cacheBlocks = cacheBlocks
            config.seed = 17
            config.maxBytes = (sustained ? limitMiB : 1) * 1_048_576
            config.durationNs = (sustained ? duration : 5) * 1_000_000_000
            launch(stream: config)
        }
        .disabled(isChecking || isLaunching || folderStatus != .available)
        if let launchWorker {
            Button(cancelRequested ? "Waiting for reads to stop..." : "Cancel active test", role: .cancel) {
                cancelRequested = true
                launchWorker.cancel()
            }
            .disabled(cancelRequested)
        }
    }

    private func launch(stream: MetalCityStreamConfig? = nil) {
        guard launchWorker == nil else { return }
        outcome = "Running launch test..."
        launchLog = []
        cancelRequested = false
        let selected = entry
        let confirmed = externalConfirmed
        let reserve = memoryReserve
        let pressure = memoryPressure
        launchMemory = MemorySnapshot.current()
        let worker = Task.detached(priority: .userInitiated) {
            PreparedGameRuntime.launch(entry: selected, stream: stream, externalConfirmed: confirmed,
                                       reserve: reserve, memoryPressure: pressure)
        }
        launchWorker = worker
        Task {
            let result = await worker.value
            DiagnosticLog.append(result.lines)
            launchLog = result.lines
            if result.passed {
                outcome = stream == nil ? "Synthetic launch passed. Six guest checksums matched."
                    : "Streaming test passed. See results for checksums and cache usage."
            } else if result.cancelled {
                outcome = "Streaming test cancelled. See results for cleanup."
            } else {
                outcome = "Launch failed. View results, then validate or reselect the folder."
                folderStatus = .unchecked
            }
            launchWorker = nil
            launchMemory = MemorySnapshot.current()
        }
    }
}
