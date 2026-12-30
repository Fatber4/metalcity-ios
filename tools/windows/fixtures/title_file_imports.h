/* Bounded synchronous adaptation of BareMetalVI-iOS host_posix/files.rs.
 * The host owns the selected directory, file identities and cancellation. */
#include "TitleInspectionABI.h"

enum { TITLE_FILE_LIMIT = 8, TITLE_FILE_NAME = 256, TITLE_FILE_BLOCK = 4096,
       TITLE_FILE_MAX_READ = 64 * 1024 };

enum { TITLE_FILE_WIN32, TITLE_FILE_STREAM, TITLE_FILE_DESCRIPTOR };
enum { TITLE_SCRATCH_FILE_MAX = 16 * 1024 * 1024, TITLE_SCRATCH_WRITE_BUDGET = 8 * 1024 * 1024 };
typedef struct {
    u64 handle, size, offset;
    unsigned kind;
    int eof, error, scratch, writable, standard;
    u32 pending;
    u8 buffer[TITLE_FILE_BLOCK];
} TitleFile;
typedef struct {
    const MetalCityTitleFileHost *host;
    const MetalCityTitleScratchHost *scratch;
    MetalCityTitleStorageReport *report;
    TitleFile files[TITLE_FILE_LIMIT];
    u64 standardHandles[3];
    u64 nextHandle;
    u32 scratchWritten;
} TitleFileSession;
static _Thread_local TitleFileSession *title_files;

static void title_file_error(Cpu *cpu, u32 error) {
    title_error(cpu, error);
    if (error && title_files) title_files->report->fileError = error;
}

static int title_file_stack(const Cpu *cpu, unsigned index, u64 *value) {
    const u8 *teb = title_active_teb(cpu);
    u64 offset = (index + 1) * 8ull;
    if (!teb || cpu->r[4] > UINT64_MAX - offset) return 0;
    u64 address = cpu->r[4] + offset;
    u64 high = ld64(teb + 8);
    if (address < ld64(teb + 16) || address >= high || high - address < 8 ||
        !title_access(address, 8, 0x40000000u, 0)) return 0;
    *value = ld64((const void *)address);
    return 1;
}

static int title_file_name(u64 address, unsigned width, char name[TITLE_FILE_NAME],
                           int *scratch) {
    char input[TITLE_FILE_NAME + 3];
    unsigned length = 0;
    for (; length < sizeof input; ++length) {
        u64 at = address + (u64)length * width;
        if (at < address || !title_access(at, width, 0x40000000u, 0)) return 0;
        unsigned value = width == 2 ? ld16((const void *)at) : *(const u8 *)at;
        if (!value) break;
        if (value < 32 || value > 126) return 0;
        input[length] = (char)value;
    }
    if (length == sizeof input) return 0;
    int drive = length >= 3 && input[1] == ':' && (input[2] == '\\' || input[2] == '/');
    *scratch = drive && (input[0] == 'T' || input[0] == 't');
    unsigned start = drive && (*scratch || input[0] == 'G' || input[0] == 'g') ? 3 : 0;
    unsigned used = length - start;
    if (!used || used >= TITLE_FILE_NAME || input[length - 1] == '.' || input[length - 1] == ' ') return 0;
    for (unsigned i = 0; i < used; ++i) {
        char ch = input[start + i];
        if (ch == '/' || ch == '\\' || ch == ':' || ch == '*' || ch == '?' ||
            ch == '<' || ch == '>' || ch == '|' || ch == '"') return 0;
        name[i] = ch;
    }
    name[used] = 0;
    return 1;
}

static u32 title_file_open(const Cpu *cpu, unsigned width, unsigned kind, int write, u64 *handle) {
    char name[TITLE_FILE_NAME];
    int scratch;
    if (!title_files) return 50;
    if (!title_active_teb(cpu) || !title_file_name(cpu->r[1], width, name, &scratch)) return 123;
    if ((write && !scratch) || (scratch && (!title_files->scratch || kind == TITLE_FILE_WIN32))) return 5;
    /* Descriptors are signed 32-bit values. Never recycle tokens within a session. */
    if (title_files->nextHandle >= INT32_MAX) return 4;
    for (u32 i = 0; i < TITLE_FILE_LIMIT; ++i) {
        TitleFile *file = &title_files->files[i];
        if (file->handle) continue;
        u64 size = 0;
        const MetalCityTitleScratchHost *host = title_files->scratch;
        u32 error = scratch ? host->open(host->context, i, name, write, &size) :
            title_files->host->open(title_files->host->context, i, name, &size);
        if (error) return error;
        ++title_files->report->filesOpened;
        if (size > INT64_MAX || (scratch && size > TITLE_SCRATCH_FILE_MAX)) {
            if (scratch) host->close(host->context, i);
            else title_files->host->close(title_files->host->context, i);
            ++title_files->report->filesClosed;
            return 87;
        }
        *file = (TitleFile){.handle = ++title_files->nextHandle, .size = size, .kind = kind,
                            .scratch = scratch, .writable = write};
        *handle = file->handle;
        return 0;
    }
    return 4;
}

