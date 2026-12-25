/* The same typed provider is used by native Windows and the iOS host thunk. */
typedef __UINT32_TYPE__ uint32_t;

uint32_t metalcity_host_transform(uint32_t value) {
    return value * 5u + 17u;
}
