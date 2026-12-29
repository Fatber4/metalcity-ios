/* Bounded exclusive SRW locks and condition waits. The public layout and
 * release/wake/reacquire order follow BareMetalVI-iOS host_posix/sync.rs.
 * The host registry owns waiter state and never stores host pointers in a lock. */
enum { TITLE_SYNC_SLOTS = 64, TITLE_SYNC_MAX_WAIT_MS = 250 };
static struct { u8 *address, *owner; } title_srw[TITLE_SYNC_SLOTS];
static struct { u8 *condition; int woken; } title_condition_waiters[TITLE_SYNC_SLOTS];
static u8 title_sync_lock;
static void title_sync_pause(void);

static void title_sync_acquire(void) {
    while (__atomic_test_and_set(&title_sync_lock, __ATOMIC_ACQUIRE)) {}
}
static void title_sync_release(void) { __atomic_clear(&title_sync_lock, __ATOMIC_RELEASE); }
static u64 title_sync_deadline(u32 milliseconds) {
    u64 now = title_monotonic_ns(), delta = (u64)milliseconds * 1000000u;
    return now > UINT64_MAX - delta ? UINT64_MAX : now + delta;
}

static unsigned title_srw_find(const u8 *address) {
    for (unsigned i = 0; i < TITLE_SYNC_SLOTS; ++i)
        if (title_srw[i].address == address) return i;
    return TITLE_SYNC_SLOTS;
}

/* 1 acquired, 0 contention, -1 invalid address/state or exhausted registry. */
static int title_srw_take(u8 *address, u8 *owner) {
    if (!address || !owner) return -1;
    unsigned index = title_srw_find(address);
    if (index != TITLE_SYNC_SLOTS)
        return title_srw[index].owner == owner || ld64(address) != 1 ? -1 : 0;
    if (ld64(address)) return -1;
    for (unsigned i = 0; i < TITLE_SYNC_SLOTS; ++i) {
        if (title_srw[i].address) continue;
        title_srw[i].address = address;
        title_srw[i].owner = owner;
        st64(address, 1);
        return 1;
    }
    return -1;
}

static int title_srw_drop(u8 *address, u8 *owner) {
    if (!address || !owner) return 0;
    unsigned index = title_srw_find(address);
    if (index == TITLE_SYNC_SLOTS || title_srw[index].owner != owner || ld64(address) != 1) return 0;
    title_srw[index].address = title_srw[index].owner = NULL;
    st64(address, 0);
    return 1;
}

static int title_srw_acquire_until(u8 *address, u8 *owner) {
    u64 deadline = title_sync_deadline(TITLE_SYNC_MAX_WAIT_MS);
    for (unsigned i = 0; i <= TITLE_SYNC_MAX_WAIT_MS; ++i) {
        title_sync_acquire();
        int acquired = title_srw_take(address, owner);
        title_sync_release();
        if (acquired) return acquired;
        if (title_monotonic_ns() >= deadline || i == TITLE_SYNC_MAX_WAIT_MS) break;
        title_sync_pause();
    }
    return 0;
}

static void title_srw_init_import(Cpu *cpu) {
    u8 *word = title_guest_output(cpu->r[1], 8, 8);
    if (!word || !title_active_teb(cpu)) { rt_trap("invalid SRW initialization"); return; }
    title_sync_acquire();
    int busy = title_srw_find(word) != TITLE_SYNC_SLOTS;
    if (!busy) st64(word, 0);
    title_sync_release();
    if (busy) rt_trap("SRW initialization while owned");
}

static void title_srw_acquire_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], 8, 8);
    int outcome = title_srw_acquire_until(address, title_active_teb(cpu));
    if (outcome != 1) rt_trap(outcome ? "invalid SRW acquisition" : "SRW acquisition exceeded diagnostic deadline");
}

static void title_srw_try_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], 8, 8);
    title_sync_acquire();
    int acquired = title_srw_take(address, title_active_teb(cpu));
    title_sync_release();
    cpu->r[0] = acquired == 1;
}

static void title_srw_release_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], 8, 8);
    title_sync_acquire();
    int released = title_srw_drop(address, title_active_teb(cpu));
    title_sync_release();
    if (!released) rt_trap("invalid SRW release");
}

static void title_cv_init_import(Cpu *cpu) {
    u8 *condition = title_guest_output(cpu->r[1], 8, 8);
    if (!condition || !title_active_teb(cpu)) { rt_trap("invalid condition initialization"); return; }
    title_sync_acquire();
    int occupied = 0;
    for (unsigned i = 0; i < TITLE_SYNC_SLOTS; ++i)
        if (title_condition_waiters[i].condition == condition) occupied = 1;
    if (!occupied) st64(condition, 0);
    title_sync_release();
    if (occupied) rt_trap("condition variable initialized with active waiters");
}

