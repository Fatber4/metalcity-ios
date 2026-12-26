import SwiftUI
import UIKit
import Darwin

struct LauncherView: View {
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
        NavigationStack {
            List {
                Section {
                    Label("Generic build - game launch unavailable", systemImage: "hammer")
                    Text("This app has no prepared game modules. See the project guide for local IPA repacking with your game executables.")
                        .font(.footnote)
                    Link("Repacking guide", destination: URL(string: "https://github.com/Fatber4/metalcity-ios/blob/feature/metalcity-launcher/docs/WINDOWS_AOT_TOOLCHAIN.md")!)
                    LabeledContent("Build", value: buildIdentifier)
                    LabeledContent("Device", value: "\(deviceModel) · iOS \(UIDevice.current.systemVersion)")
                } header: {
                    Text("Runtime")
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
