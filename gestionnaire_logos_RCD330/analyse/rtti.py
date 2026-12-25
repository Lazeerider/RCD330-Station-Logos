"""Recover C++ classes (typeinfo, bases, vtables) from RTTI in a non-PIC ARM ELF."""
from __future__ import annotations

import json
import re
import struct
import sys
from collections import defaultdict

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from armdb import ArmDB  # noqa: E402

MANGLED = re.compile(rb"(?:N(?:\d+[A-Za-z_][A-Za-z0-9_]*)+E|\d+[A-Za-z_][A-Za-z0-9_]*)\0")


def demangle_simple(n: str) -> str:
    """Demangle the typeinfo name forms we meet: 14VTunerMainPage, N3Foo3BarE, templates left raw."""
    def parse(s, i):
        parts = []
        if s[i] == "N":
            i += 1
            while i < len(s) and s[i] != "E":
                m = re.match(r"\d+", s[i:])
                if not m:
                    return "::".join(parts) + s[i:], len(s)
                ln = int(m.group(0))
                i += len(m.group(0))
                parts.append(s[i : i + ln])
                i += ln
            return "::".join(parts), i + 1
        m = re.match(r"\d+", s[i:])
        if not m:
            return s[i:], len(s)
        ln = int(m.group(0))
        i += len(m.group(0))
        return s[i : i + ln], i + ln

    try:
        name, j = parse(n, 0)
        if j < len(n):
            name += n[j:]
        return name
    except Exception:
        return n


def main(path):
    db = ArmDB.load(path)
    data = db.data
    ro_addr, ro_size, ro_off, _ = db.sections[".rodata"]
    # all words in .rodata + .data indexed by value
    words = defaultdict(list)
    for secname in (".rodata", ".data", ".data.rel.ro"):
        if secname not in db.sections:
            continue
        a, sz, o, _ = db.sections[secname]
        for i in range(0, sz - 3, 4):
            v = struct.unpack_from("<I", data, o + i)[0]
            words[v].append(a + i)
    # cxxabi vtables for typeinfo classes are imported: find their GOT/reloc names
    # In a non-PIC exe, typeinfo vptr words are relocated by R_ARM_ABS32 against
    # _ZTVN10__cxxabiv117__class_type_infoE etc. -> look in .rel.dyn
    # copy-relocated cxxabi vtables: typeinfo vptr == symbol address + 8
    abivals = {}
    for off, name in db.reldyn.items():
        if "class_type_info" in name:
            abivals[off + 8] = name
    extern_ti = {off: name for off, name in db.reldyn.items() if name.startswith("_ZTI")}
    # candidate typeinfo name strings
    classes = {}
    for m in MANGLED.finditer(data, ro_off, ro_off + ro_size):
        s = m.group(0)[:-1].decode()
        va = ro_addr + (m.start() - ro_off)
        for ref in words.get(va, []):
            ti = ref - 4
            kind = abivals.get(db.u32(ti))
            if kind is None:
                continue
            k = "class" if kind.startswith("_ZTVN10__cxxabiv117") else ("si" if "120__si" in kind else "vmi")
            bases = []
            if k == "si":
                bases.append(db.u32(ti + 8))
            elif k == "vmi":
                n = db.u32(ti + 12)
                if n is not None and n < 16:
                    for j in range(n):
                        bases.append(db.u32(ti + 16 + 8 * j))
            classes[ti] = {"mangled": s, "name": demangle_simple(s), "kind": k, "bases": bases}
    # vtables: word == typeinfo address, preceded by offset-to-top (0 or negative)
    for ti, c in classes.items():
        vts = []
        for ref in words.get(ti, []):
            ott = db.u32(ref - 4)
            if ott is None:
                continue
            ott_s = ott - (1 << 32) if ott & 0x80000000 else ott
            if not (-4096 < ott_s <= 0):
                continue
            # read virtual functions until a non-text pointer
            fns = []
            a = ref + 4
            while True:
                w = db.u32(a)
                if w is None:
                    break
                if db.text_lo <= w < db.text_hi or w in db.plt or w == 0:
                    if w == 0 and fns and fns[-1] == 0:
                        break
                    fns.append(w)
                    a += 4
                else:
                    break
                if len(fns) > 400:
                    break
            while fns and fns[-1] == 0:
                fns.pop()
            vts.append({"addr": ref + 4, "offset_to_top": ott_s, "vfuncs": fns})
        c["vtables"] = vts
    for ti, c in classes.items():
        c["base_names"] = [classes[b]["name"] if b in classes else (extern_ti.get(b) or hex(b or 0)) for b in c["bases"]]
    out = {hex(k): v for k, v in sorted(classes.items(), key=lambda kv: kv[1]["name"])}
    with open(path + ".classes.json", "w") as fh:
        json.dump(out, fh, indent=1, default=lambda x: hex(x) if isinstance(x, int) else x)
    print(len(classes), "classes with typeinfo;", sum(1 for c in classes.values() if c["vtables"]), "with vtables")
    return classes


if __name__ == "__main__":
    main(sys.argv[1])
