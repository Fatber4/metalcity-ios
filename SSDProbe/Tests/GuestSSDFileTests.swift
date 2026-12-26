import Foundation
import XCTest

final class GuestSSDFileTests: XCTestCase {
    func testReadFailureClosesAndAllowsReopening() throws {
        try withDirectory { directory, backend in
            backend.largeStream = 1
            let file = directory.appendingPathComponent("metalcity-large-stream.bin")
            try Data([1]).write(to: file)
            var size: UInt64 = 0
            XCTAssertEqual(metalcity_ssd_file_open(&backend, &size), 0)
            try FileManager.default.removeItem(at: file)
            XCTAssertEqual(metalcity_ssd_file_validate(&backend), 5)
            XCTAssertEqual(metalcity_ssd_file_close(&backend), 0)
            XCTAssertEqual(backend.file, -1)
            try Data([2, 3]).write(to: file)
            XCTAssertEqual(metalcity_ssd_file_open(&backend, &size), 0)
            XCTAssertEqual(size, 2)
            var bytes = [UInt8](repeating: 0, count: 2)
            var actual: UInt32 = 0
            XCTAssertEqual(metalcity_ssd_file_read(&backend, 0, &bytes, 2, &actual), 0)
            XCTAssertEqual(actual, 2)
            XCTAssertEqual(bytes, [2, 3])
        }
    }

    func testReadOnlyFileAndChangeDetection() throws {
        try withDirectory { directory, backend in
            let path = directory.appendingPathComponent("metalcity-ssd-test.bin")
            try Data([11, 23, 37, 41]).write(to: path)
            var size: UInt64 = 0
            XCTAssertEqual(metalcity_ssd_file_open(&backend, &size), 0)
            XCTAssertEqual(size, 4)
            var bytes = [UInt8](repeating: 0, count: 8)
            var count: UInt32 = 0
            XCTAssertEqual(metalcity_ssd_file_read(&backend, 2, &bytes, 8, &count), 0)
            XCTAssertEqual(count, 2)
            XCTAssertEqual(Array(bytes.prefix(2)), [37, 41])
            XCTAssertEqual(metalcity_ssd_file_read(&backend, 20, &bytes, 8, &count), 0)
            XCTAssertEqual(count, 0)
            XCTAssertEqual(metalcity_ssd_file_validate(&backend), 0)
            try FileManager.default.moveItem(at: path, to: directory.appendingPathComponent("old"))
            try Data([11, 23, 37, 41]).write(to: path)
            XCTAssertEqual(metalcity_ssd_file_validate(&backend), 10)
            XCTAssertEqual(metalcity_ssd_file_close(&backend), 0)
            XCTAssertEqual(backend.file, -1)
        }
    }

    func testMissingAndSymlinkAreRejected() throws {
        try withDirectory { directory, backend in
            var size: UInt64 = 0
            XCTAssertEqual(metalcity_ssd_file_open(&backend, &size), 5)
            let target = directory.appendingPathComponent("other")
            try Data([1]).write(to: target)
            try FileManager.default.createSymbolicLink(at: directory.appendingPathComponent("metalcity-ssd-test.bin"),
                                                       withDestinationURL: target)
            XCTAssertEqual(metalcity_ssd_file_open(&backend, &size), 9)
            XCTAssertEqual(backend.file, -1)
        }
    }

    func testReadAboveFourGiB() throws {
        try withDirectory { directory, backend in
            let path = directory.appendingPathComponent("metalcity-ssd-test.bin")
            try Data().write(to: path)
            let writer = try FileHandle(forWritingTo: path)
            defer { try? writer.close() }
            let offset = (UInt64(1) << 32) + 17
            try writer.seek(toOffset: offset)
            try writer.write(contentsOf: Data([31, 57, 91]))
            var size: UInt64 = 0
            XCTAssertEqual(metalcity_ssd_file_open(&backend, &size), 0)
            XCTAssertEqual(size, offset + 3)
            var bytes = [UInt8](repeating: 0, count: 4)
            var count: UInt32 = 0
            XCTAssertEqual(metalcity_ssd_file_read(&backend, offset, &bytes, 4, &count), 0)
            XCTAssertEqual(count, 3)
            XCTAssertEqual(bytes, [31, 57, 91, 0])
            XCTAssertEqual(metalcity_ssd_file_read(&backend, .max, &bytes, 1, &count), 12)
        }
    }

    func testLargeStreamFileReadsAcrossFourGiB() throws {
        try withDirectory { directory, backend in
            backend.largeStream = 1
            let path = directory.appendingPathComponent("metalcity-large-stream.bin")
            try Data().write(to: path)
            let writer = try FileHandle(forWritingTo: path)
            defer { try? writer.close() }
            let offset = (UInt64(1) << 32) - 4
            try writer.seek(toOffset: offset)
            let expected: [UInt8] = [17, 91, 24, 6, 82, 16, 5, 23]
            try writer.write(contentsOf: Data(expected))
            var size: UInt64 = 0
            XCTAssertEqual(metalcity_ssd_file_open(&backend, &size), 0)
            XCTAssertEqual(size, offset + 8)
            var actual: UInt32 = 0
            var bytes = [UInt8](repeating: 0, count: 8)
            XCTAssertEqual(metalcity_ssd_file_read(&backend, offset, &bytes, 8, &actual), 0)
            XCTAssertEqual(actual, 8)
            XCTAssertEqual(bytes, expected)
        }
    }

    private func withDirectory(_ body: (URL, inout MetalCitySSDFile) throws -> Void) throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false)
        defer { try? FileManager.default.removeItem(at: directory) }
        var backend = MetalCitySSDFile()
        let status = directory.withUnsafeFileSystemRepresentation { path in
            path.map { metalcity_ssd_directory_open(&backend, $0) } ?? 9
        }
        XCTAssertEqual(status, 0)
        guard status == 0 else { return }
        defer { metalcity_ssd_directory_close(&backend) }
        try body(directory, &backend)
    }
}
