/* Bounded adaptation of BareMetalVI-iOS native/seh/dispatch.rs and
 * title.rs::arm64. The pinned project owns the frame walker and the lifted
 * frame restore. This adapter owns exception records and dispatch policy. */
enum {
    TITLE_SEH_MAX_DEPTH = 4, TITLE_SEH_MAX_FRAMES = 64,
    TITLE_SEH_NONCONTINUABLE = 1, TITLE_SEH_UNWINDING = 2,
    TITLE_SEH_EXIT_UNWIND = 4, TITLE_SEH_TARGET_UNWIND = 0x20,
    TITLE_SEH_EHANDLER = 1, TITLE_SEH_UHANDLER = 2,
    TITLE_SEH_CONTINUE = 0, TITLE_SEH_SEARCH = 1,
};
#define TITLE_SEH_INVALID_PARAMETER 0xc000000du
#define TITLE_SEH_NONCONTINUABLE_FAILURE 0xc0000025u
#define TITLE_SEH_INVALID_DISPOSITION 0xc0000026u
#define TITLE_SEH_UNWIND 0xc0000027u
#define TITLE_SEH_BAD_STACK 0xc0000028u
#define TITLE_SEH_INVALID_TARGET 0xc0000029u
#define TITLE_SEH_UNSUPPORTED 0xc00000bbu

typedef struct { _Alignas(16) u8 bytes[TITLE_CONTEXT_BYTES]; } TitleSehContext;
typedef struct {
    u32 code, flags;
    u64 linked, address;
    u32 count, padding;
    u64 information[15];
} TitleSehRecord;
typedef struct {
    u64 controlPC, base, entry, frame, target, context, handler, data, history;
    u32 scope, padding;
} TitleSehDispatcher;
_Static_assert(sizeof(TitleSehRecord) == 0x98 && sizeof(TitleSehDispatcher) == 0x50,
               "Win64 exception ABI");

typedef struct {
    TitleSehRecord record;
    TitleSehContext context, exceptionContext;
    TitleSehDispatcher dispatcher;
    u64 pointers[2];
} TitleSehGuest;

typedef struct {
    TitleFrameResult unwind;
    u64 base, entry;
    const RtImg *mapped;
} TitleSehFrame;

static _Thread_local TitleSehGuest title_seh_guest[TITLE_SEH_MAX_DEPTH];
static _Thread_local TitleSehContext title_seh_original[TITLE_SEH_MAX_DEPTH];
static _Thread_local unsigned title_seh_depth, title_seh_unwinding;

static void title_seh_reset(void) {
    memset(title_seh_guest, 0, sizeof title_seh_guest);
    memset(title_seh_original, 0, sizeof title_seh_original);
    title_seh_depth = title_seh_unwinding = 0;
}

static int title_seh_storage(u64 address, u32 width) {
    for (unsigned i = 0; i < title_seh_depth; ++i)
        if (title_in_storage(address, width, &title_seh_guest[i], sizeof title_seh_guest[i])) return 1;
    return 0;
}

static __attribute__((noreturn)) void title_seh_fail(u32 status) {
    title_boundary_stop(METALCITY_BOUNDARY_EXCEPTION, status);
    rt_trap("guest exception outside an active supervisor");
    __builtin_unreachable();
}

static int title_seh_stack(u64 pointer, u32 bytes) {
    return tl_lo && !(pointer % 8) && pointer >= (u64)tl_lo &&
           pointer < (u64)tl_hi && bytes <= (u64)tl_hi - pointer;
}

static int title_seh_capture(const Cpu *cpu, TitleSehContext *context) {
    if (!title_boundary_active || !title_active_teb(cpu) || rt_cur != cpu ||
        !title_seh_stack(cpu->r[4], 16)) return 0;
    u64 returnPC = ld64((const void *)cpu->r[4]);
    if (!title_guest_range(returnPC, 1, 0x20000000, 0x80000000)) return 0;
    title_context_from_call(cpu, returnPC, cpu->r[4], context->bytes);
    return 1;
}

