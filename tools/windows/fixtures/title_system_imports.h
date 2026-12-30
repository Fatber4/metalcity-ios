/* Included by the diagnostic and the synthetic handler test.
 * The host supplies the registered image checks and clock/process values. */
enum TitleImportKind {
    TITLE_IMPORT_UNSUPPORTED,
    TITLE_IMPORT_COPY,
    TITLE_IMPORT_COUNTER,
    TITLE_IMPORT_FILETIME,
    TITLE_IMPORT_PROCESS_ID,
    TITLE_IMPORT_MALLOC,
    TITLE_IMPORT_CALLOC,
    TITLE_IMPORT_FREE,
    TITLE_IMPORT_STRNCMP,
    TITLE_IMPORT_THREAD_ID,
    TITLE_IMPORT_GET_LAST_ERROR,
    TITLE_IMPORT_SET_LAST_ERROR,
    TITLE_IMPORT_CURRENT_PROCESS,
    TITLE_IMPORT_PC_TO_FILE_HEADER,
    TITLE_IMPORT_SLIST_INIT,
    TITLE_IMPORT_SLIST_PUSH,
    TITLE_IMPORT_SLIST_FLUSH,
    TITLE_IMPORT_STRCPY_S,
    TITLE_IMPORT_MODULE_HANDLE_A,
    TITLE_IMPORT_MODULE_HANDLE_W,
    TITLE_IMPORT_MODULE_FILENAME,
    TITLE_IMPORT_PROC_ADDRESS,
    TITLE_IMPORT_ONEXIT_INIT,
    TITLE_IMPORT_LOOKUP_FUNCTION,
    TITLE_IMPORT_PROCESSOR_FEATURE,
    TITLE_IMPORT_INITTERM,
    TITLE_IMPORT_INITTERM_E,
    TITLE_IMPORT_LOAD_LIBRARY_A,
    TITLE_IMPORT_LOAD_LIBRARY_EX_W,
    TITLE_IMPORT_FLS_ALLOC,
    TITLE_IMPORT_FLS_FREE,
    TITLE_IMPORT_FLS_GET,
    TITLE_IMPORT_FLS_SET,
    TITLE_IMPORT_EXECUTE_ONEXIT,
    TITLE_IMPORT_CRITICAL_INIT,
    TITLE_IMPORT_CRITICAL_ENTER,
    TITLE_IMPORT_CRITICAL_LEAVE,
    TITLE_IMPORT_CRITICAL_DELETE,
    TITLE_IMPORT_ATOL,
    TITLE_IMPORT_CAPTURE_CONTEXT,
    TITLE_IMPORT_INIT_NARROW_ENV,
    TITLE_IMPORT_GET_INITIAL_NARROW_ENV,
    TITLE_IMPORT_NARROW_ENV_SLOT,
    TITLE_IMPORT_CONFIGURE_NARROW_ARGV,
    TITLE_IMPORT_NARROW_ARGC_SLOT,
    TITLE_IMPORT_NARROW_ARGV_SLOT,
    TITLE_IMPORT_DISABLE_THREAD_CALLS,
    TITLE_IMPORT_CRT_ATEXIT,
    TITLE_IMPORT_CEXIT,
    TITLE_IMPORT_ENCODE_POINTER,
    TITLE_IMPORT_DECODE_POINTER,
    TITLE_IMPORT_SET_UNHANDLED_FILTER,
    TITLE_IMPORT_UNHANDLED_FILTER,
    TITLE_IMPORT_SECURE_FORMAT,
    TITLE_IMPORT_VIRTUAL_UNWIND,
    TITLE_IMPORT_TERMINATE_PROCESS,
    TITLE_IMPORT_ABORT,
    TITLE_IMPORT_TERMINATE,
    TITLE_IMPORT_SEH_FILTER_DLL,
    TITLE_IMPORT_RAISE_EXCEPTION,
    TITLE_IMPORT_RTL_UNWIND,
    TITLE_IMPORT_RTL_UNWIND_EX,
    TITLE_IMPORT_REALLOC,
    TITLE_IMPORT_ERRNO,
    TITLE_IMPORT_COUNTER_FREQUENCY,
    TITLE_IMPORT_STRLEN,
    TITLE_IMPORT_STRNCNT,
    TITLE_IMPORT_WCSLEN,
    TITLE_IMPORT_WCSNLEN,
    TITLE_IMPORT_STRCMP,
    TITLE_IMPORT_STRICMP,
    TITLE_IMPORT_STRNICMP,
    TITLE_IMPORT_WCSCMP,
    TITLE_IMPORT_STRCSPN,
    TITLE_IMPORT_WCSDUP,
    TITLE_IMPORT_ISUPPER,
    TITLE_IMPORT_ISLOWER,
    TITLE_IMPORT_ISDIGIT,
    TITLE_IMPORT_ISSPACE,
    TITLE_IMPORT_ISXDIGIT,
    TITLE_IMPORT_ISALPHA,
    TITLE_IMPORT_ISALNUM,
    TITLE_IMPORT_TOLOWER,
    TITLE_IMPORT_TOUPPER,
    TITLE_IMPORT_COMMAND_LINE_A,
    TITLE_IMPORT_COMMAND_LINE_W,
    TITLE_IMPORT_STARTUP_INFO_W,
    TITLE_IMPORT_GET_PROCESS_ID,
    TITLE_IMPORT_MODULE_FILENAME_A,
    TITLE_IMPORT_FILETIME_PRECISE,
    TITLE_IMPORT_XMEM_ALLOC_DEFAULT,
    TITLE_IMPORT_XMEM_FREE_DEFAULT,
    TITLE_IMPORT_XMEM_TOOLS_AVAILABLE,
    TITLE_IMPORT_CRITICAL_INIT_BASIC,
    TITLE_IMPORT_CRITICAL_INIT_SPIN,
    TITLE_IMPORT_CREATE_FILE_A,
    TITLE_IMPORT_CREATE_FILE_W,
    TITLE_IMPORT_CREATE_FILE_2,
    TITLE_IMPORT_READ_FILE,
    TITLE_IMPORT_CLOSE_FILE,
    TITLE_IMPORT_FILE_SIZE_EX,
    TITLE_IMPORT_FILE_SEEK,
    TITLE_IMPORT_FILE_SEEK_EX,
    TITLE_IMPORT_FOPEN,
    TITLE_IMPORT_ACRT_IOB,
    TITLE_IMPORT_LOCALE_LOCK,
    TITLE_IMPORT_LOCALE_UNLOCK,
    TITLE_IMPORT_SETLOCALE,
    TITLE_IMPORT_LOCALECONV,
    TITLE_IMPORT_LOCALE_PCTYPE,
    TITLE_IMPORT_LOCALE_NAMES,
    TITLE_IMPORT_LOCALE_CODEPAGE,
    TITLE_IMPORT_LOCALE_MB_MAX,
    TITLE_IMPORT_WFOPEN,
    TITLE_IMPORT_FSOPEN,
    TITLE_IMPORT_WFSOPEN,
    TITLE_IMPORT_CRT_OPEN,
    TITLE_IMPORT_CRT_WOPEN,
    TITLE_IMPORT_FCLOSE,
    TITLE_IMPORT_CRT_CLOSE,
    TITLE_IMPORT_FREAD,
    TITLE_IMPORT_CRT_READ,
    TITLE_IMPORT_FGETC,
    TITLE_IMPORT_FSEEK,
    TITLE_IMPORT_FSEEKI64,
    TITLE_IMPORT_LSEEKI64,
    TITLE_IMPORT_FTELL,
    TITLE_IMPORT_FTELLI64,
    TITLE_IMPORT_FGETPOS,
    TITLE_IMPORT_FSETPOS,
    TITLE_IMPORT_FERROR,
    TITLE_IMPORT_FEOF,
    TITLE_IMPORT_CLEARERR,
    TITLE_IMPORT_REWIND,
    TITLE_IMPORT_CALLNEWH,
    TITLE_IMPORT_SET_NEW_MODE,
    TITLE_IMPORT_QUERY_NEW_MODE,
    TITLE_IMPORT_SET_NEW_HANDLER,
    TITLE_IMPORT_QUERY_NEW_HANDLER,
    TITLE_IMPORT_SET_PRIORITY_BOOST,
    TITLE_IMPORT_GET_PRIORITY_BOOST,
    TITLE_IMPORT_REGISTER_ONEXIT,
    TITLE_IMPORT_INVALID_PARAMETER,
    TITLE_IMPORT_INVALID_PARAMETER_NOINFO,
    TITLE_IMPORT_INVALID_PARAMETER_NORETURN,
    TITLE_IMPORT_INVOKE_WATSON,
    TITLE_IMPORT_SET_INVALID_PARAMETER_HANDLER,
    TITLE_IMPORT_GET_INVALID_PARAMETER_HANDLER,
    TITLE_IMPORT_SET_THREAD_INVALID_PARAMETER_HANDLER,
    TITLE_IMPORT_GET_THREAD_INVALID_PARAMETER_HANDLER,
    TITLE_IMPORT_GET_ERRNO,
    TITLE_IMPORT_SET_ERRNO,
    TITLE_IMPORT_CURRENT_THREAD,
    TITLE_IMPORT_GET_THREAD_PRIORITY,
    TITLE_IMPORT_SET_THREAD_PRIORITY,
    TITLE_IMPORT_GET_THREAD_STACK_LIMITS,
    TITLE_IMPORT_FWRITE,
    TITLE_IMPORT_CRT_WRITE,
    TITLE_IMPORT_FPUTC,
    TITLE_IMPORT_FPUTS,
    TITLE_IMPORT_FFLUSH,
    TITLE_IMPORT_VSPRINTF,
    TITLE_IMPORT_VSWPRINTF,
    TITLE_IMPORT_VSWPRINTF_S,
    TITLE_IMPORT_VSNPRINTF_S,
    TITLE_IMPORT_VSNWPRINTF_S,
    TITLE_IMPORT_VFPRINTF,
    TITLE_IMPORT_SERIALIZE_ROOT_SIGNATURE,
    TITLE_IMPORT_XMEM_VIRTUAL_QUERY,
    TITLE_IMPORT_WCS_CPY_S,
    TITLE_IMPORT_WCS_CAT_S,
    TITLE_IMPORT_STR_CAT_S,
    TITLE_IMPORT_STRN_CPY_S,
    TITLE_IMPORT_BLOB_QUERY,
    TITLE_IMPORT_BLOB_ADDREF,
    TITLE_IMPORT_BLOB_RELEASE,
    TITLE_IMPORT_BLOB_POINTER,
    TITLE_IMPORT_BLOB_SIZE,
    TITLE_IMPORT_DEBUG_STRING_A,
    TITLE_IMPORT_DEBUG_STRING_W,
    TITLE_IMPORT_DEBUGGER_PRESENT,
    TITLE_IMPORT_SRW_ACQUIRE,
    TITLE_IMPORT_SRW_RELEASE,
    TITLE_IMPORT_SRW_TRY,
    TITLE_IMPORT_SRW_INIT,
    TITLE_IMPORT_CV_SLEEP_SRW,
    TITLE_IMPORT_CV_INIT,
    TITLE_IMPORT_CV_WAKE_ONE,
    TITLE_IMPORT_CV_WAKE_ALL,
    TITLE_IMPORT_ISNAN,
    TITLE_IMPORT_WCSTOK_S,
    TITLE_IMPORT_STRTOK_S,
    TITLE_IMPORT_STRTOL,
    TITLE_IMPORT_STRTOUL,
    TITLE_IMPORT_STRTOLL,
    TITLE_IMPORT_STRTOULL,
    TITLE_IMPORT_WCSTOULL,
    TITLE_IMPORT_ATOI,
    TITLE_IMPORT_ATOLL,
    TITLE_IMPORT_WTOI,
    TITLE_IMPORT_CRITICAL_TRY,
    TITLE_IMPORT_CV_SLEEP_CS,
    TITLE_IMPORT_WCSTOMBS,
    TITLE_IMPORT_MBSTOWCS,
    TITLE_IMPORT_BTOWC,
    TITLE_IMPORT_WCTOB,
    TITLE_IMPORT_STRERROR,
    TITLE_IMPORT_CEILF,
    TITLE_IMPORT_LOG,
    TITLE_IMPORT_LOGF,
    TITLE_IMPORT_POW,
    TITLE_IMPORT_POWF,
    TITLE_IMPORT_LDEXP,
    TITLE_IMPORT_FREXP,
    TITLE_IMPORT_WORKER_CREATE,
    TITLE_IMPORT_WORKER_BEGIN_CRT,
    TITLE_IMPORT_WORKER_END_CRT,
    TITLE_IMPORT_LOAD_LIBRARY_W,
    TITLE_IMPORT_LOAD_LIBRARY_EX_A,
    TITLE_IMPORT_FREE_LIBRARY,
    TITLE_IMPORT_WASSERT,
    TITLE_IMPORT_WORKER_RESUME,
    TITLE_IMPORT_WORKER_WAIT,
    TITLE_IMPORT_WORKER_EXIT_CODE,
    TITLE_IMPORT_WORKER_CLOSE,
    TITLE_IMPORT_MODULE_HANDLE_EX_W,
    TITLE_IMPORT_CRT_AT_QUICK_EXIT,
    TITLE_IMPORT_QUICK_EXIT,
    TITLE_IMPORT_CREATE_EVENT_W,
    TITLE_IMPORT_SET_EVENT,
    TITLE_IMPORT_RESET_EVENT,
    TITLE_IMPORT_WAIT_EVENT,
    TITLE_IMPORT_WAIT_EVENT_EX,
    TITLE_IMPORT_LIMIT
};

