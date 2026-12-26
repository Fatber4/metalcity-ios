#include "rt.h"
#include "guest_ssd_image.h"
#include "guest_ssd_service.h"
#include "aot_host_memory.h"

#ifdef _WIN32
#define EXPORT __declspec(dllexport)
#else
#define EXPORT __attribute__((visibility("default")))
static _Alignas(16) jmp_buf trap_target;
#endif

extern const RtImageId rt_image_id;
static _Alignas(16) u8 image[SSD_IMAGE_BYTES], stack[512];
static McSSD services;
static u8 busy, token;

#define ENTRY_SP (512u - 0x48u)
#define IMPORT_SP (ENTRY_SP - 80u)

void rt_trap(const char *reason) {
    (void)reason;
#ifdef _WIN32
    __builtin_trap();
#else
    _longjmp(trap_target, 1);
#endif
}

static int aligned_slot(uintptr_t address) {
    return address >= (uintptr_t)stack + ENTRY_SP - 40 &&
           address <= (uintptr_t)stack + ENTRY_SP && !(address & 7);
}

u64 system_load64(u8 *p) {
    uintptr_t address = (uintptr_t)p;
    if (address != (uintptr_t)image + SSD_IAT_RVA && !aligned_slot(address))
        rt_trap("invalid guest load");
    return ld64(p);
}

void system_store64(u8 *p, u64 value) {
    uintptr_t address = (uintptr_t)p;
    if (address != (uintptr_t)stack + IMPORT_SP && !aligned_slot(address))
        rt_trap("invalid guest store");
    st64(p, value);
}

void rt_dispatch(Cpu *cpu, u64 address) {
    uintptr_t slot = (uintptr_t)stack + IMPORT_SP;
    u64 text = (uintptr_t)image + SSD_TEXT_RVA;
    u64 resume = ld64((u8 *)slot);
    uint32_t call_limit = services.stream ? 100000000 : 128;
    if (address != (uintptr_t)&token || cpu->r[4] != slot || services.report->calls >= call_limit ||
        resume < text || resume - text >= SSD_TEXT_BYTES) rt_trap("invalid guest file import");
    cpu->r[0] = mc_ssd_call(&services, cpu->r[1], cpu->r[2], cpu->r[8], cpu->r[9]);
    cpu->r[4] += 8;
}

EXPORT u32 metalcity_guest_ssd_version(void) { return 1; }

static int32_t run(const MetalCitySSDHost *host, u32 blocks, MetalCitySSDReport *report,
                   const MetalCityStreamConfig *config, MetalCityStreamReport *stream) {
    if (!report || !host || !host->open || !host->validate || !host->read || !host->close ||
        !host->now || !blocks || blocks > MC_SSD_MAX_BLOCKS) return 1;
    if (__atomic_test_and_set(&busy, __ATOMIC_ACQUIRE)) return 2;
    memset(report, 0, sizeof *report);
    memset(&services, 0, sizeof services);
    memset(stack, 0, sizeof stack);
    memcpy(image, ssd_pe_image, sizeof image);
    services.host = host;
    services.report = report;
    services.blocks = blocks;
    services.config = config;
    services.stream = stream;
    services.random = config ? config->seed : 0;
    report->temporaryBytes = MC_STREAM_MAX_READ;
    report->guestResult = UINT32_MAX;
    const uint64_t start = host->now(host->context);
    services.start = start;
    if (rt_image_id.size_of_image != sizeof image || rt_table_n != 1 ||
        rt_table[0].rva != SSD_ENTRY_RVA || rt_table[0].pad) goto cleanup;
    IMG = image;
    st64(image + SSD_IAT_RVA, (uintptr_t)&token);
    Cpu cpu = {0};
    cpu.r[4] = (uintptr_t)stack + ENTRY_SP;
#ifndef _WIN32
    if (_setjmp(trap_target)) goto cleanup;
#endif
    rt_table[0].fn(&cpu);
    if (cpu.r[4] == (uintptr_t)stack + ENTRY_SP + 8) report->guestResult = (u32)cpu.r[0];
cleanup:
    report->elapsedNs = host->now(host->context) - start;
    mc_ssd_finish(&services);
    memset(&services, 0, sizeof services);
    IMG = NULL;
    __atomic_clear(&busy, __ATOMIC_RELEASE);
    return report->guestResult || report->terminalStatus || report->cleanupStatus ? 3 : 0;
}

EXPORT int32_t metalcity_guest_ssd_run(const MetalCitySSDHost *host, u32 blocks, MetalCitySSDReport *report) {
    return run(host, blocks, report, NULL, NULL);
}

EXPORT int32_t metalcity_guest_ssd_stream(const MetalCitySSDHost *host, const MetalCityStreamConfig *config,
                                         MetalCityStreamReport *report) {
    if (!report || !config || config->maxBytes > (UINT64_C(256) << 20) ||
        config->readBytes < 256 || config->readBytes > MC_STREAM_MAX_READ ||
        config->readBytes % 4 || config->maxBytes < config->readBytes * 12 ||
        !config->durationNs || config->durationNs > UINT64_C(60000000000)) return 1;
    memset(report, 0, sizeof *report);
    return run(host, config->cacheBlocks, &report->io, config, report);
}
