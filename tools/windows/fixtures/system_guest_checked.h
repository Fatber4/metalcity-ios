#include "rt.h"
u64 system_load64(u8 *);
void system_store64(u8 *, u64);
#undef sld64
#undef ld64
#undef st64
#define sld64 system_load64
#define ld64 system_load64
#define st64 system_store64
