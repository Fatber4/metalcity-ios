/* Included in the pinned RT_MULTI translation unit to clean up its private,
 * append-only tables after this exclusive synthetic session. */
#include "UpstreamRuntimeABI.h"

typedef struct {
    const char *name, *export_name;
    const u8 *template;
    u32 bytes, data, data_size, text, text_size, reloc, reloc_size, entry, iat;
    u64 preferred;
} Image;
#include "upstream_images.h"

extern const RtUnit game_rt_unit, engine_rt_unit;
static _Alignas(16) u8 game_backing[GAME_BYTES], engine_backing[ENGINE_BYTES];
static _Alignas(16) u8 stacks[2][8192], tebs[2][128];
static u8 busy;
static unsigned unresolved, import_checks;

static int range(u64 offset, u64 size, u64 width) {
    return width <= size && offset <= size - width;
}

static int relocate_image(const Image *image, u8 *bytes, u64 base, u32 *applied) {
    if (base > UINT64_MAX - image->bytes || !range(image->reloc, image->bytes, image->reloc_size))
        return 0;
    for (u32 cursor = 0; cursor < image->reloc_size;) {
        u32 remain = image->reloc_size - cursor;
        if (remain < 8) return 0;
        const u8 *block = bytes + image->reloc + cursor;
        u32 page = ld32(block), length = ld32(block + 4);
        if ((page & 0xfff) || length < 8 || length > remain || (length & 3)) return 0;
        for (u32 i = 8; i < length; i += 2) {
            u32 record = ld16(block + i);
            if (!(record >> 12)) continue;
            u64 rva = (u64)page + (record & 0xfff);
            if ((record >> 12) != 10 || !range(rva - image->data, image->data_size, 8) ||
                !range(rva, image->bytes, 8)) return 0;
            u64 target = ld64(bytes + rva) - image->preferred;
            if (!range(target, image->bytes, 1)) return 0;
            st64(bytes + rva, base + target);
            ++*applied;
        }
        cursor += length;
    }
    return 1;
}

static int add_image(const Image *image, u8 *base, const RtUnit *unit) {
    u64 address = (u64)base;
    if (!address || address > UINT64_MAX - image->bytes || !range(image->text, image->bytes, image->text_size) ||
        !range(image->data, image->bytes, image->data_size) || *unit->n != 1 ||
        unit->tab[0].rva != image->entry || unit->tab[0].pad ||
        !range(image->entry - (u64)image->text, image->text_size, 1)) return 0;
    for (unsigned i = 0; i < images_n(); ++i)
        if (address < (u64)images[i].base + images[i].size && (u64)images[i].base < address + image->bytes)
            return 0;
    rt_image_add(base, image->bytes, unit);
    return 1;
}

static void reject_target(Cpu *cpu, u64 target) {
    (void)target;
    ++unresolved;
    cpu->r[0] = UINT64_MAX;
}

/* Upstream's exact raw-Cpu callback ABI permits an explicit Win64 signature
 * and range check without calling a host function via an incompatible type. */
static void synthetic_import(Cpu *cpu) {
    u64 pointer = cpu->r[2];
    if (!range(pointer - (u64)engine_backing, sizeof engine_backing, 4) ||
        !range(pointer - (u64)engine_backing - engine_image.data, engine_image.data_size, 4)) {
        cpu->r[0] = UINT64_MAX;
        return;
    }
    const char *before = rt_current_import();
    u64 gs = cpu->gs_base;
    if (gs != (u64)tebs[0] && gs != (u64)tebs[1]) { cpu->r[0] = UINT64_MAX; return; }
    if (!range(cpu->r[4] - (u64)tl_lo, (u64)(tl_hi - tl_lo), 8)) { cpu->r[0] = UINT64_MAX; return; }
    u64 argument = (u32)cpu->r[1];
    u64 nested = rt_call_guest((u64)engine_backing + engine_image.entry, &argument, 1, 0, NULL);
    if (before && rt_current_import() == before && cpu->gs_base == gs && tl_gs == (u8 *)gs)
        ++import_checks;
    cpu->r[0] = (u32)(nested + ld32((u8 *)pointer) + ld32((u8 *)gs + 0x60));
}

static void clear_session(void) {
    /* No other callers can reach these hidden tables. No guest runs during cleanup. */
    for (unsigned i = 0; i < n_images; ++i) free(images[i].hash);
    for (unsigned i = 0; i < n_imps; ++i) free((void *)imps[i].name);
    memset(images, 0, sizeof images);
    memset(imps, 0, sizeof imps);
    n_images = n_imps = n_seen = 0;
    *game_rt_unit.img = *engine_rt_unit.img = NULL;
    rt_set_fallback(NULL);
    rt_thread_init(NULL, NULL, NULL);
    memset(stacks, 0, sizeof stacks);
    memset(tebs, 0, sizeof tebs);
    memset(game_backing, 0, sizeof game_backing);
    memset(engine_backing, 0, sizeof engine_backing);
}