/* Offsets from pinned native/teb.rs. This prefix carries identity and
 * last-error state only. It does not expose PE TLS, the PEB or a guest stack. */
enum { TITLE_TEB_ID = 0x48, TITLE_TEB_ERROR = 0x68, TITLE_TEB_BYTES = 0x70 };

typedef struct {
    _Alignas(16) u8 teb[TITLE_TEB_BYTES];
    u32 crtErrno;
    u64 invalidParameterHandler;
    int inInvalidParameter;
    int threadPriority;
    char crtMessage[64];
} TitleThreadContext;

/* The bounded runtime owns this record. The CRT field is outside the TEB. */
static TitleThreadContext *title_active_crt_context(const Cpu *cpu);

/* Keep the Win64 EncodePointer/DecodePointer pair in the guest process
 * context. The pinned HLE's identity pair cannot provide this contract. */
static u64 title_pointer_cookie;

static void title_pointer_cookie_set(u64 cookie) {
    title_pointer_cookie = cookie;
}

static void title_encode_pointer_import(Cpu *cpu) {
    if (!title_active_teb(cpu) || !title_pointer_cookie) {
        cpu->r[0] = 0;
        return;
    }
    u64 bits = cpu->r[1] ^ title_pointer_cookie;
    unsigned shift = (unsigned)(title_pointer_cookie & 63);
    cpu->r[0] = (bits >> shift) | (bits << ((64 - shift) & 63));
}

static void title_decode_pointer_import(Cpu *cpu) {
    if (!title_active_teb(cpu) || !title_pointer_cookie) {
        cpu->r[0] = 0;
        return;
    }
    u64 bits = cpu->r[1];
    unsigned shift = (unsigned)(title_pointer_cookie & 63);
    cpu->r[0] = ((bits << shift) | (bits >> ((64 - shift) & 63))) ^ title_pointer_cookie;
}

#ifdef TITLE_MODULE_SERVICES
#include "title_process_state.h"

typedef struct {
    u64 initial[1]; /* Explicit empty guest environment, terminated by NULL. */
    u64 current;
    int initialized;
} TitleNarrowEnvironment;

static TitleNarrowEnvironment title_narrow_environment;

#define TITLE_GUEST_PROGRAM "MetalCityGuest"
static struct {
    char program[TITLE_PROCESS_NAME_CAP];
    u64 arguments[2], current;
    u32 count;
} title_narrow_arguments;

/* Based on the process-owned argv in BareMetalVI-iOS ucrt/runtime.rs.
 * The isolated DLL session supplies exactly one literal process name.
 * Its command line has no wildcard operands, so both modes use the vector. */
static void title_configure_narrow_argv_import(Cpu *cpu) {
    TitleThreadContext *context = title_active_crt_context(cpu);
    u32 mode = (u32)cpu->r[1];
    cpu->r[0] = 22;
    if (!context) return;
    if (mode > 2) {
        context->crtErrno = 22;
        return;
    }
    if (mode != 0) {
        const char *name = title_process_image_name();
        size_t length = name ? title_process_state->imageLength + 1 : sizeof TITLE_GUEST_PROGRAM;
        memcpy(title_narrow_arguments.program, name ? name : TITLE_GUEST_PROGRAM, length);
        title_narrow_arguments.arguments[0] = (u64)title_narrow_arguments.program;
        title_narrow_arguments.arguments[1] = 0;
        title_narrow_arguments.current = (u64)title_narrow_arguments.arguments;
        title_narrow_arguments.count = 1;
    }
    cpu->r[0] = 0;
}

static void title_narrow_argc_slot_import(Cpu *cpu) {
    cpu->r[0] = title_active_crt_context(cpu) ? (u64)&title_narrow_arguments.count : 0;
}

static void title_narrow_argv_slot_import(Cpu *cpu) {
    cpu->r[0] = title_active_crt_context(cpu) ? (u64)&title_narrow_arguments.current : 0;
}

static void title_narrow_arguments_reset(void) {
    memset(&title_narrow_arguments, 0, sizeof title_narrow_arguments);
}

/* Adapted from BareMetalVI-iOS ucrt/runtime.rs::environment. Preserve the
 * initial vector and keep the live pointer in a separate guest-owned cell. */
static int title_ensure_narrow_environment(const Cpu *cpu) {
    if (!title_active_crt_context(cpu)) return 0;
    if (!title_narrow_environment.initialized) {
        title_narrow_environment.initial[0] = 0;
        title_narrow_environment.current = (u64)title_narrow_environment.initial;
        title_narrow_environment.initialized = 1;
    }
    return 1;
}

static void title_init_narrow_environment_import(Cpu *cpu) {
    cpu->r[0] = title_ensure_narrow_environment(cpu) ? 0u : UINT32_MAX;
}

static void title_get_initial_narrow_environment_import(Cpu *cpu) {
    cpu->r[0] = title_ensure_narrow_environment(cpu) ? (u64)title_narrow_environment.initial : 0;
}

static void title_narrow_environment_slot_import(Cpu *cpu) {
    cpu->r[0] = title_ensure_narrow_environment(cpu) ? (u64)&title_narrow_environment.current : 0;
}

static void title_narrow_environment_reset(void) {
    memset(&title_narrow_environment, 0, sizeof title_narrow_environment);
}
#endif

static void title_teb_initialize(u8 *teb, u32 processID, u32 threadID) {
    memset(teb, 0, TITLE_TEB_BYTES);
    st64(teb + 0x30, (u64)teb);
    st64(teb + 0x40, processID);
    st64(teb + TITLE_TEB_ID, threadID);
}

static void title_thread_id_import(Cpu *cpu) {
    u8 *teb = title_active_teb(cpu);
    cpu->r[0] = teb ? ld32(teb + TITLE_TEB_ID) : 0;
}

static void title_get_last_error_import(Cpu *cpu) {
    u8 *teb = title_active_teb(cpu);
    cpu->r[0] = teb ? ld32(teb + TITLE_TEB_ERROR) : 0;
}

