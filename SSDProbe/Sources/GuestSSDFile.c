#include "GuestSSDFile.h"
#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

enum { NotFound = 5, IO = 8, Permission = 9, Changed = 10, Overflow = 12 };

static uint32_t failed(MetalCitySSDFile *file) {
    file->lastError = errno;
    if (errno == ENOENT) return NotFound;
    if (errno == EACCES || errno == EPERM || errno == ELOOP) return Permission;
    return IO;
}

static const char *selected_name(const MetalCitySSDFile *file) {
    return file->largeStream ? "metalcity-large-stream.bin" : MC_SSD_FILENAME;
}

uint32_t metalcity_ssd_directory_open(MetalCitySSDFile *file, const char *path) {
    *file = (MetalCitySSDFile){.directory = -1, .file = -1};
    file->directory = open(path, O_RDONLY | O_DIRECTORY | O_CLOEXEC | O_NOFOLLOW);
    return file->directory < 0 ? failed(file) : 0;
}

void metalcity_ssd_directory_close(MetalCitySSDFile *file) {
    metalcity_ssd_file_close(file);
    if (file->directory >= 0) close(file->directory);
    file->directory = -1;
}

uint32_t metalcity_ssd_file_open(MetalCitySSDFile *file, uint64_t *size) {
    return metalcity_ssd_file_open_named(file, selected_name(file), size);
}

uint32_t metalcity_ssd_file_open_named(MetalCitySSDFile *file, const char *name, uint64_t *size) {
    size_t length = strnlen(name, sizeof file->name);
    if (file->file >= 0 || !length || length == sizeof file->name || strchr(name, '/') ||
        strchr(name, '\\') || name[length - 1] == '.' || name[length - 1] == ' ') return Permission;
    int fd = openat(file->directory, name, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) return failed(file);
    uint32_t status = 0;
    if (fstat(fd, &file->identity) < 0) status = failed(file);
    else if (!S_ISREG(file->identity.st_mode) || file->identity.st_size < 0) status = Permission;
    if (status) {
        close(fd);
        return status;
    }
    file->file = fd;
    memcpy(file->name, name, length + 1);
    *size = (uint64_t)file->identity.st_size;
    status = metalcity_ssd_file_validate(file);
    if (status) metalcity_ssd_file_close(file);
    return status;
}

uint32_t metalcity_ssd_file_validate(MetalCitySSDFile *file) {
    struct stat named;
    if (file->file < 0) return IO;
    if (fstatat(file->directory, file->name, &named, AT_SYMLINK_NOFOLLOW) < 0) return failed(file);
    const struct stat *original = &file->identity;
    if (!S_ISREG(named.st_mode) || named.st_dev != original->st_dev || named.st_ino != original->st_ino ||
        named.st_size != original->st_size || named.st_mtimespec.tv_sec != original->st_mtimespec.tv_sec ||
        named.st_mtimespec.tv_nsec != original->st_mtimespec.tv_nsec ||
        named.st_ctimespec.tv_sec != original->st_ctimespec.tv_sec ||
        named.st_ctimespec.tv_nsec != original->st_ctimespec.tv_nsec) return Changed;
    return 0;
}

uint32_t metalcity_ssd_file_read(MetalCitySSDFile *file, uint64_t offset, uint8_t *buffer,
                                uint32_t length, uint32_t *actual) {
    *actual = 0;
    if (length > MC_SSD_BLOCK_BYTES || offset > INT64_MAX || length > INT64_MAX - offset) return Overflow;
    while (*actual < length) {
        ssize_t result = pread(file->file, buffer + *actual, length - *actual, (off_t)(offset + *actual));
        if (result < 0 && errno == EINTR) continue;
        if (result < 0) return failed(file);
        if (!result) break;
        *actual += (uint32_t)result;
    }
    return 0;
}

uint32_t metalcity_ssd_file_close(MetalCitySSDFile *file) {
    int fd = file->file;
    file->file = -1;
    file->name[0] = 0;
    return fd >= 0 && close(fd) < 0 ? failed(file) : 0;
}
