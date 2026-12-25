#ifndef STUB_DIS_H
#define STUB_DIS_H
#include "bfd.h"
#include <stdio.h>
typedef struct disassemble_info {
  unsigned long mach;
  void *stream;
  int (*fprintf_func) (void *, const char *, ...);
  int (*read_memory_func) (bfd_vma, bfd_byte *, unsigned int, struct disassemble_info *);
  void (*memory_error_func) (int, bfd_vma, struct disassemble_info *);
  void (*print_address_func) (bfd_vma, struct disassemble_info *);
} disassemble_info;
void opcodes_error_handler (const char *, ...);
int print_insn_v850 (bfd_vma, disassemble_info *);
#endif
