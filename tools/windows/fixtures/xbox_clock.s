        .text
        .macro invoke name
        callq *__imp_\name(%rip)
        .endm
        .globl xbox_clock
        .seh_proc xbox_clock
xbox_clock:
        pushq %rbx
        .seh_pushreg %rbx
        pushq %rsi
        .seh_pushreg %rsi
        subq $56, %rsp
        .seh_stackalloc 56
        .seh_endprologue
        movl %ecx, %esi
        leaq 32(%rsp), %rcx
        invoke QueryPerformanceFrequency
        cmpl $1, %eax
        jne fail
        movq 32(%rsp), %rax
        testq %rax, %rax
        jle fail
        leaq 40(%rsp), %rcx
        invoke QueryPerformanceCounter
        cmpl $1, %eax
        jne fail
        movq 40(%rsp), %rbx
        leaq 40(%rsp), %rcx
        invoke QueryPerformanceCounter
        cmpl $1, %eax
        jne fail
        movq 40(%rsp), %rax
        cmpq %rbx, %rax
        jb fail
        invoke GetTickCount64
        movq %rax, %rbx
        invoke GetTickCount64
        cmpq %rbx, %rax
        jb fail
        testl %esi, %esi
        je passed
        xorl %ecx, %ecx
        invoke QueryPerformanceCounter
        testl %eax, %eax
        jne fail
        leaq 41(%rsp), %rcx
        invoke QueryPerformanceFrequency
        testl %eax, %eax
        jne fail
passed:
        xorl %eax, %eax
        jmp done
fail:
        movl $1, %eax
done:
        addq $56, %rsp
        popq %rsi
        popq %rbx
        retq
        .seh_endproc
        .data
        .p2align 3
anchor:
        .quad anchor