static u64 title_seh_rsp(const TitleSehContext *context) {
    return ld64(context->bytes + TITLE_CONTEXT_GPR + 4 * sizeof(u64));
}

/* Find the runtime function at the call instruction for noninitial frames.
 * The native frame walker receives immutable .pdata/.xdata and guest stack. */
static int title_seh_step(TitleSehContext *context, int older, u32 kind, TitleSehFrame *frame) {
    *frame = (TitleSehFrame){0};
    u64 pc = ld64(context->bytes + TITLE_CONTEXT_RIP);
    u64 rsp = title_seh_rsp(context);
    if (!pc || !title_seh_stack(rsp, 8)) return 0;
    if (older) --pc;
    for (unsigned index = 0; index < images_n(); ++index) {
        const TitleImage *image = title_image_at(index);
        const RtImg *mapped = &images[index];
        u64 base = (u64)mapped->base;
        if (!image || pc < base || !in_section(image, pc - base, 1, 0x20000000, 0x80000000)) continue;
        u32 rva = (u32)(pc - base);
        frame->base = base;
        frame->mapped = mapped;
        size_t low = 0, high = image->runtimeTableCount;
        const u8 *table = image->bytes + image->runtimeTableRVA;
        while (low < high) {
            size_t middle = low + (high - low) / 2;
            const u8 *bytes = table + middle * 12;
            TitleRuntimeFunction function = {ld32(bytes), ld32(bytes + 4), ld32(bytes + 8)};
            if (rva < function.begin) { high = middle; continue; }
            if (rva >= function.end) { low = middle + 1; continue; }
            frame->entry = base + image->runtimeTableRVA + middle * 12;
            if (!metalcity_virtual_unwind(kind, image->bytes, (u32)image->size, rva, &function,
                                         (const u64 *)tl_lo, (u32)((tl_hi - tl_lo) / 8),
                                         context->bytes, &frame->unwind)) return 0;
            if (frame->unwind.handler) {
                u64 handler = frame->unwind.handler - (u64)image->bytes;
                u64 data = frame->unwind.handlerData - (u64)image->bytes;
                if (!in_section(image, handler, 1, 0x20000000, 0x80000000) ||
                    !in_section(image, data, 4, 0x40000000, 0xa0000000)) return 0;
                frame->unwind.handler = base + handler;
                frame->unwind.handlerData = base + data;
            }
            return title_seh_rsp(context) > rsp && title_seh_stack(title_seh_rsp(context), 8) &&
                   title_seh_stack(frame->unwind.frame, 8);
        }
        frame->unwind.frame = rsp;
        st64(context->bytes + TITLE_CONTEXT_RIP, ld64((const void *)rsp));
        st64(context->bytes + TITLE_CONTEXT_GPR + 4 * sizeof(u64), rsp + 8);
        return title_seh_stack(rsp + 8, 8);
    }
    return 0;
}

static u32 title_seh_call(Cpu *cpu, TitleSehGuest *guest, const TitleSehFrame *frame,
                          const TitleSehContext *context, const TitleSehContext *exception, u64 target) {
    u64 handler = frame->unwind.handler;
    if (!title_callback_available(cpu, handler) ||
        !title_boundary_stack_fits((u64)tl_lo, (u64)tl_hi, 1, cpu->r[4], 4)) {
        title_seh_fail(TITLE_SEH_UNSUPPORTED);
        return TITLE_SEH_SEARCH;
    }
    guest->context = *context;
    if (exception) guest->exceptionContext = *exception;
    guest->dispatcher = (TitleSehDispatcher){
        ld64(context->bytes + TITLE_CONTEXT_RIP), frame->base, frame->entry, frame->unwind.frame,
        target, (u64)&guest->context, handler, frame->unwind.handlerData, 0, 0, 0
    };
    u64 argumentsContext = (u64)(exception ? &guest->exceptionContext : &guest->context);
    const u64 args[] = {(u64)&guest->record, frame->unwind.frame,
                        argumentsContext, (u64)&guest->dispatcher};
    return (u32)rt_call_guest(handler, args, 4, 0, NULL);
}

