#import "MetalShaderConverterBridge.h"
#import <TargetConditionals.h>

#if defined(METALCITY_ENABLE_MSC) && TARGET_OS_IOS && !TARGET_OS_SIMULATOR
#define METALCITY_HAS_MSC 1
#include <metal_irconverter/metal_irconverter.h>
#define IR_PRIVATE_IMPLEMENTATION
#include <metal_irconverter_runtime/metal_irconverter_runtime.h>
#else
#define METALCITY_HAS_MSC 0
#endif

@interface MCConvertedShader ()
@property(nonatomic, readwrite) NSUInteger byteCount;
@property(nonatomic, readwrite) NSUInteger constantOffset;
@property(nonatomic, readwrite) NSUInteger pageTableOffset;
@property(nonatomic, readwrite, copy) NSString *entryPoint;
#if METALCITY_HAS_MSC
@property(nonatomic, assign) IRMetalLibBinary *binary;
#endif
@end

@implementation MCConvertedShader
#if METALCITY_HAS_MSC
- (void)dealloc {
    if (_binary) IRMetalLibBinaryDestroy(_binary);
}
#endif
@end

static void SetConverterError(NSError **error, NSInteger code, NSString *message) {
    if (error) {
        *error = [NSError errorWithDomain:@"MetalCity.MetalShaderConverter" code:code
                                userInfo:@{NSLocalizedDescriptionKey: message}];
    }
}

NSString *metalcity_msc_version(void) {
#if METALCITY_HAS_MSC
    return [NSString stringWithFormat:@"%d.%d.%d", IR_VERSION_MAJOR, IR_VERSION_MINOR, IR_VERSION_PATCH];
#else
    return nil;
#endif
}

MCConvertedShader *metalcity_msc_convert(const void *bytes, size_t count, NSError **error) {
#if METALCITY_HAS_MSC
    if (!bytes || !count) {
        SetConverterError(error, 1, @"Empty DXIL input.");
        return nil;
    }

    // Pinned ldexp fixture: b0/space0 is four inline DWORDs and t0/space2 is the page table.
    IRRootParameter1 params[2] = {0};
    params[0].ParameterType = IRRootParameterType32BitConstants;
    params[0].Constants.Num32BitValues = 4;
    params[0].ShaderVisibility = IRShaderVisibilityAll;
    params[1].ParameterType = IRRootParameterTypeSRV;
    params[1].Descriptor.RegisterSpace = 2;
    params[1].ShaderVisibility = IRShaderVisibilityAll;
    IRVersionedRootSignatureDescriptor descriptor = {0};
    descriptor.version = IRRootSignatureVersion_1_1;
    descriptor.desc_1_1.NumParameters = 2;
    descriptor.desc_1_1.pParameters = params;
    descriptor.desc_1_1.Flags = IRRootSignatureFlagCBVSRVUAVHeapDirectlyIndexed;

    IRCompiler *compiler = IRCompilerCreate();
    IRRootSignature *signature = NULL;
    IRObject *input = NULL;
    IRObject *output = NULL;
    IRMetalLibBinary *binary = NULL;
    IRError *irError = NULL;
    MCConvertedShader *result = nil;
    NSString *failure = @"IRCompilerCreate failed.";
    IRResourceLocation locations[2] = {0};
    const IRResourceLocation *constants = NULL;
    const IRResourceLocation *pageTable = NULL;
    if (!compiler) goto cleanup;

    failure = @"IRRootSignatureCreateFromDescriptor failed.";
    signature = IRRootSignatureCreateFromDescriptor(&descriptor, &irError);
    if (!signature) goto cleanup;
    if (irError) {
        IRErrorDestroy(irError);
        irError = NULL;
    }
    size_t resourceCount = IRRootSignatureGetResourceCount(signature);
    if (resourceCount != 2) {
        failure = [NSString stringWithFormat:@"Root signature reflection returned %zu resources, expected two.", resourceCount];
        goto cleanup;
    }
    IRRootSignatureGetResourceLocations(signature, locations);
    for (size_t i = 0; i < 2; ++i) {
        const IRResourceLocation *loc = &locations[i];
        if (loc->slot == 0 && loc->space == 0 && loc->resourceType == IRResourceTypeConstant) constants = loc;
        if (loc->slot == 0 && loc->space == 2 && loc->resourceType == IRResourceTypeSRV) pageTable = loc;
    }
    if (!constants || !pageTable || constants->topLevelOffset != 0 ||
        constants->sizeBytes != 16 || pageTable->topLevelOffset != 16 ||
        pageTable->sizeBytes != 8) {
        failure = [NSString stringWithFormat:
            @"Unexpected root layout. Resources (type, space, slot, offset, size): "
             "(%d, %u, %u, %u, %llu), (%d, %u, %u, %u, %llu).",
             locations[0].resourceType, locations[0].space, locations[0].slot,
             locations[0].topLevelOffset, (unsigned long long)locations[0].sizeBytes,
             locations[1].resourceType, locations[1].space, locations[1].slot,
             locations[1].topLevelOffset, (unsigned long long)locations[1].sizeBytes];
        goto cleanup;
    }

    IRCompilerSetGlobalRootSignature(compiler, signature);
    IRCompilerSetCompatibilityFlags(compiler, IRCompatibilityFlagBoundsCheck |
                                             IRCompatibilityFlagDisableNanInfOptimization);
    IRCompilerSetMinimumDeploymentTarget(compiler, IROperatingSystem_iOS, "17.0.0");
    IRCompilerSetEntryPointName(compiler, "metalcity_ldexp");
    failure = @"IRObjectCreateFromDXIL failed.";
    input = IRObjectCreateFromDXIL((const uint8_t *)bytes, count, IRBytecodeOwnershipNone);
    if (!input) goto cleanup;
    failure = @"IRCompilerAllocCompileAndLink rejected the DXIL.";
    output = IRCompilerAllocCompileAndLink(compiler, "main", input, &irError);
    if (!output) goto cleanup;
    failure = @"The converted object did not return a compute Metal library.";
    binary = IRMetalLibBinaryCreate();
    if (!binary || !IRObjectGetMetalLibBinary(output, IRShaderStageCompute, binary)) goto cleanup;
    size_t byteCount = IRMetalLibGetBytecodeSize(binary);
    if (!byteCount || byteCount > 16 * 1024 * 1024) goto cleanup;
    result = [MCConvertedShader new];
    result.byteCount = byteCount;
    result.constantOffset = constants->topLevelOffset;
    result.pageTableOffset = pageTable->topLevelOffset;
    result.entryPoint = @"metalcity_ldexp";
    result.binary = binary;
    binary = NULL;

cleanup:
    if (!result) {
        NSInteger code = irError ? IRErrorGetCode(irError) : 1;
        SetConverterError(error, code, failure);
    }
    if (irError) IRErrorDestroy(irError);
    if (binary) IRMetalLibBinaryDestroy(binary);
    if (output) IRObjectDestroy(output);
    if (input) IRObjectDestroy(input);
    if (compiler) IRCompilerDestroy(compiler);
    if (signature) IRRootSignatureDestroy(signature);
    return result;
#else
    SetConverterError(error, 1, @"The Apple converter is unavailable in this build.");
    return nil;
#endif
}