static void title_set_last_error_import(Cpu *cpu) {
    u8 *teb = title_active_teb(cpu);
    if (teb) st32(teb + TITLE_TEB_ERROR, (u32)cpu->r[1]);
}

/* Pinned host_posix/system.rs uses the Win64 current-process pseudo handle.
 * The value never enters the owned handle table. */
static void title_current_process_import(Cpu *cpu) {
    cpu->r[0] = UINT64_MAX;
}

#ifdef TITLE_MODULE_SERVICES
static void title_get_process_id_import(Cpu *cpu) {
    cpu->r[0] = cpu->r[1] == UINT64_MAX && title_active_teb(cpu) ? title_process_id() : 0;
    if (!cpu->r[0] && title_active_teb(cpu)) st32(title_active_teb(cpu) + TITLE_TEB_ERROR, 6);
}
#endif

enum { TITLE_HEAP_SLOTS = 64, TITLE_HEAP_BUDGET = 1024 * 1024, TITLE_STRING_LIMIT = 65536 };
static struct { u8 *pointer; u8 *backing; u32 bytes, charged; u64 attributes; } title_heap[TITLE_HEAP_SLOTS];
static u32 title_heap_bytes;

static void title_heap_clear(void) {
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
        if (title_heap[i].backing) title_host_release(title_heap[i].backing);
    }
    memset(title_heap, 0, sizeof title_heap);
    title_heap_bytes = 0;
}

static int title_access(u64 ptr, u32 width, u32 required, u32 forbidden) {
    if (title_guest_range(ptr, width, required, forbidden)) return 1;
    if (required & ~0xc0000000u || forbidden & 0xc0000000u) return 0;
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
        u64 base = (u64)title_heap[i].pointer;
        if (base && ptr >= base && ptr - base < title_heap[i].bytes &&
            width <= title_heap[i].bytes - (ptr - base)) return 1;
    }
    return 0;
}

/* The pinned UCRT uses Win64 size_t and turns zero-sized requests into
 * one-byte host allocations. This diagnostic bounds ownership and capacity. */
static u64 title_heap_allocate_owned(u64 bytes, int zero, u32 alignment, u64 attributes) {
    if (!bytes) bytes = 1;
    u32 padding = alignment > 16 ? alignment - 1 : 0;
    if (padding <= TITLE_HEAP_BUDGET - title_heap_bytes && bytes <= TITLE_HEAP_BUDGET - title_heap_bytes - padding) {
        for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
            if (title_heap[i].pointer) continue;
            u32 charged = (u32)bytes + padding;
            u8 *backing = title_host_allocate(charged);
            if (!backing) break;
            if ((u64)backing % 16) {
                title_host_release(backing);
                break;
            }
            u8 *pointer = (u8 *)(((u64)backing + padding) & ~((u64)alignment - 1));
            if (zero) memset(pointer, 0, (size_t)bytes);
            title_heap[i].pointer = pointer;
            title_heap[i].backing = backing;
            title_heap[i].bytes = (u32)bytes;
            title_heap[i].charged = charged;
            title_heap[i].attributes = attributes;
            title_heap_bytes += charged;
            return (u64)pointer;
        }
    }
    return 0;
}

static u64 title_heap_allocate(u64 bytes, int zero) {
    return title_heap_allocate_owned(bytes, zero, 16, UINT64_MAX);
}

static int title_heap_free_owned(u64 address, u64 attributes) {
    if (!address) return 1;
    for (unsigned i = 0; i < TITLE_HEAP_SLOTS; ++i) {
        if ((u64)title_heap[i].pointer != address || title_heap[i].attributes != attributes) continue;
        title_host_release(title_heap[i].backing);
        title_heap_bytes -= title_heap[i].charged;
        memset(&title_heap[i], 0, sizeof title_heap[i]);
        return 1;
    }
    return 0;
}

/* The console layout follows BareMetalVI-iOS modules/xmem.rs. Host-owned
 * metadata keeps the allocation header outside guest-addressable memory. */
static void title_xmem_alloc_default_import(Cpu *cpu) {
    u64 attributes = cpu->r[2];
    unsigned log_alignment = (unsigned)(attributes >> 24 & 31);
    cpu->r[0] = 0;
    if ((attributes >> 29) || (attributes >> 16 & 255) == 128 || log_alignment > 16) return;
    cpu->r[0] = title_heap_allocate_owned(cpu->r[1], 0, 1u << (log_alignment < 4 ? 4 : log_alignment), attributes);
}

static void title_xmem_free_default_import(Cpu *cpu) {
    if (cpu->r[1] && (cpu->r[2] == UINT64_MAX || !title_heap_free_owned(cpu->r[1], cpu->r[2])))
        rt_trap("XMemFreeDefault: unsupported or unowned allocation");
}

static void title_xmem_tools_available_import(Cpu *cpu) { cpu->r[0] = 0; }

static int title_callback_available(const Cpu *cpu, u64 address);
static u32 title_call_new_handler(u64 address, u64 bytes);
static struct {
    u64 handler;
    int mode, running;
} title_new_state;

static void title_new_reset(void) { memset(&title_new_state, 0, sizeof title_new_state); }

static u32 title_new_retry(Cpu *cpu, u64 bytes) {
    if (!title_new_state.handler || title_new_state.running) return 0;
    if (!title_callback_available(cpu, title_new_state.handler)) {
        rt_trap("CRT new handler is no longer callable");
        return 0;
    }
    title_new_state.running = 1;
    u32 retry = title_call_new_handler(title_new_state.handler, bytes);
    title_new_state.running = 0;
    return retry;
}

static void title_callnewh_import(Cpu *cpu) {
    cpu->r[0] = title_active_crt_context(cpu) ? title_new_retry(cpu, cpu->r[1]) : 0;
}

static void title_set_new_mode_import(Cpu *cpu) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    cpu->r[0] = UINT32_MAX;
    if (!thread) return;
    if ((u32)cpu->r[1] > 1) {
        thread->crtErrno = 22;
        return;
    }
    cpu->r[0] = title_new_state.mode;
    title_new_state.mode = (u32)cpu->r[1];
}

static void title_query_new_mode_import(Cpu *cpu) { cpu->r[0] = title_new_state.mode; }
static void title_query_new_handler_import(Cpu *cpu) { cpu->r[0] = title_new_state.handler; }

static void title_set_new_handler_import(Cpu *cpu) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    u64 target = cpu->r[1];
    cpu->r[0] = 0;
    if (!thread) return;
    if (target && !title_callback_available(cpu, target)) {
        thread->crtErrno = 22;
        return;
    }
    cpu->r[0] = title_new_state.handler;
    title_new_state.handler = target;
}

static u64 title_crt_allocate(Cpu *cpu, u64 bytes, int zero) {
    u64 result = title_heap_allocate(bytes, zero);
    TitleThreadContext *thread = title_active_crt_context(cpu);
    for (unsigned attempt = 0; !result && thread && title_new_state.mode && attempt < 8; ++attempt) {
        if (!title_new_retry(cpu, bytes)) break;
        result = title_heap_allocate(bytes, zero);
    }
    if (!result && thread) thread->crtErrno = 12;
    return result;
}

static void title_malloc_import(Cpu *cpu) {
    cpu->r[0] = title_crt_allocate(cpu, cpu->r[1], 0);
}

static void title_calloc_import(Cpu *cpu) {
    u64 count = cpu->r[1], width = cpu->r[2];
    if (width && count > UINT64_MAX / width) {
        TitleThreadContext *thread = title_active_crt_context(cpu);
        if (thread) thread->crtErrno = 12;
        cpu->r[0] = 0;
        return;
    }
    cpu->r[0] = title_crt_allocate(cpu, count * width, 1);
}

static void title_free_import(Cpu *cpu) {
    title_heap_free_owned(cpu->r[1], UINT64_MAX);
}

static void title_realloc_import(Cpu *cpu) {
    u64 address = cpu->r[1], bytes = cpu->r[2];
    TitleThreadContext *thread = title_active_crt_context(cpu);
    cpu->r[0] = 0;
    if (!thread) return;
    if (!address) {
        cpu->r[0] = title_crt_allocate(cpu, bytes, 0);
        return;
    }
    for (unsigned attempt = 0; attempt <= 8; ++attempt) {
        unsigned i = 0;
        while (i < TITLE_HEAP_SLOTS &&
               ((u64)title_heap[i].pointer != address || title_heap[i].attributes != UINT64_MAX)) ++i;
        if (i == TITLE_HEAP_SLOTS) {
            thread->crtErrno = 22;
            return;
        }
        if (!bytes) {
            title_free_import(cpu);
            return;
        }
        u32 old = title_heap[i].bytes;
        if (bytes <= TITLE_HEAP_BUDGET - (title_heap_bytes - old)) {
            u8 *replacement = title_host_allocate((u32)bytes);
            if (replacement && !((u64)replacement % 16)) {
                memcpy(replacement, title_heap[i].pointer, (size_t)(bytes < old ? bytes : old));
                title_host_release(title_heap[i].backing);
                title_heap[i].pointer = replacement;
                title_heap[i].backing = replacement;
                title_heap[i].bytes = (u32)bytes;
                title_heap[i].charged = (u32)bytes;
                title_heap_bytes = title_heap_bytes - old + (u32)bytes;
                cpu->r[0] = (u64)replacement;
                return;
            }
            if (replacement) title_host_release(replacement);
        }
        if (attempt == 8 || !title_new_state.mode || !title_new_retry(cpu, bytes)) break;
    }
    cpu->r[0] = 0;
    thread->crtErrno = 12;
}

static void title_errno_import(Cpu *cpu) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    cpu->r[0] = thread ? (u64)&thread->crtErrno : 0;
}

#include "title_crt_text_imports.h"

