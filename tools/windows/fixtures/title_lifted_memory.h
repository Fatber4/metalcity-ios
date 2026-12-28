#pragma once

enum {
    TITLE_MEMORY_READ = 1,
    TITLE_MEMORY_WRITE = 2,
    TITLE_MEMORY_READ_WRITE = 3
};

void title_validate_lifted_memory(u64 address, size_t width, unsigned access,
                                  unsigned alignment, unsigned unit, unsigned line);

#define TITLE_POINTER(pointer, width, access, alignment) __extension__({ \
    __auto_type title_address_ = (pointer); \
    title_validate_lifted_memory((u64)title_address_, (width), (access), (alignment), \
                                 TITLE_LIFTED_UNIT, __LINE__); \
    title_address_; \
})

#define TITLE_COPY_IN(out, in, width) \
    memcpy((out), TITLE_POINTER(in, width, TITLE_MEMORY_READ, 1), (width))
#define TITLE_COPY_OUT(out, in, width) \
    memcpy(TITLE_POINTER(out, width, TITLE_MEMORY_WRITE, 1), (in), (width))
#define TITLE_ZERO_CACHE_LINE(out) \
    memset(TITLE_POINTER((u8 *)(out), 64, TITLE_MEMORY_WRITE, 1), 0, 64)