static int title_seh_continue(Cpu *cpu, const TitleSehContext *before, const TitleSehContext *after) {
    if (title_seh_rsp(before) != title_seh_rsp(after) ||
        ld64(before->bytes + TITLE_CONTEXT_RIP) != ld64(after->bytes + TITLE_CONTEXT_RIP) ||
        memcmp(before->bytes + 0x30, after->bytes + 0x30, 0x18)) return 0;
    memcpy(cpu->r, after->bytes + TITLE_CONTEXT_GPR, sizeof cpu->r);
    memcpy(cpu->x, after->bytes + TITLE_CONTEXT_XMM, sizeof cpu->x);
    cpu->r[4] -= 8; /* The pinned import bridge pops the return slot. */
    return 1;
}

static void title_raise_exception_import(Cpu *cpu) {
    if (title_seh_depth >= TITLE_SEH_MAX_DEPTH || title_seh_unwinding) {
        title_seh_fail(TITLE_SEH_UNSUPPORTED);
        return;
    }
    unsigned depth = title_seh_depth;
    TitleSehContext *original = &title_seh_original[depth];
    u32 flags = (u32)cpu->r[2], count = (u32)cpu->r[8];
    if (flags & ~TITLE_SEH_NONCONTINUABLE || count > 15 ||
        (count && (cpu->r[9] % 8 || !title_access(cpu->r[9], count * 8, 0x40000000, 0x20000000))) ||
        !title_seh_capture(cpu, original)) {
        title_seh_fail(TITLE_SEH_INVALID_PARAMETER);
        return;
    }
    TitleSehGuest *guest = &title_seh_guest[depth];
    *guest = (TitleSehGuest){0};
    u32 code = (u32)cpu->r[1] & ~0x10000000u;
    guest->record = (TitleSehRecord){.code = code, .flags = flags, .count = count,
                                    .address = ld64(original->bytes + TITLE_CONTEXT_RIP)};
    if (count) memcpy(guest->record.information, (const void *)cpu->r[9], count * 8);
    const TitleSehRecord saved = guest->record;
    ++title_seh_depth;
    TitleSehContext next = *original;
    for (unsigned index = 0; index < TITLE_SEH_MAX_FRAMES; ++index) {
        if (!ld64(next.bytes + TITLE_CONTEXT_RIP)) break;
        TitleSehContext current = next;
        TitleSehFrame frame;
        if (!title_seh_step(&next, index != 0, TITLE_SEH_EHANDLER, &frame)) {
            title_seh_fail(TITLE_SEH_BAD_STACK);
            return;
        }
        if (!frame.unwind.handler) continue;
        u32 disposition = title_seh_call(cpu, guest, &frame, &current, original, 0);
        guest->record = saved;
        if (disposition == TITLE_SEH_SEARCH) continue;
        if (disposition != TITLE_SEH_CONTINUE) {
            title_seh_fail(TITLE_SEH_INVALID_DISPOSITION);
            return;
        }
        if (flags & TITLE_SEH_NONCONTINUABLE) {
            title_seh_fail(TITLE_SEH_NONCONTINUABLE_FAILURE);
            return;
        }
        if (!title_seh_continue(cpu, original, &guest->exceptionContext)) {
            title_seh_fail(TITLE_SEH_INVALID_TARGET);
            return;
        }
        --title_seh_depth;
        return;
    }
    /* A registered guest top-level filter may continue the original
     * instruction stream. Unhandled exceptions stop only this session. */
    if (title_unhandled_filter && title_callback_available(cpu, title_unhandled_filter) &&
        title_boundary_stack_fits((u64)tl_lo, (u64)tl_hi, 1, cpu->r[4], 1)) {
        guest->context = *original;
        guest->pointers[0] = (u64)&guest->record;
        guest->pointers[1] = (u64)&guest->context;
        if ((u32)rt_call_guest(title_unhandled_filter, (const u64[]){(u64)guest->pointers}, 1, 0, NULL) == UINT32_MAX) {
            if (flags & TITLE_SEH_NONCONTINUABLE) title_seh_fail(TITLE_SEH_NONCONTINUABLE_FAILURE);
            if (!title_seh_continue(cpu, original, &guest->context)) title_seh_fail(TITLE_SEH_INVALID_TARGET);
            --title_seh_depth;
            return;
        }
    }
    title_seh_fail(code);
}

