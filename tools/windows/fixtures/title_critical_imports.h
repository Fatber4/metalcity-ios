/* Bounded adaptation of host_posix/sync.rs::Cs. Keep the upstream guest
 * layout and put blocking acquisition behind the host mutex abstraction. */
enum { TITLE_CS_BYTES = 40, TITLE_CS_LIMIT = 32 };
static struct { u8 *address; u8 *owner; u32 depth, users; } title_critical[TITLE_CS_LIMIT];
static u8 title_critical_lock;
static int title_critical_host_init(unsigned index);
static int title_critical_host_enter(unsigned index);
static int title_critical_host_try(unsigned index);
static void title_critical_host_leave(unsigned index);
static void title_critical_host_destroy(unsigned index);

static void title_critical_acquire(void) {
    while (__atomic_test_and_set(&title_critical_lock, __ATOMIC_ACQUIRE)) {}
}

static void title_critical_release(void) {
    __atomic_clear(&title_critical_lock, __ATOMIC_RELEASE);
}

static unsigned title_critical_find(const u8 *address) {
    for (unsigned i = 0; i < TITLE_CS_LIMIT; ++i)
        if (title_critical[i].address == address) return i;
    return TITLE_CS_LIMIT;
}

static void title_critical_init_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], TITLE_CS_BYTES, 8);
    cpu->r[0] = 0;
    if (!address || !title_active_teb(cpu) || ((u32)cpu->r[8] & ~0x01000000u)) {
        title_error(cpu, 87);
        return;
    }
    title_critical_acquire();
    int error = 87;
    if (title_critical_find(address) == TITLE_CS_LIMIT) {
        error = 8;
        for (unsigned i = 0; i < TITLE_CS_LIMIT; ++i) {
            if (title_critical[i].address) continue;
            if (!title_critical_host_init(i)) break;
            memset(address, 0, TITLE_CS_BYTES);
            st64(address + 32, (u32)cpu->r[2]);
            title_critical[i].address = address;
            cpu->r[0] = 1;
            break;
        }
    }
    title_critical_release();
    if (!cpu->r[0]) title_error(cpu, error);
}

static void title_critical_init_spin_import(Cpu *cpu) {
    cpu->r[8] = 0;
    title_critical_init_import(cpu);
}

static void title_critical_init_basic_import(Cpu *cpu) {
    u64 result = cpu->r[0];
    cpu->r[2] = 0;
    title_critical_init_spin_import(cpu);
    if (!cpu->r[0]) rt_trap("InitializeCriticalSection: invalid or exhausted guest section");
    cpu->r[0] = result;
}

/* 1 acquired, 0 contention, -1 invalid state. The waiter pins the slot. */
static int title_critical_take(u8 *address, u8 *owner, int nonblocking) {
    if (!address || !owner) return -1;
    title_critical_acquire();
    unsigned index = title_critical_find(address);
    if (index == TITLE_CS_LIMIT || title_critical[index].users == UINT32_MAX ||
        title_critical[index].depth == INT32_MAX) {
        title_critical_release();
        return -1;
    }
    if (title_critical[index].owner == owner) {
        st32(address + 12, ++title_critical[index].depth);
        title_critical_release();
        return 1;
    }
    ++title_critical[index].users;
    title_critical_release();
    int acquired = nonblocking ? title_critical_host_try(index) : title_critical_host_enter(index);
    title_critical_acquire();
    if (acquired) {
        title_critical[index].owner = owner;
        title_critical[index].depth = 1;
        st32(address + 8, 1);
        st32(address + 12, 1);
        st64(address + 16, ld32(owner + TITLE_TEB_ID));
    }
    --title_critical[index].users;
    title_critical_release();
    return acquired ? 1 : nonblocking ? 0 : -1;
}

static void title_critical_enter_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], TITLE_CS_BYTES, 8);
    if (title_critical_take(address, title_active_teb(cpu), 0) != 1)
        rt_trap("guest critical-section acquisition failed");
}

static void title_critical_try_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], TITLE_CS_BYTES, 8);
    cpu->r[0] = title_critical_take(address, title_active_teb(cpu), 1) == 1;
}

static void title_critical_leave_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], TITLE_CS_BYTES, 8);
    u8 *owner = title_active_teb(cpu);
    if (!address || !owner) return;
    title_critical_acquire();
    unsigned index = title_critical_find(address);
    if (index != TITLE_CS_LIMIT && title_critical[index].owner == owner) {
        st32(address + 12, --title_critical[index].depth);
        if (!title_critical[index].depth) {
            title_critical[index].owner = NULL;
            st32(address + 8, 0);
            st64(address + 16, 0);
            title_critical_host_leave(index);
        }
    }
    title_critical_release();
}

static void title_critical_delete_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], TITLE_CS_BYTES, 8);
    if (!address || !title_active_teb(cpu)) return;
    title_critical_acquire();
    unsigned index = title_critical_find(address);
    if (index != TITLE_CS_LIMIT && !title_critical[index].owner && !title_critical[index].users) {
        title_critical_host_destroy(index);
        title_critical[index].address = NULL;
        memset(address, 0, TITLE_CS_BYTES);
    }
    title_critical_release();
}

/* Sessions are single-threaded. After a supervised stop the current
 * thread may still own the host lock, including recursive guest enters. */
static void title_critical_reset(void) {
    for (unsigned i = 0; i < TITLE_CS_LIMIT; ++i) {
        if (!title_critical[i].address) continue;
        if (title_critical[i].owner) title_critical_host_leave(i);
        title_critical_host_destroy(i);
    }
    memset(title_critical, 0, sizeof title_critical);
}
