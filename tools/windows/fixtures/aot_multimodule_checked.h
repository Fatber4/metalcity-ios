#include "rt.h"

u32 metalcity_multi_load32(u8 *);
u64 metalcity_multi_load64(u8 *);
void metalcity_multi_store64(u8 *, u64);

/* Preserve the upstream H(va) convention using integer arithmetic. The
   resulting guest address is translated to backing memory by the bridge. */
#undef H
#undef sld32
#undef sld64
#undef ld64
#undef st64
#define H(va) ((u8 *)(uintptr_t)((uintptr_t)IMG + ((va) - IMAGE_BASE)))
#define sld32 metalcity_multi_load32
#define sld64 metalcity_multi_load64
#define ld64 metalcity_multi_load64
#define st64 metalcity_multi_store64
