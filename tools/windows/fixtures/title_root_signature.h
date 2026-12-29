/* Bounded RTS0 payload and ID3DBlob adaptation of the GPL-3.0-or-later
 * BareMetalVI-iOS baremetal-gpu/src/{root,rootser}.rs fallback. */
enum {
    TITLE_ROOT_BLOBS = 8, TITLE_ROOT_BYTES = 16384, TITLE_ROOT_PARAMS = 64,
    TITLE_ROOT_RANGES = 256, TITLE_ROOT_SAMPLERS = 64,
};
static const u32 TITLE_HR_INVALID = 0x80070057u, TITLE_HR_POINTER = 0x80004003u;
static const u32 TITLE_HR_NOINTERFACE = 0x80004002u, TITLE_HR_NOTIMPL = 0x80004001u;
static const u32 TITLE_HR_NOMEM = 0x8007000eu;

typedef struct {
    u64 vtable;
    u32 count, bytes;
    u8 data[TITLE_ROOT_BYTES];
} TitleRootBlob;

static TitleRootBlob title_root_blobs[TITLE_ROOT_BLOBS];
static u64 title_root_vtable[5];
static u64 title_root_token(u32 kind);

static int title_root_contains(u64 address, u32 width, const void *base, u32 size) {
    u64 start = (u64)base;
    return address >= start && address - start < size && width <= size - (address - start);
}

static int title_root_access(u64 address, u32 width, u32 required, u32 forbidden) {
    if (required & ~0x40000000u || forbidden & 0x40000000u) return 0;
    if (title_root_vtable[0] && title_root_contains(address, width, title_root_vtable, sizeof title_root_vtable))
        return 1;
    for (unsigned i = 0; i < TITLE_ROOT_BLOBS; ++i) {
        const TitleRootBlob *blob = &title_root_blobs[i];
        if (blob->count && (title_root_contains(address, width, &blob->vtable, 8) ||
                            title_root_contains(address, width, blob->data, blob->bytes))) return 1;
    }
    return 0;
}

static void title_root_reset(void) {
    for (unsigned i = 0; i < TITLE_ROOT_BLOBS; ++i) title_root_blobs[i].count = 0;
    memset(title_root_vtable, 0, sizeof title_root_vtable);
}

static TitleRootBlob *title_blob(Cpu *cpu) {
    if (title_active_teb(cpu))
        for (unsigned i = 0; i < TITLE_ROOT_BLOBS; ++i)
            if (title_root_blobs[i].count && (u64)&title_root_blobs[i] == cpu->r[1])
                return &title_root_blobs[i];
    return NULL;
}

static void title_blob_query_import(Cpu *cpu) {
    static const u8 unknown[16] = {0,0,0,0,0,0,0,0,0xc0,0,0,0,0,0,0,0x46};
    static const u8 blob_id[16] = {8,0xfb,0xa5,0x8b,0x95,0x51,0xe2,0x40,0xac,0x58,0x0d,0x98,0x9c,0x3a,1,2};
    TitleRootBlob *blob = title_blob(cpu);
    u8 *out = title_guest_output(cpu->r[8], 8, 8);
    const u8 *iid = (const u8 *)cpu->r[2];
    cpu->r[0] = TITLE_HR_POINTER;
    if (!blob || !out) return;
    if (!title_access(cpu->r[2], 16, 0x40000000u, 0)) { st64(out, 0); return; }
    int matches = !memcmp(iid, unknown, sizeof unknown) || !memcmp(iid, blob_id, sizeof blob_id);
    st64(out, 0);
    cpu->r[0] = TITLE_HR_NOINTERFACE;
    if (matches && blob->count < UINT32_MAX) {
        ++blob->count;
        st64(out, (u64)blob);
        cpu->r[0] = 0;
    }
}

static void title_blob_addref_import(Cpu *cpu) {
    TitleRootBlob *blob = title_blob(cpu);
    if (blob && blob->count < UINT32_MAX) ++blob->count;
    cpu->r[0] = blob ? blob->count : 0;
}

static void title_blob_release_import(Cpu *cpu) {
    TitleRootBlob *blob = title_blob(cpu);
    cpu->r[0] = blob ? --blob->count : 0;
}

static void title_blob_pointer_import(Cpu *cpu) {
    const TitleRootBlob *blob = title_blob(cpu);
    cpu->r[0] = blob ? (u64)blob->data : 0;
}

static void title_blob_size_import(Cpu *cpu) {
    const TitleRootBlob *blob = title_blob(cpu);
    cpu->r[0] = blob ? blob->bytes : 0;
}

