/* Bounded worker ownership. Follow the pinned native/run.rs and
 * host_posix.rs lifecycle but publish completion after supervised cleanup.
 * The session owner alone changes handle visibility and joins workers. */
#ifdef _WIN32
typedef HANDLE TitleWorkerHost;
#define TITLE_WORKER_ENTRY unsigned __stdcall
#else
typedef pthread_t TitleWorkerHost;
#define TITLE_WORKER_ENTRY void *
#endif

enum { TITLE_WORKER_LIMIT = 4, TITLE_WORKER_ACTIVE = 259, TITLE_WORKER_WAIT_TIMEOUT = 258 };
typedef struct TitleWorker TitleWorker;
typedef void (*TitleWorkerBody)(TitleWorker *);
struct TitleWorker {
    TitleWorkerHost host;
    TitleWorkerBody body;
    void *context;
    u64 guestStart, argument, handle;
    u32 stackBytes, threadId;
    unsigned imageIndex;
    u32 released, cancel, done, started;
    u32 outcome, exitCode, notices;
    int open;
};

typedef struct {
    TitleWorker workers[TITLE_WORKER_LIMIT];
    u32 sequence;
} TitleWorkers;

static TITLE_WORKER_ENTRY title_worker_entry(void *input) {
    TitleWorker *worker = input;
    while (!__atomic_load_n(&worker->released, __ATOMIC_ACQUIRE) &&
           !__atomic_load_n(&worker->cancel, __ATOMIC_ACQUIRE)) title_sync_pause();
    worker->outcome = METALCITY_BOUNDARY_THREAD_CANCELLED;
    if (!__atomic_load_n(&worker->cancel, __ATOMIC_ACQUIRE)) worker->body(worker);
    __atomic_store_n(&worker->done, 1, __ATOMIC_RELEASE);
    return 0;
}

static void title_worker_join(TitleWorker *worker) {
#ifdef _WIN32
    WaitForSingleObject(worker->host, INFINITE);
    CloseHandle(worker->host);
#else
    pthread_join(worker->host, NULL);
#endif
    /* Completion is published after the worker's final guest image access. */
    while (!__atomic_load_n(&worker->done, __ATOMIC_ACQUIRE)) title_sync_pause();
    --title_worker_image_pins[worker->imageIndex];
    memset(worker, 0, sizeof *worker);
}

static TitleWorker *title_worker_handle(TitleWorkers *session, u64 handle) {
    for (unsigned i = 0; i < TITLE_WORKER_LIMIT; ++i) {
        TitleWorker *worker = &session->workers[i];
        if (worker->open && worker->handle == handle) return worker;
    }
    return NULL;
}

static TitleWorker *title_worker_start(TitleWorkers *session, TitleWorkerBody body, void *context,
                                      u64 start, u64 argument, u32 stackBytes, int suspended) {
    u64 base = title_registered_pc_base(start);
    unsigned image;
    TitleModule module;
    for (image = 0; image < TITLE_MODULE_LIMIT && title_module_at(image, &module); ++image)
        if (module.base == base) break;
    if (!base || image >= TITLE_MODULE_LIMIT || !title_module_at(image, &module)) return NULL;
    if (session->sequence == UINT32_MAX - 1) return NULL;
    for (unsigned i = 0; i < TITLE_WORKER_LIMIT; ++i) {
        TitleWorker *worker = &session->workers[i];
        if (worker->handle && !worker->open && __atomic_load_n(&worker->done, __ATOMIC_ACQUIRE))
            title_worker_join(worker);
        if (worker->handle) continue;
        const u32 sequence = ++session->sequence;
        *worker = (TitleWorker){.body = body, .context = context, .guestStart = start, .argument = argument,
            .handle = 0x4d540000ull + 16ull * sequence, .threadId = sequence + 1,
            .released = !suspended, .open = 1, .stackBytes = stackBytes, .imageIndex = image};
        ++title_worker_image_pins[image];
#ifdef _WIN32
        worker->host = (HANDLE)_beginthreadex(NULL, 0, title_worker_entry, worker, 0, NULL);
        if (worker->host) return worker;
#else
        if (!pthread_create(&worker->host, NULL, title_worker_entry, worker)) return worker;
#endif
        --title_worker_image_pins[image];
        memset(worker, 0, sizeof *worker);
        return NULL;
    }
    return NULL;
}

static u32 title_worker_resume(TitleWorker *worker) {
    return __atomic_exchange_n(&worker->released, 1, __ATOMIC_RELEASE) ? 0 : 1;
}

static u32 title_worker_wait(const TitleWorker *worker, u32 milliseconds) {
    u64 deadline = title_sync_deadline(milliseconds);
    while (!__atomic_load_n(&worker->done, __ATOMIC_ACQUIRE)) {
        if (!milliseconds || title_monotonic_ns() >= deadline) return TITLE_WORKER_WAIT_TIMEOUT;
        title_sync_pause();
    }
    return 0;
}

static u32 title_worker_exit_code(const TitleWorker *worker) {
    return __atomic_load_n(&worker->done, __ATOMIC_ACQUIRE) ? worker->exitCode : TITLE_WORKER_ACTIVE;
}

static void title_worker_close(TitleWorker *worker) {
    worker->open = 0;
    if (__atomic_load_n(&worker->done, __ATOMIC_ACQUIRE)) title_worker_join(worker);
}

static void title_workers_finish(TitleWorkers *session) {
    for (unsigned i = 0; i < TITLE_WORKER_LIMIT; ++i) {
        TitleWorker *worker = &session->workers[i];
        if (worker->handle) __atomic_store_n(&worker->cancel, 1, __ATOMIC_RELEASE);
    }
    for (unsigned i = 0; i < TITLE_WORKER_LIMIT; ++i) {
        TitleWorker *worker = &session->workers[i];
        if (worker->handle) title_worker_join(worker);
    }
}

#undef TITLE_WORKER_ENTRY
