        .text
        .globl game_run
        .seh_proc game_run
game_run:
        pushq   %rbx
        .seh_pushreg %rbx
        subq    $32, %rsp
        .seh_stackalloc 32
        .seh_endprologue
        movl    %ecx, %ebx
        callq   *__imp_engine_transform(%rip)
        movl    %eax, %ecx
        callq   *__imp_engine_transform(%rip)
        movq    game_pointer(%rip), %r10
        addl    (%r10), %eax
        addl    %ebx, %eax
        addq    $32, %rsp
        popq    %rbx
        retq
        .seh_endproc

        .data
        .p2align 3
game_pointer:
        .quad game_value
game_value:
        .long 29
