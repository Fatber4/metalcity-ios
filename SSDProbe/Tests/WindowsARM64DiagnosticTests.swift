import XCTest
@testable import SSDProbe

final class WindowsARM64DiagnosticTests: XCTestCase {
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
