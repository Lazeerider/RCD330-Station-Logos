#!/usr/bin/env python3
"""Génère hmi5614.h : adresses et empreintes du HMI 5614 utilisées par librcdlogo.

Toutes les valeurs sont relues dans le binaire d'origine (/opt/hmi du paquet
std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar) pour éviter les erreurs de recopie.

Usage : python3 gen_hmi5614.py chemin/vers/hmi > hmi5614.h
"""
from __future__ import annotations

import hashlib
import struct
import sys

EXE_SIZE = 9871535
EXE_MD5 = "e42c2c8a96603b5d853a73791b263f2f"

LOAD_BASE = 0x8000  # premier PT_LOAD : vaddr 0x8000, offset 0 (exécutable non PIE)
VT_PRESETSBAR = 0x009183E8  # point d'adresse de la vtable de VTunerPresetsBar
SLOT_SETTEXT_STR = 62  # SetText(idx, const QString&, int)
SLOT_SETTEXT_ID = 63  # SetText(idx, int idTexte) : tuile vide
FN_SETTEXT_STR = 0x002FE344
FN_SETTEXT_ID = 0x002FE434
VT_VAMFMPROXY = 0x003FE090  # point d'adresse de la vtable de VAMFMProxy (messages du tuner)
SLOT_VMF_MSG = 3  # RecieveVmfMsg(groupe, événement, données, longueur), appelée par VmfThread
FN_VMF_MSG = 0x000AE778
IMG_TABLE = 0x0069B5DC  # IMG[id] = IMG_TABLE + 24 * id
PATHS = {  # chaînes d'origine partagées par les 15 tuiles
    "n": (0x008D2AD0, "gresfiles/img_btn_tuner_main_preset_01_n_bg_ovg.bin"),
    "p": (0x008D2B38, "gresfiles/img_btn_tuner_main_preset_01_p_bg_ovg.bin"),
    "a": (0x008D2BD4, "gresfiles/img_btn_tuner_main_preset_01_a_bg_ovg.bin"),
}
STATE_SIZE = {"n": (148, 186, 8409), "p": (148, 186, 8174), "a": (172, 207, 8493)}
# Fonctions dont on compare les premiers octets (même compilation que celle analysée).
CODE_SIGS = {
    "VTunerMainPage::UpdatePresetsInfo": 0x0012349C,
    "VTunerPresetsBar::SetText(QString)": FN_SETTEXT_STR,
    "VTunerPresetsBar::SetText(id)": FN_SETTEXT_ID,
    "LoadTexture": 0x00325AFC,
    "TextureCacheSlot": 0x00326104,
    "VAMFMProxy::RecieveVmfMsg": FN_VMF_MSG,
    "VBaseProxy::v2 (appel de RecieveVmfMsg)": 0x000604A4,
}
SIG_LEN = 16
# Chargeur d'images du HMI (ouvre le fichier d'un enregistrement, décode, envoie la
# texture à OpenGL ES) et fonctions GL qu'il appelle : l'autotest remplace ces dernières
# dans la GOT pour capturer les pixels décodés par le code du HMI lui-même.
FN_LOAD_TEXTURE = 0x00325AFC
GL_FUNCS = (
    "glActiveTexture",
    "glPixelStorei",
    "glGenTextures",
    "glEnable",
    "glBindTexture",
    "glTexImage2D",
    "glTexParameteri",
    "glDeleteTextures",
)