static TitleRootBlob *title_blob_storage(void) {
    if (!title_root_vtable[0]) {
        const u32 kinds[] = {
            TITLE_IMPORT_BLOB_QUERY, TITLE_IMPORT_BLOB_ADDREF, TITLE_IMPORT_BLOB_RELEASE,
            TITLE_IMPORT_BLOB_POINTER, TITLE_IMPORT_BLOB_SIZE,
        };
        u64 tokens[5];
        for (unsigned i = 0; i < 5; ++i)
            if (!(tokens[i] = title_root_token(kinds[i]))) return NULL;
        memcpy(title_root_vtable, tokens, sizeof tokens);
    }
    for (unsigned i = 0; i < TITLE_ROOT_BLOBS; ++i) {
        TitleRootBlob *blob = &title_root_blobs[i];
        if (blob->count) continue;
        blob->vtable = (u64)title_root_vtable;
        blob->bytes = 0;
        return blob;
    }
    return NULL;
}

static const u8 *title_root_range(u64 address, u32 count, u32 stride) {
    if (!count) return NULL;
    return address && title_access(address, count * stride, 0x40000000u, 0) ? (const u8 *)address : NULL;
}

static u32 title_root_serialize(const u8 *desc, u8 *data, u32 *length) {
    *length = 0;
    if (!desc) return TITLE_HR_INVALID;
    u32 version = ld32(desc), parameters = ld32(desc + 8), samplers = ld32(desc + 24);
    if (version != 1 && version != 2) return TITLE_HR_NOTIMPL;
    if (parameters > TITLE_ROOT_PARAMS || samplers > TITLE_ROOT_SAMPLERS) return TITLE_HR_INVALID;
    const u8 *params = title_root_range(ld64(desc + 16), parameters, 32);
    const u8 *sample = title_root_range(ld64(desc + 32), samplers, 52);
    if ((parameters && !params) || (samplers && !sample)) return TITLE_HR_INVALID;
    u32 body = 24 + 12 * parameters, ranges = 0, cost = 0;
    for (u32 i = 0; i < parameters; ++i) {
        const u8 *parameter = params + 32 * i;
        u32 kind = ld32(parameter), visibility = ld32(parameter + 24);
        if (kind > 4 || visibility > 7) return TITLE_HR_INVALID;
        u8 *entry = data + 24 + 12 * i;
        st32(entry, kind);
        st32(entry + 4, visibility);
        st32(entry + 8, body);
        if (kind == 0) {
            u32 count = ld32(parameter + 8), stride = version == 1 ? 20 : 24;
            if (!count || count > TITLE_ROOT_RANGES - ranges || body + 8 + count * stride > TITLE_ROOT_BYTES)
                return TITLE_HR_INVALID;
            const u8 *items = title_root_range(ld64(parameter + 16), count, stride);
            if (!items) return TITLE_HR_INVALID;
            int sampler_table = ld32(items) == 3;
            for (u32 j = 0; j < count; ++j) {
                u32 type = ld32(items + j * stride);
                if (type > 3 || (type == 3) != sampler_table || !ld32(items + j * stride + 4))
                    return TITLE_HR_INVALID;
            }
            st32(data + body, count);
            st32(data + body + 4, body + 8);
            memcpy(data + body + 8, items, count * stride);
            ranges += count;
            body += 8 + count * stride;
            ++cost;
        } else {
            u32 width = kind == 1 || version == 2 ? 12 : 8;
            if (body + width > TITLE_ROOT_BYTES) return TITLE_HR_INVALID;
            u32 added = kind == 1 ? ld32(parameter + 16) : 2;
            if (!added || added > 64 - cost) return TITLE_HR_INVALID;
            cost += added;
            memcpy(data + body, parameter + 8, width);
            body += width;
        }
        if (cost > 64) return TITLE_HR_INVALID;
    }
    if (samplers * 52 > TITLE_ROOT_BYTES - body) return TITLE_HR_INVALID;
    if (samplers) memcpy(data + body, sample, samplers * 52);
    st32(data, version);
    st32(data + 4, parameters);
    st32(data + 8, 24);
    st32(data + 12, samplers);
    st32(data + 16, body);
    st32(data + 20, ld32(desc + 40) & 0x00ffffffu);
    *length = body + samplers * 52;
    return 0;
}

static void title_serialize_root_signature_import(Cpu *cpu) {
    u8 *out = title_guest_output(cpu->r[2], 8, 8);
    u8 *error = cpu->r[8] ? title_guest_output(cpu->r[8], 8, 8) : NULL;
    cpu->r[0] = TITLE_HR_POINTER;
    if (!title_active_teb(cpu) || !out || (cpu->r[8] && (!error || error == out))) return;
    const u8 *desc = title_root_range(cpu->r[1], 1, 44);
    TitleRootBlob *blob = title_blob_storage();
    u32 length, status = blob ? title_root_serialize(desc, blob->data, &length) : TITLE_HR_NOMEM;
    st64(out, 0);
    if (error) st64(error, 0);
    if (!status) {
        blob->bytes = length;
        blob->count = 1;
        st64(out, (u64)blob);
    } else if (error && blob) {
        const char invalid[] = "Invalid or unsupported root signature description";
        memcpy(blob->data, invalid, sizeof invalid);
        blob->bytes = sizeof invalid;
        blob->count = 1;
        st64(error, (u64)blob);
    }
    cpu->r[0] = status;
}
