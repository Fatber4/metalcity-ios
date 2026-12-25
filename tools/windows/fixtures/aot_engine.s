        .text
        .globl engine_transform
        .seh_proc engine_transform
engine_transform:
        .seh_endprologue
        movq    engine_pointer(%rip), %r10
        movl    (%r10), %eax
        imull   $3, %ecx, %ecx
        addl    %ecx, %eax
        retq
        .seh_endproc

        .data
        .p2align 3
engine_pointer:
        .quad engine_value
engine_value:
        .long 17
