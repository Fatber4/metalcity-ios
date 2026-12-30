/* Test-only platform operations for running the pinned RT_MULTI dispatch
 * and MetalCity's exception adapters over lifted x64 C on Windows. The
 * oracle uses the checked guest worker fixture without installing host signal handlers. */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <process.h>
#include <time.h>
#define strdup _strdup

typedef SRWLOCK pthread_mutex_t;
#define PTHREAD_MUTEX_INITIALIZER SRWLOCK_INIT
static int pthread_mutex_lock(pthread_mutex_t *mutex) { AcquireSRWLockExclusive(mutex); return 0; }
static int pthread_mutex_trylock(pthread_mutex_t *mutex) { return TryAcquireSRWLockExclusive(mutex) ? 0 : 1; }
static int pthread_mutex_unlock(pthread_mutex_t *mutex) { ReleaseSRWLockExclusive(mutex); return 0; }
static int pthread_mutex_init(pthread_mutex_t *mutex, const void *unused) {
    (void)unused;
    InitializeSRWLock(mutex);
    return 0;
}
static int pthread_mutex_destroy(pthread_mutex_t *mutex) { (void)mutex; return 0; }
static int pthread_threadid_np(int unused, uint64_t *tid) {
    (void)unused;
    *tid = GetCurrentThreadId();
    return 0;
}

typedef struct { const char *dli_sname, *dli_fname; void *dli_fbase, *dli_saddr; } Dl_info;
static int dladdr(const void *pc, Dl_info *info) { (void)pc; (void)info; return 0; }
#define CLOCK_UPTIME_RAW 0
#define CLOCK_REALTIME 1
static uint64_t clock_gettime_nsec_np(int unused) {
    (void)unused;
    LARGE_INTEGER ticks, rate;
    if (!QueryPerformanceCounter(&ticks) || !QueryPerformanceFrequency(&rate)) return 0;
    uint64_t count = (uint64_t)ticks.QuadPart, frequency = (uint64_t)rate.QuadPart;
    return count / frequency * 1000000000 + count % frequency * 1000000000 / frequency;
}
static int clock_gettime(int unused, struct timespec *value) {
    (void)unused;
    return timespec_get(value, TIME_UTC) != TIME_UTC;
}
int getpid(void) { return _getpid(); }
void arc4random_buf(void *output, size_t length) {
    /* A deterministic cookie for an isolated, single-threaded test. */
    memset(output, 0x9d, length);
}
#define PROT_READ 0
#define PROT_WRITE 0
#define MAP_PRIVATE 0
#define MAP_ANON 0
#define MAP_FAILED ((void *)-1)
static void *mmap(void *address, size_t bytes, int prot, int flags, int file, int offset) {
    (void)address; (void)bytes; (void)prot; (void)flags; (void)file; (void)offset;
    /* The test owns its stack. Reaching upstream's fallback is a failure. */
    return MAP_FAILED;
}
