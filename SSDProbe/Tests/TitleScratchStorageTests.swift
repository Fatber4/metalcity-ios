import XCTest
@testable import SSDProbe

final class TitleScratchStorageTests: XCTestCase {
    func testCallbacksWriteReopenAndRejectOversizedOffset() throws {
        let storage = try TitleScratchStorage()
        try withExtendedLifetime(storage) {
            let callbacks = storage.callbacks()
            let open = try XCTUnwrap(callbacks.open)
            let read = try XCTUnwrap(callbacks.read)
            let write = try XCTUnwrap(callbacks.write)
            let sync = try XCTUnwrap(callbacks.sync)
            let close = try XCTUnwrap(callbacks.close)
            var size: UInt64 = 10
            XCTAssertEqual("fixture.bin".withCString { open(callbacks.context, 0, $0, 1, &size) }, 0)
            XCTAssertEqual(size, 0)
            let payload: [UInt8] = [1, 2, 255]
            payload.withUnsafeBufferPointer {
                XCTAssertEqual(write(callbacks.context, 0, 4097, $0.baseAddress, UInt32($0.count)), 0)
                XCTAssertEqual(write(callbacks.context, 0, 1 << 32, $0.baseAddress, UInt32($0.count)), 112)
            }
            XCTAssertEqual(sync(callbacks.context, 0), 0)
            XCTAssertEqual(close(callbacks.context, 0), 0)
            XCTAssertEqual("FIXTURE.BIN".withCString { open(callbacks.context, 1, $0, 0, &size) }, 0)
            XCTAssertEqual(size, 4100)
            var readback = [UInt8](repeating: 0, count: payload.count)
            var received: UInt32 = 0
            readback.withUnsafeMutableBufferPointer {
                XCTAssertEqual(read(callbacks.context, 1, 4097, $0.baseAddress, UInt32($0.count), &received), 0)
            }
            XCTAssertEqual(received, UInt32(payload.count))
            XCTAssertEqual(readback, payload)
            XCTAssertEqual(close(callbacks.context, 1), 0)
            XCTAssertEqual(close(callbacks.context, 1), 6)
        }
    }

    func testSessionsDoNotShareGuestNames() throws {
        let first = try TitleScratchStorage()
        let second = try TitleScratchStorage()
        try withExtendedLifetime((first, second)) {
            let writer = first.callbacks(), reader = second.callbacks()
            let create = try XCTUnwrap(writer.open), open = try XCTUnwrap(reader.open)
            let close = try XCTUnwrap(writer.close)
            var size: UInt64 = 0
            XCTAssertEqual("fixture.bin".withCString { create(writer.context, 0, $0, 1, &size) }, 0)
            XCTAssertEqual(close(writer.context, 0), 0)
            XCTAssertEqual("fixture.bin".withCString { open(reader.context, 0, $0, 0, &size) }, 2)
        }
    }
}
