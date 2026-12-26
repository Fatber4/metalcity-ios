        .text
        .globl binding_run
        .seh_proc binding_run
binding_run:
        subq    $40, %rsp
        .seh_stackalloc 40
        .seh_endprologue
        leaq    copy_destination(%rip), %rcx
        movq    copy_pointer(%rip), %rdx
        movl    $4, %r8d
        callq   *__imp_memcpy(%rip)
        leaq    clock_output(%rip), %rcx
        callq   *__imp_QueryPerformanceCounter(%rip)
        leaq    clock_output(%rip), %rcx
        callq   *__imp_GetSystemTimeAsFileTime(%rip)
        callq   *__imp_GetCurrentProcessId(%rip)
        callq   *__imp_synthetic_unknown(%rip)
        addq    $40, %rsp
        retq
        .seh_endproc

        .data
        .p2align 3
copy_pointer:
        .quad copy_source
copy_source:
        .long 29
copy_destination:
        .long 0
clock_output:
        .quad 0
