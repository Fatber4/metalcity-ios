import SwiftUI
import UniformTypeIdentifiers
import UIKit
import Metal
import Darwin

enum DiagnosticArea {
    case storage, cpu, shaders

    var title: String {
        switch self {
        case .storage: return "SSD Probe"
        case .cpu: return "CPU and System APIs"
        case .shaders: return "Shader Lab"
        }
    }
}

struct DiagnosticsView: View {
    let area: DiagnosticArea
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
    @State private var selectedMixedMemoryTest = false
    @State private var streamSummary = "Not run yet"
    @State private var errorText: String?
    @State private var debugLines: [String] = []
    @State private var aotSummary = "Not run yet"
    @State private var isRunningAOTProbe = false
    @State private var windowsARM64Report = "Not run yet"
    @State private var isRunningWindowsARM64 = false
    @State private var bareMetalAOTReport = "Not run yet"
    @State private var isRunningBareMetalAOT = false
    @State private var aotRuntimeReport = "Not run yet"
    @State private var isRunningAOTRuntime = false
    @State private var aotMultiModuleReport = "Not run yet"
    @State private var isRunningAOTMultiModule = false
    @State private var systemAPIReport = "Not run yet"
    @State private var isRunningSystemAPI = false
    @State private var isRunningXboxClock = false
    @State private var xboxClockReport = "Not run yet"
    @State private var pickingGuestSSD = false
    @State private var pickingFullTitle = false
    @State private var includePairedInitialization = false
    @State private var guestSSDTask: Task<[String], Never>?
    @State private var guestSSDReport = "Not run yet"
    @State private var pendingStream: MetalCityStreamConfig?
    @State private var lastGuestWasStream = false
    @State private var streamSeed: UInt32 = 17
    @State private var streamBlock: UInt32 = 2048
    @State private var streamCache: UInt32 = 2
    @State private var streamDuration: UInt64 = 30
    @State private var streamMiB: UInt64 = 128
    @State private var streamExternalConfirmed = false
    @State private var metalShaderSummary = "Not run yet"
    @State private var isRunningMetalShaderProbe = false
    @State private var shaderLabSummary = "Not run yet"
    @State private var isRunningShaderLab = false
    @State private var rdna2CompilerSummary = "Not run yet"
    @State private var isRunningRDNA2Compiler = false
    @State private var translatedGPUReport = "Not run yet"
    @State private var isRunningTranslatedGPU = false

    private var isRunningCPUFramework: Bool {
        isRunningWindowsARM64 || isRunningBareMetalAOT || isRunningAOTRuntime || isRunningAOTMultiModule
    }

    var body: some View {
        Form {
            if area == .storage {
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
                        Button("5-minute mixed test") { beginTest(streamSeconds: 300, mixedMemory: true) }
                            .buttonStyle(.bordered)
                    }
                    .disabled(isReading || guestSSDTask != nil || showingFolderPicker)
                }

                Section("Guest SSD I/O") {
                    Button("Run guest SSD I/O test") {
                        guestSSDReport = "Select the external SSD folder containing metalcity-ssd-test.bin."
                        lastGuestWasStream = false
                        pickingGuestSSD = true
                        showingFolderPicker = true
                        log("Guest SSD test requested")
                    }
                    .disabled(isReading || guestSSDTask != nil || showingFolderPicker)
                    if let guestSSDTask, !lastGuestWasStream {
                        Button("Cancel guest SSD I/O test") {
                            guestSSDTask.cancel()
                            guestSSDReport = "Cancellation requested. Waiting for the current I/O operation to return."
                        }
                    }
                    if !lastGuestWasStream {
                        Text(guestSSDReport)
                            .font(.system(.caption, design: .monospaced))
                            .textSelection(.enabled)
                    }
                }

                Section("Large-file guest streaming") {
                    Toggle("Test folder is on the external SSD", isOn: $streamExternalConfirmed)
                    DisclosureGroup("Streaming settings") {
                        Stepper("Duration cap \(streamDuration) s", value: $streamDuration, in: 1...60)
                        Stepper("Read cap \(streamMiB) MiB", value: $streamMiB, in: 1...256)
                        Picker("Request size", selection: $streamBlock) {
                            Text("256 B").tag(UInt32(256))
                            Text("1 KiB").tag(UInt32(1024))
                            Text("2 KiB").tag(UInt32(2048))
                        }
                        Picker("Cache limit", selection: $streamCache) {
                            Text("4 KiB").tag(UInt32(1))
                            Text("8 KiB").tag(UInt32(2))
                        }
                        TextField("Random seed", value: $streamSeed, format: .number)
                            .keyboardType(.numberPad)
                    }
                    Button("Run large-file guest streaming test") { selectStreamFolder(quick: true) }
                        .disabled(isReading || guestSSDTask != nil || showingFolderPicker)
                    Button("Run sustained guest streaming test") { selectStreamFolder(quick: false) }
                        .disabled(isReading || guestSSDTask != nil || showingFolderPicker)
                    if let guestSSDTask, lastGuestWasStream {
                        Button("Cancel streaming") {
                            guestSSDTask.cancel()
                            guestSSDReport = "Cancellation requested. Waiting for the current I/O operation to return."
                        }
                    }
                    if lastGuestWasStream {
                        Text(guestSSDReport)
                            .font(.system(.caption, design: .monospaced))
                            .textSelection(.enabled)
                    }
                }
            }

