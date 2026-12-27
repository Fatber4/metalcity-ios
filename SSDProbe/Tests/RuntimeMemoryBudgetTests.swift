import XCTest
@testable import SSDProbe

final class RuntimeMemoryBudgetTests: XCTestCase {
    func testFixtureShrinksCacheBeforeRejectingLaunch() {
        let minimum = RuntimeMemoryBudget.defaultReserveBytes + RuntimeMemoryBudget.fixtureWorkingBytes
        let block = RuntimeMemoryBudget.cacheBlockBytes
        XCTAssertEqual(RuntimeMemoryBudget.fixture(headroom: minimum + 2 * block, requestedBlocks: 2).cacheBlocks, 2)
        XCTAssertEqual(RuntimeMemoryBudget.fixture(headroom: minimum + block, requestedBlocks: 2).cacheBlocks, 1)
        XCTAssertEqual(RuntimeMemoryBudget.fixture(headroom: minimum, requestedBlocks: 2).blocker, .insufficient)
        XCTAssertEqual(RuntimeMemoryBudget.fixture(headroom: .max, requestedBlocks: 2, pressure: true).cacheBlocks, 1)
        XCTAssertEqual(RuntimeMemoryBudget.fixture(headroom: 0, requestedBlocks: 2).blocker, .insufficient)
    }

    func testConfigurableReserveAndUnifiedMemoryAccounting() {
        let workload = RuntimeMemoryBudget.Workload(cpuBytes: 16_384, metalBytes: 8192,
            sharedBytes: 4096, temporaryBytes: 4096)
        let capacity = RuntimeMemoryBudget.MetalCapacity(recommendedBytes: 16_384, allocatedBytes: 8192, unified: true)
        let plan = RuntimeMemoryBudget.plan(headroom: 32_768, workload: workload,
            requestedBlocks: 2, reserve: 4096, metal: capacity)
        XCTAssertNil(plan.blocker)
        XCTAssertEqual(plan.workloadBytes, 24_576)
        XCTAssertEqual(plan.cacheBlocks, 1)
        let constrained = RuntimeMemoryBudget.MetalCapacity(recommendedBytes: 8192, allocatedBytes: 4096, unified: true)
        XCTAssertEqual(RuntimeMemoryBudget.plan(headroom: .max, workload: workload,
            requestedBlocks: 2, metal: constrained).blocker, .metal)
    }

    func testUnknownAndOverflowAreExplicit() {
        XCTAssertEqual(RuntimeMemoryBudget.plan(headroom: .max, workload: nil, requestedBlocks: 2).blocker, .unknown)
        let overflow = RuntimeMemoryBudget.Workload(cpuBytes: .max, temporaryBytes: 1)
        XCTAssertEqual(RuntimeMemoryBudget.plan(headroom: .max, workload: overflow,
            requestedBlocks: 2).blocker, .insufficient)
    }
}