static void title_open_file(Cpu *cpu, unsigned width, u64 disposition, u64 flags) {
    cpu->r[0] = UINT64_MAX;
    u32 error = 50;
    if ((u32)cpu->r[2] == 0x80000000u && !((u32)cpu->r[8] & ~7u) &&
        disposition == 3 && !(flags & ~0x18000080ull))
        error = title_file_open(cpu, width, TITLE_FILE_WIN32, 0, &cpu->r[0]);
    if (error) title_file_error(cpu, error);
}

static void title_create_file(Cpu *cpu, unsigned width) {
    u64 disposition, flags, template;
    if (cpu->r[9] || !title_file_stack(cpu, 4, &disposition) ||
        !title_file_stack(cpu, 5, &flags) || !title_file_stack(cpu, 6, &template) || template) {
        cpu->r[0] = UINT64_MAX;
        title_file_error(cpu, 50);
        return;
    }
    title_open_file(cpu, width, (u32)disposition, (u32)flags);
}

static void title_create_file_a_import(Cpu *cpu) { title_create_file(cpu, 1); }
static void title_create_file_w_import(Cpu *cpu) { title_create_file(cpu, 2); }

static void title_create_file_2_import(Cpu *cpu) {
    u64 address, flags = 0;
    if (!title_file_stack(cpu, 4, &address) ||
        (address && (!title_access(address, 32, 0x40000000u, 0) ||
         ld32((const u8 *)address) != 32 || ld32((const u8 *)address + 12) ||
         ld64((const u8 *)address + 16) || ld64((const u8 *)address + 24)))) {
        cpu->r[0] = UINT64_MAX;
        title_file_error(cpu, 50);
        return;
    }
    if (address) flags = ld32((const u8 *)address + 4) | ld32((const u8 *)address + 8);
    title_open_file(cpu, 2, (u32)cpu->r[9], flags);
}

static TitleFile *title_find_file_kind(u64 handle, unsigned kind) {
    if (!title_files || !handle) return NULL;
    for (unsigned i = 0; i < TITLE_FILE_LIMIT; ++i)
        if (title_files->files[i].handle == handle && title_files->files[i].kind == kind)
            return &title_files->files[i];
    return NULL;
}

static TitleFile *title_find_file(u64 handle) { return title_find_file_kind(handle, TITLE_FILE_WIN32); }

static u32 title_file_flush(TitleFile *file, int sync) {
    if (!file->writable) return 0;
    const MetalCityTitleScratchHost *host = title_files->scratch;
    u32 index = (u32)(file - title_files->files);
    if (file->standard && !file->scratch) {
        if (!file->pending) return 0;
        if (!host) return 50;
        /* ':' cannot occur in a guest scratch filename. */
        const char *name = file->standard == 2 ? ":stdout" : ":stderr";
        u64 size = 0;
        u32 error = host->open(host->context, index, name, 1, &size);
        if (error) return error;
        file->scratch = 1;
        ++title_files->report->filesOpened;
    }
    if (file->pending) {
        u32 error = host->write(host->context, index, file->offset - file->pending, file->buffer, file->pending);
        if (error) return error;
        file->pending = 0;
    }
    return sync ? host->sync(host->context, index) : 0;
}

static u32 title_close_file(TitleFile *file) {
    u32 index = (u32)(file - title_files->files);
    u32 error = title_file_flush(file, 0);
    const MetalCityTitleScratchHost *host = title_files->scratch;
    u32 close = 0;
    if (file->scratch || !file->standard) {
        close = file->scratch ? host->close(host->context, index) :
            title_files->host->close(title_files->host->context, index);
        ++title_files->report->filesClosed;
    }
    *file = (TitleFile){0};
    return error ? error : close;
}

static void title_close_file_import(Cpu *cpu) {
    if (title_close_event(cpu)) return;
    TitleFile *file = title_find_file(cpu->r[1]);
    u32 error = file ? title_close_file(file) : 6;
    cpu->r[0] = !error;
    if (error) title_file_error(cpu, error);
}

static void title_files_finish(void) {
    if (!title_files) return;
    for (unsigned i = 0; i < TITLE_FILE_LIMIT; ++i) {
        if (!title_files->files[i].handle) continue;
        u32 error = title_close_file(&title_files->files[i]);
        if (error) title_files->report->fileError = error;
    }
}

