"""Analyse statique du firmware du microcontrôleur (vipImage.bin, Renesas RH850).

Décodage par les tables V850 de GNU binutils (dis850/), parcours récursif depuis
les vecteurs, puis suivi des constantes : adresses absolues (gp = ep = 0 au démarrage),
appels, accès à la RAM.
"""
import bisect, collections, os, pickle, re, struct, subprocess, sys

ICI = os.path.dirname(os.path.abspath(__file__))
IMG = ICI + "/vipImage.bin"  # du firmware extrait
DIS = ICI + "/dis850/dis850"  # construit d'après LISEZMOI.txt
CACHE = ICI + "/vipImage.pkl"
DEBUT, FIN = 0x10000, 0x67000
D = open(IMG, "rb").read()


def u32(a): return struct.unpack_from("<I", D, a)[0]
def u16(a): return struct.unpack_from("<H", D, a)[0]


def decoder_tout():
    """Décode à chaque adresse paire : le parcours récursif choisit ensuite les bonnes."""
    ins = {}
    for phase in (0, 2, 4, 6):
        # quatre passes décalées : chaque passe se resynchronise, on complète ce qui manque
        out = subprocess.run([DIS, IMG, hex(DEBUT + phase), hex(FIN)], capture_output=True, text=True).stdout
        for l in out.splitlines():
            a, n, txt = l.split("\t", 2)
            ins.setdefault(int(a, 16), (int(n), txt.replace("\t", " ").strip()))
    manque = [a for a in range(DEBUT, FIN, 2) if a not in ins]
    for a in manque:
        out = subprocess.run([DIS, IMG, hex(a), hex(a + 1)], capture_output=True, text=True).stdout
        a2, n, txt = out.splitlines()[0].split("\t", 2)
        ins[a] = (int(n), txt.replace("\t", " ").strip())
    return ins


COND = re.compile(r"^(b[a-z]+|jr|jarl|jmp|loop|switch|callt|dispose|feret|eiret|ctret|reti|halt)\b")


class Base:
    pass


