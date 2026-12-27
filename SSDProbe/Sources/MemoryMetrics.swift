import Darwin
import Metal
import os

struct MemorySnapshot {
    let footprintBytes: UInt64?
    let availableBytes: UInt64

    static func current() -> MemorySnapshot {
        var info = task_vm_info_data_t()
        var count = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<integer_t>.size)
        let result = withUnsafeMutablePointer(to: &info) { infoPointer in
            infoPointer.withMemoryRebound(to: integer_t.self, capacity: Int(count)) { integerPointer in
                task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), integerPointer, &count)
            }
        }
        let footprint = result == KERN_SUCCESS ? UInt64(info.phys_footprint) : nil
        return MemorySnapshot(footprintBytes: footprint, availableBytes: headroom())
    }

    static func headroom() -> UInt64 { UInt64(os_proc_available_memory()) }
}

extension RuntimeMemoryBudget.MetalCapacity {
    init(device: MTLDevice) {
        self.init(recommendedBytes: device.recommendedMaxWorkingSetSize,
                  allocatedBytes: UInt64(device.currentAllocatedSize), unified: device.hasUnifiedMemory)
    }
}
