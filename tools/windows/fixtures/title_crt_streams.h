/* Binary read streams, adapted from the pinned BareMetalVI-iOS POSIX UCRT
 * stdio.rs state machine. Tokens use MetalCity's authorized SSD handle table. */
static void title_stream_errno(Cpu *cpu, TitleFile *file, int error) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    if (thread) thread->crtErrno = error;
    if (file) file->error = 1;
}

static int title_file_errno(u32 error) {
    switch (error) {
        case 2: case 3: return 2;  /* ENOENT */
        case 4: return 24;        /* EMFILE */
        case 5: return 13;        /* EACCES */
        case 6: return 9;         /* EBADF */
        case 50: return 40;       /* ENOSYS */
        case 87: case 123: case 131: return 22;
        case 995: return 4;       /* EINTR */
        default: return 5;        /* EIO */
    }
}

static void title_crt_open(Cpu *cpu, unsigned width, unsigned kind, int shared) {
    u64 mode = cpu->r[2], handle = 0;
    cpu->r[0] = kind == TITLE_FILE_STREAM ? 0 : UINT32_MAX;
    if (!title_active_crt_context(cpu)) return;
    if (kind == TITLE_FILE_STREAM) {
        if (!title_access(mode, width * 3, 0x40000000u, 0)) {
            title_stream_errno(cpu, NULL, 22);
            return;
        }
        const u8 *p = (const u8 *)mode;
        unsigned first = width == 2 ? ld16(p) : p[0];
        unsigned second = width == 2 ? ld16(p + 2) : p[1];
        unsigned last = width == 2 ? ld16(p + 4) : p[2];
        if (first != 'r' || second != 'b' || last || (shared && (u32)cpu->r[8] != 0x40)) {
            title_stream_errno(cpu, NULL, 40);
            return;
        }
    } else if ((u32)mode != 0x8000) {
        title_stream_errno(cpu, NULL, 40);
        return;
    }
    u32 error = title_file_open(cpu, width, kind, &handle);
    if (error) title_stream_errno(cpu, NULL, title_file_errno(error));
    else cpu->r[0] = handle;
}

static void title_fopen_import(Cpu *cpu) { title_crt_open(cpu, 1, TITLE_FILE_STREAM, 0); }
static void title_wfopen_import(Cpu *cpu) { title_crt_open(cpu, 2, TITLE_FILE_STREAM, 0); }
static void title_fsopen_import(Cpu *cpu) { title_crt_open(cpu, 1, TITLE_FILE_STREAM, 1); }
static void title_wfsopen_import(Cpu *cpu) { title_crt_open(cpu, 2, TITLE_FILE_STREAM, 1); }
static void title_open_import(Cpu *cpu) { title_crt_open(cpu, 1, TITLE_FILE_DESCRIPTOR, 0); }
static void title_wopen_import(Cpu *cpu) { title_crt_open(cpu, 2, TITLE_FILE_DESCRIPTOR, 0); }

static TitleFile *title_stream(Cpu *cpu, u64 handle, unsigned kind) {
    TitleFile *file = title_active_crt_context(cpu) ? title_find_file_kind(handle, kind) : NULL;
    if (!file) title_stream_errno(cpu, NULL, handle ? 9 : 22);
    return file;
}

static void title_crt_close(Cpu *cpu, unsigned kind) {
    TitleFile *file = title_stream(cpu, cpu->r[1], kind);
    cpu->r[0] = UINT32_MAX;
    if (!file) return;
    u32 error = title_close_file(file);
    if (error) title_stream_errno(cpu, NULL, title_file_errno(error));
    else cpu->r[0] = 0;
}

static void title_fclose_import(Cpu *cpu) { title_crt_close(cpu, TITLE_FILE_STREAM); }
static void title_close_import(Cpu *cpu) { title_crt_close(cpu, TITLE_FILE_DESCRIPTOR); }

static int title_crt_read(Cpu *cpu, TitleFile *file, u8 *output, u64 bytes, u32 *received) {
    if (bytes > TITLE_FILE_MAX_READ || !output) {
        title_stream_errno(cpu, file, bytes > TITLE_FILE_MAX_READ ? 40 : 22);
        return 0;
    }
    u32 error = title_file_read(file, output, (u32)bytes, received);
    if (error) {
        title_files->report->fileError = error;
        title_stream_errno(cpu, file, title_file_errno(error));
        return 0;
    }
    if (*received < bytes) file->eof = 1;
    return 1;
}

