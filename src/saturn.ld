OUTPUT_FORMAT("elf32-sh")
ENTRY(_start)
SECTIONS {
  . = 0x06004000;
  .text : { *(.start) *(.text .text.*) *(.rodata .rodata.*) *(.data .data.*) . = ALIGN(4); }
  __bss_start = .;
  .bss : { *(.bss .bss.* COMMON) . = ALIGN(4); }
  __bss_end = .;
  .high 0x060DE800 : { *(.high) *(.high.data) . = ALIGN(4); }     /* 1.BIN */
  ASSERT(SIZEOF(.high) < 0xD800, "1.BIN runs into the announcer")
  .far 0x060D8000 (NOLOAD) : { *(.far) }            /* behind the sprite lists and before 1.BIN, main() clears it */
  ASSERT(SIZEOF(.far) < 0x6800, "too much behind the sprite lists")
  ASSERT(__bss_end < 0x06018000, "program runs into the stage data")
}
