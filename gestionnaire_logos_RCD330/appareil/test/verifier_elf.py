#!/usr/bin/env python3
"""Vérifie que librcdlogo.so se chargera avec les bibliothèques du firmware.

- ARM 32 bits, ABI soft-float (pas de Tag_ABI_VFP_args), pas de liaison immédiate ;
- bibliothèques requises présentes dans le firmware ;
- chaque symbole importé existe dans l'une d'elles avec la version demandée ;
- aucune version de symbole plus récente que GLIBC_2.13.

Usage : verifier_elf.py bin/librcdlogo.so chemin/vers/firmware_extrait
"""
from __future__ import annotations

import sys
from pathlib import Path

from elftools.elf.dynamic import DynamicSection
from elftools.elf.elffile import ELFFile
from elftools.elf.gnuversions import GNUVerDefSection, GNUVerNeedSection, GNUVerSymSection


def exported(lib: Path) -> dict[str, set[str]]:
    """Symboles définis par une bibliothèque, avec leurs versions."""
    e = ELFFile(open(lib, "rb"))
    dynsym = e.get_section_by_name(".dynsym")
    versym = next((s for s in e.iter_sections() if isinstance(s, GNUVerSymSection)), None)
    verdef = next((s for s in e.iter_sections() if isinstance(s, GNUVerDefSection)), None)
    names = {}
    if verdef:
        for vd, aux in verdef.iter_versions():
            names[vd["vd_ndx"]] = next(aux).name
    out: dict[str, set[str]] = {}
    for i, sym in enumerate(dynsym.iter_symbols()):
        if sym["st_shndx"] == "SHN_UNDEF" or not sym.name:
            continue
        ver = ""
        if versym:
            ndx = versym.get_symbol(i)["ndx"]
            if isinstance(ndx, int):
                ver = names.get(ndx & 0x7FFF, "")
        out.setdefault(sym.name, set()).add(ver)
    return out


def main() -> None:
    so, fw = Path(sys.argv[1]), Path(sys.argv[2])
    e = ELFFile(open(so, "rb"))
    errors = []
    if e["e_machine"] != "EM_ARM" or e.elfclass != 32:
        errors.append("pas un ELF ARM 32 bits")
    attrs = e.get_section_by_name(".ARM.attributes")
    tags = {t.tag: t.value for sub in attrs.iter_subsections() for ss in sub.iter_subsubsections() for t in ss.iter_attributes()}
    if tags.get("TAG_ABI_VFP_ARGS"):
        errors.append("ABI hard-float (Tag_ABI_VFP_args) : incompatible avec le firmware")
    if tags.get("TAG_FP_ARCH"):
        errors.append(f"instructions flottantes matérielles demandées : {tags['TAG_FP_ARCH']}")
    needed, flags = [], {}
    for s in e.iter_sections():
        if isinstance(s, DynamicSection):
            for t in s.iter_tags():
                if t.entry.d_tag == "DT_NEEDED":
                    needed.append(t.needed)
                elif t.entry.d_tag in ("DT_FLAGS", "DT_FLAGS_1", "DT_BIND_NOW"):
                    flags[t.entry.d_tag] = t.entry.d_val
    if flags.get("DT_FLAGS", 0) & 0x8 or flags.get("DT_FLAGS_1", 0) & 0x1 or "DT_BIND_NOW" in flags:
        errors.append("liaison immédiate (BIND_NOW) : le ld.so 2.13 plante, compiler avec -Wl,-z,lazy")
    if e.get_section_by_name(".tbss") or e.get_section_by_name(".tdata"):
        errors.append("variables TLS présentes")
    libs = {}
    for n in needed:
        hit = next((fw / d / n for d in ("lib", "usr/lib", "opt/lib") if (fw / d / n).exists()), None)
        if not hit:
            errors.append(f"bibliothèque absente du firmware : {n}")
        else:
            libs[n] = exported(hit.resolve())
    vn = next((s for s in e.iter_sections() if isinstance(s, GNUVerNeedSection)), None)
    vnames = {}
    if vn:
        for v, aux in vn.iter_versions():
            for a in aux:
                vnames[a["vna_other"]] = a.name
                if a.name.startswith("GLIBC_") and tuple(map(int, a.name[6:].split("."))) > (2, 13):
                    errors.append(f"version trop récente : {a.name} ({v.name})")
    dynsym = e.get_section_by_name(".dynsym")
    versym = next((s for s in e.iter_sections() if isinstance(s, GNUVerSymSection)), None)
    imported = []
    for i, sym in enumerate(dynsym.iter_symbols()):
        if sym["st_shndx"] != "SHN_UNDEF" or not sym.name:
            continue
        ver = ""
        if versym:
            ndx = versym.get_symbol(i)["ndx"]
            ver = vnames.get(ndx, "") if isinstance(ndx, int) else ""
        weak = sym["st_info"]["bind"] == "STB_WEAK"
        found = any(sym.name in ex and (not ver or ver in ex[sym.name]) for ex in libs.values())
        imported.append(f"{sym.name}@{ver or '-'}")
        if not found and not weak:
            errors.append(f"symbole introuvable dans le firmware : {sym.name}@{ver}")
    print(f"{so.name} : {len(imported)} symboles importés, bibliothèques {needed}")
    print("  " + " ".join(sorted(imported)))
    if errors:
        print("ERREURS :\n  " + "\n  ".join(errors))
        sys.exit(1)
    print("OK : chargeable avec la glibc 2.13 du firmware")


if __name__ == "__main__":
    main()
