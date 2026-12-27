#ifndef METALCITY_AOT_PROBE_H
#define METALCITY_AOT_PROBE_H

#include <stdint.h>
#include "MetalCityShaderCompiler.h"
#include "AOTRuntimeABI.h"
#include "AOTMultiModuleABI.h"
#include "UpstreamRuntimeABI.h"
#include "TitleInspectionABI.h"
#include "TitleBoundaryABI.h"
#include "SystemAPIProbeABI.h"
#include "GuestSSDProbeABI.h"
#include "GuestSSDFile.h"
#include "XboxClockABI.h"
#ifdef __OBJC__
#import "MetalShaderConverterBridge.h"
#endif

uint64_t metalcity_aot_checksum(uint64_t seed, uint32_t iterations);
int metalcity_aot_compiled_for_arm64(void);

#endif
