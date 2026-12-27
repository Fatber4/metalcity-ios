        .text
        .globl boundary_trap
        .seh_proc boundary_trap
boundary_trap:
        .seh_endprologue
        ud2
        .seh_endproc