static void title_strncmp_import(Cpu *cpu) {
    u64 a = cpu->r[1], b = cpu->r[2], n = cpu->r[8];
    for (u64 i = 0; i < n; ++i) {
        if (i == TITLE_STRING_LIMIT || i > UINT64_MAX - a || i > UINT64_MAX - b ||
            !title_access(a + i, 1, 0x40000000, 0) || !title_access(b + i, 1, 0x40000000, 0)) {
            rt_trap("title strncmp: invalid guest read or diagnostic limit");
            return;
        }
        u8 left = *(const u8 *)(a + i), right = *(const u8 *)(b + i);
        if (left != right || !left) {
            cpu->r[0] = (u32)(left == right ? 0 : left < right ? -1 : 1);
            return;
        }
    }
    cpu->r[0] = 0;
}

static u8 *title_guest_output(u64 ptr, u32 width, u32 alignment) {
    if (ptr % alignment || !title_access(ptr, width, 0x80000000, 0x20000000)) return NULL;
    return (u8 *)ptr;
}

#ifdef TITLE_MODULE_SERVICES
static void title_startup_info_w_import(Cpu *cpu) {
    /* No inherited console, desktop, or standard handles in this process. */
    u8 *address = title_guest_output(cpu->r[1], 104, 8);
    if (!address) {
        rt_trap("GetStartupInfoW output leaves the guest region");
        return;
    }
    memset(address, 0, 104);
    st32(address, 104);
}
#endif
/* Adapted from BareMetalVI-iOS host_posix/system.rs. The two words hold
 * the first entry and depth. Only the matching HLE operations use this
 * layout. The shared lock serializes header and link updates. */
static u8 title_slist_lock;

static void title_slist_acquire(void) {
    while (__atomic_test_and_set(&title_slist_lock, __ATOMIC_ACQUIRE)) {}
}

static void title_slist_release(void) {
    __atomic_clear(&title_slist_lock, __ATOMIC_RELEASE);
}

static void title_slist_reset(u8 *head) {
    st64(head, 0);
    st64(head + 8, 0);
}

static void title_slist_init_import(Cpu *cpu) {
    u8 *head = title_guest_output(cpu->r[1], 16, 16);
    if (!head) return;
    title_slist_acquire();
    title_slist_reset(head);
    title_slist_release();
}

static void title_slist_push_import(Cpu *cpu) {
    u8 *head = title_guest_output(cpu->r[1], 16, 16);
    u8 *entry = title_guest_output(cpu->r[2], 8, 16);
    cpu->r[0] = 0;
    if (!head || !entry || head == entry) return;
    title_slist_acquire();
    u64 first = ld64(head), depth = ld64(head + 8);
    if (depth != UINT64_MAX && first != (u64)entry &&
        (!first || (first != (u64)head && title_guest_output(first, 8, 16)))) {
        st64(entry, first);
        st64(head, (u64)entry);
        st64(head + 8, depth + 1);
        cpu->r[0] = first;
    }
    title_slist_release();
}

static void title_slist_flush_import(Cpu *cpu) {
    u8 *head = title_guest_output(cpu->r[1], 16, 16);
    cpu->r[0] = 0;
    if (!head) return;
    title_slist_acquire();
    u64 first = ld64(head);
    if (!first || (first != (u64)head && title_guest_output(first, 8, 16))) {
        cpu->r[0] = first;
        title_slist_reset(head);
    }
    title_slist_release();
}

/* Adapted from ucrt/string.rs::g_put_s. Scan before writing and return
 * Win64 CRT error codes. Guest invalid-parameter callbacks and errno are
 * outside this bounded adapter. */
static void title_strcpy_s_import(Cpu *cpu) {
    u64 size = cpu->r[2], source = cpu->r[8];
    cpu->r[0] = 22; /* EINVAL */
    if (!size || size > UINT32_MAX) return;
    u8 *dest = title_guest_output(cpu->r[1], (u32)size, 1);
    if (!dest) return;
    for (u32 i = 0; i < size && i < TITLE_STRING_LIMIT; ++i) {
        if (i > UINT64_MAX - source || !title_access(source + i, 1, 0x40000000, 0)) {
            dest[0] = 0;
            return;
        }
        if (*(const u8 *)(source + i) != 0) continue;
        u64 output = (u64)dest, width = i + 1;
        if (output >= source ? output - source < width : source - output < width) return;
        memcpy(dest, (const void *)source, width);
        cpu->r[0] = 0;
        return;
    }
    dest[0] = 0;
    cpu->r[0] = 34; /* ERANGE */
}

/* Adapted from BareMetalVI-iOS ucrt/convert.rs::parse_int (I32).
 * Scan only the decimal prefix in the default C locale and saturate Win64 long. */
static void title_atol_import(Cpu *cpu) {
    TitleThreadContext *context = title_active_crt_context(cpu);
    cpu->r[0] = 0;
    if (!context) return;
    u64 source = cpu->r[1];
    u32 value = 0, limit = INT32_MAX;
    int prefix = 1, negative = 0, overflow = 0;
    for (u32 i = 0; i < TITLE_STRING_LIMIT; ++i) {
        if (i > UINT64_MAX - source || !title_access(source + i, 1, 0x40000000, 0)) break;
        u8 byte = *(const u8 *)(source + i);
        if (prefix) {
            if (byte == ' ' || (byte >= '\t' && byte <= '\r')) continue;
            prefix = 0;
            if (byte == '-' || byte == '+') {
                negative = byte == '-';
                limit += negative;
                continue;
            }
        }
        if (byte < '0' || byte > '9') {
            if (overflow) context->crtErrno = 34; /* Win64 ERANGE */
            cpu->r[0] = negative ? (u32)(0u - value) : value;
            return;
        }
        u32 digit = byte - '0';
        if (value > (limit - digit) / 10) {
            value = limit;
            overflow = 1;
        } else {
            value = value * 10 + digit;
        }
    }
    context->crtErrno = 22; /* Win64 EINVAL for invalid or over-budget input */
}
/* Adapted from host_posix/ucrt/runtime.rs::_initialize_onexit_table.
 * The Win64 table holds three guest pointers. Existing lists stay intact. */
static void title_onexit_init_import(Cpu *cpu) {
    u8 *table = title_guest_output(cpu->r[1], 24, 8);
    cpu->r[0] = UINT32_MAX;
    if (!table || !title_access(cpu->r[1], 24, 0x40000000, 0)) return;
    if (!ld64(table) && !ld64(table + 8)) st64(table + 16, 0);
    cpu->r[0] = 0;
}

enum {
    TITLE_CONTEXT_BYTES = 0x4d0, TITLE_CONTEXT_GPR = 0x78,
    TITLE_CONTEXT_RIP = 0xf8, TITLE_CONTEXT_XMM = 0x1a0
};

/* Adapted from BareMetalVI-iOS title.rs::arm64::{context_of,capture_context}
 * and native/seh/context.rs::Context. Capture the guest's post-return state. */
static void title_context_from_call(const Cpu *cpu, u64 rip, u64 rsp, u8 *record) {
    memset(record, 0, TITLE_CONTEXT_BYTES);
    st32(record + 0x30, 0x10000f); /* AMD64 control, integer, segments and floating point */
    st32(record + 0x34, 0x1f80);
    st16(record + 0x38, 0x33); /* CS */
    st16(record + 0x3a, 0x2b); /* DS */
    st16(record + 0x3c, 0x2b); /* ES */
    st16(record + 0x3e, 0x53); /* FS */
    st16(record + 0x40, 0x2b); /* GS */
    st16(record + 0x42, 0x2b); /* SS */
    st32(record + 0x44, 0x246);
    memcpy(record + TITLE_CONTEXT_GPR, cpu->r, sizeof cpu->r);
    st64(record + TITLE_CONTEXT_GPR + 4 * sizeof(u64), rsp + 8);
    st64(record + TITLE_CONTEXT_RIP, rip);
    st32(record + 0x118, 0x1f80); /* MXCSR in the FXSAVE area */
    memcpy(record + TITLE_CONTEXT_XMM, cpu->x, sizeof cpu->x);
}

static void title_capture_context_import(Cpu *cpu) {
    u64 rsp = cpu->r[4];
    u8 *record = title_guest_output(cpu->r[1], TITLE_CONTEXT_BYTES, 16);
    if (!title_active_teb(cpu) || !record ||
        !title_guest_range(rsp, 8, 0x40000000, 0x20000000) || rsp > UINT64_MAX - 8) return;
    u64 rip = ld64((const void *)rsp);
    if (title_guest_range(rip, 1, 0x20000000, 0x80000000))
        title_context_from_call(cpu, rip, rsp, record);
}

/* Matches the guest CPU policy in pinned host_posix/system.rs and rt_host.c.
 * The host phone's ARM features do not enter the Win64 report. */
static void title_processor_feature_import(Cpu *cpu) {
    switch ((u32)cpu->r[1]) {
        case 6: case 8: case 10: case 12: case 13: case 14: case 17:
        case 28: case 36: case 37: case 38: case 39: case 40:
            cpu->r[0] = 1;
            break;
        default:
            cpu->r[0] = 0;
            break;
    }
}

#ifdef TITLE_MODULE_SERVICES
#include "title_module_imports.h"
#include "title_initializer_imports.h"
#include "title_exception_filters.h"
#include "title_fls_imports.h"
#include "title_critical_imports.h"
#include "title_event_imports.h"
#include "title_file_imports.h"
#include "title_crt_streams.h"
#include "title_crt_parameters.h"
#include "title_crt_secure_strings.h"
#include "title_crt_integer_imports.h"
#include "title_crt_locale_imports.h"
#include "title_crt_math_imports.h"
#include "title_root_signature.h"
#include "title_xmem_query.h"
#include "title_diagnostic_imports.h"
#include "title_srw_imports.h"

static void title_current_thread_import(Cpu *cpu) {
    cpu->r[0] = title_active_teb(cpu) ? UINT64_MAX - 1 : 0;
}

