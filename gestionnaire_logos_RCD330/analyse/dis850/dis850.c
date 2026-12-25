/* Petit frontal : désassemblage linéaire d'un binaire brut RH850. */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "disassemble.h"
static unsigned char *buf; static size_t len; static char out[512]; static int pos;
static int pr (void *s, const char *f, ...) { va_list a; va_start (a, f); int n = vsnprintf (out + pos, sizeof out - pos, f, a); va_end (a); pos += n; return n; }
static int rd (bfd_vma m, bfd_byte *b, unsigned n, disassemble_info *i) { if (m + n > len) return 1; memcpy (b, buf + m, n); return 0; }
static void er (int s, bfd_vma m, disassemble_info *i) { }
static void ad (bfd_vma m, disassemble_info *i) { pr (0, "0x%lx", (unsigned long) (m & 0xffffffff)); }
void opcodes_error_handler (const char *f, ...) { }
int main (int c, char **v)
{
  if (c < 2) return 2;
  FILE *f = fopen (v[1], "rb"); if (!f) return 1;
  fseek (f, 0, SEEK_END); len = ftell (f); rewind (f); buf = malloc (len);
  if (fread (buf, 1, len, f) != len) return 1;
  size_t a = c > 2 ? strtoul (v[2], 0, 0) : 0, e = c > 3 ? strtoul (v[3], 0, 0) : len;
  disassemble_info i = { bfd_mach_v850e3v5, 0, pr, rd, er, ad };
  while (a < e) {
    pos = 0; out[0] = 0;
    int n = print_insn_v850 (a, &i);
    if (n <= 0) { n = 2; pos = 0; pr (0, ".short\t?"); }
    printf ("%06zx\t%d\t%s\n", a, n, out);
    a += n;
  }
  return 0;
}