static int relocation_rejections(void) {
    Image synthetic = game_image;
    u8 *block = game_backing + synthetic.reloc;
    u32 count = 0;
    u16 original = ld16(block + 8);
    synthetic.reloc_size = 11;
    int ok = !relocate_image(&synthetic, game_backing, synthetic.preferred, &count);
    synthetic.reloc_size = game_image.reloc_size;
    st16(block + 8, (original & 0xfff) | 0x3000);
    ok &= !relocate_image(&synthetic, game_backing, synthetic.preferred, &count);
    st16(block + 8, original);
    ok &= !relocate_image(&synthetic, game_backing, UINT64_MAX - 1, &count);
    st32(block, 0xfffff000);
    ok &= !relocate_image(&synthetic, game_backing, synthetic.preferred, &count);
    memcpy(game_backing, game_image.template, sizeof game_backing);
    return ok && !count;
}

u32 metalcity_upstream_runtime_version(void) { return 1; }

int32_t metalcity_upstream_runtime_run(MetalCityUpstreamReport *report) {
    if (!report || __atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 1;
    memset(report, 0, sizeof *report);
    unresolved = import_checks = 0;
    memcpy(game_backing, game_image.template, sizeof game_backing);
    memcpy(engine_backing, engine_image.template, sizeof engine_backing);
    if (relocation_rejections()) report->checks |= 16;
    u32 preferred = 0;
    if (relocate_image(&game_image, game_backing, game_image.preferred, &preferred) && preferred == 1 &&
        !memcmp(game_backing, game_image.template, sizeof game_backing)) report->checks |= 1;
    if (!relocate_image(&game_image, game_backing, (u64)game_backing, &report->relocations) ||
        !relocate_image(&engine_image, engine_backing, (u64)engine_backing, &report->relocations)) goto done;
    if (!add_image(&game_image, game_backing, &game_rt_unit) ||
        !add_image(&engine_image, engine_backing, &engine_rt_unit)) goto done;
    report->gameBase = (u64)game_backing;
    report->engineBase = (u64)engine_backing;
    report->gameBytes = sizeof game_backing;
    report->engineBytes = sizeof engine_backing;
    report->registered = images_n();
    if (!add_image(&game_image, game_backing, &game_rt_unit) &&
        !add_image(&game_image, (u8 *)(UINT64_MAX - 3), &game_rt_unit)) report->checks |= 2;
    if (!range(game_image.iat, game_image.bytes, 8)) goto done;
    st64(game_backing + game_image.iat, (u64)engine_backing + engine_image.entry);
    RtImport callback = {.name = "metalcity.synthetic.u32_pointer", .raw = synthetic_import};
    u64 binding = rt_import_bind(&callback);
    report->imports = 1 + n_imps;
    rt_set_fallback(reject_target);
    const u64 data_pointer = (u64)engine_backing + engine_image.data + 8;
    if (!range(engine_image.data + 8, engine_image.bytes, 4)) goto done;
    for (unsigned i = 0; i < 2; ++i) {
        rt_thread_init(tebs[i], stacks[i], stacks[i] + sizeof stacks[i]);
        st32(tebs[i] + 0x60, 10 + i);
        u64 seed = 7 + i;
        report->outputs[i] = (u32)rt_call_guest((u64)game_backing + game_image.entry, &seed, 1, 0, NULL);
        report->expected[i] = 10 * (u32)seed + 97;
        u64 args[] = {seed, data_pointer};
        if (rt_call_guest(binding, args, 2, 0, NULL) != 3 * seed + 44 + i || rt_current_import()) goto done;
        args[1] = 1;
        if (rt_call_guest(binding, args, 2, 0, NULL) != UINT64_MAX) goto done;
    }
    if (import_checks == 2 && ld32(tebs[0] + 0x60) == 10 && ld32(tebs[1] + 0x60) == 11)
        report->checks |= 4;
    Cpu cpu = {0};
    rt_dispatch(&cpu, (u64)game_backing + game_image.data);
    rt_dispatch(&cpu, 1);
    if (unresolved == 2 && cpu.r[0] == UINT64_MAX) report->checks |= 8;
done:
    clear_session();
    report->liveAllocations = n_images + n_imps;
    report->liveHandles = 0; /* The fixture acquires no file or guest kernel handles. */
    int ok = report->checks == 31 && report->registered == 2 && report->relocations == 2 &&
             report->imports == 2 && report->outputs[0] == report->expected[0] &&
             report->outputs[1] == report->expected[1] && !report->liveAllocations;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return ok ? 0 : 2;
}
