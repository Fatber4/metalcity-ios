#include <math.h>

/* Preserve the pinned UCRT libm approach and translate the result classes
 * into guest errno. The guest supplies XMM registers, including XMM1 for
 * the second floating argument, regardless of the host calling convention. */
static void title_math_errno(Cpu *cpu, double a, double b, double result) {
    TitleThreadContext *thread = title_active_crt_context(cpu);
    if (!thread) return;
    if (isnan(result) && !isnan(a) && !isnan(b)) thread->crtErrno = 33;
    else if (isinf(result) && isfinite(a) && isfinite(b)) thread->crtErrno = 34;
}

static void title_ceilf_import(Cpu *cpu) {
    cpu->x[0].f[0] = ceilf(cpu->x[0].f[0]);
}

static void title_log_import(Cpu *cpu) {
    double input = cpu->x[0].g[0], result = log(input);
    title_math_errno(cpu, input, 0, result);
    cpu->x[0].g[0] = result;
}

static void title_logf_import(Cpu *cpu) {
    float input = cpu->x[0].f[0], result = logf(input);
    title_math_errno(cpu, input, 0, result);
    cpu->x[0].f[0] = result;
}

static void title_pow_import(Cpu *cpu) {
    double base = cpu->x[0].g[0], exponent = cpu->x[1].g[0], result = pow(base, exponent);
    title_math_errno(cpu, base, exponent, result);
    cpu->x[0].g[0] = result;
}

static void title_powf_import(Cpu *cpu) {
    float base = cpu->x[0].f[0], exponent = cpu->x[1].f[0], result = powf(base, exponent);
    title_math_errno(cpu, base, exponent, result);
    cpu->x[0].f[0] = result;
}

static void title_ldexp_import(Cpu *cpu) {
    double input = cpu->x[0].g[0], result = ldexp(input, (int32_t)cpu->r[2]);
    title_math_errno(cpu, input, 0, result);
    cpu->x[0].g[0] = result;
}

static void title_frexp_import(Cpu *cpu) {
    u8 *out = title_guest_output(cpu->r[2], 4, 4);
    if (!out) {
        rt_trap("frexp exponent output leaves writable guest memory");
        return;
    }
    double input = cpu->x[0].g[0];
    int exponent = -1;
    if (isfinite(input)) cpu->x[0].g[0] = frexp(input, &exponent);
    st32(out, (u32)exponent);
}