static TitleThreadContext *title_priority_thread(Cpu *cpu) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    if (!thread || cpu->r[1] != UINT64_MAX - 1) {
        title_error(cpu, 6);
        return NULL;
    }
    return thread;
}

static void title_get_thread_priority_import(Cpu *cpu) {
    TitleThreadContext *thread = title_priority_thread(cpu);
    cpu->r[0] = thread ? (u32)thread->threadPriority : INT32_MAX;
}

static void title_set_thread_priority_import(Cpu *cpu) {
    TitleThreadContext *thread = title_priority_thread(cpu);
    int32_t priority = (int32_t)cpu->r[2];
    cpu->r[0] = 0;
    if (!thread) return;
    if ((priority < -2 || priority > 2) && priority != -15 && priority != 15) {
        title_error(cpu, 87);
        return;
    }
    thread->threadPriority = priority;
    cpu->r[0] = 1;
}

static void title_get_thread_stack_limits_import(Cpu *cpu) {
    const u8 *teb = title_active_teb(cpu);
    u8 *low = title_guest_output(cpu->r[1], 8, 8), *high = title_guest_output(cpu->r[2], 8, 8);
    if (!teb || !low || !high || low == high) {
        rt_trap("invalid guest stack-limit output");
        return;
    }
    st64(low, ld64(teb + 16));
    st64(high, ld64(teb + 8));
}

/* Preserve the process policy without altering host application scheduling. */
static int title_priority_process(Cpu *cpu) {
    if (!title_active_teb(cpu)) return 0;
    if (!title_process_state || cpu->r[1] != UINT64_MAX) {
        title_error(cpu, 6);
        return 0;
    }
    return 1;
}

static void title_set_priority_boost_import(Cpu *cpu) {
    cpu->r[0] = title_priority_process(cpu);
    if (cpu->r[0]) title_process_state->priorityBoostDisabled = (u32)cpu->r[2] != 0;
}

static void title_get_priority_boost_import(Cpu *cpu) {
    cpu->r[0] = 0;
    if (!title_priority_process(cpu)) return;
    u8 *out = title_guest_output(cpu->r[2], 4, 4);
    if (!out) {
        title_error(cpu, 87);
        return;
    }
    st32(out, title_process_state->priorityBoostDisabled);
    cpu->r[0] = 1;
}
#endif

#ifdef TITLE_CHECKED_RUNTIME
static u64 title_stack_low(void);
static u64 title_stack_high(void);
static void title_virtual_unwind_import(Cpu *cpu);
static void title_raise_exception_import(Cpu *cpu);
static void title_rtl_unwind_import(Cpu *cpu);
static void title_rtl_unwind_ex_import(Cpu *cpu);
static void title_worker_create_import(Cpu *cpu);
static void title_worker_begin_crt_import(Cpu *cpu);
static void title_worker_end_crt_import(Cpu *cpu);
static void title_worker_resume_import(Cpu *cpu);
static void title_worker_wait_import(Cpu *cpu);
static void title_worker_exit_code_import(Cpu *cpu);
static void title_worker_close_import(Cpu *cpu);
#include "title_checked_runtime.h"

/* Matches upstream _seh_filter_dll for the default DLL CRT policy.
 * The native UCRT leaves dispatch to SEH for both C++ and ordinary faults. */
static void title_seh_filter_dll_import(Cpu *cpu) {
    cpu->r[0] = 0; /* EXCEPTION_CONTINUE_SEARCH */
}

static void title_terminate_process_import(Cpu *cpu) {
    if (title_active_teb(cpu) && title_boundary_active)
        (void)title_boundary_terminate_process(cpu->r[1], (u32)cpu->r[2]);
    cpu->r[0] = 0;
    title_error(cpu, 6);
}

static void title_abort_import(Cpu *cpu) {
    if (title_active_teb(cpu)) title_boundary_abort_guest();
    rt_trap("guest abort outside a supervised execution scope");
}

/* The headless guest follows the pinned UCRT default assertion stop. */
static void title_wassert_import(Cpu *cpu) {
    if (title_active_teb(cpu)) title_debug_emit("Guest CRT assertion failed");
    title_abort_import(cpu);
}

static void title_quick_exit_import(Cpu *cpu) {
    if (title_active_teb(cpu) && title_boundary_active) {
        u32 status = (u32)cpu->r[1];
        title_crt_drain_exit(cpu, &title_crt_quick_exit);
        title_boundary_stop(METALCITY_BOUNDARY_TERMINATED, status);
    }
    rt_trap("quick_exit requires a supervised guest");
}

static void title_terminate_import(Cpu *cpu) {
    if (title_active_teb(cpu)) title_boundary_terminate_guest();
    rt_trap("guest terminate outside a supervised execution scope");
}
#endif

/* Same lookup and output contract as native/seh/dispatch.rs, limited to
 * registered PE mappings and an owned writable guest output. */
static void title_pc_to_file_header_import(Cpu *cpu) {
    u64 address = cpu->r[2];
    u8 *output = address ? title_guest_output(address, 8, 8) : NULL;
    cpu->r[0] = 0;
    if (address && !output) return;
    u64 base = title_registered_pc_base(cpu->r[1]);
    if (output) st64(output, base);
    cpu->r[0] = base;
}

/* Win64 RCX, RDX, R8 and RAX. Only the registered image is available. */
static void title_copy_import(Cpu *cpu) {
    u64 dest = cpu->r[1], source = cpu->r[2], size = cpu->r[8];
    cpu->r[0] = 0;
    if (size > UINT32_MAX || !title_access(source, (u32)size, 0x40000000, 0) ||
        (size && (dest >= source ? dest - source : source - dest) < size)) return;
    u8 *output = title_guest_output(dest, (u32)size, 1);
    if (!output) return;
    if (size) memcpy(output, (const void *)source, (size_t)size);
    cpu->r[0] = dest;
}

static void title_counter_import(Cpu *cpu) {
    u8 *output = title_guest_output(cpu->r[1], 8, 8);
    cpu->r[0] = 0;
    if (!output) return;
    u64 ticks = title_monotonic_ns();
    if (ticks > INT64_MAX) return;
    st64(output, ticks);
    cpu->r[0] = 1;
}

static void title_counter_frequency_import(Cpu *cpu) {
    u8 *address = title_guest_output(cpu->r[1], 8, 8);
    if (address) st64(address, 1000000000ull);
    cpu->r[0] = address != NULL;
}

/* FILETIME is two little-endian 32-bit words. Its Win64 alignment is four. */
static void title_filetime_import(Cpu *cpu) {
    u8 *output = title_guest_output(cpu->r[1], 8, 4);
    if (!output) return;
    u64 nanoseconds = title_realtime_ns();
    if (nanoseconds == UINT64_MAX) return;
    u64 ticks = 116444736000000000ull + nanoseconds / 100;
    st32(output, (u32)ticks);
    st32(output + 4, (u32)(ticks >> 32));
}

static void title_process_id_import(Cpu *cpu) {
    cpu->r[0] = title_process_id();
}

/* Win64 return values are written by the raw adapters. All IAT values remain
 * opaque dispatch tokens owned by the pinned runtime registry. */
