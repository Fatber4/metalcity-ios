#include "rt.h"
#include "AOTMultiModuleABI.h"
#include "aot_host_memory.h"

#define ABI 3u
#define GAME_BASE 0x10000000ull
#define ENGINE_BASE 0x20000000ull
#define STACK_BASE 0x30000000ull
#define STACK_SIZE 512u
#define STACK_ENTRY (STACK_BASE + STACK_SIZE - 0x48)
#define SAVE_SLOT (STACK_ENTRY - 8)
#define CALL_SLOT (SAVE_SLOT - 32 - 8)
#define SAVED_RBX 0x91fe223344556677ull

enum { INVALID = 1, BUSY, BAD_IMAGE, MISSING_MODULE, MISSING_EXPORT, BAD_ABI,
       BAD_ADDRESS, DUPLICATE, BAD_SIGNATURE, TRAP };
enum { NORMAL, OMIT_ENGINE, OMIT_EXPORT, WRONG_ABI, INVALID_TARGET, COLLISION,
       DUPLICATE_NAME, INVALID_RELOCATION, WRONG_SIGNATURE, INVALID_RANGE };

typedef struct {
    const char *name, *export_name;
    const u8 *template;
    u32 bytes, data, data_size, text, text_size, reloc, reloc_size, entry, iat;
    u64 preferred;
} Image;

#include "aot_multimodule_images.h"

typedef struct {
    const Image *image;
    const char *name, *export_name;
    u64 base;
    u8 *backing;
    const RtUnit *unit;
} Module;

extern const RtUnit game_rt_unit, engine_rt_unit;
extern const RtImageId game_rt_image_id, engine_rt_image_id;
static u8 game_memory[GAME_BYTES], engine_memory[ENGINE_BYTES], stack[STACK_SIZE];
static u8 busy;
static struct {
    Module modules[2];
    Module *active;
    MetalCityAOTMultiModuleReport *report;
    unsigned count, attempts;
    int32_t status;
} context;

_Static_assert(sizeof(Cpu) == 656, "Pinned Cpu layout");
_Static_assert(sizeof(MetalCityAOTMultiModuleReport) == 88, "Multi-module report layout");

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
static _Alignas(16) jmp_buf trap_target;
#endif

static int contains(u64 base, u64 size, u64 address, u64 length) {
    return length <= size && address >= base && address - base <= size - length;
}

void rt_trap(const char *reason) {
    (void)reason;
#ifdef _WIN32
    __builtin_trap(); /* Host differential tests run in a child process. */
#else
    _longjmp(trap_target, 1);
#endif
}

static unsigned lowercase(unsigned c) {
    return c >= 'A' && c <= 'Z' ? c + ('a' - 'A') : c;
}

static int name_matches(const char *a, const char *b, int fold) {
    while (*a || *b) {
        unsigned av = (u8)*a++, bv = (u8)*b++;
        if ((fold ? lowercase(av) : av) != (fold ? lowercase(bv) : bv)) return 0;
    }
    return 1;
}

static Module *lookup_module(const char *name) {
    for (unsigned index = 0; index < context.count; ++index)
        if (name_matches(context.modules[index].name, name, 1)) return &context.modules[index];
    return NULL;
}

static int32_t register_module(Module module, u32 abi) {
    if (abi != ABI) return BAD_ABI;
    if (context.count == 2 || lookup_module(module.name)) return DUPLICATE;
    if (!module.base || (module.base & 0xfff) || module.base > UINT64_MAX - module.image->bytes ||
        (module.base < STACK_BASE + STACK_SIZE && STACK_BASE < module.base + module.image->bytes))
        return BAD_ADDRESS;
    for (unsigned index = 0; index < context.count; ++index) {
        const Module *prior = &context.modules[index];
        if (module.base < prior->base + prior->image->bytes && prior->base < module.base + module.image->bytes)
            return BAD_ADDRESS;
    }
    context.modules[context.count++] = module;
    context.report->registered = context.count;
    *module.unit->img = (u8 *)(uintptr_t)module.base;
    return 0;
}