static void title_fread_import(Cpu *cpu) {
    u64 width = cpu->r[2], count = cpu->r[8];
    cpu->r[0] = 0;
    if (!width || !count) return;
    TitleFile *file = title_stream(cpu, cpu->r[9], TITLE_FILE_STREAM);
    if (!file) return;
    if (count > UINT64_MAX / width) {
        title_stream_errno(cpu, file, 22);
        return;
    }
    u64 bytes = count * width;
    u8 *out = bytes <= TITLE_FILE_MAX_READ ? title_guest_output(cpu->r[1], (u32)bytes, 1) : NULL;
    u32 received;
    if (title_crt_read(cpu, file, out, bytes, &received)) cpu->r[0] = received / width;
}

static void title_read_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, (u32)cpu->r[1], TITLE_FILE_DESCRIPTOR);
    cpu->r[0] = UINT32_MAX;
    if (!file) return;
    u32 bytes = (u32)cpu->r[8], received;
    if (!bytes) {
        cpu->r[0] = 0;
        return;
    }
    u8 *out = bytes <= TITLE_FILE_MAX_READ ? title_guest_output(cpu->r[2], bytes, 1) : NULL;
    if (title_crt_read(cpu, file, out, bytes, &received)) cpu->r[0] = received;
}

static void title_fgetc_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    cpu->r[0] = UINT32_MAX;
    u32 count;
    u8 byte;
    if (file && title_crt_read(cpu, file, &byte, 1, &count) && count) cpu->r[0] = byte;
}

static int title_crt_seek(Cpu *cpu, TitleFile *file, int64_t delta, u32 origin) {
    u64 position;
    u32 error = title_file_offset(file, delta, origin, &position);
    if (error) {
        title_stream_errno(cpu, NULL, title_file_errno(error));
        return 0;
    }
    file->offset = position;
    file->eof = 0;
    return 1;
}

static void title_crt_stream_seek(Cpu *cpu, int64_t delta) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    cpu->r[0] = file && title_crt_seek(cpu, file, delta, (u32)cpu->r[8]) ? 0 : UINT32_MAX;
}

static void title_fseeki64_import(Cpu *cpu) { title_crt_stream_seek(cpu, (int64_t)cpu->r[2]); }
static void title_fseek_import(Cpu *cpu) { title_crt_stream_seek(cpu, (int32_t)cpu->r[2]); }

static void title_lseeki64_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, (u32)cpu->r[1], TITLE_FILE_DESCRIPTOR);
    cpu->r[0] = file && title_crt_seek(cpu, file, (int64_t)cpu->r[2], (u32)cpu->r[8]) ?
        file->offset : UINT64_MAX;
}

static void title_ftelli64_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    cpu->r[0] = file ? file->offset : UINT64_MAX;
}

static void title_ftell_import(Cpu *cpu) {
    title_ftelli64_import(cpu);
    if (cpu->r[0] != UINT64_MAX && cpu->r[0] > INT32_MAX) title_stream_errno(cpu, NULL, 22);
    if (cpu->r[0] > INT32_MAX) cpu->r[0] = UINT32_MAX;
}

static void title_fgetpos_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    u8 *out = title_guest_output(cpu->r[2], 8, 8);
    cpu->r[0] = UINT32_MAX;
    if (!file) return;
    if (!out) title_stream_errno(cpu, NULL, 22);
    else {
        st64(out, file->offset);
        cpu->r[0] = 0;
    }
}

static void title_fsetpos_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    cpu->r[0] = UINT32_MAX;
    if (!file) return;
    if (!title_access(cpu->r[2], 8, 0x40000000u, 0)) title_stream_errno(cpu, NULL, 22);
    else if (title_crt_seek(cpu, file, (int64_t)ld64((const void *)cpu->r[2]), 0)) cpu->r[0] = 0;
}

static void title_ferror_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    cpu->r[0] = file ? file->error : 0;
}

static void title_feof_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    cpu->r[0] = file ? file->eof : 0;
}

static void title_clearerr_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    if (file) file->eof = file->error = 0;
}

static void title_rewind_import(Cpu *cpu) {
    TitleFile *file = title_stream(cpu, cpu->r[1], TITLE_FILE_STREAM);
    if (file && title_crt_seek(cpu, file, 0, 0)) file->error = 0;
}
