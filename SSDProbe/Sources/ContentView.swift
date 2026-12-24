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
    @State private var errorText: String?
    @State private var debugLines: [String] = []

    var body: some View {
        NavigationStack {
            Form {
                Section("External storage") {
                    Text(selectedName)
                        .font(.subheadline)
                        .textSelection(.enabled)
                    Button("Choose SSD folder…") {
                        log("Folder picker requested")
                        showingFolderPicker = true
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
                        Button("Clear") { debugLines.removeAll() }
                    }
                }

                Section {
                    Text("The probe opens one file at a time and reads 4 MiB chunks directly from the selected folder. It does not copy the file into the app. Keep the SSD connected until the read finishes.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("SSD Probe")
            .sheet(isPresented: $showingFolderPicker, onDismiss: {
                log("Picker sheet dismissed")
            }) {
                ExternalFolderPicker(
                    onPick: { folderURL in
                        log("Picker returned folder URL: \(folderURL.lastPathComponent)")
                        showingFolderPicker = false
                        selectedName = folderURL.lastPathComponent
                        status = "Folder selected. Finding a readable file…"
                        bytesRead = 0
                        readRate = "—"
                        Task { await probe(folderURL) }
                    },
                    onCancel: {
                        log("Picker cancellation callback received")
                        showingFolderPicker = false
                        status = "Folder selection cancelled."
                    },
                    onLog: { message in log(message) }
                )
                .ignoresSafeArea()
                .onAppear { log("Picker view appeared") }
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
    }

    @MainActor
    private func probe(_ folderURL: URL) async {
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
            status = "Reading \(name) directly from the selected folder…"
            isReading = true
            defer { isReading = false }

            let result = try await Task.detached(priority: .userInitiated) {
                try Self.readSequentially(fileURL)
            }.value

            bytesRead = result.bytes
            log("Read completed: \(result.bytes) bytes in \(String(format: "%.2f", result.seconds)) seconds")
            let mibPerSecond = Double(result.bytes) / result.seconds / 1_048_576
            readRate = String(format: "%.1f MiB/s", mibPerSecond)
            status = "Finished reading \(name). No app-container copy was made."
        } catch {
            log("Probe error: \(error.localizedDescription)")
            status = "Read stopped. Check that the SSD is connected and select its folder again."
            errorText = error.localizedDescription
        }
    }

    private static func findLargestReadableFile(in folderURL: URL) throws -> URL {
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

    private static func readSequentially(_ url: URL) throws -> (bytes: Int64, seconds: TimeInterval) {
        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }
        let start = ContinuousClock.now
        var total: Int64 = 0
        while true {
            try Task.checkCancellation()
            let chunk = try handle.read(upToCount: 4 * 1024 * 1024) ?? Data()
            if chunk.isEmpty { break }
            total += Int64(chunk.count)
        }
        let duration = start.duration(to: ContinuousClock.now)
        let seconds = Double(duration.components.seconds) + Double(duration.components.attoseconds) / 1e18
        return (total, max(seconds, 0.001))
    }

    private enum ProbeError: LocalizedError {
        case folderUnavailable
        case noReadableFile

        var errorDescription: String? {
            switch self {
            case .folderUnavailable: return "The selected folder is no longer available."
            case .noReadableFile: return "No non-empty readable file was found in the selected folder."
            }
        }
    }
}

private struct ExternalFolderPicker: UIViewControllerRepresentable {
    let onPick: (URL) -> Void
    let onCancel: () -> Void
    let onLog: (String) -> Void

    func makeCoordinator() -> Coordinator {
        Coordinator(onPick: onPick, onCancel: onCancel, onLog: onLog)
    }

    func makeUIViewController(context: Context) -> UIDocumentPickerViewController {
        context.coordinator.log("Creating UIDocumentPickerViewController for folder")
        let picker = UIDocumentPickerViewController(forOpeningContentTypes: [.folder], asCopy: false)
        picker.allowsMultipleSelection = false
        picker.delegate = context.coordinator
        return picker
    }

    func updateUIViewController(_ controller: UIDocumentPickerViewController, context: Context) {}

    final class Coordinator: NSObject, UIDocumentPickerDelegate {
        private let onPick: (URL) -> Void
        private let onCancel: () -> Void
        private let onLog: (String) -> Void

        init(onPick: @escaping (URL) -> Void, onCancel: @escaping () -> Void, onLog: @escaping (String) -> Void) {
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
