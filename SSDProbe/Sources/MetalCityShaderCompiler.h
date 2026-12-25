#ifndef METALCITY_SHADER_COMPILER_H
#define METALCITY_SHADER_COMPILER_H

#include <stddef.h>
#include <stdint.h>

typedef struct MetalCityShaderBuffer {
    uint8_t *bytes;
    size_t length;
    size_t capacity;
} MetalCityShaderBuffer;

enum MetalCityShaderStatus {
    METALCITY_SHADER_OK = 0,
    METALCITY_SHADER_INVALID_ARGUMENT = 1,
    METALCITY_SHADER_INVALID_INPUT = 2,
    METALCITY_SHADER_TRANSLATION_FAILED = 3,
    METALCITY_SHADER_PANIC_CAUGHT = 4,
    METALCITY_SHADER_STRUCTURE_FAILED = 5,
    METALCITY_SHADER_RESOURCE_FAILED = 6,
    METALCITY_SHADER_IO_FAILED = 7,
    METALCITY_SHADER_EMISSION_FAILED = 8,
    METALCITY_SHADER_CONTAINER_FAILED = 9
};

/// Input must be little-endian GFX10 instruction words, not an Xbox game
/// container. This first adapter describes a compute stage with root constants.
/// On success, output owns Rust memory and must be released exactly once.
int32_t metalcity_translate_gfx10_compute(
    const uint8_t *input,
    size_t input_length,
    uint32_t user_sgprs,
    uint32_t rsrc2,
    uint32_t thread_count_x,
    uint8_t wave64,
    MetalCityShaderBuffer *output,
    char *error_message,
    size_t error_capacity);

void metalcity_shader_buffer_release(MetalCityShaderBuffer *buffer);

#endif
