"""Static analysis database for a stripped ARM (EABI5, ARM mode) ELF executable.

Builds, with capstone only:
  - section map, PLT stub -> imported symbol name
  - function starts from .ARM.exidx (+ BL targets)
  - per function: literal-pool words, BL targets, string references
  - reverse indexes: string -> functions, callee -> callers, word -> pool sites
The result is pickled next to the binary (<path>.armdb.pkl).
"""
from __future__ import annotations

import bisect
import pickle
import re
import struct
import sys
from collections import defaultdict
from pathlib import Path

from capstone import CS_ARCH_ARM, CS_MODE_ARM, Cs
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection

LDR_PC = re.compile(r"\[pc, #(-?0x[0-9a-f]+|-?\d+)\]")
ADD_PC = re.compile(r"^(r\d+|sb|sl|fp|ip), pc, #(0x[0-9a-f]+|\d+)$")


def _imm(ops: str) -> int:
    """Value of the last immediate of an operand string, rotated form ``#imm, #rot`` included."""
    parts = [t.strip() for t in ops.split(",") if t.strip().startswith("#")]
    vals = [int(t[1:], 0) for t in parts]
    if len(vals) >= 2:
        imm, rot = vals[-2], vals[-1]
        return ((imm >> rot) | (imm << (32 - rot))) & 0xFFFFFFFF if rot else imm
    return vals[-1]