static const struct {
    const char *name;
    void (*handler)(Cpu *);
} title_import_adapters[TITLE_IMPORT_LIMIT] = {
#ifdef TITLE_CHECKED_RUNTIME
    [TITLE_IMPORT_SECURE_FORMAT] = {"api-ms-win-crt-stdio-l1-1-0.dll!__stdio_common_vsprintf_s", title_secure_format_import},
    [TITLE_IMPORT_VSPRINTF] = {"api-ms-win-crt-stdio-l1-1-0.dll!__stdio_common_vsprintf", title_vsprintf_import},
    [TITLE_IMPORT_VSWPRINTF] = {"api-ms-win-crt-stdio-l1-1-0.dll!__stdio_common_vswprintf", title_vswprintf_import},
    [TITLE_IMPORT_VSWPRINTF_S] = {"api-ms-win-crt-stdio-l1-1-0.dll!__stdio_common_vswprintf_s", title_vswprintf_s_import},
    [TITLE_IMPORT_VSNPRINTF_S] = {"api-ms-win-crt-stdio-l1-1-0.dll!__stdio_common_vsnprintf_s", title_vsnprintf_s_import},
    [TITLE_IMPORT_VSNWPRINTF_S] = {"api-ms-win-crt-stdio-l1-1-0.dll!__stdio_common_vsnwprintf_s", title_vsnwprintf_s_import},
    [TITLE_IMPORT_VFPRINTF] = {"api-ms-win-crt-stdio-l1-1-0.dll!__stdio_common_vfprintf", title_vfprintf_import},
    [TITLE_IMPORT_VIRTUAL_UNWIND] = {"api-ms-win-core-rtlsupport-l1-1-0.dll!RtlVirtualUnwind", title_virtual_unwind_import},
    [TITLE_IMPORT_TERMINATE_PROCESS] = {"api-ms-win-core-processthreads-l1-1-0.dll!TerminateProcess", title_terminate_process_import},
    [TITLE_IMPORT_ABORT] = {"api-ms-win-crt-runtime-l1-1-0.dll!abort", title_abort_import},
    [TITLE_IMPORT_TERMINATE] = {"api-ms-win-crt-runtime-l1-1-0.dll!terminate", title_terminate_import},
    [TITLE_IMPORT_SEH_FILTER_DLL] = {"api-ms-win-crt-runtime-l1-1-0.dll!_seh_filter_dll", title_seh_filter_dll_import},
    [TITLE_IMPORT_RAISE_EXCEPTION] = {"api-ms-win-core-errorhandling-l1-1-0.dll!RaiseException", title_raise_exception_import},
    [TITLE_IMPORT_RTL_UNWIND] = {"api-ms-win-core-rtlsupport-l1-1-0.dll!RtlUnwind", title_rtl_unwind_import},
    [TITLE_IMPORT_RTL_UNWIND_EX] = {"api-ms-win-core-rtlsupport-l1-1-0.dll!RtlUnwindEx", title_rtl_unwind_ex_import},
    [TITLE_IMPORT_WORKER_CREATE] = {"CreateThread", title_worker_create_import},
    [TITLE_IMPORT_WORKER_BEGIN_CRT] = {"_beginthreadex", title_worker_begin_crt_import},
    [TITLE_IMPORT_WORKER_END_CRT] = {"_endthreadex", title_worker_end_crt_import},
    [TITLE_IMPORT_WASSERT] = {"_wassert", title_wassert_import},
    [TITLE_IMPORT_QUICK_EXIT] = {"quick_exit", title_quick_exit_import},
    [TITLE_IMPORT_WORKER_RESUME] = {"ResumeThread", title_worker_resume_import},
    [TITLE_IMPORT_WORKER_WAIT] = {"WaitForSingleObject", title_worker_wait_import},
    [TITLE_IMPORT_WORKER_EXIT_CODE] = {"GetExitCodeThread", title_worker_exit_code_import},
    [TITLE_IMPORT_WORKER_CLOSE] = {"CloseHandle", title_worker_close_import},
#endif
    [TITLE_IMPORT_COPY] = {"vcruntime140.dll!memcpy", title_copy_import},
    [TITLE_IMPORT_COUNTER] = {"api-ms-win-core-profile-l1-1-0.dll!QueryPerformanceCounter", title_counter_import},
    [TITLE_IMPORT_COUNTER_FREQUENCY] = {"api-ms-win-core-profile-l1-1-0.dll!QueryPerformanceFrequency", title_counter_frequency_import},
    [TITLE_IMPORT_REALLOC] = {"api-ms-win-crt-heap-l1-1-0.dll!realloc", title_realloc_import},
    [TITLE_IMPORT_ERRNO] = {"api-ms-win-crt-runtime-l1-1-0.dll!_errno", title_errno_import},
    [TITLE_IMPORT_STRLEN] = {"api-ms-win-crt-string-l1-1-0.dll!strlen", title_strlen_import},
    [TITLE_IMPORT_STRNCNT] = {"api-ms-win-crt-string-l1-1-0.dll!__strncnt", title_strncnt_import},
    [TITLE_IMPORT_WCSLEN] = {"api-ms-win-crt-string-l1-1-0.dll!wcslen", title_wcslen_import},
    [TITLE_IMPORT_WCSNLEN] = {"api-ms-win-crt-string-l1-1-0.dll!wcsnlen", title_wcsnlen_import},
    [TITLE_IMPORT_STRCMP] = {"api-ms-win-crt-string-l1-1-0.dll!strcmp", title_strcmp_import},
    [TITLE_IMPORT_STRICMP] = {"api-ms-win-crt-string-l1-1-0.dll!_stricmp", title_stricmp_import},
    [TITLE_IMPORT_STRNICMP] = {"api-ms-win-crt-string-l1-1-0.dll!_strnicmp", title_strnicmp_import},
    [TITLE_IMPORT_WCSCMP] = {"api-ms-win-crt-string-l1-1-0.dll!wcscmp", title_wcscmp_import},
    [TITLE_IMPORT_STRCSPN] = {"api-ms-win-crt-string-l1-1-0.dll!strcspn", title_strcspn_import},
    [TITLE_IMPORT_WCSDUP] = {"api-ms-win-crt-string-l1-1-0.dll!_wcsdup", title_wcsdup_import},
    [TITLE_IMPORT_ISUPPER] = {"api-ms-win-crt-string-l1-1-0.dll!isupper", title_isupper_import},
    [TITLE_IMPORT_ISLOWER] = {"api-ms-win-crt-string-l1-1-0.dll!islower", title_islower_import},
    [TITLE_IMPORT_ISDIGIT] = {"api-ms-win-crt-string-l1-1-0.dll!isdigit", title_isdigit_import},
    [TITLE_IMPORT_ISSPACE] = {"api-ms-win-crt-string-l1-1-0.dll!isspace", title_isspace_import},
    [TITLE_IMPORT_ISXDIGIT] = {"api-ms-win-crt-string-l1-1-0.dll!isxdigit", title_isxdigit_import},
    [TITLE_IMPORT_ISALPHA] = {"api-ms-win-crt-string-l1-1-0.dll!isalpha", title_isalpha_import},
    [TITLE_IMPORT_ISALNUM] = {"api-ms-win-crt-string-l1-1-0.dll!isalnum", title_isalnum_import},
    [TITLE_IMPORT_TOLOWER] = {"api-ms-win-crt-string-l1-1-0.dll!tolower", title_tolower_import},
    [TITLE_IMPORT_TOUPPER] = {"api-ms-win-crt-string-l1-1-0.dll!toupper", title_toupper_import},
    [TITLE_IMPORT_FILETIME] = {"api-ms-win-core-sysinfo-l1-1-0.dll!GetSystemTimeAsFileTime", title_filetime_import},
    [TITLE_IMPORT_PROCESS_ID] = {"api-ms-win-core-processthreads-l1-1-0.dll!GetCurrentProcessId", title_process_id_import},
    [TITLE_IMPORT_MALLOC] = {"api-ms-win-crt-heap-l1-1-0.dll!malloc", title_malloc_import},
    [TITLE_IMPORT_CALLOC] = {"api-ms-win-crt-heap-l1-1-0.dll!calloc", title_calloc_import},
    [TITLE_IMPORT_FREE] = {"api-ms-win-crt-heap-l1-1-0.dll!free", title_free_import},
    [TITLE_IMPORT_STRNCMP] = {"api-ms-win-crt-string-l1-1-0.dll!strncmp", title_strncmp_import},
    [TITLE_IMPORT_THREAD_ID] = {"api-ms-win-core-processthreads-l1-1-0.dll!GetCurrentThreadId", title_thread_id_import},
    [TITLE_IMPORT_GET_LAST_ERROR] = {"api-ms-win-core-errorhandling-l1-1-0.dll!GetLastError", title_get_last_error_import},
    [TITLE_IMPORT_SET_LAST_ERROR] = {"api-ms-win-core-errorhandling-l1-1-0.dll!SetLastError", title_set_last_error_import},
    [TITLE_IMPORT_CURRENT_PROCESS] = {"api-ms-win-core-processthreads-l1-1-0.dll!GetCurrentProcess", title_current_process_import},
    [TITLE_IMPORT_PC_TO_FILE_HEADER] = {"api-ms-win-core-rtlsupport-l1-1-0.dll!RtlPcToFileHeader", title_pc_to_file_header_import},
    [TITLE_IMPORT_SLIST_INIT] = {"api-ms-win-core-interlocked-l1-1-0.dll!InitializeSListHead", title_slist_init_import},
    [TITLE_IMPORT_SLIST_PUSH] = {"api-ms-win-core-interlocked-l1-1-0.dll!InterlockedPushEntrySList", title_slist_push_import},
    [TITLE_IMPORT_SLIST_FLUSH] = {"api-ms-win-core-interlocked-l1-1-0.dll!InterlockedFlushSList", title_slist_flush_import},
    [TITLE_IMPORT_STRCPY_S] = {"api-ms-win-crt-string-l1-1-0.dll!strcpy_s", title_strcpy_s_import},
    [TITLE_IMPORT_ONEXIT_INIT] = {"api-ms-win-crt-runtime-l1-1-0.dll!_initialize_onexit_table", title_onexit_init_import},
    [TITLE_IMPORT_PROCESSOR_FEATURE] = {"api-ms-win-core-processthreads-l1-1-1.dll!IsProcessorFeaturePresent", title_processor_feature_import},
    [TITLE_IMPORT_CAPTURE_CONTEXT] = {"api-ms-win-core-rtlsupport-l1-1-0.dll!RtlCaptureContext", title_capture_context_import},
    [TITLE_IMPORT_ENCODE_POINTER] = {"api-ms-win-core-util-l1-1-0.dll!EncodePointer", title_encode_pointer_import},
    [TITLE_IMPORT_DECODE_POINTER] = {"api-ms-win-core-util-l1-1-0.dll!DecodePointer", title_decode_pointer_import},
#ifdef TITLE_MODULE_SERVICES
    [TITLE_IMPORT_CREATE_FILE_A] = {"CreateFileA", title_create_file_a_import},
    [TITLE_IMPORT_CREATE_FILE_W] = {"CreateFileW", title_create_file_w_import},
    [TITLE_IMPORT_CREATE_FILE_2] = {"CreateFile2", title_create_file_2_import},
    [TITLE_IMPORT_READ_FILE] = {"ReadFile", title_read_file_import},
    [TITLE_IMPORT_CLOSE_FILE] = {"CloseHandle", title_close_file_import},
    [TITLE_IMPORT_CREATE_EVENT_W] = {"CreateEventW", title_create_event_w_import},
    [TITLE_IMPORT_SET_EVENT] = {"SetEvent", title_set_event_import},
    [TITLE_IMPORT_RESET_EVENT] = {"ResetEvent", title_reset_event_import},
    [TITLE_IMPORT_WAIT_EVENT] = {"WaitForSingleObject", title_wait_event_import},
    [TITLE_IMPORT_WAIT_EVENT_EX] = {"WaitForSingleObjectEx", title_wait_event_ex_import},
    [TITLE_IMPORT_DEBUG_STRING_A] = {"OutputDebugStringA", title_debug_string_a_import},
    [TITLE_IMPORT_DEBUG_STRING_W] = {"OutputDebugStringW", title_debug_string_w_import},
    [TITLE_IMPORT_DEBUGGER_PRESENT] = {"IsDebuggerPresent", title_debugger_present_import},
    [TITLE_IMPORT_SRW_ACQUIRE] = {"AcquireSRWLockExclusive", title_srw_acquire_import},
    [TITLE_IMPORT_SRW_RELEASE] = {"ReleaseSRWLockExclusive", title_srw_release_import},
    [TITLE_IMPORT_SRW_TRY] = {"TryAcquireSRWLockExclusive", title_srw_try_import},
    [TITLE_IMPORT_SRW_INIT] = {"InitializeSRWLock", title_srw_init_import},
    [TITLE_IMPORT_CV_SLEEP_SRW] = {"SleepConditionVariableSRW", title_cv_sleep_srw_import},
    [TITLE_IMPORT_CV_INIT] = {"InitializeConditionVariable", title_cv_init_import},
    [TITLE_IMPORT_CV_WAKE_ONE] = {"WakeConditionVariable", title_cv_wake_one_import},
    [TITLE_IMPORT_CV_WAKE_ALL] = {"WakeAllConditionVariable", title_cv_wake_all_import},
    [TITLE_IMPORT_ISNAN] = {"_isnan", title_isnan_import},
    [TITLE_IMPORT_WCSTOK_S] = {"wcstok_s", title_wcstok_s_import},
    [TITLE_IMPORT_STRTOK_S] = {"strtok_s", title_strtok_s_import},
    [TITLE_IMPORT_STRTOL] = {"strtol", title_strtol_import},
    [TITLE_IMPORT_STRTOUL] = {"strtoul", title_strtoul_import},
    [TITLE_IMPORT_STRTOLL] = {"strtoll", title_strtoll_import},
    [TITLE_IMPORT_STRTOULL] = {"strtoull", title_strtoull_import},
    [TITLE_IMPORT_WCSTOULL] = {"wcstoull", title_wcstoull_import},
    [TITLE_IMPORT_ATOI] = {"atoi", title_atoi_import},
    [TITLE_IMPORT_ATOLL] = {"atoll", title_atoll_import},
    [TITLE_IMPORT_WTOI] = {"_wtoi", title_wtoi_import},
    [TITLE_IMPORT_CRITICAL_TRY] = {"TryEnterCriticalSection", title_critical_try_import},
    [TITLE_IMPORT_CV_SLEEP_CS] = {"SleepConditionVariableCS", title_cv_sleep_cs_import},
    [TITLE_IMPORT_WCSTOMBS] = {"wcstombs", title_wcstombs_import},
    [TITLE_IMPORT_MBSTOWCS] = {"mbstowcs", title_mbstowcs_import},
    [TITLE_IMPORT_BTOWC] = {"btowc", title_btowc_import},
    [TITLE_IMPORT_WCTOB] = {"wctob", title_wctob_import},
    [TITLE_IMPORT_STRERROR] = {"strerror", title_strerror_import},
    [TITLE_IMPORT_CEILF] = {"ceilf", title_ceilf_import},
    [TITLE_IMPORT_LOG] = {"log", title_log_import},
    [TITLE_IMPORT_LOGF] = {"logf", title_logf_import},
    [TITLE_IMPORT_POW] = {"pow", title_pow_import},
    [TITLE_IMPORT_POWF] = {"powf", title_powf_import},
    [TITLE_IMPORT_LDEXP] = {"ldexp", title_ldexp_import},
    [TITLE_IMPORT_FREXP] = {"frexp", title_frexp_import},
    [TITLE_IMPORT_SERIALIZE_ROOT_SIGNATURE] = {"d3d12_xs.dll!D3D12SerializeVersionedRootSignature", title_serialize_root_signature_import},
    [TITLE_IMPORT_XMEM_VIRTUAL_QUERY] = {"xmem.dll!XMemVirtualQuery", title_xmem_virtual_query_import},
    [TITLE_IMPORT_WCS_CPY_S] = {"wcscpy_s", title_wcs_cpy_s_import},
    [TITLE_IMPORT_WCS_CAT_S] = {"wcscat_s", title_wcs_cat_s_import},
    [TITLE_IMPORT_STR_CAT_S] = {"strcat_s", title_str_cat_s_import},
    [TITLE_IMPORT_STRN_CPY_S] = {"strncpy_s", title_strn_cpy_s_import},
    [TITLE_IMPORT_BLOB_QUERY] = {"ID3DBlob::QueryInterface", title_blob_query_import},
    [TITLE_IMPORT_BLOB_ADDREF] = {"ID3DBlob::AddRef", title_blob_addref_import},
    [TITLE_IMPORT_BLOB_RELEASE] = {"ID3DBlob::Release", title_blob_release_import},
    [TITLE_IMPORT_BLOB_POINTER] = {"ID3DBlob::GetBufferPointer", title_blob_pointer_import},
    [TITLE_IMPORT_BLOB_SIZE] = {"ID3DBlob::GetBufferSize", title_blob_size_import},
    [TITLE_IMPORT_FWRITE] = {"fwrite", title_fwrite_import},
    [TITLE_IMPORT_CRT_WRITE] = {"_write", title_write_import},
    [TITLE_IMPORT_FPUTC] = {"fputc", title_fputc_import},
    [TITLE_IMPORT_FPUTS] = {"fputs", title_fputs_import},
    [TITLE_IMPORT_FFLUSH] = {"fflush", title_fflush_import},
    [TITLE_IMPORT_REGISTER_ONEXIT] = {"_register_onexit_function", title_register_onexit_import},
    [TITLE_IMPORT_INVALID_PARAMETER] = {"_invalid_parameter", title_invalid_parameter_import},
    [TITLE_IMPORT_INVALID_PARAMETER_NOINFO] = {"_invalid_parameter_noinfo", title_invalid_parameter_noinfo_import},
    [TITLE_IMPORT_INVALID_PARAMETER_NORETURN] = {"_invalid_parameter_noinfo_noreturn", title_invalid_parameter_noinfo_noreturn_import},
    [TITLE_IMPORT_INVOKE_WATSON] = {"_invoke_watson", title_invoke_watson_import},
    [TITLE_IMPORT_SET_INVALID_PARAMETER_HANDLER] = {"_set_invalid_parameter_handler", title_set_invalid_parameter_handler_import},
    [TITLE_IMPORT_GET_INVALID_PARAMETER_HANDLER] = {"_get_invalid_parameter_handler", title_get_invalid_parameter_handler_import},
    [TITLE_IMPORT_SET_THREAD_INVALID_PARAMETER_HANDLER] = {"_set_thread_local_invalid_parameter_handler", title_set_thread_local_invalid_parameter_handler_import},
    [TITLE_IMPORT_GET_THREAD_INVALID_PARAMETER_HANDLER] = {"_get_thread_local_invalid_parameter_handler", title_get_thread_local_invalid_parameter_handler_import},
    [TITLE_IMPORT_GET_ERRNO] = {"_get_errno", title_get_errno_import},
    [TITLE_IMPORT_SET_ERRNO] = {"_set_errno", title_set_errno_import},
    [TITLE_IMPORT_CURRENT_THREAD] = {"GetCurrentThread", title_current_thread_import},
    [TITLE_IMPORT_GET_THREAD_PRIORITY] = {"GetThreadPriority", title_get_thread_priority_import},
    [TITLE_IMPORT_SET_THREAD_PRIORITY] = {"SetThreadPriority", title_set_thread_priority_import},
    [TITLE_IMPORT_GET_THREAD_STACK_LIMITS] = {"GetCurrentThreadStackLimits", title_get_thread_stack_limits_import},
    [TITLE_IMPORT_FOPEN] = {"fopen", title_fopen_import},
    [TITLE_IMPORT_ACRT_IOB] = {"__acrt_iob_func", title_acrt_iob_import},
    [TITLE_IMPORT_LOCALE_LOCK] = {"_lock_locales", title_locale_lock_import},
    [TITLE_IMPORT_LOCALE_UNLOCK] = {"_unlock_locales", title_locale_unlock_import},
    [TITLE_IMPORT_SETLOCALE] = {"setlocale", title_setlocale_import},
    [TITLE_IMPORT_LOCALECONV] = {"localeconv", title_localeconv_import},
    [TITLE_IMPORT_LOCALE_PCTYPE] = {"__pctype_func", title_locale_pctype_import},
    [TITLE_IMPORT_LOCALE_NAMES] = {"___lc_locale_name_func", title_locale_names_import},
    [TITLE_IMPORT_LOCALE_CODEPAGE] = {"C-locale codepage", title_locale_codepage_import},
    [TITLE_IMPORT_LOCALE_MB_MAX] = {"___mb_cur_max_func", title_locale_mb_max_import},
    [TITLE_IMPORT_WFOPEN] = {"_wfopen", title_wfopen_import},
    [TITLE_IMPORT_FSOPEN] = {"_fsopen", title_fsopen_import},
    [TITLE_IMPORT_WFSOPEN] = {"_wfsopen", title_wfsopen_import},
    [TITLE_IMPORT_CRT_OPEN] = {"_open", title_open_import},
    [TITLE_IMPORT_CRT_WOPEN] = {"_wopen", title_wopen_import},
    [TITLE_IMPORT_FCLOSE] = {"fclose", title_fclose_import},
    [TITLE_IMPORT_CRT_CLOSE] = {"_close", title_close_import},
    [TITLE_IMPORT_FREAD] = {"fread", title_fread_import},
    [TITLE_IMPORT_CRT_READ] = {"_read", title_read_import},
    [TITLE_IMPORT_FGETC] = {"fgetc", title_fgetc_import},
    [TITLE_IMPORT_FSEEK] = {"fseek", title_fseek_import},
    [TITLE_IMPORT_FSEEKI64] = {"_fseeki64", title_fseeki64_import},
    [TITLE_IMPORT_LSEEKI64] = {"_lseeki64", title_lseeki64_import},
    [TITLE_IMPORT_FTELL] = {"ftell", title_ftell_import},
    [TITLE_IMPORT_FTELLI64] = {"_ftelli64", title_ftelli64_import},
    [TITLE_IMPORT_FGETPOS] = {"fgetpos", title_fgetpos_import},
    [TITLE_IMPORT_FSETPOS] = {"fsetpos", title_fsetpos_import},
    [TITLE_IMPORT_FERROR] = {"ferror", title_ferror_import},
    [TITLE_IMPORT_FEOF] = {"feof", title_feof_import},
    [TITLE_IMPORT_CLEARERR] = {"clearerr", title_clearerr_import},
    [TITLE_IMPORT_REWIND] = {"rewind", title_rewind_import},
    [TITLE_IMPORT_CALLNEWH] = {"_callnewh", title_callnewh_import},
    [TITLE_IMPORT_SET_NEW_MODE] = {"_set_new_mode", title_set_new_mode_import},
    [TITLE_IMPORT_QUERY_NEW_MODE] = {"_query_new_mode", title_query_new_mode_import},
    [TITLE_IMPORT_SET_NEW_HANDLER] = {"_set_new_handler", title_set_new_handler_import},
    [TITLE_IMPORT_QUERY_NEW_HANDLER] = {"_query_new_handler", title_query_new_handler_import},
    [TITLE_IMPORT_SET_PRIORITY_BOOST] = {"SetProcessPriorityBoost", title_set_priority_boost_import},
    [TITLE_IMPORT_GET_PRIORITY_BOOST] = {"GetProcessPriorityBoost", title_get_priority_boost_import},
    [TITLE_IMPORT_FILE_SIZE_EX] = {"GetFileSizeEx", title_file_size_ex_import},
    [TITLE_IMPORT_FILE_SEEK] = {"SetFilePointer", title_file_seek_import},
    [TITLE_IMPORT_FILE_SEEK_EX] = {"SetFilePointerEx", title_file_seek_ex_import},
    [TITLE_IMPORT_XMEM_ALLOC_DEFAULT] = {"xmem.dll!XMemAllocDefault", title_xmem_alloc_default_import},
    [TITLE_IMPORT_XMEM_FREE_DEFAULT] = {"xmem.dll!XMemFreeDefault", title_xmem_free_default_import},
    [TITLE_IMPORT_XMEM_TOOLS_AVAILABLE] = {"xmem.dll!XMemIsToolsMemAvailable", title_xmem_tools_available_import},
    [TITLE_IMPORT_CRITICAL_INIT_BASIC] = {"InitializeCriticalSection", title_critical_init_basic_import},
    [TITLE_IMPORT_CRITICAL_INIT_SPIN] = {"InitializeCriticalSectionAndSpinCount", title_critical_init_spin_import},
    [TITLE_IMPORT_COMMAND_LINE_A] = {"api-ms-win-core-processenvironment-l1-1-0.dll!GetCommandLineA", title_command_line_a_import},
    [TITLE_IMPORT_COMMAND_LINE_W] = {"api-ms-win-core-processenvironment-l1-1-0.dll!GetCommandLineW", title_command_line_w_import},
    [TITLE_IMPORT_STARTUP_INFO_W] = {"api-ms-win-core-processthreads-l1-1-0.dll!GetStartupInfoW", title_startup_info_w_import},
    [TITLE_IMPORT_GET_PROCESS_ID] = {"api-ms-win-core-processthreads-l1-1-0.dll!GetProcessId", title_get_process_id_import},
    [TITLE_IMPORT_MODULE_FILENAME_A] = {"api-ms-win-core-libraryloader-l1-2-0.dll!GetModuleFileNameA", title_module_filename_a_import},
    [TITLE_IMPORT_FILETIME_PRECISE] = {"api-ms-win-core-sysinfo-l1-2-0.dll!GetSystemTimePreciseAsFileTime", title_filetime_import},
    [TITLE_IMPORT_MODULE_HANDLE_A] = {"api-ms-win-core-libraryloader-l1-2-0.dll!GetModuleHandleA", title_module_handle_a_import},
    [TITLE_IMPORT_MODULE_HANDLE_W] = {"api-ms-win-core-libraryloader-l1-2-0.dll!GetModuleHandleW", title_module_handle_w_import},
    [TITLE_IMPORT_MODULE_FILENAME] = {"api-ms-win-core-libraryloader-l1-2-0.dll!GetModuleFileNameW", title_module_filename_import},
    [TITLE_IMPORT_PROC_ADDRESS] = {"api-ms-win-core-libraryloader-l1-2-0.dll!GetProcAddress", title_proc_address_import},
    [TITLE_IMPORT_LOOKUP_FUNCTION] = {"api-ms-win-core-rtlsupport-l1-1-0.dll!RtlLookupFunctionEntry", title_lookup_function_import},
    [TITLE_IMPORT_INITTERM] = {"api-ms-win-crt-runtime-l1-1-0.dll!_initterm", title_initterm_import},
    [TITLE_IMPORT_INITTERM_E] = {"api-ms-win-crt-runtime-l1-1-0.dll!_initterm_e", title_initterm_e_import},
    [TITLE_IMPORT_LOAD_LIBRARY_A] = {"api-ms-win-core-libraryloader-l1-2-1.dll!LoadLibraryA", title_load_library_a_import},
    [TITLE_IMPORT_LOAD_LIBRARY_EX_W] = {"api-ms-win-core-libraryloader-l1-2-0.dll!LoadLibraryExW", title_load_library_ex_w_import},
    [TITLE_IMPORT_LOAD_LIBRARY_W] = {"LoadLibraryW", title_load_library_w_import},
    [TITLE_IMPORT_LOAD_LIBRARY_EX_A] = {"LoadLibraryExA", title_load_library_ex_a_import},
    [TITLE_IMPORT_FREE_LIBRARY] = {"FreeLibrary", title_free_library_import},
    [TITLE_IMPORT_MODULE_HANDLE_EX_W] = {"GetModuleHandleExW", title_module_handle_ex_w_import},
    [TITLE_IMPORT_DISABLE_THREAD_CALLS] = {"api-ms-win-core-libraryloader-l1-2-0.dll!DisableThreadLibraryCalls", title_disable_thread_calls_import},
    [TITLE_IMPORT_FLS_ALLOC] = {"api-ms-win-core-fibers-l1-1-0.dll!FlsAlloc", title_fls_alloc_import},
    [TITLE_IMPORT_FLS_FREE] = {"api-ms-win-core-fibers-l1-1-0.dll!FlsFree", title_fls_free_import},
    [TITLE_IMPORT_FLS_GET] = {"api-ms-win-core-fibers-l1-1-0.dll!FlsGetValue", title_fls_get_import},
    [TITLE_IMPORT_FLS_SET] = {"api-ms-win-core-fibers-l1-1-0.dll!FlsSetValue", title_fls_set_import},
    [TITLE_IMPORT_EXECUTE_ONEXIT] = {"api-ms-win-crt-runtime-l1-1-0.dll!_execute_onexit_table", title_execute_onexit_import},
    [TITLE_IMPORT_CRT_ATEXIT] = {"api-ms-win-crt-runtime-l1-1-0.dll!_crt_atexit", title_crt_atexit_import},
    [TITLE_IMPORT_CRT_AT_QUICK_EXIT] = {"_crt_at_quick_exit", title_crt_at_quick_exit_import},
    [TITLE_IMPORT_CEXIT] = {"api-ms-win-crt-runtime-l1-1-0.dll!_cexit", title_cexit_import},
    [TITLE_IMPORT_SET_UNHANDLED_FILTER] = {"api-ms-win-core-errorhandling-l1-1-0.dll!SetUnhandledExceptionFilter", title_set_unhandled_filter_import},
    [TITLE_IMPORT_UNHANDLED_FILTER] = {"api-ms-win-core-errorhandling-l1-1-0.dll!UnhandledExceptionFilter", title_unhandled_exception_filter_import},
    [TITLE_IMPORT_ATOL] = {"api-ms-win-crt-convert-l1-1-0.dll!atol", title_atol_import},
    [TITLE_IMPORT_INIT_NARROW_ENV] = {"api-ms-win-crt-runtime-l1-1-0.dll!_initialize_narrow_environment", title_init_narrow_environment_import},
    [TITLE_IMPORT_GET_INITIAL_NARROW_ENV] = {"api-ms-win-crt-runtime-l1-1-0.dll!_get_initial_narrow_environment", title_get_initial_narrow_environment_import},
    [TITLE_IMPORT_NARROW_ENV_SLOT] = {"api-ms-win-crt-runtime-l1-1-0.dll!__p__environ", title_narrow_environment_slot_import},
    [TITLE_IMPORT_CONFIGURE_NARROW_ARGV] = {"api-ms-win-crt-runtime-l1-1-0.dll!_configure_narrow_argv", title_configure_narrow_argv_import},
    [TITLE_IMPORT_NARROW_ARGC_SLOT] = {"api-ms-win-crt-runtime-l1-1-0.dll!__p___argc", title_narrow_argc_slot_import},
    [TITLE_IMPORT_NARROW_ARGV_SLOT] = {"api-ms-win-crt-runtime-l1-1-0.dll!__p___argv", title_narrow_argv_slot_import},
    [TITLE_IMPORT_CRITICAL_INIT] = {"api-ms-win-core-synch-l1-1-0.dll!InitializeCriticalSectionEx", title_critical_init_import},
    [TITLE_IMPORT_CRITICAL_ENTER] = {"api-ms-win-core-synch-l1-1-0.dll!EnterCriticalSection", title_critical_enter_import},
    [TITLE_IMPORT_CRITICAL_LEAVE] = {"api-ms-win-core-synch-l1-1-0.dll!LeaveCriticalSection", title_critical_leave_import},
    [TITLE_IMPORT_CRITICAL_DELETE] = {"api-ms-win-core-synch-l1-1-0.dll!DeleteCriticalSection", title_critical_delete_import},
#endif
};
