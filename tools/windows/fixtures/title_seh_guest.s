        .text
        .globl  seh_guest
        .seh_proc seh_guest
seh_guest:
        subq    $88, %rsp
        .seh_stackalloc 88
        .seh_endprologue
        .seh_handler seh_language, @except, @unwind
        movl    %ecx, seh_mode(%rip)
        movl    $0, seh_cleanups(%rip)
        movq    $93, 48(%rsp)
        movl    $0xe1230101, %ecx
        xorl    %edx, %edx
        cmpl    $4, seh_mode(%rip)
        sete    %dl
        movl    $1, %r8d
        leaq    48(%rsp), %r9
        cmpl    $8, seh_mode(%rip)
        jne     guarded
        movq    $1, %r9
guarded:
        callq   *__imp_RaiseException(%rip)
        movl    $41, %eax
        addq    $88, %rsp
        retq
landing:
        addl    seh_cleanups(%rip), %eax
        addq    $88, %rsp
        retq
        .seh_handlerdata
        .long   1
        .rva    guarded, landing, seh_language, landing
        .text
        .seh_endproc

        .seh_proc seh_language
seh_language:
        subq    $1320, %rsp
        .seh_stackalloc 1320
        .seh_endprologue
        testl   $2, 4(%rcx)
        jnz     seh_cleanup
        cmpl    $0xe1230101, (%rcx)
        jne     seh_search
        cmpl    $1, 24(%rcx)
        jne     seh_search
        cmpq    $93, 32(%rcx)
        jne     seh_search
        movl    seh_mode(%rip), %eax
        cmpl    $1, %eax
        je      seh_unwind_ex
        cmpl    $2, %eax
        je      seh_unwind
        cmpl    $3, %eax
        je      seh_unsupported
        cmpl    $5, %eax
        je      seh_bad_target
        cmpl    $6, %eax
        je      seh_nested_call
        cmpl    $7, %eax
        je      seh_loop
        cmpl    $9, %eax
        je      seh_search
        jmp     seh_continue
seh_nested_call:
        callq   seh_nested
        cmpl    $51, %eax
        jne     seh_unsupported
seh_continue:
        xorl    %eax, %eax
        jmp     seh_handler_return
seh_unwind_ex:
        leaq    64(%rsp), %rax
        movq    %rax, 32(%rsp)
        movq    $0, 40(%rsp)
        movq    %rdx, %rcx
        leaq    landing(%rip), %rdx
        xorl    %r8d, %r8d
        movl    $77, %r9d
        callq   *__imp_RtlUnwindEx(%rip)
        jmp     seh_unsupported
seh_bad_target:
        movq    %rdx, %rcx
        movq    $1, %rdx
        jmp     seh_unwind_args
seh_unwind:
        movq    %rdx, %rcx
        leaq    landing(%rip), %rdx
seh_unwind_args:
        xorl    %r8d, %r8d
        movl    $88, %r9d
        callq   *__imp_RtlUnwind(%rip)
seh_unsupported:
        movl    $3, %eax
        jmp     seh_handler_return
seh_cleanup:
        incl    seh_cleanups(%rip)
seh_search:
        movl    $1, %eax
seh_handler_return:
        addq    $1320, %rsp
        retq
seh_loop:
        jmp     seh_loop
        .seh_endproc

        .seh_proc seh_nested
seh_nested:
        subq    $40, %rsp
        .seh_stackalloc 40
        .seh_endprologue
        .seh_handler seh_nested_language, @except
        movl    $0xe1230102, %ecx
        xorl    %edx, %edx
        xorl    %r8d, %r8d
        xorl    %r9d, %r9d
seh_nested_range:
        callq   *__imp_RaiseException(%rip)
        movl    $51, %eax
        addq    $40, %rsp
        retq
seh_nested_pad:
        movl    $-1, %eax
        addq    $40, %rsp
        retq
        .seh_handlerdata
        .long   1
        .rva    seh_nested_range, seh_nested_pad, seh_nested_language, seh_nested_pad
        .text
        .seh_endproc

        .seh_proc seh_nested_language
seh_nested_language:
        .seh_endprologue
        xorl    %eax, %eax
        cmpl    $0xe1230102, (%rcx)
        setne   %al
        retq
        .seh_endproc

        .globl memory_guest
        .seh_proc memory_guest
