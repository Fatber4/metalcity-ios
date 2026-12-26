#ifndef METALCITY_XBOX_CLOCK_ABI_H
#define METALCITY_XBOX_CLOCK_ABI_H
#include <stdint.h>

typedef uint64_t (*MetalCityXboxClockNow)(void);
typedef struct {
    uint64_t frequency, counterFirst, counterLast, tickFirst, tickLast;
    uint32_t calls, rejectedPointers, rejectedImports, guestResult;
} MetalCityXboxClockReport;
#endif
