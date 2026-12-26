! Entry point. The console BIOS loads this file to 0x06004000 and jumps here.
    .section .start, "ax"
    .global _start
_start:
    mov.l   stack, r15
    mov.l   sr_mask, r0
    ldc     r0, sr              ! interrupts off, everything is polled
    mov.l   bss_start, r1
    mov.l   bss_end, r2
    mov     #0, r0
1:  cmp/hs  r2, r1
    bt      2f
    mov.l   r0, @r1
    bra     1b
    add     #4, r1
2:  mov.l   main_addr, r0
    jsr     @r0
    nop
3:  bra     3b
    nop
    .align 2
stack:      .long 0x06100000
sr_mask:    .long 0x000000F0
bss_start:  .long __bss_start
bss_end:    .long __bss_end
main_addr:  .long _main

    .section .rodata
    .macro blob name, file
    .align 5
    .global _\name
_\name:
    .incbin "\file"
    .endm
    blob sin_data, "gen/sin.bin"
    blob sign_data, "gen/sign.bin"
    blob flag_data, "gen/flag.bin"
    blob remark_times, "gen/remarks.bin"
    blob say83_data, "gen/say83.bin"
    .align 5
    .section .high, "ax"
    blob ticker_data, "gen/ticker.bin"
    blob number_data, "gen/number.bin"
    blob arrow_data, "gen/arrow.bin"
    blob lap_data, "gen/lap.bin"
    .align 5
