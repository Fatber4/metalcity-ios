        .text
        .macro invoke op
        movl $\op, %ecx
        callq *__imp_metalcity_guest_file_call(%rip)
        .endm
        .macro reject status
        movabsq $(0x8000000000000000 + \status), %r11
        cmpq %r11, %rax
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
        movl $2048, %edx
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
        movabsq $4294971392, %r11
        cmpq %r11, %rax
        jb fail
        movl %ebx, %edx
        xorl %r8d, %r8d
        movl $4, %r9d
        invoke 5
        reject 2
        movl %ebx, %edx
        movabsq $-1, %r8
        movl %esi, %r9d
        shlq $32, %r9
        orq $4, %r9
        invoke 5
        reject 12
        movl %ebx, %edx
        xorl %r8d, %r8d
        movl %esi, %r9d
        shlq $32, %r9
        orq $2049, %r9
        invoke 5
        reject 3
        xorl %edx, %edx
        xorl %r8d, %r8d
        xorl %r9d, %r9d
        invoke 5
        reject 4
next_read:
        invoke 10
        testq %rax, %rax
        js fail
        je finished
        movq %rax, %r13
        invoke 11
        movl %esi, %r9d
        shlq $32, %r9
        orq %rax, %r9
        movq %r13, %r8
        decq %r8
        movl %ebx, %edx
        invoke 5
        testq %rax, %rax
        js fail
        testl $3, %eax
        jne fail
        movl %eax, %r12d
        xorl %edi, %edi
        movl %esi, %r13d
        testl %r12d, %r12d
        je submit
word_loop:
        movl %r13d, %edx
        invoke 12
        testq %rax, %rax
        js fail
        addl %eax, %edi
        addl $4, %r13d
        subl $4, %r12d
        jne word_loop
submit:
        movl %edi, %edx
        invoke 8
        testq %rax, %rax
        jne fail
        jmp next_read
finished:
        movl %ebx, %edx
        invoke 6
        testq %rax, %rax
        jne fail
        movl %ebx, %edx
        invoke 6
        reject 4
        movl %esi, %edx
        invoke 2
        testq %rax, %rax
        jne fail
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
