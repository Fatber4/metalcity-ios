        .text
        .globl title_crt_guest
        .seh_proc title_crt_guest
title_crt_guest:
        pushq   %rbx
        .seh_pushreg %rbx
        pushq   %rsi
        .seh_pushreg %rsi
        subq    $40, %rsp
        .seh_stackalloc 40
        .seh_endprologue
        callq   *__imp_GetCurrentThreadId(%rip)
        testl   %eax, %eax
        je      failed
        movl    %eax, %ebx
        callq   *__imp_GetCurrentThreadId(%rip)
        cmpl    %ebx, %eax
        jne     failed
        movabsq $0x12345678fabc1234, %rcx
        callq   *__imp_SetLastError(%rip)
        callq   *__imp_GetLastError(%rip)
        cmpl    $0xfabc1234, %eax
        jne     failed
        callq   *__imp_GetCurrentProcess(%rip)
        cmpq    $-1, %rax
        jne     failed
        movl    $48, %ecx
        callq   *__imp_malloc(%rip)
        testq   %rax, %rax
        je      failed
        movq    %rax, %rbx
        movl    $2, %ecx
        movl    $4, %edx
        callq   *__imp_calloc(%rip)
        testq   %rax, %rax
        je      free_first
        movq    %rax, %rsi
        cmpq    $0, (%rsi)
        jne     free_both
        movw    $0xff, (%rbx)
        movw    $1, (%rsi)
        movq    %rbx, %rcx
        movq    %rsi, %rdx
        movl    $8, %r8d
        callq   *__imp_strncmp(%rip)
        testl   %eax, %eax
        jle     free_both
        movq    %rsi, %rcx
        movq    %rbx, %rdx
        movl    $8, %r8d
        callq   *__imp_strncmp(%rip)
        testl   %eax, %eax
        jge     free_both
        movq    %rbx, %rcx
        movq    %rbx, %rdx
        movl    $8, %r8d
        callq   *__imp_strncmp(%rip)
        testl   %eax, %eax
        jne     free_both
        leaq    title_crt_guest(%rip), %rcx
        movq    %rbx, %rdx
        callq   *__imp_RtlPcToFileHeader(%rip)
        testq   %rax, %rax
        je      free_both
        cmpq    (%rbx), %rax
        jne     free_both
        xorl    %ecx, %ecx
        movq    %rbx, %rdx
        callq   *__imp_RtlPcToFileHeader(%rip)
        testq   %rax, %rax
        jne     free_both
        movw    $0x0061, (%rsi)
        leaq    32(%rbx), %rcx
        movl    $8, %edx
        movq    %rsi, %r8
        callq   *__imp_strcpy_s(%rip)
        testl   %eax, %eax
        jne     free_both
        cmpw    $0x0061, 32(%rbx)
        jne     free_both
        movq    %rbx, %rcx
        callq   *__imp_InitializeSListHead(%rip)
        movq    %rbx, %rcx
        leaq    16(%rbx), %rdx
        callq   *__imp_InterlockedPushEntrySList(%rip)
        testq   %rax, %rax
        jne     free_both
        movq    %rbx, %rcx
        leaq    32(%rbx), %rdx
        callq   *__imp_InterlockedPushEntrySList(%rip)
        leaq    16(%rbx), %rdx
        cmpq    %rdx, %rax
        jne     free_both
        movq    %rbx, %rcx
        callq   *__imp_InterlockedFlushSList(%rip)
        leaq    32(%rbx), %rdx
        cmpq    %rdx, %rax
        jne     free_both
        movq    %rbx, %rcx
        callq   *__imp_InterlockedFlushSList(%rip)
        testq   %rax, %rax
        jne     free_both
        xorps   %xmm0, %xmm0
        movups  %xmm0, (%rbx)
        movq    $0, 16(%rbx)
        movq    %rbx, %rcx
        callq   *__imp__initialize_onexit_table(%rip)
        testl   %eax, %eax
        jne     free_both
        movq    (%rbx), %rax
        cmpq    %rax, 8(%rbx)
        jne     free_both
        cmpq    %rax, 16(%rbx)
        jne     free_both
        movq    %rsi, %rcx
        callq   *__imp_free(%rip)
        movq    %rbx, %rcx
        callq   *__imp_free(%rip)
        movl    $17, %eax
        jmp     done
free_both:
        movq    %rsi, %rcx
        callq   *__imp_free(%rip)
free_first:
        movq    %rbx, %rcx
        callq   *__imp_free(%rip)
failed:
        xorl    %eax, %eax
done:
        addq    $40, %rsp
        popq    %rsi
        popq    %rbx
        retq
        .seh_endproc

        .data
        .p2align 3
title_crt_guest_address:
        .quad title_crt_guest
