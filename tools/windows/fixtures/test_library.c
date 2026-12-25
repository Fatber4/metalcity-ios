/* The freestanding fixture uses Clang's target-specific fixed-width type. */
typedef __INT32_TYPE__ int32_t;
_Static_assert(sizeof(int32_t) == 4, "Expected a 32-bit type");

/* The diagnostic calls this function only with representable sums. */
__attribute__((visibility("default")))
int32_t metalcity_test_add(int32_t a, int32_t b) {
    return a + b;
}