memory_guest:
        subq    $72, %rsp
        .seh_stackalloc 72
        .seh_endprologue
        movq    %rcx, 40(%rsp)
        movq    %rdx, 48(%rsp)
        movl    $16, %ecx
        callq   *__imp_malloc(%rip)
        testq   %rax, %rax
        jz      memory_failure
        movq    %rax, 56(%rsp)
        cmpq    $0, 40(%rsp)
        je      memory_valid
        leaq    memory_clean(%rip), %rcx
        callq   *__imp__crt_atexit(%rip)
        testl   %eax, %eax
        jnz     memory_failure
        xorl    %ecx, %ecx
        callq   *__imp_FlsAlloc(%rip)
        cmpl    $-1, %eax
        je      memory_failure
        leaq    memory_lock(%rip), %rcx
        xorl    %edx, %edx
        xorl    %r8d, %r8d
        callq   *__imp_InitializeCriticalSectionEx(%rip)
        testl   %eax, %eax
        jz      memory_failure
        leaq    memory_lock(%rip), %rcx
        callq   *__imp_EnterCriticalSection(%rip)
        movl    $13, memory_dirty(%rip)
        movq    40(%rsp), %rcx
        movq    56(%rsp), %rdx
        cmpq    $1, %rcx
        je      memory_read_null
        cmpq    $2, %rcx
        je      memory_vector
        cmpq    $3, %rcx
        je      memory_protection
        cmpq    $4, %rcx
        je      memory_atomic
        cmpq    $5, %rcx
        je      memory_terminate
        cmpq    $6, %rcx
        je      memory_budget
        cmpq    $7, %rcx
        je      memory_exception
        cmpq    $8, %rcx
        jne     memory_failure
        movq    $-4, %rdx
        movq    (%rdx), %rax
        jmp     memory_failure
memory_read_null:
        xorl    %edx, %edx
        movq    (%rdx), %rax
        jmp     memory_failure
memory_vector:
        pxor    %xmm0, %xmm0
        movdqu  %xmm0, 1(%rdx)
        jmp     memory_failure
memory_protection:
        movq    48(%rsp), %rdx
        movb    $0, (%rdx)
        jmp     memory_failure
memory_atomic:
        lock incq 1(%rdx)
        jmp     memory_failure
memory_terminate:
        movq    $-1, %rcx
        movl    $73, %edx
        callq   *__imp_TerminateProcess(%rip)
        jmp     memory_failure
memory_budget:
        jmp     memory_budget
memory_exception:
        movl    $0xe1230103, %ecx
        xorl    %edx, %edx
        xorl    %r8d, %r8d
        xorl    %r9d, %r9d
        callq   *__imp_RaiseException(%rip)
        jmp     memory_failure
memory_valid:
        cmpl    $0, memory_dirty(%rip)
        jne     memory_failure
        movq    48(%rsp), %r8
        cmpw    $0x5a4d, (%r8)
        jne     memory_failure
        movq    $9, (%rax)
        movq    $0, 8(%rax)
        lock incq (%rax)
        movdqu  (%rax), %xmm0
        movdqu  %xmm0, (%rax)
        movq    %rdi, 32(%rsp)
        movq    %rsi, 64(%rsp)
        movq    %rax, %rsi
        leaq    8(%rax), %rdi
        movl    $4, %ecx
        rep movsb
        movq    32(%rsp), %rdi
        movq    64(%rsp), %rsi
        cmpl    $10, 8(%rax)
        jne     memory_failure
        movq    %rax, %rcx
        callq   *__imp_free(%rip)
        leaq    memory_clean(%rip), %rcx
        callq   *__imp__crt_atexit(%rip)
        testl   %eax, %eax
        jnz     memory_failure
        callq   *__imp__cexit(%rip)
        movl    memory_dirty(%rip), %eax
        jmp     memory_return
memory_failure:
        xorl    %eax, %eax
memory_return:
        addq    $72, %rsp
        retq
        .seh_endproc

        .seh_proc memory_clean
memory_clean:
        .seh_endprologue
        movl    $41, memory_dirty(%rip)
        retq
        .seh_endproc

        .globl tls_probe
tls_probe:
        movq    %gs:0x58, %rax
        movq    (%rax), %rax
        movl    (%rax), %edx
        addl    4(%rax), %edx
        movl    %ecx, 4(%rax)
        movl    %edx, %eax
        retq

        .globl tls_fixture_callback
tls_fixture_callback:
        cmpw    $0x5a4d, (%rcx)
        jne     tls_callback_return
        testq   %r8, %r8
        jne     tls_callback_return
        movq    %gs:0x58, %rax
        movq    (%rax), %rax
        movl    %edx, 4(%rax)
tls_callback_return:
        retq

        .globl thread_loop
thread_loop:
        testq   %rcx, %rcx
        je      thread_loop_return
        addq    $1, %rax
        jmp     thread_loop
thread_loop_return:
        retq

        .globl thread_create_guest
        .seh_proc thread_create_guest
thread_create_guest:
        subq    $56, %rsp
        .seh_stackalloc 56
        .seh_endprologue
        movq    %r8, %r10
        andl    $0x7fffffff, %r8d
        movq    %r8, 32(%rsp)
        movl    $0, 48(%rsp)
        leaq    48(%rsp), %rax
        movq    %rax, 40(%rsp)
        movq    %rcx, %r8
        movq    %rdx, %r9
        xorl    %ecx, %ecx
        xorl    %edx, %edx
        testl   %r10d, %r10d
        js      thread_begin_crt
        callq   *__imp_CreateThread(%rip)
        jmp     thread_created