static RtFrame *title_seh_live_frame(u64 rsp) {
    RtFrame *live = rt_frames;
    for (unsigned depth = 0; live && depth < TITLE_SEH_MAX_FRAMES; ++depth, live = live->prev)
        if (live->entry_rsp > rsp) return live;
    return NULL;
}

/* The generated direct-pad thunks also call rt_resume. Guard them at the
 * shared entry point, including calls that bypass the exception adapters. */
static void title_resume_guard(const u64 *gpr, u64 target) {
    if (!title_boundary_active || !title_seh_stack(gpr[4], 8))
        title_seh_fail(TITLE_SEH_BAD_STACK);
    if (title_seh_depth || title_seh_unwinding) title_seh_fail(TITLE_SEH_UNSUPPORTED);
    RtFrame *live = title_seh_live_frame(gpr[4]);
    if (!live || !title_seh_stack(live->entry_rsp, 8) ||
        !title_resume_point(live->title_owner, target))
        title_seh_fail(TITLE_SEH_INVALID_TARGET);
}

static int title_seh_target(const TitleSehFrame *frame, const TitleSehContext *current,
                            const TitleSehContext *next, u64 target) {
    if (!frame->entry || target < frame->base || target - frame->base >= frame->mapped->size) return 0;
    const RtEntry *entry = lookup(frame->mapped, (u32)(target - frame->base));
    if (!entry || !entry->pad) return 0;
    /* Match exactly the frame BareMetalVI's rt_resume would select.
     * The owner field set by the lifter preparation distinguishes padding
     * in another function and recursive activations of this function. */
    RtFrame *live = title_seh_live_frame(title_seh_rsp(current));
    return live && live->entry_rsp + 8 == title_seh_rsp(next) &&
           title_resume_point(live->title_owner, target);
}