class ArmDB:
    def __init__(self, path: str):
        self.path = path
        data = Path(path).read_bytes()
        self.data = data
        elf = ELFFile(open(path, "rb"))
        self.sections = {}
        for s in elf.iter_sections():
            if s["sh_addr"]:
                self.sections[s.name] = (s["sh_addr"], s["sh_size"], s["sh_offset"], s["sh_type"])
        # loadable segments for va->offset
        self.segs = []
        for seg in elf.iter_segments():
            if seg["p_type"] == "PT_LOAD":
                self.segs.append((seg["p_vaddr"], seg["p_filesz"], seg["p_offset"], seg["p_memsz"]))
        # dynamic symbols / imports
        dynsym = elf.get_section_by_name(".dynsym")
        self.dynsyms = {}
        for i, sym in enumerate(dynsym.iter_symbols()):
            self.dynsyms[i] = (sym.name, sym["st_value"], sym["st_shndx"])
        self.exports = {v[1]: v[0] for v in self.dynsyms.values() if v[1] and v[2] != "SHN_UNDEF"}
        relplt = elf.get_section_by_name(".rel.plt")
        self.got2name = {}
        if isinstance(relplt, RelocationSection):
            for r in relplt.iter_relocations():
                self.got2name[r["r_offset"]] = self.dynsyms[r["r_info_sym"]][0]
        reldyn = elf.get_section_by_name(".rel.dyn")
        self.reldyn = {}
        if isinstance(reldyn, RelocationSection):
            for r in reldyn.iter_relocations():
                self.reldyn[r["r_offset"]] = self.dynsyms[r["r_info_sym"]][0]
        self.plt = {}
        self._parse_plt()

    # ------------------------------------------------------------------ memory
    def off(self, va: int):
        for vaddr, filesz, offset, memsz in self.segs:
            if vaddr <= va < vaddr + filesz:
                return offset + va - vaddr
        return None

    def u32(self, va: int):
        o = self.off(va)
        if o is None or o + 4 > len(self.data):
            return None
        return struct.unpack_from("<I", self.data, o)[0]

    def bytes_at(self, va: int, n: int):
        o = self.off(va)
        return self.data[o : o + n] if o is not None else None

    def cstr(self, va: int, maxlen: int = 400):
        o = self.off(va)
        if o is None:
            return None
        end = self.data.find(b"\0", o, o + maxlen)
        if end < 0:
            return None
        raw = self.data[o:end]
        try:
            s = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None
        if len(s) < 2 or any((ord(c) < 32 and c not in "\t\n\r") for c in s):
            return None
        return s

    def in_sec(self, va: int, name: str):
        s = self.sections.get(name)
        return s is not None and s[0] <= va < s[0] + s[1]

    # --------------------------------------------------------------------- plt
    def _parse_plt(self):
        addr, size, offset, _ = self.sections[".plt"]
        md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        code = self.data[offset : offset + size]
        insns = list(md.disasm_lite(code, addr))
        # glibc/binutils ARM PLT entry: add ip, pc, #X ; add ip, ip, #Y ; ldr pc, [ip, #Z]!
        for i in range(len(insns) - 2):
            a0, _, m0, o0 = insns[i]
            a1, _, m1, o1 = insns[i + 1]
            a2, _, m2, o2 = insns[i + 2]
            if m0 == "add" and o0.startswith("ip, pc, #") and m1 == "add" and m2 == "ldr" and "[ip, #" in o2:
                x = _imm(o0)
                y = _imm(o1)
                z = int(o2.split("#")[1].rstrip("]!"), 0)
                got = a0 + 8 + x + y + z
                name = self.got2name.get(got)
                if name:
                    self.plt[a0] = name

    # ---------------------------------------------------------------- analysis
    def build(self):
        tx_addr, tx_size, tx_off, _ = self.sections[".text"]
        self.text_lo, self.text_hi = tx_addr, tx_addr + tx_size
        # function starts from exidx
        starts = set()
        ex = self.sections.get(".ARM.exidx")
        if ex:
            ea, es, eo, _ = ex
            for i in range(0, es, 8):
                w0 = struct.unpack_from("<I", self.data, eo + i)[0]
                off31 = w0 & 0x7FFFFFFF
                if off31 & 0x40000000:
                    off31 -= 0x80000000
                fa = (ea + i + off31) & 0xFFFFFFFF
                if self.text_lo <= fa < self.text_hi:
                    starts.add(fa)
        self.exidx_starts = set(starts)
        md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
        code = self.data[tx_off : tx_off + tx_size]
        # single linear sweep: capstone stops on invalid words, so iterate in chunks
        self.insn = {}  # addr -> (mnem, ops)
        pos = 0
        while pos < tx_size:
            got_any = False
            for a, sz, m, o in md.disasm_lite(code[pos:], tx_addr + pos):
                self.insn[a] = (m, o)
                pos = a - tx_addr + sz
                got_any = True
            if pos < tx_size:
                pos += 4
        # BL targets as extra function starts
        self.bl_from = defaultdict(list)  # target -> [site]
        for a, (m, o) in self.insn.items():
            if m in ("bl", "blx") and o.startswith("#"):
                t = int(o[1:], 0)
                self.bl_from[t].append(a)
                if self.text_lo <= t < self.text_hi:
                    starts.add(t)
        self.funcs = sorted(starts)
        # literal pool loads and pc-relative adds
        self.lit = {}  # insn addr -> (pool addr, value)
        self.word_refs = defaultdict(list)  # value -> [insn addr]
        for a, (m, o) in self.insn.items():
            if m.startswith("ldr") and "[pc, #" in o and not m.startswith("ldrb") and not m.startswith("ldrh") and not m.startswith("ldrd") and not m.startswith("ldrs"):
                mm = LDR_PC.search(o)
                if mm:
                    pa = a + 8 + int(mm.group(1), 0)
                    v = self.u32(pa)
                    if v is not None:
                        self.lit[a] = (pa, v)
                        self.word_refs[v].append(a)
            elif m == "add":
                mm = ADD_PC.match(o)
                if mm:
                    v = a + 8 + int(mm.group(2), 0)
                    self.lit[a] = (None, v)
                    self.word_refs[v].append(a)
        # strings referenced from code
        self.str_refs = defaultdict(list)
        self.strings = {}
        for v, sites in self.word_refs.items():
            if self.in_sec(v, ".rodata") or self.in_sec(v, ".data"):
                s = self.cstr(v)
                if s is not None:
                    self.strings[v] = s
                    self.str_refs[s].extend(sites)
        return self

    # ----------------------------------------------------------------- queries
    def func_of(self, a: int):
        i = bisect.bisect_right(self.funcs, a) - 1
        return self.funcs[i] if i >= 0 else None

    def func_end(self, f: int):
        i = bisect.bisect_right(self.funcs, f)
        return self.funcs[i] if i < len(self.funcs) else self.text_hi

    def callee_name(self, t: int):
        if t in self.plt:
            return self.plt[t]
        return None

    def funcs_referencing(self, s: str, exact=True):
        out = set()
        if exact:
            for site in self.str_refs.get(s, []):
                out.add(self.func_of(site))
        else:
            for k, sites in self.str_refs.items():
                if s in k:
                    for site in sites:
                        out.add(self.func_of(site))
        return sorted(x for x in out if x is not None)

    def save(self):
        p = Path(self.path + ".armdb.pkl")
        d = self.__dict__.copy()
        d.pop("data", None)
        with open(p, "wb") as fh:
            pickle.dump(d, fh, protocol=pickle.HIGHEST_PROTOCOL)
        return p

    @classmethod
    def load(cls, path: str):
        self = cls.__new__(cls)
        with open(path + ".armdb.pkl", "rb") as fh:
            self.__dict__.update(pickle.load(fh))
        self.data = Path(path).read_bytes()
        return self


if __name__ == "__main__":
    db = ArmDB(sys.argv[1]).build()
    print("functions:", len(db.funcs), "exidx:", len(db.exidx_starts), "insns:", len(db.insn))
    print("plt imports:", len(db.plt), "strings referenced:", len(db.strings))
    print("saved", db.save())
