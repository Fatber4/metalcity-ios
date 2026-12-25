#ifdef _WIN32
/* The COFF differential-check DLL uses /nodefaultlib and no C runtime. */
void *memcpy(void *dst, const void *src, size_t count) {
    volatile u8 *out = dst;
    const volatile u8 *in = src;
    for (size_t i = 0; i < count; ++i) out[i] = in[i];
    return dst;
}

void *memset(void *dst, int value, size_t count) {
    volatile u8 *out = dst;
    for (size_t i = 0; i < count; ++i) out[i] = (u8)value;
    return dst;
}
#endif
