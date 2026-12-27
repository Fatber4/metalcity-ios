        .text
        .globl switch_probe
        .seh_proc switch_probe
switch_probe:
        .seh_endprologue
        leaq    __ImageBase(%rip), %r8
        cmpl    $5, %ecx
        jbe     .Ldispatch
        movl    $-1, %eax
        retq
.Ldispatch:
        movslq  %ecx, %rax
        movzbl  .Lremap@IMGREL(%r8,%rax), %eax
        movl    .Ltargets@IMGREL(%r8,%rax,4), %edx
        addq    %r8, %rdx
        jmpq    *%rdx
.Lfirst:
        movl    $10, %eax
        retq
.Lsecond:
        movl    $20, %eax
        retq
.Lthird:
        movl    $30, %eax
        retq
        .p2align 2
.Ltargets:
        .rva    .Lfirst, .Lsecond, .Lthird
.Lremap:
        .byte   0, 1, 2, 2, 1, 0
        .seh_endproc

        .globl round_probe
        .seh_proc round_probe
round_probe:
        .seh_endprologue
        movups  (%rcx), %xmm0
        movups  16(%rcx), %xmm1
        roundss $10, %xmm1, %xmm0
        movups  %xmm0, (%rdx)
        roundsd $10, 24(%rcx), %xmm0
        movups  %xmm0, 16(%rdx)
        retq
        .seh_endproc
