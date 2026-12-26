import SwiftUI
import UIKit

struct LauncherView: View {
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
                    Label("Game launch unavailable", systemImage: "hammer")
                    LabeledContent("Build", value: buildIdentifier)
                    LabeledContent("Device", value: "\(UIDevice.current.model) · iOS \(UIDevice.current.systemVersion)")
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
                    NavigationLink {
                        DiagnosticsView(area: .shaders)
                    } label: {
                        Label("Shader Lab", systemImage: "cube.transparent")
                    }
                }
            }
            .navigationTitle("MetalCity")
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
