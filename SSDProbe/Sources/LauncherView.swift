import SwiftUI
import UIKit
import Darwin

struct LauncherView: View {
    private struct PackagedGame: Decodable {
        let name: String
        let version: String
        let platform: String
    }

    private struct Preparation: Decodable {
        let schemaVersion: Int
        let kind: String
        let framework: String
    }

    private var preparationStatus: String {
        guard let url = Bundle.main.url(forResource: "MetalCityPreparation", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let manifest = try? JSONDecoder().decode(Preparation.self, from: data) else {
            return "Preparation manifest missing or invalid"
        }
        guard manifest.schemaVersion == 1, manifest.kind == "diagnostic",
              manifest.framework == "MetalCityTest" else {
            return "Unsupported preparation manifest"
        }
        let framework = Bundle.main.bundleURL
            .appendingPathComponent("Frameworks/MetalCityTest.framework/MetalCityTest")
        return FileManager.default.fileExists(atPath: framework.path)
            ? "Diagnostic module present"
            : "Diagnostic module missing"
    }

    private var packagedGame: PackagedGame? {
        guard let url = Bundle.main.url(forResource: "MetalCityGameMetadata", withExtension: "json"),
              let data = try? Data(contentsOf: url) else { return nil }
        return try? JSONDecoder().decode(PackagedGame.self, from: data)
    }

    private var deviceModel: String {
        var size = 0
        guard sysctlbyname("hw.machine", nil, &size, nil, 0) == 0, size > 0 else {
            return UIDevice.current.model
        }
        var buffer = [CChar](repeating: 0, count: size)
        guard sysctlbyname("hw.machine", &buffer, &size, nil, 0) == 0 else {
            return UIDevice.current.model
        }
        let identifier = String(cString: buffer)
        return ["iPhone18,3": "iPhone 17"][identifier] ?? identifier
    }

    private var buildIdentifier: String {
        let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String
        let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String
        switch (version, build) {
        case let (version?, build?): return "\(version) (\(build))"
        case let (version?, nil): return version
        case let (nil, build?): return build
        case (nil, nil): return "Development build"
        }
    }

    var body: some View {
        let preparation = PreparedGameRuntime.validate()
        let gameInfo = preparation.title.map { PackagedGame(name: $0.name, version: $0.version, platform: $0.platform) }
            ?? packagedGame
        NavigationStack {
            List {
                Section("Game Info") {
                    if let game = gameInfo {
                        LabeledContent("Packaged for", value: game.name)
                        LabeledContent("Game version", value: game.version)
                        LabeledContent("Original platform", value: game.platform)
                        if preparation.manifest != nil {
                            let test = preparation.manifest?.fixture == .streaming ? "Synthetic streaming test" : "Synthetic launch test"
                            LabeledContent("Preparation", value: preparation.ready ? test : "Blocked")
                            if preparation.ready {
                                Text("Associate the external folder in Game Library to run the test.")
                            } else {
                                ForEach(preparation.blockers, id: \.self) { Text($0) }
                            }
                        } else {
                            LabeledContent("Preparation", value: preparationStatus)
                            Label("Game launch unavailable", systemImage: "hammer")
                        }
                    } else if FullTitleDiagnostic.isPackaged() {
                        LabeledContent("Preparation", value: "Full-title AOT inspection")
                        Label("Game launch unavailable", systemImage: "hammer")
                    } else {
                        Label("Generic build - game launch unavailable", systemImage: "hammer")
                        Text("This app has no prepared game modules. See the project guide for local IPA repacking with your game executables.")
                            .font(.footnote)
                        Link("Repacking guide", destination: URL(string: "https://github.com/Fatber4/metalcity-ios/blob/feature/metalcity-launcher/docs/WINDOWS_AOT_TOOLCHAIN.md")!)
                    }
                }

                Section("App Info") {
                    LabeledContent("App version and build", value: buildIdentifier)
                    LabeledContent("Device", value: "\(deviceModel) · iOS \(UIDevice.current.systemVersion)")
                }

                Section {
                    NavigationLink {
                        GameLibraryView()
                    } label: {
                        Label("Game Library", systemImage: "gamecontroller")
                    }
                    NavigationLink {
                        diagnostics
                    } label: {
                        Label("Diagnostics", systemImage: "stethoscope")
                    }
                }
            }
            .navigationTitle("MetalCity iOS")
        }
    }

    private var diagnostics: some View {
        List {
            NavigationLink("SSD Probe") { DiagnosticsView(area: .storage) }
            NavigationLink("CPU and System APIs") { DiagnosticsView(area: .cpu) }
            NavigationLink("Shader Lab") { DiagnosticsView(area: .shaders) }
        }
        .navigationTitle("Diagnostics")
    }
}
