#ifndef METALCITY_METAL_SHADER_CONVERTER_BRIDGE_H
#define METALCITY_METAL_SHADER_CONVERTER_BRIDGE_H

#import <Metal/Metal.h>

NS_ASSUME_NONNULL_BEGIN

/// Owns the converter's Metal library bytes until Metal has loaded them.
@interface MCConvertedShader : NSObject
@property(nonatomic, readonly) NSUInteger byteCount;
@property(nonatomic, readonly) NSUInteger constantOffset;
@property(nonatomic, readonly) NSUInteger pageTableOffset;
@property(nonatomic, readonly) NSString *entryPoint;
@end

NSString * _Nullable metalcity_msc_version(void);
MCConvertedShader * _Nullable metalcity_msc_convert(
    const void *bytes, size_t count, NSError * _Nullable * _Nullable error);
id<MTLLibrary> _Nullable metalcity_msc_load(
    MCConvertedShader *shader, id<MTLDevice> device, NSError * _Nullable * _Nullable error);
NSData * _Nullable metalcity_msc_copy_library(MCConvertedShader *shader);
id<MTLLibrary> _Nullable metalcity_msc_load_library_bytes(
    const void * _Nullable bytes, size_t count, id<MTLDevice> device, NSError * _Nullable * _Nullable error);

/// Writes the four raw-buffer descriptors and binds the converter's argument and heap slots.
/// The caller retains the buffers through command completion.
NSUInteger metalcity_msc_heap_size(void);
void metalcity_msc_bind(
    id<MTLComputeCommandEncoder> encoder, id<MTLBuffer> arguments,
    id<MTLBuffer> heap, id<MTLBuffer> pageTable, id<MTLBuffer> output);

NS_ASSUME_NONNULL_END

#endif