id<MTLLibrary> metalcity_msc_load(MCConvertedShader *shader, id<MTLDevice> device, NSError **error) {
#if METALCITY_HAS_MSC
    dispatch_data_t data = IRMetalLibGetBytecodeData(shader.binary);
    if (!data || dispatch_data_get_size(data) != shader.byteCount) {
        SetConverterError(error, 1, @"The converter returned invalid Metal library storage.");
        return nil;
    }
    return [device newLibraryWithData:data error:error];
#else
    SetConverterError(error, 1, @"The Apple converter is unavailable in this build.");
    return nil;
#endif
}

NSData *metalcity_msc_copy_library(MCConvertedShader *shader) {
#if METALCITY_HAS_MSC
    dispatch_data_t data = IRMetalLibGetBytecodeData(shader.binary);
    if (!data || dispatch_data_get_size(data) != shader.byteCount) return nil;
    const void *bytes = NULL;
    size_t count = 0;
    dispatch_data_t mapping __attribute__((objc_precise_lifetime)) =
        dispatch_data_create_map(data, &bytes, &count);
    if (!mapping || !bytes || count != shader.byteCount) return nil;
    return [NSData dataWithBytes:bytes length:count];
#else
    return nil;
#endif
}

id<MTLLibrary> metalcity_msc_load_library_bytes(const void *bytes, size_t count, id<MTLDevice> device, NSError **error) {
    if (!bytes || !count || count > 16 * 1024 * 1024) {
        SetConverterError(error, 1, @"Invalid cached Metal library size.");
        return nil;
    }
    dispatch_data_t data = dispatch_data_create(bytes, count, NULL, DISPATCH_DATA_DESTRUCTOR_DEFAULT);
    if (!data) {
        SetConverterError(error, 1, @"Could not allocate Metal library storage.");
        return nil;
    }
    return [device newLibraryWithData:data error:error];
}

NSUInteger metalcity_msc_heap_size(void) {
#if METALCITY_HAS_MSC
    return 4 * sizeof(IRDescriptorTableEntry);
#else
    return 0;
#endif
}

void metalcity_msc_bind(id<MTLComputeCommandEncoder> encoder, id<MTLBuffer> arguments,
                       id<MTLBuffer> heap, id<MTLBuffer> pageTable, id<MTLBuffer> output) {
#if METALCITY_HAS_MSC
    IRDescriptorTableEntry *entries = heap.contents;
    // Descriptor pair 0/1 is the null view. Pair 2/3 maps the writable fixture page.
    IRDescriptorTableSetBuffer(&entries[0], output.gpuAddress, 0);
    IRDescriptorTableSetBuffer(&entries[1], output.gpuAddress, 0);
    IRDescriptorTableSetBuffer(&entries[2], output.gpuAddress, output.length);
    IRDescriptorTableSetBuffer(&entries[3], output.gpuAddress, output.length);
    [encoder setBuffer:arguments offset:0 atIndex:kIRArgumentBufferBindPoint];
    [encoder setBuffer:heap offset:0 atIndex:kIRDescriptorHeapBindPoint];
    [encoder useResource:pageTable usage:MTLResourceUsageRead];
    [encoder useResource:output usage:MTLResourceUsageRead | MTLResourceUsageWrite];
#endif
}
