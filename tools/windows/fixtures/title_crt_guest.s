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
        movl    $8, %ecx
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
