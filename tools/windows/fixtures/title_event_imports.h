/* Unnamed events use one process-owned table, following the pinned
 * host_posix event object. Waiters pin an object after its handle closes. */
enum { TITLE_EVENT_LIMIT = 32, TITLE_EVENT_MAX_WAIT_MS = 250 };
#define TITLE_EVENT_TAG UINT64_C(0x4d56000000000000)
typedef struct {
    u64 handle;
    unsigned waiters;
    int open, manual, signaled;
} TitleEvent;

static TitleEvent title_events[TITLE_EVENT_LIMIT];
static u32 title_event_sequence;
static u8 title_event_lock;
static void title_sync_pause(void);

static void title_event_acquire(void) {
    while (__atomic_test_and_set(&title_event_lock, __ATOMIC_ACQUIRE)) {}
}
static void title_event_release(void) { __atomic_clear(&title_event_lock, __ATOMIC_RELEASE); }

static TitleEvent *title_event_find(u64 handle) {
    for (unsigned i = 0; i < TITLE_EVENT_LIMIT; ++i)
        if (title_events[i].open && title_events[i].handle == handle) return &title_events[i];
    return NULL;
}

static void title_event_reset(void) {
    memset(title_events, 0, sizeof title_events);
    title_event_sequence = 0;
}

static void title_create_event_w_import(Cpu *cpu) {
    cpu->r[0] = 0;
    if (!title_active_teb(cpu)) return;
    if (cpu->r[1] || cpu->r[9]) { title_error(cpu, 50); return; }
    title_event_acquire();
    if (title_event_sequence != UINT32_MAX) {
        for (unsigned i = 0; i < TITLE_EVENT_LIMIT; ++i) {
            if (title_events[i].handle) continue;
            cpu->r[0] = TITLE_EVENT_TAG | ++title_event_sequence;
            title_events[i] = (TitleEvent){cpu->r[0], 0, 1, (u32)cpu->r[2] != 0, (u32)cpu->r[8] != 0};
            break;
        }
    }
    title_event_release();
    if (!cpu->r[0]) title_error(cpu, 8);
}

static void title_change_event(Cpu *cpu, int signaled) {
    cpu->r[0] = 0;
    if (!title_active_teb(cpu)) return;
    title_event_acquire();
    TitleEvent *event = title_event_find(cpu->r[1]);
    if (event) event->signaled = signaled;
    title_event_release();
    cpu->r[0] = event != NULL;
    if (!event) title_error(cpu, 6);
}

static void title_set_event_import(Cpu *cpu) { title_change_event(cpu, 1); }
static void title_reset_event_import(Cpu *cpu) { title_change_event(cpu, 0); }

static int title_close_event(Cpu *cpu) {
    if ((cpu->r[1] & UINT64_C(0xffffffff00000000)) != TITLE_EVENT_TAG) return 0;
    cpu->r[0] = 0;
    if (!title_active_teb(cpu)) return 1;
    title_event_acquire();
    TitleEvent *event = title_event_find(cpu->r[1]);
    if (event) {
        event->open = 0;
        if (!event->waiters) *event = (TitleEvent){0};
        cpu->r[0] = 1;
    }
    title_event_release();
    if (!event) title_error(cpu, 6);
    return 1;
}

static void title_wait_event_import(Cpu *cpu) {
    const u32 timeout = (u32)cpu->r[2];
    const u32 budget = timeout < TITLE_EVENT_MAX_WAIT_MS ? timeout : TITLE_EVENT_MAX_WAIT_MS;
    const u64 started = title_monotonic_ns();
    cpu->r[0] = UINT32_MAX;
    if (!title_active_teb(cpu)) return;
    title_event_acquire();
    TitleEvent *event = title_event_find(cpu->r[1]);
    if (!event || event->waiters == UINT32_MAX) {
        title_event_release();
        title_error(cpu, event ? 8 : 6);
        return;
    }
    ++event->waiters;
    int signaled = 0;
    for (unsigned ticks = 0;; ++ticks) {
        if (event->signaled) {
            if (!event->manual) event->signaled = 0;
            signaled = 1;
            break;
        }
        if (!budget || title_monotonic_ns() - started >= (u64)budget * 1000000u || ticks == budget) break;
        title_event_release();
        title_sync_pause();
        title_event_acquire();
    }
    --event->waiters;
    if (!event->open && !event->waiters) *event = (TitleEvent){0};
    title_event_release();
    if (!signaled && timeout > budget) {
        rt_trap("event wait exceeded the supervised time budget");
        return;
    }
    cpu->r[0] = signaled ? 0 : 258;
}

static void title_wait_event_ex_import(Cpu *cpu) {
    if ((u32)cpu->r[8]) {
        cpu->r[0] = UINT32_MAX;
        title_error(cpu, 50);
        return;
    }
    title_wait_event_import(cpu);
}

#undef TITLE_EVENT_TAG
