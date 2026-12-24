import SwiftUI
import UniformTypeIdentifiers
import UIKit

struct ContentView: View {
    @State private var showingFolderPicker = false
    @State private var isReading = false
    @State private var selectedName = "No folder selected"
    @State private var status = "Choose a folder on the external SSD. The probe reads files in place."
    @State private var bytesRead: Int64 = 0
    @State private var readRate = "—"
    @State private var randomReadSummary = "Not run yet"
    @State private var isStreamingTest = false
    @State private var renderFPS = 0.0
    @State private var streamBytes = Int64(0)
    @State private var lastMemoryLogBytes = Int64(0)
    @State private var selectedStreamDuration: TimeInterval = 30
    @State private var streamSummary = "Not run yet"
    @State private var errorText: String?
    @State private var debugLines: [String] = []

    var body: some View {
        NavigationStack {
            Form {
                Section("Live responsiveness") {
                    MetalClearView(isActive: isStreamingTest) { fps in
                        renderFPS = fps
                    }
                    .frame(height: 130)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                    LabeledContent("Metal clear-loop rate", value: String(format: "%.1f FPS", renderFPS))
                    LabeledContent("Streamed during soak", value: ByteCountFormatter.string(fromByteCount: streamBytes, countStyle: .file))
                    TimelineView(.periodic(from: .now, by: 0.5)) { context in
                        Text("UI heartbeat: \(context.date.formatted(date: .omitted, time: .standard))")
                            .font(.caption.monospaced())
                    }
                    TimelineView(.periodic(from: .now, by: 1)) { _ in
                        let memory = MemorySnapshot.current()
                        LabeledContent(
                            "App memory footprint",
                            value: memory.footprintBytes.map { ByteCountFormatter.string(fromByteCount: Int64($0), countStyle: .memory) } ?? "Unavailable"
                        )
                        LabeledContent(
                            "Headroom under app limit",
                            value: ByteCountFormatter.string(fromByteCount: Int64(memory.availableBytes), countStyle: .memory)
                        )
                    }
                    Text("In LiveContainer these values describe the LiveContainer process, not an isolated SSD Probe process. Headroom is advisory and is not total free iPhone RAM.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }

                Section("External storage") {
                    Text(selectedName)
                        .font(.subheadline)
                        .textSelection(.enabled)
                    HStack {
                        Button("Quick test · 30 sec") { beginTest(streamSeconds: 30) }
                            .buttonStyle(.borderedProminent)
                        Button("5-minute test") { beginTest(streamSeconds: 300) }
                            .buttonStyle(.bordered)
                    }
                    .disabled(isReading)
                }

                Section("Read probe") {
                    Text(status)
                    LabeledContent("Bytes read", value: ByteCountFormatter.string(fromByteCount: bytesRead, countStyle: .file))
                    LabeledContent("Average rate", value: readRate)
                    if isReading {
                        ProgressView()
                    }
                }

                Section("Random-read probe") {
                    Text(randomReadSummary)
                        .font(.subheadline)
                        .textSelection(.enabled)
                }

                Section("Metal + SSD soak") {
                    Text(streamSummary)
                        .font(.subheadline)
                        .textSelection(.enabled)
                    Text("The quick test uses a 256 MiB rolling cache. The 5-minute test grows a rolling cache toward 5 GiB while reserving about 1 GiB of current app-limit headroom. Both read random 1 MiB chunks and replace old chunks as new data arrives, alongside a simple Metal clear loop.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }

                Section("Debug log") {
                    Text(debugLines.isEmpty ? "No events yet." : debugLines.joined(separator: "\n"))
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                        .frame(maxWidth: .infinity, alignment: .leading)
                    HStack {
                        Button("Copy log") {
                            UIPasteboard.general.string = debugLines.joined(separator: "\n")
                            log("Diagnostic log copied")
                        }
                        Button("Clear") {
                            debugLines.removeAll()
                            UserDefaults.standard.removeObject(forKey: "SSDProbe.debugLines")
                        }
                    }
                }

                Section {
                    Text("The probe reads up to 256 MiB from one file in 4 MiB chunks directly on the SSD. It does not copy the file into the app or read the whole game file. Keep the SSD connected until the sample finishes.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("SSD Probe")
            .onAppear {
                if debugLines.isEmpty {
                    debugLines = UserDefaults.standard.stringArray(forKey: "SSDProbe.debugLines") ?? []
                }
            }
            .background {
                ExternalFolderPicker(
                    isPresented: $showingFolderPicker,
                    onPick: { folderURL in
                        log("Picker returned folder URL: \(folderURL.lastPathComponent)")
                        showingFolderPicker = false
                        selectedName = folderURL.lastPathComponent
                        status = "Folder selected. Finding a readable file…"
                        bytesRead = 0
                        readRate = "—"
            randomReadSummary = "Not run yet"
                        Task { await probe(folderURL, streamSeconds: selectedStreamDuration) }
                    },
                    onCancel: {
                        log("Picker cancellation callback received")
                        showingFolderPicker = false
                        status = "Folder selection cancelled."
                    },
                    onLog: { message in log(message) }
                )
                .frame(width: 1, height: 1)
            }
            .alert("Read failed", isPresented: Binding(
                get: { errorText != nil },
                set: { if !$0 { errorText = nil } }
            )) {
                Button("OK", role: .cancel) { errorText = nil }
            } message: {
                Text(errorText ?? "Unknown error")
            }
        }
    }

    private func log(_ message: String) {
        let timestamp = Date.now.formatted(date: .omitted, time: .standard)
        let line = "[\(timestamp)] \(message)"
        print("[SSDProbe] \(line)")
        debugLines.append(line)
        if debugLines.count > 80 { debugLines.removeFirst(debugLines.count - 80) }
        UserDefaults.standard.set(debugLines, forKey: "SSDProbe.debugLines")
    }

    private func beginTest(streamSeconds: TimeInterval) {
        selectedStreamDuration = streamSeconds
        streamSummary = "Waiting for SSD folder selection…"
        log("Starting \(Int(streamSeconds))-second test; opening folder picker")
        showingFolderPicker = true
    }

    @MainActor
    private func probe(_ folderURL: URL, streamSeconds: TimeInterval) async {
        var currentStage = "folder scan"
        log("Checking security-scoped access")
        guard folderURL.startAccessingSecurityScopedResource() else {
            log("startAccessingSecurityScopedResource returned false")
            status = "Could not get access to this folder. Select it again in Files."
            errorText = "iOS did not grant security-scoped access to the selected folder."
            return
        }
        log("Security-scoped access granted")
        defer { folderURL.stopAccessingSecurityScopedResource() }

        do {
            log("Scanning selected folder for largest non-empty file")
            let fileURL = try await Task.detached(priority: .userInitiated) {
                try Self.findLargestReadableFile(in: folderURL)
            }.value

            let name = fileURL.lastPathComponent
            log("Selected file: \(name)")
            status = "Reading up to 256 MiB from \(name) directly on the SSD…"
            isReading = true
            defer { isReading = false }

            currentStage = "sequential read"
            let result = try await Task.detached(priority: .userInitiated) {
                try Self.readSequentially(fileURL, maxBytes: 256 * 1024 * 1024)
            }.value

            bytesRead = result.bytes
            log("Read completed: \(result.bytes) bytes in \(String(format: "%.2f", result.seconds)) seconds")
            let mibPerSecond = Double(result.bytes) / result.seconds / 1_048_576
            readRate = String(format: "%.1f MiB/s", mibPerSecond)
            status = "Read sample from \(name). No app-container copy was made."

            status = "Testing scattered reads from \(name)…"
                log("Starting 256 scattered reads each at 4 KiB, 64 KiB, and 1 MiB across the selected file; results may include OS/device cache")
            do {
                let blockSizes = [4 * 1024, 64 * 1024, 1024 * 1024]
                var resultLines: [String] = []
                for blockSize in blockSizes {
                    do {
                        currentStage = "random \(blockSize)-byte reads"
                        let randomResult = try await Task.detached(priority: .userInitiated) {
                            try Self.readRandomly(fileURL, readSize: blockSize, readCount: 256)
                        }.value
                        let sizeLabel = blockSize >= 1024 * 1024 ? "1 MiB" : "\(blockSize / 1024) KiB"
                        let line = String(
                            format: "%@: %.1f MiB/s; median %.2f ms; p95 %.2f ms",
                            sizeLabel,
                            randomResult.mibPerSecond,
                            randomResult.medianMilliseconds,
                            randomResult.p95Milliseconds
                        )
                        resultLines.append(line)
                        log("Random \(sizeLabel) completed: \(String(format: "%.1f", randomResult.mibPerSecond)) MiB/s, median \(String(format: "%.2f", randomResult.medianMilliseconds)) ms, p95 \(String(format: "%.2f", randomResult.p95Milliseconds)) ms")
                    } catch ProbeError.fileTooSmall {
                        let sizeLabel = blockSize >= 1024 * 1024 ? "1 MiB" : "\(blockSize / 1024) KiB"
                        resultLines.append("\(sizeLabel): skipped; file is smaller than one block")
                        log("Random \(sizeLabel) test skipped because the file is smaller than one block")
                    }
                }
                randomReadSummary = resultLines.joined(separator: "\n") + "\nCache-sensitive; each size uses 256 reads across the file."
                
                status = "Starting \(Int(streamSeconds))-second SSD stream test…"
                log("Starting \(Int(streamSeconds))-second SSD stream with the Metal clear loop active")
                currentStage = "sustained SSD stream"
                streamBytes = 0
                lastMemoryLogBytes = 0
                let availableAtStart = Int64(MemorySnapshot.current().availableBytes)
                let requestedCacheBytes: Int64 = streamSeconds >= 300 ? 5 * 1024 * 1024 * 1024 : 256 * 1024 * 1024
                let safetyReserve: Int64 = 1024 * 1024 * 1024
                let cacheLimitBytes = min(requestedCacheBytes, max(0, availableAtStart - safetyReserve))
                guard cacheLimitBytes >= 1024 * 1024 else { throw ProbeError.insufficientMemoryHeadroom }
                log("Rolling cache target: \(ByteCountFormatter.string(fromByteCount: cacheLimitBytes, countStyle: .memory)); reserving at least 1 GiB app-limit headroom")
                isStreamingTest = true
                defer { isStreamingTest = false }
                let streamResult = try await Task.detached(priority: .userInitiated) {
                    try Self.streamForDuration(fileURL, seconds: streamSeconds, chunkSize: 1024 * 1024, cacheLimitBytes: cacheLimitBytes) { bytes in
                        DispatchQueue.main.async {
                            streamBytes = bytes
                            if bytes - lastMemoryLogBytes >= 256 * 1024 * 1024 {
                                lastMemoryLogBytes = bytes
                                let memory = MemorySnapshot.current()
                                let footprint = memory.footprintBytes.map { ByteCountFormatter.string(fromByteCount: Int64($0), countStyle: .memory) } ?? "unavailable"
                                let headroom = ByteCountFormatter.string(fromByteCount: Int64(memory.availableBytes), countStyle: .memory)
                                log("Streaming memory: footprint \(footprint), app-limit headroom \(headroom)")
                            }
                        }
                    }
                }.value
                let cacheMiB = Double(streamResult.cacheBytes) / 1_048_576
                let streamMiB = Double(streamResult.bytes) / 1_048_576
                let streamRate = streamMiB / streamResult.seconds
                streamSummary = "Random-streamed \(String(format: "%.1f", streamMiB)) MiB in \(String(format: "%.1f", streamResult.seconds)) s (\(String(format: "%.1f", streamRate)) MiB/s); \(String(format: "%.0f", cacheMiB)) MiB cache, \(streamResult.replacements) replacements; Metal \(String(format: "%.1f", renderFPS)) FPS."
                log("Random SSD stream completed: \(String(format: "%.1f", streamMiB)) MiB, \(String(format: "%.0f", cacheMiB)) MiB cache, \(streamResult.replacements) replacements, \(String(format: "%.1f", streamRate)) MiB/s, Metal \(String(format: "%.1f", renderFPS)) FPS")
                status = "SSD stream test finished without an early read error. No app-container copy was made."
            } catch {
                randomReadSummary = "Failed: \(error.localizedDescription)"
                let memory = MemorySnapshot.current()
                let footprint = memory.footprintBytes.map { ByteCountFormatter.string(fromByteCount: Int64($0), countStyle: .memory) } ?? "unavailable"
                let headroom = ByteCountFormatter.string(fromByteCount: Int64(memory.availableBytes), countStyle: .memory)
                log("Memory at failure: footprint \(footprint), app-limit headroom \(headroom)")
                log("Probe failed during \(currentStage): \(error.localizedDescription)")
                status = "Probe stopped during \(currentStage) because a file read failed."
            }
        } catch {
            log("Probe error: \(error.localizedDescription)")
            status = "Read stopped. Check that the SSD is connected and select its folder again."
            errorText = error.localizedDescription
        }
    }

    nonisolated private static func findLargestReadableFile(in folderURL: URL) throws -> URL {
        let keys: [URLResourceKey] = [.isRegularFileKey, .fileSizeKey]
        guard let enumerator = FileManager.default.enumerator(
            at: folderURL,
            includingPropertiesForKeys: keys,
            options: [.skipsHiddenFiles]
        ) else {
            throw ProbeError.folderUnavailable
        }

        var largest: (url: URL, size: Int)?
        for case let url as URL in enumerator {
            do {
                let values = try url.resourceValues(forKeys: Set(keys))
                guard values.isRegularFile == true, let size = values.fileSize, size > 0 else { continue }
                if largest == nil || size > largest!.size { largest = (url, size) }
            } catch {
                // Skip entries the provider cannot currently inspect; reading the chosen file will report real I/O failures.
                continue
            }
        }
        guard let largest else { throw ProbeError.noReadableFile }
        return largest.url
    }

    nonisolated private static func readSequentially(_ url: URL, maxBytes: Int64) throws -> (bytes: Int64, seconds: TimeInterval) {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        let start = ContinuousClock.now
        var total: Int64 = 0
        while total < maxBytes {
            try Task.checkCancellation()
            let bytesRemaining = maxBytes - total
            let chunkSize = Int(min(Int64(4 * 1024 * 1024), bytesRemaining))
            let chunkCount = try autoreleasepool {
                try handle.read(upToCount: chunkSize)?.count ?? 0
            }
            if chunkCount == 0 { break }
            total += Int64(chunkCount)
        }
        let duration = start.duration(to: ContinuousClock.now)
        let seconds = Double(duration.components.seconds) + Double(duration.components.attoseconds) / 1e18
        return (total, max(seconds, 0.001))
    }

    nonisolated private static func streamForDuration(
        _ url: URL,
        seconds: TimeInterval,
        chunkSize: Int,
        cacheLimitBytes: Int64,
        progress: @escaping @Sendable (Int64) -> Void
    ) throws -> (bytes: Int64, seconds: TimeInterval, cacheBytes: Int64, replacements: Int) {
        let values = try url.resourceValues(forKeys: [.fileSizeKey])
        let fileSize = Int64(values.fileSize ?? 0)
        guard fileSize > 0 else { throw ProbeError.noReadableFile }

        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }

        let actualChunkSize = Int(min(Int64(chunkSize), fileSize))
        let maxOffset = UInt64(fileSize - Int64(actualChunkSize))
        var randomState: UInt64 = 0x5353445354524541
        let cacheSlotCount = max(1, Int(cacheLimitBytes / Int64(actualChunkSize)))
        let cacheBytes = Int64(cacheSlotCount) * Int64(actualChunkSize)
        var cache = [Data?](repeating: nil, count: cacheSlotCount)
        var cacheIndex = 0
        var replacements = 0
        let clock = ContinuousClock()
        let start = clock.now
        let deadline = start.advanced(by: .seconds(Int64(seconds)))
        var total: Int64 = 0
        var lastProgress = start

        while clock.now < deadline {
            try Task.checkCancellation()
            randomState = randomState &* 6_364_136_223_846_793_005 &+ 1
            let offset = maxOffset == 0 ? 0 : randomState % (maxOffset + 1)
            try handle.seek(toOffset: offset)
            let chunk = try autoreleasepool { () throws -> Data in
                try handle.read(upToCount: actualChunkSize) ?? Data()
            }
            guard chunk.count == actualChunkSize else { throw ProbeError.unexpectedEndOfFile }
            total += Int64(chunk.count)
            if cache[cacheIndex] != nil { replacements += 1 }
            cache[cacheIndex] = chunk
            cacheIndex = (cacheIndex + 1) % cache.count
            let now = clock.now
            if lastProgress.duration(to: now) >= .milliseconds(500) {
                progress(total)
                lastProgress = now
            }
        }

        let duration = start.duration(to: clock.now)
        let elapsed = Double(duration.components.seconds) + Double(duration.components.attoseconds) / 1e18
        return (total, max(elapsed, 0.001), cacheBytes, replacements)
    }

    nonisolated private static func readRandomly(
        _ url: URL,
        readSize: Int,
        readCount: Int
    ) throws -> (mibPerSecond: Double, medianMilliseconds: Double, p95Milliseconds: Double) {
        let values = try url.resourceValues(forKeys: [.fileSizeKey])
        let fileSize = Int64(values.fileSize ?? 0)
        guard readSize > 0, fileSize >= Int64(readSize) else { throw ProbeError.fileTooSmall }

        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }

        var state: UInt64 = 0x4D4554414C
        let maxOffset = UInt64(fileSize - Int64(readSize))
        let overallStart = ContinuousClock.now
        var totalBytes: Int64 = 0
        var latencies: [Double] = []
        latencies.reserveCapacity(readCount)

        for _ in 0..<readCount {
            try Task.checkCancellation()
            state = state &* 6_364_136_223_846_793_005 &+ 1
            let offset = maxOffset == 0 ? 0 : state % (maxOffset + 1)
            try handle.seek(toOffset: offset)

            let readStart = ContinuousClock.now
            let bytesRead = try autoreleasepool {
                try handle.read(upToCount: readSize)?.count ?? 0
            }
            let duration = readStart.duration(to: ContinuousClock.now)
            let seconds = Double(duration.components.seconds) + Double(duration.components.attoseconds) / 1e18
            guard bytesRead == readSize else { throw ProbeError.unexpectedEndOfFile }
            totalBytes += Int64(bytesRead)
            latencies.append(seconds * 1000)
        }

        let elapsed = overallStart.duration(to: ContinuousClock.now)
        let totalSeconds = max(Double(elapsed.components.seconds) + Double(elapsed.components.attoseconds) / 1e18, 0.001)
        latencies.sort()
        let median = latencies[latencies.count / 2]
        let p95 = latencies[min(Int(Double(latencies.count - 1) * 0.95), latencies.count - 1)]
        let mibPerSecond = Double(totalBytes) / totalSeconds / 1_048_576
        return (mibPerSecond, median, p95)
    }

    private enum ProbeError: LocalizedError {
        case folderUnavailable
        case noReadableFile
        case fileTooSmall
        case unexpectedEndOfFile
        case insufficientMemoryHeadroom

        var errorDescription: String? {
            switch self {
            case .folderUnavailable: return "The selected folder is no longer available."
            case .noReadableFile: return "No non-empty readable file was found in the selected folder."
            case .fileTooSmall: return "The file is smaller than one random-read block."
            case .unexpectedEndOfFile: return "The file returned fewer bytes than requested during a random read."
            case .insufficientMemoryHeadroom: return "There is not enough app-limit headroom to start the selected rolling-cache test safely."
            }
        }
    }
}

private struct ExternalFolderPicker: UIViewControllerRepresentable {
    @Binding var isPresented: Bool
    let onPick: (URL) -> Void
    let onCancel: () -> Void
    let onLog: (String) -> Void

    func makeCoordinator() -> Coordinator {
        Coordinator(onPick: onPick, onCancel: onCancel, onLog: onLog)
    }

    func makeUIViewController(context: Context) -> PickerHostController {
        let host = PickerHostController()
        host.onLog = { context.coordinator.log($0) }
        return host
    }

    func updateUIViewController(_ controller: PickerHostController, context: Context) {
        context.coordinator.update(onPick: onPick, onCancel: onCancel, onLog: onLog)
        controller.update(shouldPresent: isPresented, coordinator: context.coordinator)
    }

    final class PickerHostController: UIViewController, UIAdaptivePresentationControllerDelegate {
        var onLog: ((String) -> Void)?
        private var coordinator: Coordinator?
        private var wantsPicker = false
        private var pickerIsPresented = false

        override func viewDidAppear(_ animated: Bool) {
            super.viewDidAppear(animated)
            presentIfReady()
        }

        func update(shouldPresent: Bool, coordinator: Coordinator) {
            self.coordinator = coordinator
            wantsPicker = shouldPresent
            if shouldPresent { presentIfReady() }
        }

        private func presentIfReady() {
            guard wantsPicker, !pickerIsPresented, view.window != nil, let coordinator else { return }
            onLog?("Creating and presenting UIDocumentPickerViewController for folder")
            let picker = UIDocumentPickerViewController(forOpeningContentTypes: [.folder], asCopy: false)
            picker.allowsMultipleSelection = false
            picker.delegate = coordinator
            pickerIsPresented = true
            present(picker, animated: true) { [weak self] in
                picker.presentationController?.delegate = self
                self?.onLog?("System document picker presentation completed")
            }
        }

        func presentationControllerDidDismiss(_ presentationController: UIPresentationController) {
            pickerIsPresented = false
            wantsPicker = false
            onLog?("System document picker dismissed")
        }
    }

    final class Coordinator: NSObject, UIDocumentPickerDelegate {
        private var onPick: (URL) -> Void
        private var onCancel: () -> Void
        private var onLog: (String) -> Void

        init(onPick: @escaping (URL) -> Void, onCancel: @escaping () -> Void, onLog: @escaping (String) -> Void) {
            self.onPick = onPick
            self.onCancel = onCancel
            self.onLog = onLog
        }

        func update(onPick: @escaping (URL) -> Void, onCancel: @escaping () -> Void, onLog: @escaping (String) -> Void) {
            self.onPick = onPick
            self.onCancel = onCancel
            self.onLog = onLog
        }

        func log(_ message: String) {
            DispatchQueue.main.async { self.onLog(message) }
        }

        func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
            log("Delegate didPickDocumentsAt called with \(urls.count) URL(s)")
            guard let folderURL = urls.first else {
                onCancel()
                return
            }
            onPick(folderURL)
        }

        func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentAt url: URL) {
            log("Deprecated single-URL selection callback received: \(url.lastPathComponent)")
            onPick(url)
        }

        func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
            log("Delegate documentPickerWasCancelled called")
            onCancel()
        }
    }
}
