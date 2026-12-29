/* Process-owned storage for an isolated diagnostic. The TEB/PEB offsets
 * follow the pinned BareMetalVI-iOS native/teb.rs implementation. */
enum { TITLE_PROCESS_NAME_CAP = 128, TITLE_PROCESS_PEB_BYTES = 0x800 };
typedef struct {
    _Alignas(16) u8 peb[TITLE_PROCESS_PEB_BYTES];
    char image[TITLE_PROCESS_NAME_CAP];
    char command[TITLE_PROCESS_NAME_CAP + 2];
    u16 commandWide[TITLE_PROCESS_NAME_CAP + 2];
    unsigned imageLength;
    int priorityBoostDisabled;
    u64 imageBase;
} TitleProcessState;

static _Thread_local TitleProcessState *title_process_state;

static int title_process_initialize(TitleProcessState *state, TitleThreadContext *thread,
                                    const char *name, u64 base) {
    if (title_process_state || !base) return 0;
    unsigned size = 0;
    while (size < TITLE_PROCESS_NAME_CAP && name[size]) {
        unsigned value = (unsigned char)name[size];
        if (value < 32 || value > 126 ||
            value == '"' || value == '/' || value == '\\' || value == ':') return 0;
        ++size;
    }
    if (!size || size == TITLE_PROCESS_NAME_CAP) return 0;
    memcpy(state->image, name, size + 1);
    state->imageLength = size;
    state->imageBase = base;
    state->command[0] = '"';
    memcpy(state->command + 1, name, size);
    state->command[size + 1] = '"';
    state->command[size + 2] = 0;
    for (unsigned i = 0; i <= size + 2; ++i) state->commandWide[i] = (u16)(unsigned char)state->command[i];
    st64(state->peb + 0x10, base);
    st64(thread->teb + 0x60, (u64)state->peb);
    title_process_state = state;
    return 1;
}

static void title_process_clear(TitleThreadContext *thread) {
    if (!title_process_state) return;
    memset(title_process_state, 0, sizeof *title_process_state);
    title_process_state = NULL;
    st64(thread->teb + 0x60, 0);
}

static u64 title_main_base(void) {
    return title_process_state ? title_process_state->imageBase : 0;
}

static const char *title_process_image_name(void) {
    return title_process_state ? title_process_state->image : NULL;
}

static void title_command_line_a_import(Cpu *cpu) {
    cpu->r[0] = title_active_teb(cpu) && title_process_state ? (u64)title_process_state->command : 0;
}

static void title_command_line_w_import(Cpu *cpu) {
    cpu->r[0] = title_active_teb(cpu) && title_process_state ? (u64)title_process_state->commandWide : 0;
}