            if area == .cpu {
                Section("ARM64 AOT execution probe") {
                    Text(aotSummary)
                        .font(.system(.subheadline, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningAOTProbe ? "Running…" : "Run native code probe") {
                        runAOTExecutionProbe()
                    }
                    .disabled(isRunningAOTProbe)
                    Text("Calls a small C function compiled into this app for the iOS device architecture. This checks native ARM64 code linked into the app; it does not test runtime code generation, Xbox execution, or signature policy for generated code.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }

            if area == .shaders {
                Section("Native Metal compute baseline") {
                    Text(metalShaderSummary)
                        .font(.system(.subheadline, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningMetalShaderProbe ? "Running…" : "Run native Metal compute check") {
                        runNativeMetalShaderDiagnostic()
                    }
                    .disabled(isRunningMetalShaderProbe)
                    Text("Compiles an app-owned MSL compute shader, dispatches it, and checks known output values. This measures the device’s native Metal path; it does not translate or execute RDNA2 code.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }

                Section("Shader Lab: on-device RDNA2 to DXIL") {
                    Text(rdna2CompilerSummary)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningRDNA2Compiler ? "Compiling…" : "Compile synthetic GFX10 fixture") {
                        runRDNA2CompilerDiagnostic()
                    }
                    .disabled(isRunningRDNA2Compiler || isRunningTranslatedGPU)
                    Text("Runs the linked BareMetalVI compiler on the bundled 28-byte input. It validates the DXIL container and reports memory samples. No SSD is needed. Metal conversion and GPU dispatch are separate stages.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }

            if area == .cpu {
                Section("CPU Toolchain") {
                    Button(isRunningWindowsARM64 ? "Running…" : "Run Windows-built ARM64 library test") {
                        isRunningWindowsARM64 = true
                        Task {
                            let report = await Task.detached(priority: .userInitiated) {
                                WindowsARM64Diagnostic.run()
                            }.value
                            windowsARM64Report = report.joined(separator: "\n")
                            for line in report { log("Windows ARM64: \(line)") }
                            isRunningWindowsARM64 = false
                        }
                    }
                    .disabled(isRunningCPUFramework)
                    Text(windowsARM64Report)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningBareMetalAOT ? "Running…" : "Run recompiled x86-64 test") {
                        isRunningBareMetalAOT = true
                        Task {
                            let report = await Task.detached(priority: .userInitiated) {
                                BareMetalAOTDiagnostic.run()
                            }.value
                            bareMetalAOTReport = report.joined(separator: "\n")
                            for line in report { log("BareMetalVI AOT: \(line)") }
                            isRunningBareMetalAOT = false
                        }
                    }
                    .disabled(isRunningCPUFramework)
                    Text(bareMetalAOTReport)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningAOTRuntime ? "Running…" : "Run AOT runtime test") {
                        isRunningAOTRuntime = true
                        Task {
                            let report = await Task.detached(priority: .userInitiated) {
                                AOTRuntimeDiagnostic.run()
                            }.value
                            aotRuntimeReport = report.joined(separator: "\n")
                            for line in report { log("BareMetalVI AOT runtime: \(line)") }
                            isRunningAOTRuntime = false
                        }
                    }
                    .disabled(isRunningCPUFramework)
                    Text(aotRuntimeReport)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningAOTMultiModule ? "Running…" : "Run multi-module AOT test") {
                        isRunningAOTMultiModule = true
                        Task {
                            let report = await Task.detached(priority: .userInitiated) {
                                AOTMultiModuleDiagnostic.run()
                            }.value
                            aotMultiModuleReport = report.joined(separator: "\n")
                            for line in report { log("BareMetalVI multi-module AOT: \(line)") }
                            isRunningAOTMultiModule = false
                        }
                    }
                    .disabled(isRunningCPUFramework)
                    Text(aotMultiModuleReport)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button("Run upstream runtime test") {
                        isRunningAOTMultiModule = true
                        Task {
                            let report = await Task.detached(priority: .userInitiated) {
                                UpstreamRuntimeDiagnostic.run()
                            }.value
                            aotMultiModuleReport = report.joined(separator: "\n")
                            for line in report { log("Upstream runtime: \(line)") }
                            isRunningAOTMultiModule = false
                        }
                    }
                    .disabled(isRunningCPUFramework)
                    Button("Verify runtime bindings") {
                        runTitleInspection(checkInitialization: false)
                    }
                    .disabled(isRunningCPUFramework)
                    Button("Check DLL initialization readiness") {
                        runTitleInspection(checkInitialization: true)
                    }
                    .disabled(isRunningCPUFramework)
                    Button("Check full-title AOT preparation") {
                        runFullTitlePreflight()
                    }
                    .disabled(isRunningCPUFramework)
                    if FullTitleDiagnostic.isPackaged() {
                        Button("Check preparation against SSD executables") {
                            includePairedInitialization = false
                            pickingFullTitle = true
                            showingFolderPicker = true
                        }
                        .disabled(isRunningCPUFramework || showingFolderPicker)
                        Button("Run combined startup diagnostic") {
                            includePairedInitialization = true
                            pickingFullTitle = true
                            showingFolderPicker = true
                        }
                        .disabled(isRunningCPUFramework || showingFolderPicker)
                    }
                    Button("Run controlled DLL initialization diagnostic") {
                        isRunningAOTMultiModule = true
                        Task {
                            let sampled = await RDNA2CompilerDiagnostic.measured {
                                TitleBoundaryDiagnostic.run()
                            }
                            let report = sampled.lines
                            aotMultiModuleReport = report.joined(separator: "\n")
                            for line in report { log("Controlled initialization \(line)") }
                            isRunningAOTMultiModule = false
                        }
                    }
                    .disabled(isRunningCPUFramework)
                    Button(isRunningSystemAPI ? "Running…" : "Run system API bridge test") {
                        isRunningSystemAPI = true
                        Task {
                            let report = await Task.detached(priority: .userInitiated) {
                                SystemAPIDiagnostic.run()
                            }.value
                            systemAPIReport = report.joined(separator: "\n")
                            for line in report { log("System API: \(line)") }
                            isRunningSystemAPI = false
                        }
                    }
                    .disabled(isRunningCPUFramework || isRunningSystemAPI)
                    Text(systemAPIReport)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningXboxClock ? "Running…" : "Run Xbox system library test") {
                        isRunningXboxClock = true
                        Task {
                            let report = await Task.detached(priority: .userInitiated) {
                                XboxClockDiagnostic.run()
                            }.value
                            xboxClockReport = report.joined(separator: "\n")
                            for line in report { log("Xbox system libraries: \(line)") }
                            isRunningXboxClock = false
                        }
                    }
                    .disabled(isRunningCPUFramework || isRunningXboxClock)
                    Text(xboxClockReport)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                }
            }

            if area == .shaders {
                Section("Translated RDNA2 GPU test") {
                    Text(translatedGPUReport)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningTranslatedGPU ? "Running translated shader…" : "Run translated RDNA2 shader on GPU") {
                        runTranslatedShaderDiagnostic(useCache: false)
                    }
                    .disabled(isRunningTranslatedGPU || isRunningRDNA2Compiler || isReading)
                    Button("Run cached translated shader") {
                        runTranslatedShaderDiagnostic(useCache: true)
                    }
                    .disabled(isRunningTranslatedGPU || isRunningRDNA2Compiler || isReading)
                    Button("Clear shader test cache") {
                        isRunningTranslatedGPU = true
                        Task {
                            let message = await TranslatedRDNA2Diagnostic.clearCache()
                            translatedGPUReport = message
                            log("Translated RDNA2: \(message)")
                            isRunningTranslatedGPU = false
                        }
                    }
                    .disabled(isRunningTranslatedGPU || isRunningRDNA2Compiler || isReading)
                }

                Section("Packaged Metal library diagnostic") {
                    Text(shaderLabSummary)
                        .font(.system(.caption, design: .monospaced))
                        .textSelection(.enabled)
                    Button(isRunningShaderLab ? "Checking packaged library…" : "Check legacy packaged-library harness") {
                        runShaderLab()
                    }
                    .disabled(isRunningShaderLab)
                    Text("This legacy harness requires a packaged Metal library, which is not included in this build. Use the GFX10 compiler diagnostic above for the current test.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }

                Section("RDNA2 translation subsystem") {
                    Text("The linked compiler accepts raw GFX10 compute instructions. The translated GPU test requires the converter-enabled device build.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }

            Section("License") {
                Text("MetalCity iOS is licensed under GPL-3.0-only. This software is provided without warranty.")
                    .font(.footnote)
                Link("View the GPL-3.0 license", destination: URL(string: "https://www.gnu.org/licenses/gpl-3.0.html")!)
                Link("MetalCity iOS source code", destination: URL(string: "https://github.com/Fatber4/metalcity-ios")!)
            }

            if area == .storage {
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

                Section("SSD + memory stress") {
                    Text(streamSummary)
                        .font(.subheadline)
                        .textSelection(.enabled)
                    Text("The quick test keeps its 256 MiB SSD rolling cache and Metal clear loop. The 5-minute mixed test targets up to 5 GiB total: about 80% SSD-backed CPU cache and 20% Metal buffers. It logs compute dispatches, sampled minimum headroom, and thermal state, and stops if two consecutive one-second samples fall below 1 GiB headroom.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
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
                    Button("Clear") {
                        debugLines.removeAll()
                        UserDefaults.standard.removeObject(forKey: "SSDProbe.debugLines")
                    }
                }
            }

            if area == .storage {
                Section {
                    Text("The probe reads up to 256 MiB from one file in 4 MiB chunks directly on the SSD. It does not copy the file into the app or read the whole game file. Keep the SSD connected until the sample finishes.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .navigationTitle(area.title)
        .onAppear {
            debugLines = UserDefaults.standard.stringArray(forKey: "SSDProbe.debugLines") ?? []
        }
        .background {
            ExternalFolderPicker(
                isPresented: $showingFolderPicker,
                onPick: { folderURL in
                    log("Picker returned folder URL: \(folderURL.lastPathComponent)")
                    showingFolderPicker = false
                    selectedName = folderURL.lastPathComponent
                    if pickingFullTitle {
                        pickingFullTitle = false
                        let includePair = includePairedInitialization
                        includePairedInitialization = false
                        runFullTitlePreflight(folder: folderURL, includePair: includePair)
                        return
                    }
                    if pickingGuestSSD {
                        pickingGuestSSD = false
                        let config = pendingStream
                        pendingStream = nil
                        runGuestSSD(folderURL, stream: config)
                        return
                    }
                    status = "Folder selected. Finding a readable file…"
                    bytesRead = 0
                    readRate = "—"
                    randomReadSummary = "Not run yet"
                    Task { await probe(folderURL, streamSeconds: selectedStreamDuration, mixedMemory: selectedMixedMemoryTest) }
                },
                onCancel: {
                    log("Picker cancellation callback received")
                    showingFolderPicker = false
                    pickingFullTitle = false
                    includePairedInitialization = false
                    if pickingGuestSSD {
                        pickingGuestSSD = false
                        pendingStream = nil
                        guestSSDReport = "Guest SSD I/O: NOT RUN, folder selection cancelled."
                    }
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

    private func runTitleInspection(checkInitialization: Bool) {
        isRunningAOTMultiModule = true
        Task {
            let report = await Task.detached(priority: .userInitiated) {
                TitleInspectionDiagnostic.run(checkInitialization: checkInitialization)
            }.value
            aotMultiModuleReport = report.joined(separator: "\n")
            for line in report { log("Title inspection \(line)") }
            isRunningAOTMultiModule = false
        }
    }

    private func runFullTitlePreflight(folder: URL? = nil, includePair: Bool = false) {
        isRunningAOTMultiModule = true
        Task {
            let report: [String]
            if includePair {
                report = await RDNA2CompilerDiagnostic.measured {
                    FullTitleDiagnostic.run(folder: folder, includePair: true)
                }.lines
            } else {
                report = await Task.detached(priority: .userInitiated) {
                    FullTitleDiagnostic.run(folder: folder)
                }.value
            }
            aotMultiModuleReport = report.joined(separator: "\n")
            for line in report { log("Full-title AOT: \(line)") }
            isRunningAOTMultiModule = false
        }
    }

    private func log(_ message: String) {
        debugLines = DiagnosticLog.append([message])
    }

    private func selectStreamFolder(quick: Bool) {
        guard !isReading, guestSSDTask == nil, !showingFolderPicker else { return }
        var config = MetalCityStreamConfig()
        config.maxBytes = (quick ? 1 : streamMiB) * 1_048_576
        config.durationNs = (quick ? 5 : streamDuration) * 1_000_000_000
        config.readBytes = streamBlock
        config.seed = streamSeed
        config.cacheBlocks = streamCache
        pendingStream = config
        lastGuestWasStream = true
        guestSSDReport = "Select the folder containing metalcity-large-stream.bin."
        pickingGuestSSD = true
        showingFolderPicker = true
    }

    private func runGuestSSD(_ folder: URL, stream: MetalCityStreamConfig? = nil) {
        guestSSDReport = "Running guest SSD I/O…"
        let externalConfirmed = streamExternalConfirmed
        let worker = Task.detached(priority: .userInitiated) {
            GuestSSDDiagnostic.run(folder: folder, stream: stream, externalConfirmed: externalConfirmed)
        }
        guestSSDTask = worker
        Task {
            let report = await worker.value
            guestSSDReport = report.joined(separator: "\n")
            for line in report { log("Guest SSD: \(line)") }
            guestSSDTask = nil
        }
    }

    private func runAOTExecutionProbe() {
        guard !isRunningAOTProbe else { return }
        isRunningAOTProbe = true
        aotSummary = "Running compiled C function…"
        log("Starting bundled AOT C execution probe")

        Task.detached(priority: .userInitiated) {
            let started = ContinuousClock.now
            let first = metalcity_aot_checksum(0x4D6574616C436974, 1_000_000)
            let second = metalcity_aot_checksum(0x4D6574616C436974, 1_000_000)
            let elapsed = started.duration(to: ContinuousClock.now)
            let milliseconds = Double(elapsed.components.seconds) * 1_000
                + Double(elapsed.components.attoseconds) / 1e15
            let compiledForARM64 = metalcity_aot_compiled_for_arm64() != 0
            let passed = first == second && compiledForARM64
            let result = "\(passed ? "PASS" : "FAIL"): \(compiledForARM64 ? "ARM64" : "not ARM64"), repeatable checksum \(String(first, radix: 16)), 1,000,000 iterations, \(String(format: "%.2f", milliseconds)) ms"

            await MainActor.run {
                aotSummary = result
                isRunningAOTProbe = false
                log("Bundled AOT C probe \(passed ? "passed" : "failed"): \(result)")
            }
        }
    }

    private func runNativeMetalShaderDiagnostic() {
        guard !isRunningMetalShaderProbe else { return }
        isRunningMetalShaderProbe = true
        metalShaderSummary = "Running native Metal compute check…"
        log("Starting native Metal compute baseline; not an RDNA2 translation test")

        Task.detached(priority: .userInitiated) {
            let report: String
            do {
                report = try MetalShaderDiagnostic.run()
            } catch {
                report = "FAIL — \(error.localizedDescription)"
            }
            await MainActor.run {
                metalShaderSummary = report
                isRunningMetalShaderProbe = false
                log("Native Metal compute baseline: \(report)")
            }
        }
    }

    private func runShaderLab() {
        guard !isRunningShaderLab else { return }
        isRunningShaderLab = true
        shaderLabSummary = "Running staged translation evidence check…"
        log("Shader Lab v0.1 started; native Metal baseline is a separate control")

        Task.detached(priority: .userInitiated) {
            let report = await ShaderLabDiagnostic.run()
            await MainActor.run {
                shaderLabSummary = report.lines.joined(separator: "\n")
                for line in report.lines { log("Shader Lab: \(line)") }
                isRunningShaderLab = false
            }
        }
    }

    private func runTranslatedShaderDiagnostic(useCache: Bool) {
        isRunningTranslatedGPU = true
        translatedGPUReport = "Running translated shader…"
        Task {
            let report: RDNA2CompilerDiagnostic.Report
            if useCache {
                report = await TranslatedRDNA2Diagnostic.runCached()
            } else {
                report = await TranslatedRDNA2Diagnostic.run()
            }
            translatedGPUReport = report.lines.joined(separator: "\n")
            for line in report.lines { log("Translated RDNA2: \(line)") }
            isRunningTranslatedGPU = false
        }
    }

    private func runRDNA2CompilerDiagnostic() {
        guard !isRunningRDNA2Compiler else { return }
        isRunningRDNA2Compiler = true
        rdna2CompilerSummary = "Compiling the bundled GFX10 fixture…"
        log("Starting RDNA2 to DXIL compiler diagnostic")
        Task {
            let report = await RDNA2CompilerDiagnostic.run()
            rdna2CompilerSummary = report.lines.joined(separator: "\n")
            for line in report.lines { log("RDNA2 compiler: \(line)") }
            isRunningRDNA2Compiler = false
        }
    }

    private func beginTest(streamSeconds: TimeInterval, mixedMemory: Bool = false) {
        selectedStreamDuration = streamSeconds
        selectedMixedMemoryTest = mixedMemory
        streamSummary = "Waiting for SSD folder selection…"
        log("Starting \(Int(streamSeconds))-second \(mixedMemory ? "mixed CPU + Metal" : "SSD") test; opening folder picker")
        showingFolderPicker = true
    }

    @MainActor
    private func probe(_ folderURL: URL, streamSeconds: TimeInterval, mixedMemory: Bool) async {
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
                currentStage = mixedMemory ? "sustained SSD + Metal memory test" : "sustained SSD stream"
                streamBytes = 0
                lastMemoryLogBytes = 0
                let availableAtStart = Int64(MemorySnapshot.current().availableBytes)
                let requestedCacheBytes: Int64 = streamSeconds >= 300 ? 5 * 1024 * 1024 * 1024 : 256 * 1024 * 1024
                let safetyReserve: Int64 = 1024 * 1024 * 1024
                let planningMargin: Int64 = 128 * 1024 * 1024
                let totalLimitBytes = min(requestedCacheBytes, max(0, availableAtStart - safetyReserve - (mixedMemory ? planningMargin : 0)))
                let cacheLimitBytes = mixedMemory ? totalLimitBytes * 4 / 5 : totalLimitBytes
                let metalLimitBytes = mixedMemory ? totalLimitBytes - cacheLimitBytes : 0
                guard cacheLimitBytes >= 1024 * 1024 else { throw ProbeError.insufficientMemoryHeadroom }
                let startHeadroom = ByteCountFormatter.string(fromByteCount: availableAtStart, countStyle: .memory)
                log("Memory target: CPU SSD cache \(ByteCountFormatter.string(fromByteCount: cacheLimitBytes, countStyle: .memory)), Metal buffers \(ByteCountFormatter.string(fromByteCount: metalLimitBytes, countStyle: .memory)); starting headroom \(startHeadroom), thermal \(ThermalDiagnostics.label(ProcessInfo.processInfo.thermalState)); target includes a 128 MiB planning margin; mixed test stops after two one-second samples below 1 GiB headroom")
                isStreamingTest = true
                defer { isStreamingTest = false }
                let streamResult = try await Task.detached(priority: .userInitiated) {
                    try Self.streamForDuration(fileURL, seconds: streamSeconds, chunkSize: 1024 * 1024, cacheLimitBytes: cacheLimitBytes, metalLimitBytes: metalLimitBytes) { progress in
                        DispatchQueue.main.async {
                            streamBytes = progress.bytes
                            if progress.bytes - lastMemoryLogBytes >= 256 * 1024 * 1024 {
                                lastMemoryLogBytes = progress.bytes
                                let footprint = progress.footprintBytes.map { ByteCountFormatter.string(fromByteCount: $0, countStyle: .memory) } ?? "unavailable"
                                let headroom = ByteCountFormatter.string(fromByteCount: progress.availableBytes, countStyle: .memory)
                                let minimum = ByteCountFormatter.string(fromByteCount: progress.minimumAvailableBytes, countStyle: .memory)
                                log("Streaming diagnostics: footprint \(footprint), headroom \(headroom), minimum sampled headroom \(minimum), compute passes \(progress.computePasses) (\(String(format: "%.1f", progress.computeMilliseconds)) ms), thermal \(progress.thermalState), peak thermal \(progress.peakThermalState)")
                            }
                        }
                    }
                }.value
                let cacheMiB = Double(streamResult.cacheBytes) / 1_048_576
                let streamMiB = Double(streamResult.bytes) / 1_048_576
                let streamRate = streamMiB / streamResult.seconds
                let metalMiB = Double(streamResult.metalBytes) / 1_048_576
                let minHeadroom = ByteCountFormatter.string(fromByteCount: streamResult.minimumAvailableBytes, countStyle: .memory)
                streamSummary = "Random-streamed \(String(format: "%.1f", streamMiB)) MiB in \(String(format: "%.1f", streamResult.seconds)) s (\(String(format: "%.1f", streamRate)) MiB/s); CPU cache \(String(format: "%.0f", cacheMiB)) MiB, Metal buffers \(String(format: "%.0f", metalMiB)) MiB, \(streamResult.replacements) replacements; compute \(streamResult.computePasses) passes / \(String(format: "%.1f", streamResult.computeMilliseconds)) ms, minimum sampled headroom \(minHeadroom), peak thermal \(streamResult.peakThermalState), clear loop \(String(format: "%.1f", renderFPS)) FPS."
                log("Random SSD stream completed: \(String(format: "%.1f", streamMiB)) MiB, CPU cache \(String(format: "%.0f", cacheMiB)) MiB, Metal buffers \(String(format: "%.0f", metalMiB)) MiB, \(streamResult.replacements) replacements, compute \(streamResult.computePasses) passes / \(String(format: "%.1f", streamResult.computeMilliseconds)) ms, minimum sampled headroom \(minHeadroom), peak thermal \(streamResult.peakThermalState), \(String(format: "%.1f", streamRate)) MiB/s, clear loop \(String(format: "%.1f", renderFPS)) FPS")
                status = "Memory and SSD stream test completed. No app-container copy was made."
            } catch {
                randomReadSummary = "Failed: \(error.localizedDescription)"
                let memory = MemorySnapshot.current()
                let footprint = memory.footprintBytes.map { ByteCountFormatter.string(fromByteCount: Int64($0), countStyle: .memory) } ?? "unavailable"
                let headroom = ByteCountFormatter.string(fromByteCount: Int64(memory.availableBytes), countStyle: .memory)
                log("Memory at failure: footprint \(footprint), app-limit headroom \(headroom)")
                log("Thermal state at failure: \(ThermalDiagnostics.label(ProcessInfo.processInfo.thermalState))")
                if let reserveError = error as? StreamHeadroomError {
                    let minimum = ByteCountFormatter.string(fromByteCount: Int64(reserveError.minimumHeadroomBytes), countStyle: .memory)
                    log("Headroom guard: minimum sampled headroom \(minimum), compute \(reserveError.computePasses) passes / \(String(format: "%.1f", reserveError.computeMilliseconds)) ms, peak thermal \(reserveError.thermalState)")
                }
                log("Probe failed during \(currentStage): \(error.localizedDescription)")
                status = "Test stopped during \(currentStage): \(error.localizedDescription)"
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
        metalLimitBytes: Int64,
        progress: @escaping @Sendable (StreamProgress) -> Void
    ) throws -> StreamResult {
        let values = try url.resourceValues(forKeys: [.fileSizeKey])
        let fileSize = Int64(values.fileSize ?? 0)
        guard fileSize > 0 else { throw ProbeError.noReadableFile }

        let handle = try FileHandle(forReadingFrom: url)
        defer { try? handle.close() }

        let metalStress = metalLimitBytes > 0 ? try MetalMemoryStress(targetBytes: metalLimitBytes, minimumHeadroomBytes: 1024 * 1024 * 1024) : nil
        if let metalStress {
            print("[SSDProbe] Allocated and initialized \(metalStress.allocatedBytes) bytes of staged Metal buffers")
        }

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
        var lastSample = start
        var minimumAvailableBytes = min(MemorySnapshot.current().availableBytes, metalStress?.minimumAvailableBytes ?? UInt64.max)
        var computePasses = 0
        var computeMilliseconds = 0.0
        var peakThermalState = ThermalDiagnostics.label(ProcessInfo.processInfo.thermalState)
        var peakThermalRank = ThermalDiagnostics.rank(ProcessInfo.processInfo.thermalState)
        var samplesBelowReserve = 0
        let minimumHeadroomBytes: UInt64 = 1024 * 1024 * 1024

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
            if let metalStress, total % (64 * 1024 * 1024) < Int64(actualChunkSize) {
                let computeStart = ContinuousClock.now
                try metalStress.runComputePass()
                let computeDuration = computeStart.duration(to: ContinuousClock.now)
                let computeSeconds = Double(computeDuration.components.seconds) + Double(computeDuration.components.attoseconds) / 1e18
                computeMilliseconds += computeSeconds * 1000
                computePasses += 1
            }
            let now = clock.now
            if lastSample.duration(to: now) >= .seconds(1) {
                let memory = MemorySnapshot.current()
                minimumAvailableBytes = min(minimumAvailableBytes, memory.availableBytes)
                let thermal = ProcessInfo.processInfo.thermalState
                let thermalRank = ThermalDiagnostics.rank(thermal)
                if thermalRank > peakThermalRank {
                    peakThermalRank = thermalRank
                    peakThermalState = ThermalDiagnostics.label(thermal)
                }
                progress(StreamProgress(
                    bytes: total,
                    footprintBytes: memory.footprintBytes.map { Int64($0) },
                    availableBytes: Int64(memory.availableBytes),
                    minimumAvailableBytes: Int64(minimumAvailableBytes),
                    computePasses: computePasses,
                    computeMilliseconds: computeMilliseconds,
                    thermalState: ThermalDiagnostics.label(thermal),
                    peakThermalState: peakThermalState
                ))
                if metalStress != nil && memory.availableBytes < minimumHeadroomBytes {
                    samplesBelowReserve += 1
                } else {
                    samplesBelowReserve = 0
                }
                lastSample = now
                if samplesBelowReserve >= 2 {
                    throw StreamHeadroomError(
                        minimumHeadroomBytes: minimumAvailableBytes,
                        computePasses: computePasses,
                        computeMilliseconds: computeMilliseconds,
                        thermalState: peakThermalState
                    )
                }
            }
        }

        let finalMemory = MemorySnapshot.current()
        minimumAvailableBytes = min(minimumAvailableBytes, finalMemory.availableBytes)
        let finalThermal = ProcessInfo.processInfo.thermalState
        if ThermalDiagnostics.rank(finalThermal) > peakThermalRank {
            peakThermalState = ThermalDiagnostics.label(finalThermal)
        }
        if metalStress != nil && finalMemory.availableBytes < minimumHeadroomBytes {
            throw StreamHeadroomError(
                minimumHeadroomBytes: minimumAvailableBytes,
                computePasses: computePasses,
                computeMilliseconds: computeMilliseconds,
                thermalState: peakThermalState
            )
        }

        let duration = start.duration(to: clock.now)
        let elapsed = Double(duration.components.seconds) + Double(duration.components.attoseconds) / 1e18
        return StreamResult(
            bytes: total,
            seconds: max(elapsed, 0.001),
            cacheBytes: cacheBytes,
            metalBytes: metalStress?.allocatedBytes ?? 0,
            replacements: replacements,
            computePasses: computePasses,
            computeMilliseconds: computeMilliseconds,
            minimumAvailableBytes: Int64(minimumAvailableBytes),
            peakThermalState: peakThermalState
        )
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

private struct StreamProgress: Sendable {
    let bytes: Int64
    let footprintBytes: Int64?
    let availableBytes: Int64
    let minimumAvailableBytes: Int64
    let computePasses: Int
    let computeMilliseconds: Double
    let thermalState: String
    let peakThermalState: String
}

private struct StreamResult: Sendable {
    let bytes: Int64
    let seconds: TimeInterval
    let cacheBytes: Int64
    let metalBytes: Int64
    let replacements: Int
    let computePasses: Int
    let computeMilliseconds: Double
    let minimumAvailableBytes: Int64
    let peakThermalState: String
}

private struct StreamHeadroomError: LocalizedError {
    let minimumHeadroomBytes: UInt64
    let computePasses: Int
    let computeMilliseconds: Double
    let thermalState: String

    var errorDescription: String? {
        "The mixed test stopped after app-limit headroom stayed below 1 GiB for two consecutive samples."
    }
}

private enum ThermalDiagnostics {
    static func label(_ state: ProcessInfo.ThermalState) -> String {
        switch state {
        case .nominal: return "nominal"
        case .fair: return "fair"
        case .serious: return "serious"
        case .critical: return "critical"
        @unknown default: return "unknown"
        }
    }

    static func rank(_ state: ProcessInfo.ThermalState) -> Int {
        switch state {
        case .nominal: return 0
        case .fair: return 1
        case .serious: return 2
        case .critical: return 3
        @unknown default: return -1
        }
    }
}

private final class MetalMemoryStress {
    private static let allocationChunkBytes = 32 * 1024 * 1024
    private let buffers: [MTLBuffer]
    private let pipeline: MTLComputePipelineState
    private let commandQueue: MTLCommandQueue
    private let activeBuffer: MTLBuffer
    let allocatedBytes: Int64
    let minimumAvailableBytes: UInt64

    init(targetBytes: Int64, minimumHeadroomBytes: UInt64) throws {
        guard let device = MTLCreateSystemDefaultDevice(),
              let commandQueue = device.makeCommandQueue() else {
            throw MetalMemoryError.deviceUnavailable
        }
        let shaderSource = """
        #include <metal_stdlib>
        using namespace metal;
        kernel void memoryTouch(device uint *words [[buffer(0)]], uint index [[thread_position_in_grid]]) {
            words[index] = words[index] * 1664525u + 1013904223u;
        }
        """
        let library = try device.makeLibrary(source: shaderSource, options: nil)
        guard let function = library.makeFunction(name: "memoryTouch") else {
            throw MetalMemoryError.shaderUnavailable
        }
        let pipeline = try device.makeComputePipelineState(function: function)
        var allocated: [MTLBuffer] = []
        var remaining = targetBytes
        var minimumAvailable = UInt64.max
        while remaining > 0 {
            let memory = MemorySnapshot.current()
            minimumAvailable = min(minimumAvailable, memory.availableBytes)
            guard memory.availableBytes > minimumHeadroomBytes else {
                throw MetalMemoryError.headroomReached
            }
            let length = Int(min(Int64(Self.allocationChunkBytes), remaining))
            guard let buffer = device.makeBuffer(length: length, options: .storageModeShared) else {
                throw MetalMemoryError.allocationFailed
            }
            memset(buffer.contents(), 0, length)
            allocated.append(buffer)
            minimumAvailable = min(minimumAvailable, MemorySnapshot.current().availableBytes)
            remaining -= Int64(length)
        }
        guard let activeBuffer = allocated.first else { throw MetalMemoryError.allocationFailed }
        self.buffers = allocated
        self.pipeline = pipeline
        self.commandQueue = commandQueue
        self.activeBuffer = activeBuffer
        self.allocatedBytes = targetBytes
        self.minimumAvailableBytes = minimumAvailable
    }

    func runComputePass() throws {
        guard let commandBuffer = commandQueue.makeCommandBuffer(),
              let encoder = commandBuffer.makeComputeCommandEncoder() else {
            throw MetalMemoryError.commandUnavailable
        }
        encoder.setComputePipelineState(pipeline)
        encoder.setBuffer(activeBuffer, offset: 0, index: 0)
        let words = activeBuffer.length / MemoryLayout<UInt32>.size
        let width = max(1, pipeline.threadExecutionWidth)
        let groups = (words + width - 1) / width
        encoder.dispatchThreadgroups(MTLSize(width: groups, height: 1, depth: 1),
                                     threadsPerThreadgroup: MTLSize(width: width, height: 1, depth: 1))
        encoder.endEncoding()
        commandBuffer.commit()
        commandBuffer.waitUntilCompleted()
        if let error = commandBuffer.error { throw error }
    }
}

private enum MetalMemoryError: LocalizedError {
    case deviceUnavailable, shaderUnavailable, allocationFailed, headroomReached, commandUnavailable

    var errorDescription: String? {
        switch self {
        case .deviceUnavailable: return "Metal device or command queue is unavailable."
        case .shaderUnavailable: return "The synthetic Metal compute shader could not be created."
        case .allocationFailed: return "Metal could not allocate the next staged memory buffer."
        case .headroomReached: return "Metal allocation stopped to preserve the 1 GiB memory headroom reserve."
        case .commandUnavailable: return "Metal could not create a compute command."
        }
    }
}

struct ExternalFolderPicker: UIViewControllerRepresentable {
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
            if shouldPresent {
                presentIfReady()
            } else if pickerIsPresented {
                finishPresentation()
            }
        }

        private func finishPresentation() {
            pickerIsPresented = false
            wantsPicker = false
        }

        private func presentIfReady() {
            guard wantsPicker, !pickerIsPresented, view.window != nil, let coordinator else { return }
            onLog?("Creating and presenting UIDocumentPickerViewController for folder")
            let picker = UIDocumentPickerViewController(forOpeningContentTypes: [.folder], asCopy: false)
            picker.allowsMultipleSelection = false
            picker.delegate = coordinator
            coordinator.onFinish = { [weak self] in self?.finishPresentation() }
            pickerIsPresented = true
            present(picker, animated: true) { [weak self] in
                picker.presentationController?.delegate = self
                self?.onLog?("System document picker presentation completed")
            }
        }

        func presentationControllerDidDismiss(_ presentationController: UIPresentationController) {
            finishPresentation()
            onLog?("System document picker dismissed")
            coordinator?.cancel()
        }
    }

    final class Coordinator: NSObject, UIDocumentPickerDelegate {
        var onFinish: (() -> Void)?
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
            onFinish?()
            log("Delegate didPickDocumentsAt called with \(urls.count) URL(s)")
            guard let folderURL = urls.first else {
                onCancel()
                return
            }
            onPick(folderURL)
        }

        func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentAt url: URL) {
            onFinish?()
            log("Deprecated single-URL selection callback received: \(url.lastPathComponent)")
            onPick(url)
        }

        func documentPickerWasCancelled(_ controller: UIDocumentPickerViewController) {
            log("Delegate documentPickerWasCancelled called")
            cancel()
        }

        func cancel() {
            onFinish?()
            onCancel()
        }
    }
}
