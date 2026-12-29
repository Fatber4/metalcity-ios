import Foundation

/// Private files for one supervised guest session. Guest names are dictionary
/// keys. Only locally assigned filenames are passed to Foundation.
final class TitleScratchStorage {
    private struct OpenFile {
        let key: String
        let handle: FileHandle
        let writable: Bool
    }

    private let directory: URL
    private var names: [String: URL] = [:]
    private var files: [UInt32: OpenFile] = [:]

    init() throws {
        directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString, isDirectory: true)
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: false,
                                                attributes: [.posixPermissions: 0o700])
    }

    deinit {
        for file in files.values { try? file.handle.close() }
        try? FileManager.default.removeItem(at: directory)
    }

    func callbacks() -> MetalCityTitleScratchHost {
        MetalCityTitleScratchHost(
            context: Unmanaged.passUnretained(self).toOpaque(),
            open: { context, index, name, mode, size in
                guard let context, let name, let size else { return 87 }
                return Unmanaged<TitleScratchStorage>.fromOpaque(context).takeUnretainedValue()
                    .open(index, name: name, writable: mode == 1, size: size)
            },
            read: { context, index, offset, target, length, actual in
                guard let context, let target, let actual else { return 87 }
                return Unmanaged<TitleScratchStorage>.fromOpaque(context).takeUnretainedValue()
                    .read(index, offset: offset, target: target, count: length, actual: actual)
            },
            write: { context, index, offset, source, length in
                guard let context, let source else { return 87 }
                return Unmanaged<TitleScratchStorage>.fromOpaque(context).takeUnretainedValue()
                    .write(index, offset: offset, source: source, count: length)
            },
            sync: { context, index in
                guard let context else { return 87 }
                return Unmanaged<TitleScratchStorage>.fromOpaque(context).takeUnretainedValue().sync(index)
            },
            close: { context, index in
                guard let context else { return 87 }
                return Unmanaged<TitleScratchStorage>.fromOpaque(context).takeUnretainedValue().close(index)
            }
        )
    }

    private func open(_ index: UInt32, name: UnsafePointer<CChar>, writable: Bool,
                      size: UnsafeMutablePointer<UInt64>) -> UInt32 {
        guard !Task.isCancelled else { return 995 }
        guard index < 8, files[index] == nil else { return 4 }
        guard let key = String(validatingUTF8: name)?.lowercased(), !key.isEmpty else { return 123 }
        guard files.values.allSatisfy({ $0.key != key }) else { return 5 }
        do {
            let url: URL
            if let existing = names[key] {
                url = existing
            } else {
                guard writable else { return 2 }
                guard names.count < 8 else { return 4 }
                url = directory.appendingPathComponent("file-\(names.count)")
                try Data().write(to: url, options: .withoutOverwriting)
                names[key] = url
            }
            let handle: FileHandle
            if writable {
                handle = try FileHandle(forWritingTo: url)
            } else {
                handle = try FileHandle(forReadingFrom: url)
            }
            do {
                if writable {
                    try handle.truncate(atOffset: 0)
                    size.pointee = 0
                } else {
                    size.pointee = try handle.seekToEnd()
                }
            } catch {
                try? handle.close()
                throw error
            }
            files[index] = OpenFile(key: key, handle: handle, writable: writable)
            return 0
        } catch { return 30 }
    }

    private func read(_ index: UInt32, offset: UInt64, target: UnsafeMutablePointer<UInt8>,
                      count: UInt32, actual: UnsafeMutablePointer<UInt32>) -> UInt32 {
        guard !Task.isCancelled else { return 995 }
        guard let file = files[index], !file.writable else { return 6 }
        guard count <= 4096 else { return 87 }
        do {
            try file.handle.seek(toOffset: offset)
            let data = try file.handle.read(upToCount: Int(count)) ?? Data()
            actual.pointee = UInt32(data.count)
            data.copyBytes(to: target, count: data.count)
            return 0
        } catch { return 30 }
    }

    private func write(_ index: UInt32, offset: UInt64, source: UnsafePointer<UInt8>,
                       count: UInt32) -> UInt32 {
        guard !Task.isCancelled else { return 995 }
        guard let file = files[index], file.writable else { return 6 }
        let limit: UInt64 = 16 * 1024 * 1024
        guard count <= 4096, offset <= limit, UInt64(count) <= limit - offset else { return 112 }
        do {
            try file.handle.seek(toOffset: offset)
            try file.handle.write(contentsOf: Data(bytes: source, count: Int(count)))
            return 0
        } catch { return 29 }
    }

    private func sync(_ index: UInt32) -> UInt32 {
        guard !Task.isCancelled else { return 995 }
        guard let file = files[index], file.writable else { return 6 }
        do {
            try file.handle.synchronize()
            return 0
        } catch { return 29 }
    }

    private func close(_ index: UInt32) -> UInt32 {
        guard let file = files.removeValue(forKey: index) else { return 6 }
        do {
            try file.handle.close()
            return 0
        } catch { return 30 }
    }
}
