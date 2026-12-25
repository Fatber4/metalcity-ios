        .text
        .globl metalcity_runtime_guest
        .seh_proc metalcity_runtime_guest
metalcity_runtime_guest:
        subq    $40, %rsp
        .seh_stackalloc 40
        .seh_endprologue
        movq    guest_data_pointer(%rip), %r10
        movl    (%r10), %eax
        addl    %ecx, %eax
        cmpl    $0, %edx
        je      .Ldone
        movl    %eax, %ecx
        cmpl    $1, %edx
        je      .Lfirst
        cmpl    $2, %edx
        je      .Lsecond
        cmpl    $3, %edx
        je      .Lbad_inside
        cmpl    $4, %edx
        je      .Lbad_outside
        callq   *__imp_metalcity_host_transform(%rip)
        xorl    $170, %eax
        jmp     .Ldone
.Lfirst:
        movq    guest_first_pointer(%rip), %r10
        jmp     .Lindirect
.Lsecond:
        movq    guest_second_pointer(%rip), %r10
        jmp     .Lindirect
.Lbad_inside:
        leaq    guest_initialized(%rip), %r10
        jmp     .Lindirect
.Lbad_outside:
        movl    $1, %r10d
.Lindirect:
        callq   *%r10
.Ldone:
        addq    $40, %rsp
        retq
        .seh_endproc

        .globl metalcity_guest_first
        .seh_proc metalcity_guest_first
metalcity_guest_first:
        .seh_endprologue
        leal    19(%rcx), %eax
        retq
        .seh_endproc

        .globl metalcity_guest_second
        .seh_proc metalcity_guest_second
metalcity_guest_second:
        .seh_endprologue
        leal    7(%rcx,%rcx,2), %eax
        retq
        .seh_endproc

        .data
        .p2align 3
guest_data_pointer:
        .quad guest_initialized
guest_first_pointer:
        .quad metalcity_guest_first
guest_second_pointer:
        .quad metalcity_guest_second
guest_initialized:
        .long 41