def sections(data: bytes) -> dict[str, tuple[int, int]]:
    """(adresse, taille) de chaque section, d'après les en-têtes de section."""
    shoff, = struct.unpack_from("<I", data, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    secs = [struct.unpack_from("<10I", data, shoff + i * shentsize) for i in range(shnum)]
    shstr = secs[shstrndx][4]
    return {data[shstr + sec[0] : data.index(b"\0", shstr + sec[0])].decode("ascii"): (sec[3], sec[5]) for sec in secs}


def jump_slots(data: bytes) -> dict[str, int]:
    """Adresse de l'entrée GOT de chaque fonction importée (relocations R_ARM_JUMP_SLOT)."""
    shoff, = struct.unpack_from("<I", data, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    secs = [struct.unpack_from("<10I", data, shoff + i * shentsize) for i in range(shnum)]

    def name(off: int) -> str:
        return data[off : data.index(b"\0", off)].decode("ascii")

    shstr = secs[shstrndx][4]
    by_name = {name(shstr + sec[0]): sec for sec in secs}
    relplt = by_name[".rel.plt"]
    dynsym = secs[relplt[6]]
    dynstr = secs[dynsym[6]][4]
    slots = {}
    for o in range(relplt[4], relplt[4] + relplt[5], 8):
        r_offset, r_info = struct.unpack_from("<II", data, o)
        assert r_info & 0xFF == 22  # R_ARM_JUMP_SLOT
        st_name, = struct.unpack_from("<I", data, dynsym[4] + 16 * (r_info >> 8))
        slots[name(dynstr + st_name)] = r_offset
    return slots


def rec_ids(tile: int) -> tuple[int, int, int]:
    """Identifiants des enregistrements n_bg, p_bg et a_bg de la tuile 0..14."""
    nbg = 30294 + 35 * (tile // 5) + 4 * (tile % 5)
    abg = 30315 + 35 * (tile // 5) + 3 * (tile % 5)
    return nbg, nbg + 2, abg


def main() -> None:
    data = open(sys.argv[1], "rb").read()
    if len(data) != EXE_SIZE or hashlib.md5(data).hexdigest() != EXE_MD5:
        sys.exit("hmi inattendu : taille ou MD5 différents de la version 5614 analysée")

    def u32(va: int) -> int:
        return struct.unpack_from("<I", data, va - LOAD_BASE)[0]

    def cstr(va: int) -> str:
        o = va - LOAD_BASE
        return data[o : data.index(b"\0", o)].decode("ascii")

    vt62 = VT_PRESETSBAR + 4 * SLOT_SETTEXT_STR
    vt63 = VT_PRESETSBAR + 4 * SLOT_SETTEXT_ID
    assert u32(vt62) == FN_SETTEXT_STR and u32(vt63) == FN_SETTEXT_ID
    vt_msg = VT_VAMFMPROXY + 4 * SLOT_VMF_MSG
    assert u32(vt_msg) == FN_VMF_MSG
    for addr, text in PATHS.values():
        assert cstr(addr) == text, (hex(addr), cstr(addr))

    out = []
    w = out.append
    w("/* Généré par gen_hmi5614.py à partir de /opt/hmi (logiciel 5614). Ne pas modifier. */")
    w("#ifndef HMI5614_H")
    w("#define HMI5614_H")
    w("")
    w(f"#define HMI_EXE_SIZE        {EXE_SIZE}u")
    w(f'#define HMI_EXE_MD5         "{EXE_MD5}"')
    w(f"#define HMI_VT_SLOT_STR     0x{vt62:08x}u  /* vtable VTunerPresetsBar + 4*62 */")
    w(f"#define HMI_VT_SLOT_ID      0x{vt63:08x}u  /* vtable VTunerPresetsBar + 4*63 */")
    w(f"#define HMI_FN_SETTEXT_STR  0x{FN_SETTEXT_STR:08x}u")
    w(f"#define HMI_FN_SETTEXT_ID   0x{FN_SETTEXT_ID:08x}u")
    w(f"#define HMI_VT_SLOT_MSG     0x{vt_msg:08x}u  /* vtable VAMFMProxy + 4*3, mode station */")
    w(f"#define HMI_FN_VMF_MSG      0x{FN_VMF_MSG:08x}u")
    w(f"#define HMI_IMG_TABLE       0x{IMG_TABLE:08x}u")
    w("")
    w("/* Chemins d'origine des fonds de tuile : normal (n), appuyé (p), actif (a). */")
    w("static const uintptr_t hmi_path_addr[3] = {" + ", ".join(f"0x{PATHS[s][0]:08x}u" for s in "npa") + "};")
    w("static const char *const hmi_path_text[3] = {")
    for s in "npa":
        w(f'    "{PATHS[s][1]}",')
    w("};")
    w("static const uint16_t hmi_state_w[3] = {" + ", ".join(str(STATE_SIZE[s][0]) for s in "npa") + "};")
    w("static const uint16_t hmi_state_h[3] = {" + ", ".join(str(STATE_SIZE[s][1]) for s in "npa") + "};")
    w("static const uint32_t hmi_state_size[3] = {" + ", ".join(str(STATE_SIZE[s][2]) for s in "npa") + "};")
    w("")
    w("/* Enregistrements d'image des 15 tuiles : {n_bg, p_bg, a_bg}. */")
    w("static const uint16_t hmi_tile_rec[15][3] = {")
    for t in range(15):
        ids = rec_ids(t)
        for s, rid in zip("npa", ids):
            rec = IMG_TABLE + 24 * rid
            fmt, flags = data[rec - LOAD_BASE], data[rec - LOAD_BASE + 1]
            size = u32(rec + 8)
            ww, hh = struct.unpack_from("<HH", data, rec + 0xC - LOAD_BASE)
            path = u32(rec + 0x14)
            exp_w, exp_h, exp_size = STATE_SIZE[s]
            assert (fmt, flags & 0x7F, size, ww, hh, path) == (
                0x41,
                2,
                exp_size,
                exp_w,
                exp_h,
                PATHS[s][0],
            ), (t, s, rid)
        w(f"    {{{ids[0]}, {ids[1]}, {ids[2]}}},")
    w("};")
    w("")
    # La bibliothèque rend inscriptibles (mprotect RW, donc sans droit d'exécution) les pages
    # des 45 enregistrements et celles des entrées de vtable : elles doivent être entièrement
    # dans .rodata, sans code.
    rod_lo, rod_size = sections(data)[".rodata"]
    recs = [IMG_TABLE + 24 * rid for t in range(15) for rid in rec_ids(t)]
    for lo, hi in ((min(recs), max(recs) + 24), (vt62, vt63 + 4), (vt_msg, vt_msg + 4)):
        page_lo, page_hi = lo & ~0xFFF, (hi + 0xFFF) & ~0xFFF
        assert rod_lo <= page_lo and page_hi <= rod_lo + rod_size, (hex(page_lo), hex(page_hi))
    slots = jump_slots(data)
    w("/* Autotest seulement : chargeur d'images du HMI et entrées GOT des fonctions GL")
    w(" * qu'il appelle (remplacées sous qemu pour capturer les pixels décodés). */")
    w(f"#define HMI_FN_LOAD_TEXTURE 0x{FN_LOAD_TEXTURE:08x}u")
    w("static const struct { const char *name; uintptr_t got; } hmi_gl_got[] = {")
    for fn in GL_FUNCS:
        w(f'    {{"{fn}", 0x{slots[fn]:08x}u}},')
    w("};")
    w("")
    w(f"#define HMI_SIG_LEN {SIG_LEN}")
    w("static const struct { uintptr_t addr; uint8_t bytes[HMI_SIG_LEN]; } hmi_code_sig[] = {")
    for name, addr in CODE_SIGS.items():
        b = data[addr - LOAD_BASE : addr - LOAD_BASE + SIG_LEN]
        w(f"    {{0x{addr:08x}u, {{{', '.join(f'0x{x:02x}' for x in b)}}}}}, /* {name} */")
    w("};")
    w("")
    w("#endif")
    print("\n".join(out))


if __name__ == "__main__":
    main()
