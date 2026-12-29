/* Only C frames inside an exclusive guest session may use this scope.
 * The supervisor owns resources and performs cleanup after scope_run returns. */
#include <setjmp.h>
#include "TitleBoundaryABI.h"

typedef struct {
    jmp_buf continuation;
    MetalCityBoundaryCase *result;
    uint32_t limit;
    uintptr_t hostFrame;
} TitleBoundaryScope;

static _Thread_local TitleBoundaryScope *title_boundary_active;
static _Thread_local const uint32_t *title_boundary_cancel;

static void title_boundary_stop(uint32_t outcome, uint32_t status) {
    TitleBoundaryScope *scope = title_boundary_active;
    if (!scope) return;
    scope->result->outcome = outcome;
    scope->result->status = status;
#ifdef _WIN32
    longjmp(scope->continuation, 1);
#else
    _longjmp(scope->continuation, 1);
#endif
}

/* The pinned host calls this before its fatal trap path. Scope ownership
 * keeps ordinary host traps outside the guest supervisor. */
static void title_boundary_runtime_trap(const char *reason) {
    uint32_t status = reason && !strcmp(reason, "int3/ud2")
        ? METALCITY_BOUNDARY_ILLEGAL_INSTRUCTION : 0;
    title_boundary_stop(METALCITY_BOUNDARY_RUNTIME_TRAP, status);
}

/* Clang instruments only the compiler-generated guest units. The hook
 * has no allocation, lock or callback into the app. */
void __sanitizer_cov_trace_pc(void) {
    TitleBoundaryScope *scope = title_boundary_active;
    if (!scope) return;
    if (title_boundary_cancel && __atomic_load_n(title_boundary_cancel, __ATOMIC_ACQUIRE))
        title_boundary_stop(METALCITY_BOUNDARY_THREAD_CANCELLED, 0);
    if (scope->result->checks == scope->limit)
        title_boundary_stop(METALCITY_BOUNDARY_BUDGET, 0);
    uintptr_t frame = (uintptr_t)__builtin_frame_address(0);
    if (frame < scope->hostFrame && scope->hostFrame - frame > 65536)
        title_boundary_stop(METALCITY_BOUNDARY_BUDGET, 1);
    ++scope->result->checks;
}

typedef uint32_t (*TitleBoundaryBody)(void *);

static int title_boundary_run(TitleBoundaryBody body, void *input, uint32_t limit,
                              MetalCityBoundaryCase *result) {
    if (title_boundary_active || !body || !result || !limit) return 0;
    TitleBoundaryScope scope;
    scope.result = result;
    scope.limit = limit;
    scope.hostFrame = (uintptr_t)__builtin_frame_address(0);
    *result = (MetalCityBoundaryCase){0};
    title_boundary_active = &scope;
#ifdef _WIN32
    if (setjmp(scope.continuation) == 0) {
#else
    if (_setjmp(scope.continuation) == 0) {
#endif
        result->status = body(input);
        result->outcome = METALCITY_BOUNDARY_RETURNED;
    }
    title_boundary_active = NULL;
    return 1;
}

/* Guest process semantics borrowed from modules/kernel.rs and ucrt/runtime.rs.
 * This session exposes only the current-process pseudo handle and the default
 * CRT termination policy. An invalid handle returns FALSE, with guest error 6. */
static int title_boundary_terminate_process(uint64_t handle, uint32_t status) {
    if (handle != UINT64_MAX) return 0;
    title_boundary_stop(METALCITY_BOUNDARY_TERMINATED, status);
    return 0;
}

static void title_boundary_abort_guest(void) {
    title_boundary_stop(METALCITY_BOUNDARY_ABORTED, 3);
}

static void title_boundary_terminate_guest(void) {
    title_boundary_stop(METALCITY_BOUNDARY_CPP_TERMINATED, 3);
}