static u32 title_file_read(TitleFile *file, u8 *buffer, u32 length, u32 *actual) {
    *actual = 0;
    if (file->writable) return 6;
    if (length > TITLE_FILE_MAX_READ) return 50;
    if (file->standard) return 0;
    ++title_files->report->fileReads;
    u64 remaining = file->offset < file->size ? file->size - file->offset : 0;
    u32 wanted = length < remaining ? length : (u32)remaining;
    u8 staging[TITLE_FILE_MAX_READ];
    u32 index = (u32)(file - title_files->files), copied = 0;
    while (copied < wanted) {
        u32 count = wanted - copied, received = 0;
        if (count > TITLE_FILE_BLOCK) count = TITLE_FILE_BLOCK;
        const MetalCityTitleScratchHost *host = title_files->scratch;
        u32 error = file->scratch ? host->read(host->context, index, file->offset + copied,
                                              staging + copied, count, &received) :
            title_files->host->read(title_files->host->context, index, file->offset + copied,
                                    staging + copied, count, &received);
        if (error || received != count) return error ? error : 30;
        copied += count;
    }
    if (copied) memcpy(buffer, staging, copied);
    file->offset += copied;
    *actual = copied;
    return 0;
}

static u32 title_file_write(TitleFile *file, const u8 *data, u32 bytes, u32 *accepted) {
    *accepted = 0;
    if (!file->writable) return 6;
    if (bytes > TITLE_FILE_MAX_READ) return 50;
    if (file->offset > TITLE_SCRATCH_FILE_MAX || bytes > TITLE_SCRATCH_FILE_MAX - file->offset ||
        bytes > TITLE_SCRATCH_WRITE_BUDGET - title_files->scratchWritten) return 112;
    while (*accepted < bytes) {
        if (file->pending == TITLE_FILE_BLOCK) {
            u32 error = title_file_flush(file, 0);
            if (error) return error;
        }
        u32 width = bytes - *accepted, free = TITLE_FILE_BLOCK - file->pending;
        if (width > free) width = free;
        memcpy(file->buffer + file->pending, data + *accepted, width);
        file->pending += width;
        file->offset += width;
        *accepted += width;
        title_files->scratchWritten += width;
        if (file->offset > file->size) file->size = file->offset;
    }
    return 0;
}

static void title_read_file_import(Cpu *cpu) {
    TitleFile *file = title_find_file(cpu->r[1]);
    u8 *actual = title_guest_output(cpu->r[9], 4, 4);
    u32 length = (u32)cpu->r[8];
    u8 *buffer = length ? title_guest_output(cpu->r[2], length, 1) : NULL;
    u64 overlapped;
    cpu->r[0] = 0;
    if (!file || !actual || (length && !buffer) || !title_file_stack(cpu, 4, &overlapped) ||
        (length && (u64)actual < (u64)buffer + length && (u64)buffer < (u64)actual + 4)) {
        title_file_error(cpu, file ? 87 : 6);
        return;
    }
    st32(actual, 0);
    if (overlapped) {
        title_file_error(cpu, 50);
        return;
    }
    u32 copied;
    u32 error = title_file_read(file, buffer, length, &copied);
    if (error) {
        title_file_error(cpu, error);
        return;
    }
    st32(actual, copied);
    cpu->r[0] = 1;
}

static void title_file_size_ex_import(Cpu *cpu) {
    TitleFile *file = title_find_file(cpu->r[1]);
    u8 *output = title_guest_output(cpu->r[2], 8, 8);
    cpu->r[0] = file && output;
    if (cpu->r[0]) st64(output, file->size);
    else title_file_error(cpu, file ? 87 : 6);
}

static u32 title_file_offset(TitleFile *file, int64_t delta, u32 method, u64 *position) {
    if (!file) return 6;
    if (method > 2) return 87;
    u64 base = method == 0 ? 0 : method == 1 ? file->offset : file->size;
    if (delta < 0 && (0ull - (u64)delta) > base) return 131;
    if (delta >= 0 && (u64)delta > INT64_MAX - base) return 87;
    *position = base + (u64)delta;
    return 0;
}

static void title_file_seek_ex_import(Cpu *cpu) {
    TitleFile *file = title_find_file(cpu->r[1]);
    u8 *output = cpu->r[8] ? title_guest_output(cpu->r[8], 8, 8) : NULL;
    u64 position;
    u32 error = cpu->r[8] && !output ? 87 : title_file_offset(file, (int64_t)cpu->r[2], (u32)cpu->r[9], &position);
    cpu->r[0] = !error;
    if (error) title_file_error(cpu, error);
    else {
        file->offset = position;
        if (output) st64(output, position);
    }
}

static void title_file_seek_import(Cpu *cpu) {
    TitleFile *file = title_find_file(cpu->r[1]);
    u8 *high = cpu->r[8] ? title_guest_output(cpu->r[8], 4, 4) : NULL;
    u64 position;
    int64_t delta = high ? (int64_t)(((u64)ld32(high) << 32) | (u32)cpu->r[2]) : (int32_t)cpu->r[2];
    u32 error = cpu->r[8] && !high ? 87 : title_file_offset(file, delta, (u32)cpu->r[9], &position);
    if (!error && !high && position > UINT32_MAX) error = 87;
    cpu->r[0] = UINT32_MAX;
    if (error) title_file_error(cpu, error);
    else {
        file->offset = position;
        if (high) st32(high, (u32)(position >> 32));
        cpu->r[0] = (u32)position;
        if (cpu->r[0] == UINT32_MAX) title_file_error(cpu, 0);
    }
}
