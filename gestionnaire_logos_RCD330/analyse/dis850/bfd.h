#ifndef STUB_BFD_H
#define STUB_BFD_H
#include <stdint.h>
#include <stdbool.h>
typedef uint64_t bfd_vma;
typedef unsigned char bfd_byte;
#define bfd_mach_v850 1
#define bfd_mach_v850e 'E'
#define bfd_mach_v850e1 '1'
#define bfd_mach_v850e2 0x4532
#define bfd_mach_v850e2v3 0x45325633
#define bfd_mach_v850e3v5 0x45335635
#define ARRAY_SIZE(a) (sizeof (a) / sizeof ((a)[0]))
#define ATTRIBUTE_UNUSED __attribute__((unused))
#define ATTRIBUTE_NORETURN __attribute__((noreturn))
static inline unsigned long bfd_getl16 (const void *p) { const unsigned char *b = p; return b[0] | (b[1] << 8); }
static inline unsigned long bfd_getl32 (const void *p) { const unsigned char *b = p; return (unsigned long) b[0] | ((unsigned long) b[1] << 8) | ((unsigned long) b[2] << 16) | ((unsigned long) b[3] << 24); }
enum { BFD_RELOC_NONE, BFD_RELOC_16, BFD_RELOC_32, BFD_RELOC_HI16, BFD_RELOC_LO16, BFD_RELOC_V850_16_PCREL, BFD_RELOC_V850_16_S1, BFD_RELOC_V850_16_SPLIT_OFFSET, BFD_RELOC_V850_17_PCREL, BFD_RELOC_V850_22_PCREL, BFD_RELOC_V850_23, BFD_RELOC_V850_32_ABS, BFD_RELOC_V850_32_PCREL, BFD_RELOC_V850_9_PCREL, BFD_RELOC_V850_CALLT_6_7_OFFSET, BFD_RELOC_V850_LO16_SPLIT_OFFSET, BFD_RELOC_V850_TDA_4_4_OFFSET, BFD_RELOC_V850_TDA_4_5_OFFSET, BFD_RELOC_V850_TDA_6_8_OFFSET, BFD_RELOC_V850_TDA_7_7_OFFSET, BFD_RELOC_V850_TDA_7_8_OFFSET };
#endif
