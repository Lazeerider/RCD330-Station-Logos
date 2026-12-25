"""Annotated disassembly helpers on top of ArmDB + recovered classes."""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from armdb import ArmDB  # noqa: E402

import os
DB_PATH = os.environ.get("HDIS_BIN", __file__.rsplit("/", 1)[0] + "/hmi.bin")
_db = None
_names = None


def db():
    global _db
    if _db is None:
        _db = ArmDB.load(DB_PATH)
    return _db


def names():
    """addr -> label (vtable slots of known classes, PLT imports, user labels)."""
    global _names
    if _names is not None:
        return _names
    d = db()
    n = {}
    for a, s in d.plt.items():
        n[a] = s + "@plt"
    try:
        cls = json.load(open(DB_PATH + ".classes.json"))
        for ti, c in cls.items():
            for vt in c["vtables"]:
                if vt["offset_to_top"] != 0:
                    continue
                for i, f in enumerate(vt["vfuncs"]):
                    f = int(f, 16) if isinstance(f, str) else f
                    if f and f not in n:
                        n[f] = f"{c['name']}::v{i}"
    except FileNotFoundError:
        pass
    try:
        for line in open(DB_PATH + ".labels"):
            line = line.strip()
            if line and not line.startswith("#"):
                a, lab = line.split(None, 1)
                n[int(a, 16)] = lab
    except FileNotFoundError:
        pass
    _names = n
    return n


def label(a):
    return names().get(a)


def dis(f, maxn=2000, show=True):
    d = db()
    if f not in d.insn:
        f = d.func_of(f)
    end = d.func_end(f)
    out = []
    lab = label(f)
    out.append(f"\n==== {hex(f)} {lab or ''}  (size {end - f})")
    a = f
    n = 0
    while a < end and n < maxn:
        ins = d.insn.get(a)
        if ins is None:
            w = d.u32(a)
            out.append(f"  {a:08x}:  .word {w:#010x}")
            a += 4
            continue
        m, o = ins
        ann = ""
        if a in d.lit:
            pa, v = d.lit[a]
            s = d.strings.get(v)
            if s is not None:
                ann = f'  ; "{s[:90]}"'
            elif label(v):
                ann = f"  ; ={v:#x} {label(v)}"
            else:
                ann = f"  ; ={v:#x}"
        elif m in ("bl", "blx", "b", "bne", "beq", "bgt", "blt", "bge", "ble", "bhi", "bls", "bcc", "bcs") and o.startswith("#"):
            t = int(o[1:], 0)
            if label(t):
                ann = f"  ; {label(t)}"
        out.append(f"  {a:08x}:  {m:8s} {o}{ann}")
        a += 4
        n += 1
    text = "\n".join(out)
    if show:
        print(text)
    return text


def callers(f):
    d = db()
    return sorted({d.func_of(s) for s in d.bl_from.get(f, [])})


def callees(f):
    d = db()
    end = d.func_end(f)
    out = []
    a = f
    while a < end:
        ins = d.insn.get(a)
        if ins and ins[0] in ("bl", "blx") and ins[1].startswith("#"):
            out.append((a, int(ins[1][1:], 0)))
        a += 4
    return out


def strs(f):
    d = db()
    end = d.func_end(f)
    out = []
    for a in range(f, end, 4):
        if a in d.lit:
            v = d.lit[a][1]
            if v in d.strings:
                out.append((a, d.strings[v]))
    return out


def find_str(sub):
    d = db()
    return {s: sorted({d.func_of(x) for x in sites}) for s, sites in d.str_refs.items() if sub in s}


if __name__ == "__main__":
    for x in sys.argv[1:]:
        dis(int(x, 16))


def calls(f, ctx=3, show=True, rng=None):
    """Compact view: each BL with the few instructions that set r0-r3 before it."""
    d = db()
    end = d.func_end(f)
    lines = []
    a = f
    window = []
    while a < end:
        ins = d.insn.get(a)
        if ins is None:
            a += 4
            continue
        m, o = ins
        if rng and not (rng[0] <= a < rng[1]):
            a += 4
            window = []
            continue
        if m in ("bl", "blx"):
            tgt = o
            name = ""
            if o.startswith("#"):
                t = int(o[1:], 0)
                name = label(t) or ""
                tgt = hex(t)
            if tgt == "r6" or tgt == "r5":
                window = []
                a += 4
                continue
            setup = []
            for (wa, wm, wo, ann) in window[-ctx:]:
                setup.append(f"{wm} {wo}{ann}")
            lines.append(f"  {a:08x}: {m} {tgt} {name}   <- " + " | ".join(setup))
            window = []
        else:
            ann = ""
            if a in d.lit:
                v = d.lit[a][1]
                s = d.strings.get(v)
                ann = f' "{s[:60]}"' if s else (f" ={v:#x}" + (f" {label(v)}" if label(v) else ""))
            window.append((a, m, o, ann))
        a += 4
    text = "\n".join(lines)
    if show:
        print(f"==== {hex(f)} {label(f) or ''}")
        print(text)
    return text