static void title_cv_wake(Cpu *cpu, int all) {
    u8 *condition = title_guest_output(cpu->r[1], 8, 8);
    if (!condition || !title_active_teb(cpu)) { rt_trap("invalid condition wake"); return; }
    title_sync_acquire();
    int valid = !ld64(condition);
    for (unsigned i = 0; valid && i < TITLE_SYNC_SLOTS; ++i) {
        if (title_condition_waiters[i].condition != condition || title_condition_waiters[i].woken) continue;
        title_condition_waiters[i].woken = 1;
        if (!all) break;
    }
    title_sync_release();
    if (!valid) rt_trap("uninitialized condition variable");
}

static void title_cv_wake_one_import(Cpu *cpu) { title_cv_wake(cpu, 0); }
static void title_cv_wake_all_import(Cpu *cpu) { title_cv_wake(cpu, 1); }

/* The condition registry lock covers both releasing the lock and publishing
 * the waiter so a wake cannot fall between those operations. */
static void title_cv_sleep(Cpu *cpu, int critical) {
    u8 *condition = title_guest_output(cpu->r[1], 8, 8);
    u32 lock_bytes = critical ? TITLE_CS_BYTES : 8;
    u8 *lock = title_guest_output(cpu->r[2], lock_bytes, 8), *owner = title_active_teb(cpu);
    u32 requested = (u32)cpu->r[8];
    cpu->r[0] = 0;
    if (!lock || !condition || !owner ||
        ((u64)lock < (u64)condition + 8 && (u64)condition < (u64)lock + lock_bytes) ||
        (!critical && (u32)cpu->r[9])) {
        title_error(cpu, 87);
        return;
    }
    title_sync_acquire();
    unsigned index = 0;
    while (index < TITLE_SYNC_SLOTS && title_condition_waiters[index].condition) ++index;
    int dropped = 0;
    unsigned cs = TITLE_CS_LIMIT;
    if (index != TITLE_SYNC_SLOTS && !ld64(condition)) {
        if (critical) {
            title_critical_acquire();
            cs = title_critical_find(lock);
            if (cs != TITLE_CS_LIMIT && title_critical[cs].owner == owner &&
                title_critical[cs].depth == 1 && title_critical[cs].users < UINT32_MAX) {
                ++title_critical[cs].users;
                title_critical[cs].owner = NULL;
                title_critical[cs].depth = 0;
                memset(lock + 8, 0, 16);
                title_critical_host_leave(cs);
                dropped = 1;
            }
            title_critical_release();
        } else {
            dropped = title_srw_drop(lock, owner);
        }
    }
    if (!dropped) {
        title_sync_release();
        title_error(cpu, index == TITLE_SYNC_SLOTS ? 8 : 87);
        return;
    }
    title_condition_waiters[index].condition = condition;
    title_condition_waiters[index].woken = 0;
    title_sync_release();
    int bounded = requested > TITLE_SYNC_MAX_WAIT_MS;
    u32 duration = bounded ? TITLE_SYNC_MAX_WAIT_MS : requested;
    u64 deadline = title_sync_deadline(duration);
    int signaled;
    for (unsigned i = 0;; ++i) {
        title_sync_acquire();
        signaled = title_condition_waiters[index].woken;
        if (signaled || title_monotonic_ns() >= deadline || i == TITLE_SYNC_MAX_WAIT_MS) {
            title_condition_waiters[index].condition = NULL;
            title_condition_waiters[index].woken = 0;
            title_sync_release();
            break;
        }
        title_sync_release();
        title_sync_pause();
    }
    int acquired = 0;
    if (critical) {
        u64 reacquire = title_sync_deadline(TITLE_SYNC_MAX_WAIT_MS);
        for (unsigned i = 0; i <= TITLE_SYNC_MAX_WAIT_MS; ++i) {
            acquired = title_critical_take(lock, owner, 1);
            if (acquired || title_monotonic_ns() >= reacquire || i == TITLE_SYNC_MAX_WAIT_MS) break;
            title_sync_pause();
        }
        title_critical_acquire();
        --title_critical[cs].users;
        title_critical_release();
    } else {
        acquired = title_srw_acquire_until(lock, owner);
    }
    if (acquired != 1) {
        rt_trap("condition variable could not reacquire its lock");
        return;
    }
    if (!signaled && bounded) {
        rt_trap("condition wait exceeded diagnostic deadline");
        return;
    }
    cpu->r[0] = signaled;
    if (!signaled) title_error(cpu, 1460);
}

static void title_cv_sleep_srw_import(Cpu *cpu) { title_cv_sleep(cpu, 0); }
static void title_cv_sleep_cs_import(Cpu *cpu) { title_cv_sleep(cpu, 1); }

static void title_sync_reset(void) {
    memset(title_srw, 0, sizeof title_srw);
    memset(title_condition_waiters, 0, sizeof title_condition_waiters);
}