static void title_seh_unwind(Cpu *cpu, int extended) {
    if (title_seh_depth > 1 || title_seh_unwinding) {
        title_seh_fail(TITLE_SEH_UNSUPPORTED);
        return;
    }
    u64 targetFrame = cpu->r[1], target = cpu->r[2], recordAddress = cpu->r[8], value = cpu->r[9];
    u64 contextAddress = 0, history = 0;
    if (extended &&
        (!title_win64_stack_argument(cpu, 4, (u64)tl_lo, (u64)tl_hi, &contextAddress) ||
         !title_win64_stack_argument(cpu, 5, (u64)tl_lo, (u64)tl_hi, &history) ||
         !title_guest_output(contextAddress, TITLE_CONTEXT_BYTES, 16) ||
         (history && !title_guest_output(history, 216, 8)))) {
        title_seh_fail(TITLE_SEH_INVALID_PARAMETER);
        return;
    }
    TitleSehContext original;
    if ((targetFrame && (!target || !title_seh_stack(targetFrame, 8))) ||
        !title_seh_capture(cpu, &original)) {
        title_seh_fail(TITLE_SEH_INVALID_TARGET);
        return;
    }
    TitleSehGuest *guest = &title_seh_guest[title_seh_depth];
    *guest = (TitleSehGuest){0};
    guest->record = (TitleSehRecord){.code = TITLE_SEH_UNWIND, .address = ld64(original.bytes + TITLE_CONTEXT_RIP)};
    if (recordAddress) {
        if (recordAddress % 8 || !title_access(recordAddress, sizeof guest->record, 0x40000000, 0x20000000)) {
            title_seh_fail(TITLE_SEH_INVALID_PARAMETER);
            return;
        }
        memcpy(&guest->record, (const void *)recordAddress, sizeof guest->record);
        if (guest->record.count > 15 || guest->record.linked || guest->record.code == 0x80000029u) {
            title_seh_fail(TITLE_SEH_UNSUPPORTED); /* Chained exception or STATUS_UNWIND_CONSOLIDATE. */
            return;
        }
    }
    if (title_seh_depth) original = title_seh_original[0];
    ++title_seh_depth;
    title_seh_unwinding = 1;
    guest->record.flags |= TITLE_SEH_UNWINDING | (targetFrame ? 0 : TITLE_SEH_EXIT_UNWIND);
    TitleSehRecord saved = guest->record;
    /* Validate the destination before any termination handler runs. */
    for (unsigned pass = 0; pass < 2; ++pass) {
        TitleSehContext next = original;
        for (unsigned index = 0; index < TITLE_SEH_MAX_FRAMES; ++index) {
            if (!ld64(next.bytes + TITLE_CONTEXT_RIP)) {
                if (!targetFrame) {
                    if (pass) title_seh_fail(TITLE_SEH_UNWIND);
                    break;
                }
                title_seh_fail(TITLE_SEH_INVALID_TARGET);
                return;
            }
            TitleSehContext current = next;
            TitleSehFrame frame;
            if (!title_seh_step(&next, index != 0, TITLE_SEH_UHANDLER, &frame)) {
                title_seh_fail(TITLE_SEH_BAD_STACK);
                return;
            }
            int reached = targetFrame && frame.unwind.frame == targetFrame;
            if ((targetFrame && frame.unwind.frame > targetFrame) ||
                (reached && !title_seh_target(&frame, &current, &next, target))) {
                title_seh_fail(TITLE_SEH_INVALID_TARGET);
                return;
            }
            if (pass && frame.unwind.handler) {
                guest->record.flags = saved.flags | (reached ? TITLE_SEH_TARGET_UNWIND : 0);
                if (title_seh_call(cpu, guest, &frame, &current, NULL, target) != TITLE_SEH_SEARCH) {
                    title_seh_fail(TITLE_SEH_INVALID_DISPOSITION);
                    return;
                }
                guest->record = saved;
            }
            if (!reached) {
                if (index + 1 == TITLE_SEH_MAX_FRAMES) title_seh_fail(TITLE_SEH_BAD_STACK);
                continue;
            }
            if (!pass) break;
            if (!title_seh_target(&frame, &current, &next, target)) {
                title_seh_fail(TITLE_SEH_INVALID_TARGET);
                return;
            }
            st64(current.bytes + TITLE_CONTEXT_GPR, value);
            st64(current.bytes + TITLE_CONTEXT_RIP, target);
            if (extended) {
                u8 *output = title_guest_output(contextAddress, TITLE_CONTEXT_BYTES, 16);
                if (!output) { title_seh_fail(TITLE_SEH_INVALID_PARAMETER); return; }
                memcpy(output, current.bytes, TITLE_CONTEXT_BYTES);
            }
            u64 gpr[16];
            X128 xmm[16];
            memcpy(gpr, current.bytes + TITLE_CONTEXT_GPR, sizeof gpr);
            memcpy(xmm, current.bytes + TITLE_CONTEXT_XMM, sizeof xmm);
            title_seh_reset(); /* rt_resume discards the dispatch's native frames. */
            rt_resume(gpr, xmm, target, 0);
        }
    }
    title_seh_fail(TITLE_SEH_INVALID_TARGET);
}

static void title_rtl_unwind_import(Cpu *cpu) { title_seh_unwind(cpu, 0); }
static void title_rtl_unwind_ex_import(Cpu *cpu) { title_seh_unwind(cpu, 1); }
