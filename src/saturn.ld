OUTPUT_FORMAT("elf32-sh")
ENTRY(_start)
SECTIONS {
  . = 0x06004000;
  .text : { *(.start) *(.text .text.*) *(.rodata .rodata.*) *(.data .data.*) . = ALIGN(4); }
  __bss_start = .;
  .bss : { *(.bss .bss.* COMMON) . = ALIGN(4); }
  __bss_end = .;
  .high 0x060E0000 : { *(.high) . = ALIGN(4); }     /* 1.BIN */
  ASSERT(SIZEOF(.high) < 0xC000, "1.BIN runs into the announcer")
  .far 0x060DC000 (NOLOAD) : { *(.far) }            /* behind the sprite lists, main() clears it */
  ASSERT(__bss_end < 0x06018000, "program runs into the stage data")
}