def construire():
    ins = decoder_tout()
    fonctions = set()
    file_ = [DEBUT]
    for a in range(DEBUT, DEBUT + 0x180, 16):
        file_.append(a)
    for a in range(0x10200, 0x10600, 4):
        v = u32(a)
        if DEBUT <= v < FIN and v % 2 == 0: file_.append(v); fonctions.add(v)
    file_ += [0x455d2, 0x13de2]
    fonctions |= {0x455d2, 0x13de2}
    vu = {}
    sauts = {}
    appels = collections.defaultdict(list)
    tables = {}

    def parcourir(pile):
        while pile:
            a = pile.pop()
            while True:
                if a in vu or not (DEBUT <= a < FIN) or a % 2: break
                n, t = ins[a]
                vu[a] = n
                op = t.split(" ", 1)[0]
                arg = t.split(" ", 1)[1] if " " in t else ""
                m = re.search(r"0x([0-9a-f]+)", arg)
                if op == "jarl":
                    m2 = re.match(r"0x([0-9a-f]+), ?(\w+)", arg)
                    if m2:
                        c = int(m2.group(1), 16)
                        appels[c].append(a); fonctions.add(c); pile.append(c)
                elif op == "jr":
                    if m:
                        c = int(m.group(1), 16); sauts.setdefault(c, []).append(a); pile.append(c)
                    break
                elif op == "jmp":
                    if m and "[r0]" in arg: pile.append(int(m.group(1), 16))
                    break
                elif op in ("feret", "eiret", "ctret", "reti", "halt"): break
                elif op == "dispose" and arg.count(",") >= 2 and re.search(r"\}, ?\[?\w+\]?$", arg): break
                elif op == "switch":
                    # table de déplacements 16 bits juste après l'instruction
                    base = a + 2
                    # nombre de cas : premier déplacement positif minimal = taille de la table
                    k = 0; mini = None; cibles = []
                    while True:
                        if mini is not None and base + 2 * k >= mini: break
                        d = struct.unpack_from("<h", D, base + 2 * k)[0] * 2
                        c = base + d
                        if not (DEBUT <= c < FIN): break
                        cibles.append(c); k += 1
                        if c > base: mini = c if mini is None else min(mini, c)
                        if k > 512: break
                    tables[a] = cibles
                    pile.extend(cibles)
                    for c in cibles: sauts.setdefault(c, []).append(a)
                    break
                elif op in ("br",):
                    c = int(m.group(1), 16); sauts.setdefault(c, []).append(a); pile.append(c); break
                elif re.match(r"^b[a-z]+$", op) and m and op not in ("bsh", "bsw", "bins"):
                    c = int(m.group(1), 16); sauts.setdefault(c, []).append(a); pile.append(c)
                elif op == "loop" and m:
                    c = int(m.group(1), 16); sauts.setdefault(c, []).append(a); pile.append(c)
                elif op.startswith(".") : break
                a += n

    parcourir(file_)
    # pointeurs de fonctions : constantes 32 bits et tables de données pointant sur un « prepare »
    change = True
    while change:
        change = False
        cand = set()
        for a in list(vu):
            t = ins[a][1]
            m = re.match(r"mov 0x([0-9a-f]+), ", t)
            if m:
                c = int(m.group(1), 16)
                if DEBUT <= c < FIN and c % 2 == 0 and c not in vu and ins[c][1].startswith(("prepare", "jmp [lp]", "mov ", "movea", "movhi", "ld.", "st.", "add")):
                    if ins[c][1].startswith("prepare"): cand.add(c)
        for a in range(DEBUT, FIN - 4, 2):
            if a in vu: continue
            v = u32(a)
            if DEBUT <= v < FIN and v % 2 == 0 and v not in vu and ins[v][1].startswith("prepare"): cand.add(v)
        if cand:
            change = True
            fonctions.update(cand)
            parcourir(list(cand))
    b = dict(ins=ins, vu=vu, fonctions=sorted(fonctions), sauts=sauts, appels=dict(appels), tables=tables)
    pickle.dump(b, open(CACHE, "wb"))
    return b


_b = None
def base():
    global _b
    if _b is None:
        _b = pickle.load(open(CACHE, "rb")) if os.path.exists(CACHE) else construire()
    return _b


def fonction_de(a):
    f = base()["fonctions"]
    i = bisect.bisect_right(f, a) - 1
    return f[i] if i >= 0 else None


def fin_de(f):
    fs = base()["fonctions"]
    i = bisect.bisect_right(fs, f)
    return fs[i] if i < len(fs) else FIN


REG = r"(r\d+|sp|gp|ep|lp)"