static int32_t relocate(const Module *module, int corrupt, u32 *count, int64_t *delta) {
    const Image *image = module->image;
    u8 *memory = module->backing;
    memcpy(memory, image->template, image->bytes);
    /* Each fixture has exactly one DIR64 and one ABSOLUTE padding entry. */
    if (image->reloc_size != 12 || !contains(0, image->bytes, image->reloc, 12)) return BAD_IMAGE;
    const u8 *block = memory + image->reloc;
    const u32 page = ld32(block), block_size = ld32(block + 4);
    const u32 record = corrupt ? 0xaff8 : ld16(block + 8);
    const u64 rva = (u64)page + (record & 0xfff);
    const u64 distance = module->base < image->preferred ? image->preferred - module->base : module->base - image->preferred;
    if ((page & 0xfff) || block_size != 12 || ld16(block + 10) != 0 ||
        (record >> 12) != 10 || (rva & 7) || !contains(image->data, image->data_size, rva, 8) ||
        !contains(0, image->bytes, rva, 8) || !distance || distance > INT64_MAX) return BAD_IMAGE;
    const u64 original = ld64(memory + rva);
    if (!contains(image->preferred + image->data, image->data_size, original, 4)) return BAD_IMAGE;
    st64(memory + rva, module->base + (original - image->preferred));
    *count = 1;
    *delta = module->base < image->preferred ? -(int64_t)distance : (int64_t)distance;
    return 0;
}

u32 metalcity_multi_load32(u8 *value) {
    const Module *module = context.active;
    u64 address = (uintptr_t)value;
    if (!contains(module->base + module->image->data, module->image->data_size, address, 4))
        rt_trap("read outside active module data");
    if (module->image == &engine_image) ++context.report->engineReads;
    return ld32(module->backing + (address - module->base));
}

u64 metalcity_multi_load64(u8 *value) {
    const Module *module = context.active;
    u64 address = (uintptr_t)value;
    if (module->image == &game_image && address == SAVE_SLOT) return ld64(stack + (address - STACK_BASE));
    if ((module->image == &game_image && address == module->base + module->image->iat) ||
        contains(module->base + module->image->data, module->image->data_size, address, 8))
        return ld64(module->backing + (address - module->base));
    rt_trap("read outside module data, IAT or save slot");
    return 0;
}

void metalcity_multi_store64(u8 *value, u64 word) {
    u64 address = (uintptr_t)value;
    if (context.active->image != &game_image || (address != CALL_SLOT && address != SAVE_SLOT))
        rt_trap("write outside caller stack slots");
    st64(stack + (address - STACK_BASE), word);
}

static RtFn entry(const Module *module, u64 address) {
    if (!contains(module->base + module->image->text, module->image->text_size, address, 1) ||
        address - module->base != module->image->entry || *module->unit->n != 1) return NULL;
    const RtEntry *item = module->unit->tab;
    return !item->pad && item->rva == module->image->entry ? item->fn : NULL;
}

void rt_dispatch(Cpu *cpu, u64 address) {
    Module *caller = context.active;
    MetalCityAOTMultiModuleReport *report = context.report;
    u64 return_address = ld64(stack + (CALL_SLOT - STACK_BASE));
    if (caller->image != &game_image || cpu->r[4] != CALL_SLOT || context.attempts >= 2 ||
        return_address != caller->base + game_return_rvas[context.attempts] ||
        !contains(caller->base + caller->image->text, caller->image->text_size, return_address, 1))
        rt_trap("invalid cross-module call frame");
    ++context.attempts;
    Module *callee = lookup_module(game_import_module);
    RtFn function = callee && address == report->exportAddress ? entry(callee, address) : NULL;
    if (!function) {
        context.status = BAD_ADDRESS;
        cpu->r[4] += 8;
        return;
    }
    ++report->calls;
    u64 nonvolatile = cpu->r[3];
    context.active = callee;
    function(cpu); /* Genuine lifted DLL function with the same Win64 Cpu. */
    context.active = caller;
    if (cpu->r[4] != CALL_SLOT + 8 || cpu->r[3] != nonvolatile || cpu->r[0] > UINT32_MAX ||
        ld64(stack + (CALL_SLOT - STACK_BASE)) != return_address) rt_trap("invalid cross-module return");
    ++report->returns;
    if (report->returns == 1) report->firstReturn = (u32)cpu->r[0];
    else report->secondReturn = (u32)cpu->r[0];
}

