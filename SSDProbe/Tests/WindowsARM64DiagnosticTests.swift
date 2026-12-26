import XCTest
@testable import SSDProbe

final class WindowsARM64DiagnosticTests: XCTestCase {
    func testGenericAppReportsAbsentTitleInspectionFramework() {
        let report = TitleInspectionDiagnostic.run()
        XCTAssertTrue(report.contains { $0.hasPrefix("ABSENT:") })
        XCTAssertFalse(report.contains { $0.hasPrefix("Inspection status") })
    }
    func testGenericAppReportsAbsentUpstreamRuntimeFramework() {
        let report = UpstreamRuntimeDiagnostic.run()
        XCTAssertTrue(report.contains { $0.hasSuffix("/Frameworks/MetalCityUpstreamRuntime.framework/MetalCityUpstreamRuntime") })
        XCTAssertTrue(report.contains { $0.hasPrefix("ABSENT:") })
        XCTAssertFalse(report.contains { $0.contains("Run 1 status 0") })
    }

    func testGenericAppReportsAbsentAOTMultiModuleFramework() {
        let report = AOTMultiModuleDiagnostic.run()
        XCTAssertTrue(report.contains { $0.hasSuffix("/Frameworks/MetalCityAOTMultiModule.framework/MetalCityAOTMultiModule") })
        XCTAssertTrue(report.contains { $0.hasPrefix("ABSENT:") })
        XCTAssertFalse(report.contains { $0.contains("Multi-module validation: PASS") })
    }

    func testGenericAppReportsAbsentAOTRuntimeFramework() {
        let report = AOTRuntimeDiagnostic.run()
        XCTAssertTrue(report.contains { $0.hasSuffix("/Frameworks/MetalCityAOTRuntime.framework/MetalCityAOTRuntime") })
        XCTAssertTrue(report.contains { $0.hasPrefix("ABSENT:") })
        XCTAssertFalse(report.contains { $0.contains("Runtime output validation: PASS") })
    }

    func testGenericAppReportsAbsentAOTFramework() {
        let report = BareMetalAOTDiagnostic.run()
        XCTAssertTrue(report.contains { $0.hasSuffix("/Frameworks/MetalCityAOT.framework/MetalCityAOT") })
        XCTAssertTrue(report.contains { $0.hasPrefix("ABSENT:") })
    }

    func testGenericAppReportsAbsentEmbeddedLibrary() {
        let report = WindowsARM64Diagnostic.run()
        XCTAssertTrue(report.contains {
            $0.hasPrefix("Library path: ") && $0.hasSuffix("/Frameworks/MetalCityTest.framework/MetalCityTest")
        })
        XCTAssertTrue(report.contains { $0.hasPrefix("ABSENT:") })
    }
}
