#include "rt.h"

u32 metalcity_checked_sld32(const u8 *);
u64 metalcity_checked_sld64(const u8 *);
void metalcity_checked_st64(u8 *, u64);

#undef sld32
#undef sld64
#undef st64
#define sld32 metalcity_checked_sld32
#define sld64 metalcity_checked_sld64
#define st64 metalcity_checked_st64
