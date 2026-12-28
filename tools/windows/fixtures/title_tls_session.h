/* Per-thread static TLS storage for the bounded runtime. Layout follows
 * BareMetalVI-iOS native/teb.rs. The session owns all allocations. */
enum { TITLE_TLS_LIMIT = 32, TITLE_TLS_BUDGET = 1048576, TITLE_TLS_TEB_VECTOR = 0x58 };

typedef struct {
    const u8 *initial;
    u32 initialBytes, zeroBytes, alignment;
} TitleTlsTemplate;

typedef struct {
    u8 *allocations[TITLE_TLS_LIMIT];
    u64 vector[TITLE_TLS_LIMIT];
    u32 lengths[TITLE_TLS_LIMIT];
    unsigned count;
} TitleTlsThread;

static void title_tls_release(TitleTlsThread *thread, u8 *teb) {
    st64(teb + TITLE_TLS_TEB_VECTOR, 0);
    for (unsigned i = 0; i < thread->count; ++i) free(thread->allocations[i]);
    memset(thread, 0, sizeof *thread);
}

static int title_tls_install(TitleTlsThread *thread, u8 *teb,
                             const TitleTlsTemplate *templates, unsigned count) {
    if (thread->count || !count || count > TITLE_TLS_LIMIT) return 0;
    size_t reserved = 0;
    for (unsigned i = 0; i < count; ++i) {
        const TitleTlsTemplate *item = &templates[i];
        u64 bytes = (u64)item->initialBytes + item->zeroBytes;
        if (!item->alignment || item->alignment > 4096 || (item->alignment & (item->alignment - 1)) ||
            (item->initialBytes && !title_access((u64)item->initial, item->initialBytes, 0x40000000u, 0)))
            goto fail;
        size_t padding = item->alignment - 1;
        if (bytes == 0) bytes = 1;
        if (padding + bytes > TITLE_TLS_BUDGET - reserved) goto fail;
        reserved += (size_t)bytes + padding;
        u8 *allocation = calloc(1, (size_t)bytes + padding);
        if (!allocation) goto fail;
        u8 *block = (u8 *)(((uintptr_t)allocation + padding) & ~(uintptr_t)padding);
        if (item->initialBytes) memcpy(block, item->initial, item->initialBytes);
        thread->allocations[i] = allocation;
        thread->vector[i] = (u64)block;
        thread->lengths[i] = (u32)bytes;
        ++thread->count;
    }
    st64(teb + TITLE_TLS_TEB_VECTOR, (u64)thread->vector);
    return 1;
fail:
    title_tls_release(thread, teb);
    return 0;
}

static int title_tls_access(const TitleTlsThread *thread, u64 address, u32 width,
                            u32 required, u32 forbidden) {
    if (!(required & ~0x40000000u) && !(forbidden & 0x40000000u) &&
        title_in_storage(address, width, thread->vector, thread->count * sizeof(u64))) return 1;
    if ((required & ~0xc0000000u) || (forbidden & 0xc0000000u)) return 0;
    for (unsigned i = 0; i < thread->count; ++i) {
        u64 base = thread->vector[i];
        if (address >= base && address - base < thread->lengths[i] &&
            width <= thread->lengths[i] - (address - base)) return 1;
    }
    return 0;
}
