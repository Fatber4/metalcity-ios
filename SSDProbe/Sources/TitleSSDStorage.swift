import Foundation

/// Adapts the selected SSD folder to the supervised runtime's file callbacks.
final class TitleSSDStorage {
    private let folder: URL
    private var files: [UInt32: MetalCitySSDFile] = [:]

    init(folder: URL) { self.folder = folder }

    deinit {
        for var file in files.values {
            metalcity_ssd_directory_close(&file)
        }
    }

    func callbacks() -> MetalCityTitleFileHost {
        MetalCityTitleFileHost(
            context: Unmanaged.passUnretained(self).toOpaque(),
            open: { context, index, name, size in
                guard let context, let name, let size else { return 87 }
                return Unmanaged<TitleSSDStorage>.fromOpaque(context).takeUnretainedValue()
                    .open(index, name: name, size: size)
            },
            read: { context, index, offset, target, length, actual in
                guard let context, let target, let actual else { return 87 }
                return Unmanaged<TitleSSDStorage>.fromOpaque(context).takeUnretainedValue()
                    .read(index, offset: offset, target: target, length: length, actual: actual)
            },
            close: { context, index in
                guard let context else { return 87 }
                return Unmanaged<TitleSSDStorage>.fromOpaque(context).takeUnretainedValue().close(index)
            }
        )
    }

    private func open(_ index: UInt32, name: UnsafePointer<CChar>, size: UnsafeMutablePointer<UInt64>) -> UInt32 {
        guard !Task.isCancelled else { return 995 }
        guard index < 8, files[index] == nil else { return 4 }
        var file = MetalCitySSDFile()
        let directory = folder.withUnsafeFileSystemRepresentation { path in
            path.map { metalcity_ssd_directory_open(&file, $0) } ?? 9
        }
        guard directory == 0 else { return win32Error(directory) }
        let status = metalcity_ssd_file_open_named(&file, name, size)
        if status != 0 {
            metalcity_ssd_directory_close(&file)
            return win32Error(status)
        }
        files[index] = file
        return 0
    }

    private func read(_ index: UInt32, offset: UInt64, target: UnsafeMutablePointer<UInt8>,
                      length: UInt32, actual: UnsafeMutablePointer<UInt32>) -> UInt32 {
        guard !Task.isCancelled else { return 995 }
        guard var file = files[index] else { return 6 }
        let before = metalcity_ssd_file_validate(&file)
        guard before == 0 else { return win32Error(before) }
        let status = metalcity_ssd_file_read(&file, offset, target, length, actual)
        guard status == 0 else { return win32Error(status) }
        return Task.isCancelled ? 995 : win32Error(metalcity_ssd_file_validate(&file))
    }

    private func close(_ index: UInt32) -> UInt32 {
        guard var file = files.removeValue(forKey: index) else { return 6 }
        let status = metalcity_ssd_file_close(&file)
        metalcity_ssd_directory_close(&file)
        return win32Error(status)
    }

    private func win32Error(_ status: UInt32) -> UInt32 {
        switch status {
        case 0: 0
        case 5: 2
        case 9: 5
        case 12: 87
        default: 30
        }
    }
}
