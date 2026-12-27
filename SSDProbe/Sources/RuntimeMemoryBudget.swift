struct RuntimeMemoryBudget {
    static let mebibyte: UInt64 = 1_048_576
    // Conservative allowance for the project-owned CPU fixture and loading
    // its small native module. Commercial working sets remain unknown.
    static let fixtureWorkingBytes = 8 * mebibyte
    static let defaultReserveBytes = 32 * mebibyte
    static let cacheBlockBytes: UInt64 = 4096

    struct Workload {
        var cpuBytes: UInt64
        var metalBytes: UInt64 = 0
        var sharedBytes: UInt64 = 0
        var temporaryBytes: UInt64 = 0
    }

    struct MetalCapacity {
        let recommendedBytes: UInt64
        let allocatedBytes: UInt64
        let unified: Bool
    }

    enum Blocker: String {
        case unknown = "Working-set estimate unavailable."
        case insufficient = "Available memory cannot cover this workload and its reserve. Close other workloads or recheck the signing configuration."
        case metal = "The workload exceeds the available Metal budget."
    }

    let headroomBytes: UInt64
    let reserveBytes: UInt64
    let workloadBytes: UInt64?
    let cacheBlocks: UInt32
    let blocker: Blocker?

    static func plan(headroom: UInt64, workload: Workload?, requestedBlocks: UInt32,
                     reserve: UInt64 = defaultReserveBytes, pressure: Bool = false,
                     metal: MetalCapacity? = nil) -> Self {
        guard let workload else {
            return Self(headroomBytes: headroom, reserveBytes: reserve, workloadBytes: nil,
                        cacheBlocks: 0, blocker: .unknown)
        }
        // All sizes describe new allocations. The OS headroom already
        // reflects existing process allocations, including resident Metal.
        let overlap = min(workload.sharedBytes, min(workload.cpuBytes, workload.metalBytes))
        let extraMetal = metal?.unified == false ? 0 : workload.metalBytes - overlap
        let (working, workOverflow) = workload.cpuBytes.addingReportingOverflow(extraMetal)
        let (required, tempOverflow) = working.addingReportingOverflow(workload.temporaryBytes)
        let validSize = !workOverflow && !tempOverflow
        let room = headroom - min(headroom, reserve)
        let requested = min(requestedBlocks, 2)
        let blocks = validSize && required <= room ? min(requested, UInt32(min(2, (room - required) / cacheBlockBytes))) : 0

        let blocker: Blocker?
        if workload.metalBytes > 0 && (metal.map {
            workload.metalBytes > $0.recommendedBytes - min($0.allocatedBytes, $0.recommendedBytes)
        } ?? true) {
            blocker = .metal
        } else if headroom < reserve || !validSize || required > room || (requested > 0 && blocks == 0) {
            blocker = .insufficient
        } else {
            blocker = nil
        }
        return Self(headroomBytes: headroom, reserveBytes: reserve,
                    workloadBytes: validSize ? required : nil,
                    cacheBlocks: blocker == nil ? (pressure ? min(blocks, 1) : blocks) : 0, blocker: blocker)
    }

    static func fixture(headroom: UInt64, requestedBlocks: UInt32, pressure: Bool = false,
                        reserve: UInt64 = defaultReserveBytes) -> Self {
        plan(headroom: headroom, workload: .init(cpuBytes: fixtureWorkingBytes),
             requestedBlocks: requestedBlocks, reserve: reserve, pressure: pressure)
    }
}