def annoter(f, fin=None):
    """Désassemblage d'une fonction, avec les adresses absolues reconstituées."""
    b = base(); ins = b["ins"]
    fin = fin or fin_de(f)
    lignes = []
    a = f
    regs = {}
    while a < fin:
        n, t = ins[a]
        note = ""
        if a in b["sauts"]: regs = {}
        op, _, arg = t.partition(" ")
        m = re.match(r"movhi (-?\d+), r0, " + REG, t)
        if m: regs[m.group(2)] = (int(m.group(1)) << 16) & 0xffffffff
        elif re.match(r"movhi (-?\d+), " + REG + ", " + REG, t):
            m = re.match(r"movhi (-?\d+), " + REG + ", " + REG, t); regs.pop(m.group(3), None)
        elif re.match(r"mov 0x([0-9a-f]+), " + REG, t):
            m = re.match(r"mov 0x([0-9a-f]+), " + REG, t); v = int(m.group(1), 16); regs[m.group(2)] = v
            note = nom_adresse(v)
        elif re.match(r"movea (-?\d+), " + REG + ", " + REG, t):
            m = re.match(r"movea (-?\d+), " + REG + ", " + REG, t)
            if m.group(2) == "r0": regs[m.group(3)] = int(m.group(1)) & 0xffffffff
            elif m.group(2) in regs:
                v = (regs[m.group(2)] + int(m.group(1))) & 0xffffffff; regs[m.group(3)] = v; note = "= 0x%x %s" % (v, nom_adresse(v))
            else: regs.pop(m.group(3), None)
        elif re.match(r"mov (-?\d+), " + REG, t):
            m = re.match(r"mov (-?\d+), " + REG, t); regs[m.group(2)] = int(m.group(1)) & 0xffffffff
        elif re.match(r"mov " + REG + ", " + REG + "$", t):
            m = re.match(r"mov " + REG + ", " + REG + "$", t)
            if m.group(1) in regs: regs[m.group(2)] = regs[m.group(1)]
            else: regs.pop(m.group(2), None)
            if m.group(1) == "r0": regs[m.group(2)] = 0
        else:
            m = re.search(r"(-?\d+)\[" + REG + r"\]", t)
            if m and m.group(2) in regs and op.startswith(("ld", "st", "sld", "sst", "set1", "clr1", "tst1", "not1")):
                v = (regs[m.group(2)] + int(m.group(1))) & 0xffffffff
                note = "@0x%x %s" % (v, nom_adresse(v))
            # registre détruit
            if op in ("jarl",):
                for r in ("r1", "r2", "r5", "r6", "r7", "r8", "r9", "r10", "r11", "r12", "r13", "r14", "r15", "r16", "r17", "r18", "r19"): regs.pop(r, None)
                m = re.match(r"jarl 0x([0-9a-f]+)", t)
            elif not op.startswith(("st", "sst", "cmp", "tst", "b", "jr", "jmp", "set1", "clr1", "not1")):
                m = re.search(REG + r"$", arg)
                if m: regs.pop(m.group(1), None)
        marque = ">" if a in b["sauts"] else " "
        lignes.append((a, "%s %06x  %-44s %s" % (marque, a, t, ("; " + note) if note else "")))
        a += n
        if a not in b["vu"] and a < fin and a - n in b["tables"]:
            cibles = b["tables"][a - n]
            lignes.append((a, "    table : " + " ".join("%d:%x" % (i, c) for i, c in enumerate(cibles))))
            a += 2 * len(cibles)
            regs = {}
    return lignes


def nom_adresse(v):
    if DEBUT <= v < FIN:
        s = D[v:v + 60]
        m = re.match(rb"[\x20-\x7e]{4,}", s)
        if m: return '"%s"' % m.group().decode()
        if v in base()["fonctions"]: return "fonction"
        return "rom"
    return ""


def dis(f, fin=None):
    for _, l in annoter(f, fin): print(l)


_refs = None
def refs():
    """Accès mémoire et constantes : adresse -> liste (site, genre, fonction)."""
    global _refs
    if _refs is None:
        _refs = collections.defaultdict(list)
        b = base()
        for f in b["fonctions"]:
            if f not in b["vu"]: continue
            for a, l in annoter(f):
                if a not in b["vu"]: continue
                m = re.search(r"@0x([0-9a-f]+)", l)
                if m:
                    op = l[2:].split()[1]
                    _refs[int(m.group(1), 16)].append((a, "E" if op.startswith(("st", "sst", "set1", "clr1", "not1")) else "L", f))
                    continue
                m = re.search(r"mov 0x([0-9a-f]+), ", l) or re.search(r"; = 0x([0-9a-f]+)", l)
                if m: _refs[int(m.group(1), 16)].append((a, "A", f))
    return _refs


if __name__ == "__main__":
    b = construire() if "--refaire" in sys.argv or not os.path.exists(CACHE) else base()
    print("instructions atteintes", len(b["vu"]), "octets", sum(b["vu"].values()), "fonctions", len(b["fonctions"]), "tables", len(b["tables"]))
