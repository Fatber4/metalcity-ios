/* Auditable Windows x64 fixture. RCX = seed, RDX = iteration count (at most 32).
   All arithmetic is on uint32_t registers. The 40-byte frame includes the
   Windows x64 call shadow space and one local DWORD. */
        .text
        .globl metalcity_guest
        .seh_proc metalcity_guest
metalcity_guest:
#ifdef METALCITY_UNSUPPORTED_PROBE
        rdmsr
#endif
        subq    $40, %rsp
        .seh_stackalloc 40
        .seh_endprologue
        movl    %ecx, %eax
        testl   %edx, %edx
        je      .Ldone
.Lloop:
        addl    %edx, %eax
        testl   $1, %edx
        je      .Leven
        xorl    $0x55, %eax
.Leven:
        subl    $1, %edx
        jne     .Lloop
.Ldone:
        movl    %eax, 32(%rsp)
        movl    32(%rsp), %ecx
        callq   metalcity_helper
        addq    $40, %rsp
        retq
        .seh_endproc

        .seh_proc metalcity_helper
metalcity_helper:
        .seh_endprologue
        leal    7(%rcx,%rcx,2), %eax
        retq
        .seh_endproc