thread_begin_crt:
        callq   *__imp__beginthreadex(%rip)
thread_created:
        cmpl    $0, 48(%rsp)
        jne     thread_create_return
        xorl    %eax, %eax
thread_create_return:
        addq    $56, %rsp
        retq
        .seh_endproc

        .globl thread_exit_guest
        .seh_proc thread_exit_guest
thread_exit_guest:
        subq    $40, %rsp
        .seh_stackalloc 40
        .seh_endprologue
        callq   *__imp__endthreadex(%rip)
        int3
        addq    $40, %rsp
        retq
        .seh_endproc

        .globl thread_fls_destructor
thread_fls_destructor:
        movq    %gs:0x58, %rax
        movq    (%rax), %rax
        cmpl    $3, 4(%rax)
        jne     thread_fls_return
        addl    $65536, %ecx
        movl    %ecx, 4(%rax)
thread_fls_return:
        retq

        .globl thread_notice_dllmain
thread_notice_dllmain:
        movq    %gs:0x58, %rax
        movq    (%rax), %rax
        cmpl    $2, %edx
        jne     thread_notice_detach
        cmpl    $2, 4(%rax)
        jne     thread_notice_return
        movl    $12, 4(%rax)
        jmp     thread_notice_return
thread_notice_detach:
        cmpl    $3, %edx
        jne     thread_notice_return
        movl    $13, 4(%rax)
thread_notice_return:
        movl    $1, %eax
        retq

        .globl thread_handle_guest
        .seh_proc thread_handle_guest
thread_handle_guest:
        subq    $56, %rsp
        .seh_stackalloc 56
        .seh_endprologue
        cmpl    $0, %edx
        je      thread_handle_resume
        cmpl    $1, %edx
        je      thread_handle_wait
        cmpl    $2, %edx
        je      thread_handle_exit_code
        callq   *__imp_CloseHandle(%rip)
        jmp     thread_handle_return
thread_handle_resume:
        callq   *__imp_ResumeThread(%rip)
        jmp     thread_handle_return
thread_handle_wait:
        movl    %r8d, %edx
        callq   *__imp_WaitForSingleObject(%rip)
        jmp     thread_handle_return
thread_handle_exit_code:
        leaq    40(%rsp), %rdx
        callq   *__imp_GetExitCodeThread(%rip)
        testl   %eax, %eax
        je      thread_handle_error
        movl    40(%rsp), %eax
        jmp     thread_handle_return
thread_handle_error:
        movl    $-1, %eax
thread_handle_return:
        addq    $56, %rsp
        retq
        .seh_endproc

        .globl crt_assert_guest
        .seh_proc crt_assert_guest
crt_assert_guest:
        subq    $40, %rsp
        .seh_stackalloc 40
        .seh_endprologue
        leaq    crt_assert_text(%rip), %rcx
        movq    %rcx, %rdx
        movl    $17, %r8d
        callq   *__imp__wassert(%rip)
        int3
        addq    $40, %rsp
        retq
        .seh_endproc

        .globl crt_quick_guest
        .seh_proc crt_quick_guest
crt_quick_guest:
        subq    $56, %rsp
        .seh_stackalloc 56
        .seh_endprologue
        cmpl    $1, %ecx
        je      crt_quick_result
        movl    %ecx, 40(%rsp)
        movl    $0, crt_quick_order(%rip)
        leaq    crt_quick_forbidden(%rip), %rcx
        callq   *__imp__crt_atexit(%rip)
        leaq    crt_quick_last(%rip), %rcx
        callq   *__imp__crt_at_quick_exit(%rip)
        leaq    crt_quick_first(%rip), %rcx
        cmpl    $2, 40(%rsp)
        jne     crt_quick_register
        leaq    crt_quick_interrupt(%rip), %rcx
crt_quick_register:
        callq   *__imp__crt_at_quick_exit(%rip)
        movl    $61, %ecx
        callq   *__imp_quick_exit(%rip)
        int3
crt_quick_result:
        movl    crt_quick_order(%rip), %eax
        addq    $56, %rsp
        retq
        .seh_endproc

crt_quick_first:
        movl    $1, crt_quick_order(%rip)
        retq
crt_quick_last:
        cmpl    $1, crt_quick_order(%rip)
        jne     crt_quick_forbidden
        movl    $2, crt_quick_order(%rip)
        retq
crt_quick_forbidden:
        int3
        retq
        .seh_proc crt_quick_interrupt
crt_quick_interrupt:
        subq    $40, %rsp
        .seh_stackalloc 40
        .seh_endprologue
        movq    $-1, %rcx
        movl    $62, %edx
        callq   *__imp_TerminateProcess(%rip)
        int3
        addq    $40, %rsp
        retq
        .seh_endproc

        .data
crt_assert_text: .short 65, 0
crt_quick_order: .long 0
seh_mode:       .long 0
seh_cleanups:   .long 0
memory_dirty:   .long 0
        .p2align 3
memory_lock:    .zero 40
        .quad seh_guest
