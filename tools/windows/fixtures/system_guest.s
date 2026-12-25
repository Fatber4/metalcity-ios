        .text
        .globl system_guest
        .seh_proc system_guest
system_guest:
        pushq %rbx
        .seh_pushreg %rbx
        subq $32, %rsp
        .seh_stackalloc 32
        .seh_endprologue
        /* Offsets and handle are returned by the deterministic fresh arena. */
        movl $1, %ecx
        movl $8, %edx
        callq *__imp_metalcity_system_call(%rip)
        movl $1, %ecx
        movl $8, %edx
        callq *__imp_metalcity_system_call(%rip)
        movl $4, %ecx
        movl $1, %edx
        callq *__imp_metalcity_system_call(%rip)
        movl %eax, %edx
        movl $7, %ecx
        movl $16, %r8d
        movl $8, %r9d
        callq *__imp_metalcity_system_call(%rip)
        movl $3, %ecx
        movl $24, %edx
        movl $16, %r8d
        movl $8, %r9d
        callq *__imp_metalcity_system_call(%rip)
        movl $9, %ecx
        movl $24, %edx
        movl $8, %r8d
        callq *__imp_metalcity_system_call(%rip)
        movl %eax, %ebx
        movl $8, %ecx
        movl $257, %edx
        callq *__imp_metalcity_system_call(%rip)
        movl $6, %ecx
        movl $257, %edx
        movl $1, %r8d
        callq *__imp_metalcity_system_call(%rip)
        movl $2, %ecx
        movl $16, %edx
        callq *__imp_metalcity_system_call(%rip)
        movl $2, %ecx
        movl $24, %edx
        callq *__imp_metalcity_system_call(%rip)
        movl %ebx, %eax
        addq $32, %rsp
        popq %rbx
        retq
        .seh_endproc

        .data
        .p2align 3
system_anchor:
        .quad system_anchor
