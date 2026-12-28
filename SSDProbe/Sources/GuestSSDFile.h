#ifndef METALCITY_GUEST_SSD_FILE_H
#define METALCITY_GUEST_SSD_FILE_H
#include <sys/stat.h>
#include "GuestSSDProbeABI.h"

#define MC_SSD_FILENAME "metalcity-ssd-test.bin"

typedef struct {
    int directory, file, lastError, largeStream;
    struct stat identity;
    char name[256];
} MetalCitySSDFile;

uint32_t metalcity_ssd_directory_open(MetalCitySSDFile *, const char *);
void metalcity_ssd_directory_close(MetalCitySSDFile *);
uint32_t metalcity_ssd_file_open(MetalCitySSDFile *, uint64_t *);
uint32_t metalcity_ssd_file_open_named(MetalCitySSDFile *, const char *, uint64_t *);
uint32_t metalcity_ssd_file_validate(MetalCitySSDFile *);
uint32_t metalcity_ssd_file_read(MetalCitySSDFile *, uint64_t, uint8_t *, uint32_t, uint32_t *);
uint32_t metalcity_ssd_file_close(MetalCitySSDFile *);
#endif
