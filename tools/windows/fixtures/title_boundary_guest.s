        .text
        .globl boundary_guest
        .seh_proc boundary_guest
boundary_guest:
        subq    $88, %rsp
        .seh_stackalloc 88
        .seh_endprologue
        cmpl    $1, %ecx
        je      loop
        cmpl    $2, %ecx
        je      invalid
        cmpl    $3, %ecx
        je      stop_process
        cmpl    $4, %ecx
        je      abort_case
        cmpl    $5, %ecx
        je      terminate_case
        cmpl    $6, %ecx
        je      nested
        cmpl    $7, %ecx
        je      illegal_instruction
        callq   boundary_helper
done:
        addq    $88, %rsp
        retq
loop:
        incq    (%rsp)
        jmp     loop
invalid:
        movl    $1, %eax
        callq   *%rax
        jmp     returned_early
illegal_instruction:
        callq   *__imp_boundary_trap(%rip)
        jmp     returned_early
stop_process:
        movl    $1, %ecx
        movl    $99, %edx
        callq   *__imp_TerminateProcess(%rip)
        testl   %eax, %eax
        jne     returned_early
        movq    $-1, %rcx
        movl    $42, %edx
        callq   *__imp_TerminateProcess(%rip)
        jmp     returned_early
abort_case:
        callq   *__imp_abort(%rip)
        jmp     returned_early
terminate_case:
        callq   *__imp_terminate(%rip)
        jmp     returned_early
nested:
        # Fifth argument and va_list in sixth argument on the Win64 stack.
        movq    $0, 32(%rsp)
        leaq    48(%rsp), %rax
        movq    %rax, 40(%rsp)
        movq    $-7, 48(%rsp)
        movabsq $0x4004000000000000, %rax
        movq    %rax, 56(%rsp)
        leaq    72(%rsp), %rax
        movq    %rax, 64(%rsp)
        movq    $33, 72(%rsp)
        callq   *__imp_nested_guest(%rip)
returned_early:
        movl    $-1, %eax
        jmp     done
        .seh_endproc

        .seh_proc boundary_helper
boundary_helper:
        .seh_endprologue
        movl    $41, %eax
        retq
        .seh_endproc