EXPORT u32 metalcity_aot_multimodule_version(void) { return ABI; }

EXPORT int32_t metalcity_aot_multimodule_run(u32 seed, u32 mode, MetalCityAOTMultiModuleReport *report) {
    if (!report || mode > INVALID_RANGE) return INVALID;
    if (__atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return BUSY;
    memset(report, 0, sizeof *report);
    memset(&context, 0, sizeof context);
    context.report = report;
    report->gameBytes = sizeof game_memory;
    report->engineBytes = sizeof engine_memory;
    report->runtimeBytes = sizeof context + 2 * (sizeof(Image) + sizeof(RtUnit) + sizeof(RtImageId)) +
                           sizeof game_return_rvas;
    Module game = {&game_image, game_image.name, game_image.export_name, GAME_BASE, game_memory, &game_rt_unit};
    Module engine = {&engine_image, engine_image.name, engine_image.export_name, ENGINE_BASE, engine_memory, &engine_rt_unit};
    int32_t status = BAD_IMAGE;
    if (game_rt_image_id.size_of_image != sizeof game_memory ||
        engine_rt_image_id.size_of_image != sizeof engine_memory) goto cleanup;
    if (mode == COLLISION) engine.base = game.base;
    if (mode == INVALID_RANGE) engine.base = UINT64_MAX & ~0xfffull;
    if (mode == DUPLICATE_NAME) engine.name = "GAME.EXE";
    if (mode == OMIT_EXPORT) engine.export_name = "unexpected_export";
    status = register_module(game, ABI);
    if (status) goto cleanup;
    report->gameBase = game.base;
    if (mode != OMIT_ENGINE) {
        status = register_module(engine, mode == WRONG_ABI ? ABI - 1 : ABI);
        if (status) goto cleanup;
        report->engineBase = engine.base;
        status = relocate(&engine, mode == INVALID_RELOCATION, &report->engineRelocations, &report->engineDelta);
        if (status) goto cleanup;
    }
    status = relocate(&game, 0, &report->gameRelocations, &report->gameDelta);
    if (status) goto cleanup;
    Module *dependency = lookup_module(game_import_module);
    if (!dependency) { status = MISSING_MODULE; goto cleanup; }
    if (!name_matches(dependency->export_name, game_import_name, 0)) { status = MISSING_EXPORT; goto cleanup; }
    if (mode == WRONG_SIGNATURE) { status = BAD_SIGNATURE; goto cleanup; }
    report->exportAddress = dependency->base + dependency->image->entry;
    if (!entry(dependency, report->exportAddress)) { status = BAD_ADDRESS; goto cleanup; }
    st64(game_memory + game_image.iat, report->exportAddress + (mode == INVALID_TARGET));
    context.active = &context.modules[0];
    RtFn execute = entry(context.active, game.base + game.image->entry);
    if (!execute) { status = BAD_ADDRESS; goto cleanup; }

    Cpu cpu = {0};
    cpu.r[1] = seed;
    cpu.r[3] = SAVED_RBX;
    cpu.r[4] = STACK_ENTRY;
    memset(stack, 0, sizeof stack);
#ifndef _WIN32
    if (_setjmp(trap_target)) { status = TRAP; goto cleanup; }
#endif
    execute(&cpu);
    status = context.status;
    if (!status && (cpu.r[3] != SAVED_RBX || cpu.r[4] != STACK_ENTRY + 8 || cpu.r[0] > UINT32_MAX ||
                    report->calls != 2 || report->returns != 2 || report->engineReads != 2))
        status = TRAP;
    if (!status) report->output = (u32)cpu.r[0];
cleanup:
    *game_rt_unit.img = NULL;
    *engine_rt_unit.img = NULL;
    context.active = NULL;
    context.report = NULL;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return status;
}
