        .text
        .macro invoke op
        movl $\op, %ecx
        callq *__imp_metalcity_guest_file_call(%rip)
        .endm

        .macro read offset, length
        movl %ebx, %edx
        movabsq $\offset, %r8
        movl %esi, %r9d
        shlq $32, %r9
        orq $\length, %r9
        invoke 5
        .endm

        .macro reject status
        movabsq $(0x8000000000000000 + \status), %r11
        cmpq %r11, %rax
        jne fail
        .endm

        .macro sample offset, length, expected
        read \offset, \length
        cmpq $\expected, %rax
        jne fail
        movl %eax, %r12d
        xorl %edi, %edi
        movl %esi, %r13d
        testl %r12d, %r12d
        je 2f
1:
        movl %r13d, %edx
        invoke 7
        cmpq $255, %rax
        ja fail
        addl %eax, %edi
        incl %r13d
        decl %r12d
        jne 1b
2:
        movl %edi, %edx
        invoke 8
        testq %rax, %rax
        jne fail
        .endm

        .globl guest_ssd
        .seh_proc guest_ssd
guest_ssd:
        pushq %rbx
        .seh_pushreg %rbx
        pushq %rsi
        .seh_pushreg %rsi
        pushq %rdi
        .seh_pushreg %rdi
        pushq %r12
        .seh_pushreg %r12
        pushq %r13
        .seh_pushreg %r13
        subq $32, %rsp
        .seh_stackalloc 32
        .seh_endprologue
        movl $256, %edx
        invoke 1
        testq %rax, %rax
        js fail
        movl %eax, %esi
        movl $1, %edx
        invoke 3
        testq %rax, %rax
        js fail
        movl %eax, %ebx
        movl %ebx, %edx
        invoke 4
        cmpq $12296, %rax
        jne fail
        sample 0, 8, 8
        sample 4094, 8, 8
        sample 0, 8, 8
        sample 8192, 8, 8
        sample 12292, 8, 4
        sample 4294967313, 8, 0

        read 0, 257
        reject 3
        read -1, 8
        reject 12
        movl %ebx, %edx
        xorl %r8d, %r8d
        movabsq $0xffffffff00000008, %r9
        invoke 5
        reject 2
        movl %esi, %edx
        invoke 2
        testq %rax, %rax
        jne fail
        read 0, 8
        reject 3
        movl %ebx, %edx
        invoke 6
        testq %rax, %rax
        jne fail
        read 0, 8
        reject 4
        movl %ebx, %edx
        invoke 6
        reject 4
        xorl %eax, %eax
        jmp done
fail:
        movl $1, %eax
done:
        addq $32, %rsp
        popq %r13
        popq %r12
        popq %rdi
        popq %rsi
        popq %rbx
        retq
        .seh_endproc

        .data
        .p2align 3
guest_ssd_anchor:
        .quad guest_ssd_anchor
