#!/usr/bin/env python3
"""Gestionnaire de logos FM pour le RCD330 (logiciel 5614) — outil pour l'ordinateur.

Première installation : une seule commande prépare toute la clé USB.

  preparer    écrit sur la clé le paquet d'installation et les logos ; le paquet vérifie
              lui-même l'autoradio (HMI, variante, place, fichiers) avant d'y toucher

Ensuite, pour changer de logos, sans mise à jour :

  exporter    compose « fond de tuile + logo » pour chaque station et écrit le dossier
              RCDLOGO d'une clé USB ou d'une carte SD, avec un aperçu des 3 pages
  effacer     prépare une clé qui efface tous les logos de l'autoradio
  restaurer   prépare une clé qui remet le jeu de logos précédent
  desactiver  prépare une clé qui désactive rcdlogo (HMI d'origine seul)

Autres commandes :

  ressources  extrait du firmware d'origine les fonds de tuile et la police VW (preparer
              le fait au besoin)
  paquets     fabrique les paquets de mise à jour, sans aucune station : installation,
              désinstallation, et pour le dépannage diagnostic et sonde (T1 à T15)
  diagnostic  lit le rapport du paquet de diagnostic rapporté sur la clé
  verifier    décode un fichier .bin du HMI en PNG

Stations : chaque image porte la fréquence affichée par l'autoradio, puis le nom de la
station, « 98.0 Ma radio.png ». Une liste (.rtf, .txt ou .csv) rangée avec les images peut
la remplacer.

Deux modes (option --mode de preparer et d'exporter) :

  frequence   le logo est celui de la fréquence affichée sur la touche (par défaut)
  station     le logo est celui du nom RDS que la radio reçoit sur cette fréquence, avec la
              fréquence en secours : il suit la station d'une région à l'autre

Fonctionne sous Windows, macOS et Linux. Dépendance : Pillow (python3 -m pip install
pillow). Python 3.8 ou plus récent.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import re
import secrets
import shlex
import sys
import tarfile
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    sys.exit("Pillow est nécessaire : python3 -m pip install pillow")

ICI = Path(__file__).resolve().parent
RESSOURCES = ICI / "ressources"
APPAREIL = ICI.parent / "appareil"  # ce qui s'exécute sur l'autoradio
VERSION = "2.0"

HMI_MD5 = "e42c2c8a96603b5d853a73791b263f2f"  # /opt/hmi du logiciel 5614
HMI_SIZE = 9871535

# Fonds de tuile du HMI : dimensions fixées par les enregistrements d'image.
ETATS = {"n": (148, 186), "p": (148, 186), "a": (172, 207)}
FICHIERS_TUILE = {
    "n_bg": ("img_btn_tuner_main_preset_01_n_bg_ovg.bin", 148, 186),
    "p_bg": ("img_btn_tuner_main_preset_01_p_bg_ovg.bin", 148, 186),
    "a_bg": ("img_btn_tuner_main_preset_01_a_bg_ovg.bin", 172, 207),
    "n_ln": ("img_btn_tuner_main_preset_01_n_ln_ovg.bin", 148, 186),
    "p_ln": ("img_btn_tuner_main_preset_01_p_ln_ovg.bin", 148, 186),
    "a_ln": ("img_btn_tuner_main_preset_01_a_ln_ovg.bin", 172, 207),
    "a_sh": ("img_btn_tuner_main_preset_01_a_sh_ovg.bin", 268, 250),
}
POLICES = ("VWThesis MQB Regular.ttf", "VWThesis MQB Light.ttf")

# Géométrie mesurée sur les fonds d'origine (pixels de l'image).
# Corps de la tuile : normal x 1..146, y 1..131 ; appuyé x 4..143, y 4..128 (réduit) ;
# actif x 1..170, y 1..152 (agrandi). Trait de séparation : y 89 (n), 86 (p), 104 (a).
# CORPS : (x, y, largeur, hauteur) du corps de la tuile dans chaque état.
CORPS = {"n": (1, 1, 146, 131), "p": (4, 4, 140, 125), "a": (1, 1, 170, 152)}
# Zones du logo en coordonnées de la tuile normale (x0, y0, x1, y1), au-dessus du trait.
# Le numéro de présélection est dessiné par le HMI en haut à droite (x ≥ 108, y ≤ 40).
ZONES = {
    "gauche": (7, 7, 103, 85),    # à gauche du numéro
    "dessous": (7, 44, 141, 85),  # sous le numéro, toute la largeur
    "centre": (7, 7, 141, 85),    # toute la zone : le numéro peut chevaucher le logo
}
LIMITE_JEU = 2 << 20  # l'autoradio refuse un jeu de plus de 2 Mo
MAX_STATIONS = 40  # stations par jeu (ST_MAX_LOGOS dans appareil/stations.h)
F_MIN, F_MAX = 6500, 10800  # en unités de 10 kHz


# --------------------------------------------------------------- format RLE


def rle_decoder(data: bytes, w: int, h: int) -> Image.Image:
    """Décode un .bin du HMI (RLE sur pixels RGBA, cf. rapport) ; erreur s'il est incomplet."""
    out = bytearray()
    i, besoin = 0, w * h * 4
    while i < len(data) and len(out) < besoin:
        c = data[i]
        i += 1
        n = (c & 0x7F) + 1
        if c & 0x80:
            out += data[i : i + 4] * n
            i += 4
        else:
            out += data[i : i + 4 * n]
            i += 4 * n
    if len(out) != besoin or i != len(data):
        raise ValueError(f"flux RLE incomplet ou trop long ({len(out) // 4} pixels sur {w * h})")
    return Image.frombytes("RGBA", (w, h), bytes(out))


def rle_encoder(img: Image.Image) -> bytes:
    """Encode une image RGBA au format RLE du HMI (paquets de 1 à 128 pixels)."""
    px = img.convert("RGBA").tobytes()
    n = len(px) // 4
    pix = [px[4 * k : 4 * k + 4] for k in range(n)]
    out = bytearray()
    i = 0
    while i < n:
        j = i + 1
        while j < n and j - i < 128 and pix[j] == pix[i]:
            j += 1
        if j - i >= 2:  # répétition
            out.append(0x80 | (j - i - 1))
            out += pix[i]
            i = j
            continue
        # littéraux jusqu'au prochain motif répété (au moins 3 pixels identiques)
        j = i + 1
        while j < n and j - i < 128:
            if j + 2 < n and pix[j] == pix[j + 1] == pix[j + 2]:
                break
            j += 1
        out.append(j - i - 1)
        for k in range(i, j):
            out += pix[k]
        i = j
    data = bytes(out)
    if rle_decoder(data, *img.size).tobytes() != img.convert("RGBA").tobytes():
        raise RuntimeError("erreur interne : l'encodage RLE ne redonne pas l'image")
    return data


# ---------------------------------------------------------------- ressources


def lire_firmware(source: Path) -> dict[str, bytes]:
    """Lit dans le .tar d'origine (ou un dossier extrait) les fichiers utiles."""
    voulus = {f"opt/gresfiles/{v[0]}": k for k, v in FICHIERS_TUILE.items()}
    voulus.update({f"opt/gresfiles/{p}": p for p in POLICES})
    voulus["opt/stdplus.ini"] = "stdplus.ini"
    voulus["opt/hmi"] = "hmi"
    trouves: dict[str, bytes] = {}
    if source.is_dir():
        for chemin, cle in voulus.items():
            f = source / chemin
            if f.is_file():
                trouves[cle] = f.read_bytes()
    else:
        with tarfile.open(source) as tar:
            for m in tar:
                nom = m.name.lstrip("./")
                if nom in voulus and m.isfile():
                    trouves[voulus[nom]] = tar.extractfile(m).read()
    return trouves


def ressources_presentes() -> bool:
    return all((RESSOURCES / n).is_file() for n in ("stdplus.ini", *(f"{k}.png" for k in FICHIERS_TUILE)))


def est_firmware_5614(fichiers: dict[str, bytes]) -> bool:
    return hashlib.md5(fichiers.get("hmi", b"")).hexdigest() == HMI_MD5


def extraire_ressources(fichiers: dict[str, bytes]) -> None:
    manque = [k for k in FICHIERS_TUILE if k not in fichiers]
    if manque:
        sys.exit(f"fichiers absents du firmware : {manque}")
    if not est_firmware_5614(fichiers):
        print("ATTENTION : ce firmware n'est pas le 5614 analysé ; les fonds seront extraits quand même.")
    RESSOURCES.mkdir(exist_ok=True)
    for cle, (_, w, h) in FICHIERS_TUILE.items():
        rle_decoder(fichiers[cle], w, h).save(RESSOURCES / f"{cle}.png")
    for p in POLICES:
        if p in fichiers:
            (RESSOURCES / p).write_bytes(fichiers[p])
    (RESSOURCES / "stdplus.ini").write_bytes(fichiers["stdplus.ini"])
    print(f"Ressources extraites dans {RESSOURCES} (fonds de tuile, police VW, stdplus.ini).")
    print("Elles viennent de votre firmware : ne les diffusez pas.")


def ressource(nom: str) -> Image.Image:
    f = RESSOURCES / f"{nom}.png"
    if not f.exists():
        sys.exit("Ressources absentes : lancez d'abord  rcdlogo.py ressources --firmware <le .tar d'origine FR 5614>")
    return Image.open(f).convert("RGBA")


def police(taille: int, legere: bool = False) -> ImageFont.ImageFont:
    for nom in (POLICES[1], POLICES[0]) if legere else POLICES:
        f = RESSOURCES / nom
        if f.exists():
            return ImageFont.truetype(str(f), taille)
    for nom in ("DejaVuSans.ttf", "arial.ttf", "Arial.ttf"):
        try:
            return ImageFont.truetype(nom, taille)
        except OSError:
            continue
    return ImageFont.load_default()


def a_glyphe_mhz() -> bool:
    return (RESSOURCES / POLICES[0]).exists()


# ------------------------------------------------------------------ stations


LG_RDS = 8  # caractères d'un nom RDS
MAX_RDS = 8  # noms RDS par station (ST_MAX_RDS dans appareil/stations.h)


@dataclass
class Station:
    tuile: int
    nom: str
    freq: int  # unités de 10 kHz : 104.3 MHz -> 10430 ; 0 = pas de fréquence
    logo: Path | None
    qui: str  # comment la nommer dans les messages : tuile et nom, ou fichier de l'image
    rds: list[str] = field(default_factory=list)  # noms RDS, forme comparée ; « ICI* » : commence par ICI
    id: str = ""  # nom de ses fichiers : sa fréquence, ou « s07 » si elle n'en a pas en propre

    @property
    def mhz(self) -> str:
        if not self.freq:
            return ""
        return f"{self.freq / 100:.1f}" if self.freq % 10 == 0 else f"{self.freq / 100:.2f}"

    @property
    def ou(self) -> str:
        return f"{self.mhz} MHz" if self.freq else "sans fréquence"


def lire_frequence(texte: str, qui: str) -> int:
    """Fréquence d'une station telle que la touche l'affiche : le HMI écrit « %.1f », donc
    104.25 se lit « 104.2 »."""
    m = re.search(r"(?<![\d.,])(\d{2,3})(?:[.,](\d{1,2}))?(?![.,]?\d)", texte)
    f = int(m.group(1)) * 100 + int((m.group(2) or "0").ljust(2, "0")) if m else 0
    if not F_MIN <= f <= F_MAX or f % 5:
        sys.exit(f"{qui} : « {texte} » n'est pas une fréquence FM, de {F_MIN // 100} à {F_MAX // 100} MHz (exemple : 98.0).")
    g = int(round(float("%.1f" % (f / 100.0)) * 100))
    if g != f:
        print(
            f"ATTENTION : {qui} : {f / 100:.2f} MHz s'affiche « {g / 100:.1f} » sur la touche ; "
            f"son logo est attaché à {g / 100:.1f} MHz."
        )
    return g


EXTENSIONS_LISTE = (".rtf", ".txt", ".csv")
FICHIERS_NON_LISTE = ("lisezmoi.txt", "readme.txt", "resultat.txt", "manifest.txt")
EXTENSIONS_IMAGE = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff")
EXEMPLE_IMAGE = "98.0 Ma radio.png"


def nfc(texte: str) -> str:
    return unicodedata.normalize("NFC", texte)


def sans_accents(texte: str) -> str:
    texte = texte.replace("œ", "oe").replace("Œ", "OE")
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))


def mots(nom: str) -> str:
    """« Chérie FM » -> « CHERIE FM » : les mots que l'autoradio compare aux noms RDS."""
    return " ".join(re.findall(r"[A-Z0-9]+", sans_accents(nom).upper()))


def noms_rds(valeur: str, station: str) -> list[str]:
    """Noms RDS d'une ligne « Nom RDS : RMC, RMC SPOR », sous la forme que compare
    l'autoradio : lettres et chiffres, en majuscules, « * » final gardé."""
    noms: list[str] = []
    for brut in re.split(r"[,;]", valeur):
        nom = mots(brut).replace(" ", "")
        if not nom:
            continue
        if len(nom) > LG_RDS:
            print(f"ATTENTION : « {brut.strip()} » ({station}) : un nom RDS a {LG_RDS} caractères au plus ; ignoré.")
            continue
        nom += "*" if brut.strip().endswith("*") else ""
        if nom not in noms:
            noms.append(nom)
    if len(noms) > MAX_RDS:
        print(f"ATTENTION : {station} : seuls les {MAX_RDS} premiers noms RDS sont gardés.")
    return noms[:MAX_RDS]


def fichiers_visibles(dossier: Path) -> list[Path]:
    """Fichiers d'un dossier, sans les fichiers cachés : .DS_Store et les « ._* » que macOS
    écrit sur les clés USB et les disques Windows."""
    return sorted(f for f in dossier.iterdir() if f.is_file() and not f.name.startswith("."))


def lire_texte(chemin: Path) -> str:
    """Texte en UTF-8, sinon dans l'encodage Windows ou Mac le plus plausible (CSV d'Excel)."""
    brut = chemin.read_bytes()
    try:
        return brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    francais = set("éèêëàâäîïôöùûüçÉÈÊÀÇœŒ«»’")
    candidats = []
    for encodage in ("cp1252", "mac_roman"):
        try:
            texte = brut.decode(encodage)
        except UnicodeDecodeError:
            continue
        candidats.append((sum(c in francais for c in texte), encodage == "cp1252", texte))
    return max(candidats)[2]


DESTINATIONS_RTF = {
    "fonttbl", "colortbl", "expandedcolortbl", "stylesheet", "info", "pict", "header",
    "headerl", "headerr", "footer", "footerl", "footerr", "listtable", "listoverridetable",
    "rsidtbl", "generator", "xmlnstbl", "themedata", "colorschememapping", "latentstyles",
    "datastore", "object", "fldinst", "filetbl", "revtbl", "nonshppict", "shp",
}
SYMBOLES_RTF = {
    "par": "\n", "line": "\n", "sect": "\n", "page": "\n", "row": "\n", "tab": "\t",
    "cell": "\t", "emdash": "—", "endash": "–", "bullet": "•", "lquote": "‘", "rquote": "’",
    "ldblquote": "“", "rdblquote": "”", "emspace": " ", "enspace": " ", "qmspace": " ",
}
MOT_RTF = re.compile(r"([a-zA-Z]{1,32})(-?\d{1,10})? ?")


def rtf_vers_texte(rtf: str) -> str:
    """Texte d'un RTF simple, comme ceux de TextEdit (macOS) ou de WordPad (Windows)."""
    m = re.search(r"\\ansicpg(\d+)", rtf)
    page = f"cp{m.group(1)}" if m else "cp1252"
    try:
        "".encode(page)
    except LookupError:
        page = "cp1252"
    sortie: list[str] = []
    octets = bytearray()
    pile: list[tuple[bool, int]] = []
    ignorer, uc, sauter = False, 1, 0
    i, n = 0, len(rtf)

    def ecrire(texte: str) -> None:
        if octets:
            sortie.append(octets.decode(page, errors="replace"))
            octets.clear()
        if not ignorer:
            sortie.append(texte)

    while i < n:
        c = rtf[i]
        if c == "{":
            ecrire("")
            pile.append((ignorer, uc))
            i += 1
        elif c == "}":
            ecrire("")
            ignorer, uc = pile.pop() if pile else (False, 1)
            i += 1
        elif c == "\\":
            suivant = rtf[i + 1 : i + 2]
            if suivant == "'":
                code = rtf[i + 2 : i + 4]
                i += 4
                if sauter:
                    sauter -= 1
                elif not ignorer and re.fullmatch(r"[0-9a-fA-F]{2}", code):
                    octets.append(int(code, 16))
            elif suivant in ("\\", "{", "}"):
                i += 2
                if sauter:
                    sauter -= 1
                else:
                    ecrire(suivant)
            elif suivant in ("\n", "\r"):
                i += 2
                ecrire("\n")
            elif suivant == "~":
                i += 2
                ecrire("\xa0")
            elif suivant == "_":
                i += 2
                ecrire("-")
            elif suivant == "*":
                i += 2
                ignorer = True
            else:
                m = MOT_RTF.match(rtf, i + 1)
                if not m:
                    i += 2
                    continue
                i = m.end()
                mot, arg = m.group(1), m.group(2)
                if mot in DESTINATIONS_RTF:
                    ecrire("")
                    ignorer = True
                elif mot == "uc":
                    uc = int(arg or 1)
                elif mot == "u" and arg is not None:
                    v = int(arg)
                    ecrire(chr(v + 0x10000 if v < 0 else v))
                    sauter = uc
                elif mot in SYMBOLES_RTF:
                    ecrire(SYMBOLES_RTF[mot])
        elif c in "\r\n":
            i += 1
        else:
            i += 1
            if sauter:
                sauter -= 1
            else:
                ecrire(c)
    ecrire("")
    return "".join(sortie).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def stations_texte(texte: str) -> list[dict[str, str]]:
    """Blocs « Tuile N », puis « Nom de la radio : … », « Nom du fichier : … »,
    « Fréquence de la station : … » et, au besoin, « Nom RDS : … », dans un ordre quelconque."""
    blocs: list[dict[str, str]] = []
    bloc: dict[str, str] | None = None
    for ligne in nfc(texte).splitlines():
        ligne = ligne.replace("\xa0", " ").strip()
        cle = sans_accents(ligne).lower()
        m = re.match(r"(?:tuile|touche|preset|preselection)\s*(?:n[°o]\s*)?(\d+)\b", cle)
        if m:
            bloc = {"tuile": m.group(1)}
            blocs.append(bloc)
            continue
        if bloc is None or ":" not in ligne:
            continue
        valeur = ligne.split(":", 1)[1].strip()
        if re.match(r"(?:noms?\s+)?rds\b", cle):
            bloc["rds"] = valeur
        elif re.match(r"(?:nom\s+du\s+)?(?:fichier|logo|image)\b", cle):
            bloc["logo"] = valeur
        elif re.match(r"(?:nom|radio|station)\b", cle):
            bloc.setdefault("nom", valeur)
        elif cle.startswith("frequence"):
            bloc["frequence"] = valeur
    return blocs


ALIAS_COLONNES = {
    "tuile": "tuile", "touche": "tuile", "preset": "tuile",
    "nom": "nom", "radio": "nom", "station": "nom", "nom de la radio": "nom",
    "frequence": "frequence", "freq": "frequence", "frequence de la station": "frequence",
    "logo": "logo", "fichier": "logo", "nom du fichier": "logo", "image": "logo",
    "rds": "rds", "nom rds": "rds", "noms rds": "rds", "ps": "rds",
}


def stations_csv(texte: str) -> list[dict[str, str]]:
    texte = texte.replace("\r\n", "\n").replace("\r", "\n")  # CSV d'Excel pour Mac : fins de ligne CR
    premiere = next((ligne for ligne in texte.splitlines() if ligne.strip()), "")
    sep = max(";,\t", key=premiere.count)
    lignes = []
    for brute in csv.DictReader(io.StringIO(texte), delimiter=sep):
        ligne: dict[str, str] = {}
        for k, v in brute.items():
            cle = ALIAS_COLONNES.get(sans_accents((k or "").replace("\xa0", " ")).strip().lower())
            if cle and isinstance(v, str) and v.strip():
                ligne[cle] = nfc(v).strip()
        if ligne:
            lignes.append(ligne)
    return lignes


def nom_image(valeur: str) -> str:
    """Nom de fichier d'image dans une valeur, sans guillemets ni texte parasite autour."""
    m = re.search(r"(.+?\.(?:png|jpe?g|gif|bmp|webp|tiff?))(?!\w)", valeur, re.IGNORECASE)
    return (m.group(1) if m else valeur).strip(" \t\"'«»“”")


def trouver_logo(dossier: Path, valeur: str) -> Path:
    """Logo d'une station : le nom tel quel, sinon sans tenir compte de la casse ni de la
    forme des accents (macOS écrit souvent « é » en deux caractères)."""
    nom = nom_image(valeur)
    direct = dossier / nom
    if direct.is_file():
        return direct
    cle = nfc(nom).casefold()
    for f in fichiers_visibles(dossier):
        if nfc(f.name).casefold() == cle:
            return f
    return direct


def trouver_liste(dossier: Path) -> Path | None:
    """La liste des stations rangée avec les logos, s'il y en a une."""
    candidats = [
        f for f in fichiers_visibles(dossier)
        if f.suffix.lower() in EXTENSIONS_LISTE and f.name.lower() not in FICHIERS_NON_LISTE
    ]
    if len(candidats) < 2:
        return candidats[0] if candidats else None
    sys.exit(
        f"Plusieurs listes dans {dossier} : " + ", ".join(f.name for f in candidats)
        + " ; choisissez-en une avec --stations."
    )


def lire_stations(chemin: Path, dossier_logos: Path) -> list[Station]:
    """Liste des stations : RTF (TextEdit, WordPad), texte en blocs « Tuile N » ou CSV
    (colonnes tuile, nom, frequence, logo, rds). La fréquence et le nom RDS sont facultatifs."""
    brut = chemin.read_bytes()
    if brut.lstrip()[:5] == b"{\\rtf":
        try:
            rtf = brut.decode("utf-8")
        except UnicodeDecodeError:
            rtf = brut.decode("latin-1")
        lignes = stations_texte(rtf_vers_texte(rtf))
    else:
        texte = lire_texte(chemin)
        premiere = next((ligne for ligne in texte.splitlines() if ligne.strip()), "")
        if any(s in premiere for s in ";,\t") and "freq" in sans_accents(premiere).lower():
            lignes = stations_csv(texte)
        else:
            lignes = stations_texte(texte)
    if not lignes:
        sys.exit(
            f"Aucune station lue dans {chemin} : voir le format attendu dans LISEZMOI.md. "
            "Si ce fichier n'est pas une liste de stations, sortez-le du dossier des logos."
        )
    stations = []
    for ligne in lignes:
        nom = ligne.get("nom", "")
        tuile = int(ligne.get("tuile") or len(stations) + 1)
        qui = f"tuile {tuile} ({nom or 'sans nom'})"
        logo = ligne.get("logo", "")
        stations.append(
            Station(
                tuile=tuile,
                nom=nom,
                freq=lire_frequence(ligne["frequence"], qui) if ligne.get("frequence") else 0,
                logo=trouver_logo(dossier_logos, logo) if logo else None,
                qui=qui,
                rds=noms_rds(ligne.get("rds", ""), nom),
            )
        )
    return stations


def stations_des_images(dossier: Path) -> list[Station]:
    """Sans liste : une station par image, dont le nom de fichier commence par la fréquence
    affichée sur la touche, « 98.0 Ma radio.png ». Sans fréquence, il n'est que le nom de la
    station. Les tuiles des aperçus suivent l'ordre des fréquences."""
    stations = []
    for f in fichiers_visibles(dossier):
        nom = nfc(f.stem)
        freq = 0
        m = re.match(r"\s*(\d{2,3}[.,]\d{1,2})(?!\d)(?:\s*mhz(?![a-z]))?[\s._-]*(.*)", nom, re.IGNORECASE)
        if f.suffix.lower() not in EXTENSIONS_IMAGE:
            if m:
                print(f"ATTENTION : {f.name} : format d'image non lu ; enregistrez ce logo en PNG.")
            continue
        if m:
            freq, nom = lire_frequence(m.group(1), f.name), m.group(2)
        stations.append(Station(tuile=0, nom=nom.replace("_", " ").strip(), freq=freq, logo=f, qui=f.name))
    stations.sort(key=lambda s: (not s.freq, s.freq, s.nom))
    for rang, s in enumerate(stations, 1):
        s.tuile = rang
    return stations


# ---------------------------------------------------------------- composition


def preparer_logo(chemin: Path) -> Image.Image:
    try:
        img = Image.open(chemin).convert("RGBA")
    except OSError:
        sys.exit(f"{chemin.name} : image illisible ; enregistrez ce logo en PNG.")
    boite = img.getchannel("A").getbbox()
    return img.crop(boite) if boite else img


def choisir_zone(logo: Image.Image, disposition: str) -> tuple[int, int, int, int]:
    if disposition != "auto":
        return ZONES[disposition]

    def aire(z: tuple[int, int, int, int]) -> float:
        zw, zh = z[2] - z[0], z[3] - z[1]
        k = min(zw / logo.width, zh / logo.height)
        return logo.width * logo.height * k * k

    return max((ZONES["gauche"], ZONES["dessous"]), key=aire)


def vers_etat(etat: str, x: float, y: float) -> tuple[float, float]:
    """Coordonnées de la tuile normale -> coordonnées de l'image de l'état."""
    nx, ny, nw, nh = CORPS["n"]
    ex, ey, ew, eh = CORPS[etat]
    return ex + (x - nx) * ew / nw, ey + (y - ny) * eh / nh


def composer(logo: Image.Image, etat: str, disposition: str) -> Image.Image:
    fond = ressource(f"{etat}_bg")
    z = choisir_zone(logo, disposition)
    x0, y0 = vers_etat(etat, z[0], z[1])
    x1, y1 = vers_etat(etat, z[2], z[3])
    k = min((x1 - x0) / logo.width, (y1 - y0) / logo.height)
    w, h = max(1, round(logo.width * k)), max(1, round(logo.height * k))
    petit = logo.resize((w, h), Image.LANCZOS)
    px = round(x0 + (x1 - x0 - w) / 2)
    py = round(y0 + (y1 - y0 - h) / 2)
    out = fond.copy()
    out.alpha_composite(petit, (px, py))
    return out


# ---------------------------------------------------------------- aperçu


def dessiner_tuile(page: Image.Image, img_fond: Image.Image, etat: str, x: int, y: int, numero: int, freq: str) -> None:
    """Dessine une tuile comme le HMI : fond, trait, numéro et fréquence (approximation)."""
    if etat == "a":
        ombre = ressource("a_sh")
        page.alpha_composite(ombre, (x - 60, y - 32))
        ox, oy = x - 12, y - 10
    else:
        ox, oy = x, y
    page.alpha_composite(img_fond, (ox, oy))
    page.alpha_composite(ressource(f"{etat}_ln"), (ox, oy))
    d = ImageDraw.Draw(page)
    k = CORPS[etat][2] / CORPS["n"][2]
    num_x, num_y = vers_etat(etat, 136, 4)
    d.text((ox + num_x, oy + num_y), str(numero), font=police(round(40 * k), legere=True), fill="white", anchor="ra")
    if freq:
        fx, fy = vers_etat(etat, 74, 121)
        texte = freq + (" " if a_glyphe_mhz() else " MHz")
        d.text((ox + fx, oy + fy), texte, font=police(round(27 * k)), fill="white", anchor="ms")


def apercu(stations: list[Station], images: dict[str, dict[str, Image.Image]], actif: int, sortie: Path) -> list[Path]:
    par_tuile = {s.tuile: s for s in stations}
    fichiers = []
    for p in range(3):
        page = Image.new("RGBA", (800, 300), (0, 0, 0, 255))
        d = ImageDraw.Draw(page)
        d.text((400, 24), f"Aperçu présélections {5 * p + 1} à {5 * p + 5}", font=police(22), fill="#bbbbbb", anchor="mm")
        ordre = [t for t in range(5 * p + 1, 5 * p + 6) if t != actif] + ([actif] if 5 * p < actif <= 5 * p + 5 else [])
        for t in ordre:
            i = (t - 1) % 5
            s = par_tuile.get(t)
            etat = "a" if t == actif else "n"
            fond = images.get(s.id, {}).get(etat) if s else None
            dessiner_tuile(page, fond or ressource(f"{etat}_bg"), etat, 26 + i * 150, 70, t, s.mhz if s else "")
        f = sortie / f"apercu_page{p + 1}.png"
        page.convert("RGB").save(f)
        fichiers.append(f)
    return fichiers


def planche(stations: list[Station], images: dict[str, dict[str, Image.Image]], sortie: Path) -> Path:
    vues = [s for s in stations if s.id in images]
    page = Image.new("RGBA", (560, max(1, len(vues)) * 225 + 10), (24, 24, 24, 255))
    d = ImageDraw.Draw(page)
    for r, s in enumerate(vues):
        y = 10 + r * 225
        for c, etat in enumerate("npa"):
            page.alpha_composite(images[s.id][etat], (10 + c * 180, y))
        d.text((10, y + 208), f"{s.ou}  {s.nom}  (normal, appuyé, actif)", font=police(14), fill="#dddddd")
    f = sortie / "planche_etats.png"
    page.convert("RGB").save(f)
    return f


# ------------------------------------------------------------------ export


def nouvel_id() -> str:
    return time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)


def etiquette(nom: str) -> str:
    """Nom affiché dans les comptes rendus de l'autoradio (39 octets UTF-8 au plus)."""
    return nom.encode("utf-8")[:39].decode("utf-8", errors="ignore")


def ecrire_manifest(dossier: Path, action: str, stations: list[Station] = (), mode: str = "frequence") -> str:
    ident = nouvel_id()
    lignes = [
        "# rcdlogo : fichier lu par l'autoradio (ne pas modifier à la main)",
        "format=2" if mode == "station" else "format=1",
        f"id={ident}",
        f"action={action}",
    ]
    if mode == "station":
        lignes.append("mode=station")
    for s in stations:
        lignes.append(f"logo={s.id} {etiquette(s.nom)}")
        if mode == "station":
            lignes.append(f"mots={s.id} {mots(s.nom)[:39]}")
            lignes += [f"rds={s.id} {n}" for n in s.rds]
    # Fins de ligne Unix sur tous les systèmes (write_text n'a newline= qu'à partir de Python 3.10).
    (dossier / "manifest.txt").write_bytes(("\n".join(lignes) + "\n").encode("utf-8"))
    return ident


LISEZMOI_CLE = """Dossier RCDLOGO — gestionnaire de logos FM du RCD330

Ce dossier a été préparé par rcdlogo.py sur l'ordinateur. Branchez la clé USB (ou insérez la
carte SD) dans l'autoradio, contact mis, rcdlogo installé : l'import est automatique.
Après quelques secondes, l'autoradio écrit ici le fichier resultat.txt (logos importés,
refusés, place restante, fréquences vues sur les tuiles et, en mode station, noms RDS
reçus et logo choisi pour chacun).

Les logos apparaissent au prochain rafraîchissement de l'écran radio (par exemple :
passer sur MEDIA puis revenir sur RADIO).
"""


def racine_cle(chemin: str) -> Path:
    """Racine de la clé USB ou de la carte SD. Elle doit exister : le dossier RCDLOGO n'est
    jamais créé ailleurs que sur un support branché."""
    racine = Path(chemin).expanduser()
    if not racine.is_dir():
        sys.exit(
            f"Support introuvable : {racine}\n"
            "Branchez la clé ou la carte SD. Son chemin est /Volumes/<nom> sur Mac "
            "(par exemple /Volumes/RCD330), une lettre comme E:\\ sous Windows."
        )
    return racine


def choisir_stations(stations: list[Station], mode: str) -> list[Station]:
    """Stations qui auront un logo, avec leur identifiant. En mode frequence, un seul logo par
    fréquence ; en mode station, une station sans fréquence en propre reste reconnue par son
    nom RDS."""
    retenues: list[Station] = []
    par_freq: dict[int, Station] = {}
    par_rds: dict[str, Station] = {}
    for s in sorted(stations, key=lambda s: s.tuile):
        if not s.logo or not s.logo.is_file():
            print(f"ATTENTION : {s.qui} : logo introuvable ({s.logo}) ; pas de logo pour elle.")
            continue
        if mode == "frequence" and not s.freq:
            print(f"ATTENTION : {s.qui} sans fréquence : pas de logo (seul le mode station peut s'en passer).")
            continue
        if mode == "frequence" and s.freq in par_freq:
            print(
                f"ATTENTION : {s.qui} : {s.mhz} MHz est déjà pris par {par_freq[s.freq].qui} ; "
                "un seul logo par fréquence, celui-ci est ignoré."
            )
            continue
        if mode == "station":
            complet = mots(s.nom).replace(" ", "")
            if 0 < len(complet) <= LG_RDS and complet not in s.rds:
                s.rds = [complet, *s.rds][:MAX_RDS]  # nom assez court pour être celui du RDS
            for n in [n for n in s.rds if n in par_rds]:
                print(f"ATTENTION : {s.qui} : le nom RDS « {n} » est déjà celui de « {par_rds[n].nom} » ; ignoré ici.")
                s.rds.remove(n)
            if (not s.freq or s.freq in par_freq) and not s.rds:
                print(
                    f"ATTENTION : {s.qui} n'a ni fréquence à elle ni nom RDS : rien ne pourrait la faire "
                    f"reconnaître. Donnez-lui une fréquence, ou un nom RDS ({LG_RDS} caractères au plus)."
                )
                continue
            par_rds.update({n: s for n in s.rds})
        if s.freq and s.freq not in par_freq:
            par_freq[s.freq] = s
            s.id = str(s.freq)
        else:
            s.id = f"s{len(retenues) + 1:02d}"
        retenues.append(s)
    return retenues


def exporter(logos: Path, liste: Path | None, racine: Path, mode: str, disposition: str, actif: int) -> Path:
    """Écrit le dossier RCDLOGO de la clé (logos composés, manifest, aperçus)."""
    if not logos.is_dir():
        sys.exit(f"Dossier des logos introuvable : {logos}")
    liste = liste or trouver_liste(logos)
    print(f"Stations : {liste or f'le nom des images de {logos}'}")
    print(f"Mode : {mode}")
    stations = lire_stations(liste, logos) if liste else stations_des_images(logos)
    retenues = choisir_stations(stations, mode)
    if not retenues:
        sys.exit(
            f"Aucun logo à préparer avec la liste {liste}."
            if liste
            else "Aucun logo à préparer : le nom de chaque image doit commencer par la fréquence affichée sur la "
            f"touche, par exemple « {EXEMPLE_IMAGE} »."
        )
    if len(retenues) > MAX_STATIONS:
        sys.exit(f"Trop de stations : {len(retenues)}, l'autoradio en accepte {MAX_STATIONS}.")
    images: dict[str, dict[str, Image.Image]] = {}
    for s in retenues:
        logo = preparer_logo(s.logo)
        images[s.id] = {etat: composer(logo, etat, disposition) for etat in "npa"}
        noms = ""
        if mode == "station":
            noms = "  nom RDS : " + (", ".join(s.rds) or f"appris en écoutant {s.mhz} MHz")
        print(f"  {s.ou:>14}  {s.nom:<20} -> {s.id}_n/p/a.bin{noms}")
    fichiers = {f"{i}_{etat}.bin": rle_encoder(img) for i, etats in images.items() for etat, img in etats.items()}
    total = sum(map(len, fichiers.values()))
    if total > LIMITE_JEU:
        sys.exit(f"Jeu de logos trop gros pour l'autoradio : {total // 1024} Ko (limite {LIMITE_JEU // 1024} Ko).")
    # La clé n'est modifiée qu'ici, une fois tout prêt.
    dossier = racine / "RCDLOGO"
    fm = dossier / "fm"
    fm.mkdir(parents=True, exist_ok=True)
    for vieux in fm.glob("*.bin"):
        vieux.unlink()
    for nom, data in fichiers.items():
        (fm / nom).write_bytes(data)
    ident = ecrire_manifest(dossier, "remplacer", retenues, mode)
    (dossier / "LISEZMOI.txt").write_text(LISEZMOI_CLE, encoding="utf-8")
    (dossier / "resultat.txt").unlink(missing_ok=True)
    pages = apercu(stations, images, actif or retenues[0].tuile, dossier)
    pl = planche(retenues, images, dossier)
    print(f"\n{len(retenues)} logo(s), {total // 1024} Ko, identifiant {ident}")
    print(f"Dossier prêt : {dossier}")
    print("Aperçus : " + ", ".join(p.name for p in pages) + f", {pl.name}")
    return dossier


def cmd_exporter(a: argparse.Namespace) -> None:
    liste = Path(a.stations).expanduser() if a.stations else None
    exporter(Path(a.logos).expanduser(), liste, racine_cle(a.sortie), a.mode, a.disposition, a.actif)
    print("Éjectez la clé (ou la carte) avant de la retirer.")


def cmd_action(a: argparse.Namespace, action: str, texte: str) -> None:
    dossier = racine_cle(a.sortie) / "RCDLOGO"
    dossier.mkdir(exist_ok=True)
    ident = ecrire_manifest(dossier, action)
    (dossier / "resultat.txt").unlink(missing_ok=True)
    print(f"Clé prête ({action}, identifiant {ident}) : {texte}")


# -------------------------------------------------------------------- sonde


def fabriquer_sonde() -> dict[str, bytes]:
    """Tuiles « T1 » à « T15 » : chaque enregistrement affiche son numéro et son état."""
    fichiers: dict[str, bytes] = {}
    index = ["# rcdlogo sonde : tuile etat taille"]
    for t in range(1, 16):
        for etat in "npa":
            img = ressource(f"{etat}_bg")
            d = ImageDraw.Draw(img)
            x0, y0 = vers_etat(etat, 10, 8)
            k = CORPS[etat][2] / CORPS["n"][2]
            d.text((x0, y0), f"T{t}", font=police(round(46 * k)), fill=(255, 210, 0, 255))
            d.text(vers_etat(etat, 12, 62), {"n": "normal", "p": "appuyé", "a": "actif"}[etat], font=police(round(16 * k)), fill="white")
            data = rle_encoder(img)
            fichiers[f"sonde/T{t:02d}_{etat}.bin"] = data
            index.append(f"{t} {etat} {len(data)}")
    fichiers["sonde/index.txt"] = ("\n".join(index) + "\n").encode()
    return fichiers


# ------------------------------------------------------------------ paquets

PREFIXE_PAQUET = "std_plus_pss-6.5inch"  # sysupdate ne regarde que les .tar qui commencent ainsi
CONFIG_TXT = "kernel_update:0\nbootloader_update:0\nvip_update:0\nbt_update:0\nmiddleware_update:1\n[file]:[opt]\n"

# Contrôle d'acceptation de sysupdate (IsPackageValid, RAPPORT_ANALYSE.md §7.5), qui lit le
# opt/stdplus.ini du paquet. Deux cas donnent « Erreur : conflit de variantes » (code 6) :
# - son PACK_TYPE n'est pas la variante de l'autoradio, que celui-ci déduit de la section
#   [VIP] de son stdplus.ini (marque, plateforme, vitesse du bus CAN) ;
# - son AP_VER est celui de l'autoradio (7.4.1.6 pour le FR 5614). Un AP_VER qui commence
#   par 0 est toujours accepté : c'est celui des paquets rcdlogo. Le script d'après remet le
#   stdplus.ini de l'autoradio, que l'extraction du paquet a remplacé.
AP_VER_PAQUETS = "0.1.0.0"
VARIANTES = ("VW_PQ_PSS", "VW_PQ_PSS_HS", "VW_MQB_PSS", "SKODA_PQ_PSS", "SKODA_MQB_PSS")
VARIANTES_VIP = {"VW_PQ": "VW_PQ_PSS", "VW_MQB": "VW_MQB_PSS", "SKODA_MQB": "SKODA_MQB_PSS", "SKODA_PQ": "SKODA_PQ_PSS"}


# Paquets : ce que chacun ajoute à appareil/paquet/commun.sh, avant et après l'extraction.
INSTALLATION = (
    ("installation_commun.sh", "installation_avant.sh"),
    ("installation_commun.sh", "installation_apres.sh"),
)
PAQUETS = {
    "installation": INSTALLATION,
    "desinstallation": (("desinstallation_avant.sh",), ("desinstallation_apres.sh",)),
    "diagnostic": (("diagnostic_avant.sh",), ("diagnostic_apres.sh",)),
    "sonde": INSTALLATION,
}


def nom_paquet(nom: str) -> str:
    return f"{PREFIXE_PAQUET}_RCDLOGO_{nom}.tar"


def lire_script(nom: str) -> str:
    f = APPAREIL / "paquet" / nom
    if not f.is_file():
        sys.exit(f"{f} introuvable : gardez les dossiers outil_pc et appareil côte à côte.")
    return f.read_text(encoding="utf-8").replace("\r\n", "\n")


def stdplus_d_origine(fichiers: dict[str, bytes] | None) -> bytes:
    """stdplus.ini du firmware FR 5614 : celui du .tar s'il est donné, sinon celui des ressources."""
    if fichiers is not None:
        if not est_firmware_5614(fichiers):
            sys.exit("Ce .tar n'est pas le firmware FR 5614 analysé : rien n'est construit.")
        stdplus = fichiers["stdplus.ini"]
    elif (RESSOURCES / "stdplus.ini").is_file():
        stdplus = (RESSOURCES / "stdplus.ini").read_bytes()
    else:
        sys.exit("Première utilisation : ajoutez --firmware <le .tar d'origine FR 5614>.")
    if b"PACK_TYPE=VW_PQ_PSS" not in stdplus or b"CUSTM_PQ=5614" not in stdplus:
        sys.exit("stdplus.ini inattendu dans le firmware.")
    return stdplus


def stdplus_du_paquet(stdplus: bytes, variante: str) -> bytes:
    """stdplus.ini du firmware avec l'AP_VER des paquets rcdlogo et la variante demandée."""
    texte, n_ver = re.subn(rb"(?m)^AP_VER=[^\r\n]*", b"AP_VER=" + AP_VER_PAQUETS.encode(), stdplus)
    texte, n_var = re.subn(rb"(?m)^PACK_TYPE=[^\r\n]*", b"PACK_TYPE=" + variante.encode(), texte)
    if n_ver != 1 or n_var != 1:
        sys.exit("stdplus.ini inattendu dans le firmware.")
    return texte


def lire_ini(texte: str) -> dict[str, dict[str, str]]:
    """Sections et clés d'un .ini comme les lit minIni (première valeur, espaces ôtés)."""
    ini: dict[str, dict[str, str]] = {}
    section = ""
    for ligne in texte.splitlines():
        ligne = ligne.strip()
        if ligne.startswith("[") and "]" in ligne:
            section = ligne[1 : ligne.index("]")].strip()
            ini.setdefault(section, {})
        elif "=" in ligne and not ligne.startswith((";", "#")):
            cle, valeur = ligne.split("=", 1)
            ini.setdefault(section, {}).setdefault(cle.strip(), valeur.strip())
    return ini


def variante_autoradio(ini: dict[str, dict[str, str]]) -> tuple[str | None, str]:
    """Variante que sysupdate attribue à l'autoradio (GetVarietyFromFileSys) et sa source."""
    vip = ini.get("VIP", {})
    plat, marque, can = (vip.get(k, "NA") for k in ("PLAT", "BRAND", "CANSPEED"))
    combinaison = f"{marque}_{plat}"
    source = f"microcontrôleur : marque {marque}, plateforme {plat}, bus CAN {can}"
    if combinaison == "VW_PQ" and can == "HS":
        return "VW_PQ_PSS_HS", source
    if combinaison in VARIANTES_VIP:
        return VARIANTES_VIP[combinaison], source
    pack = ini.get("Upgrade", {}).get("PACK_TYPE", "NA")
    return (pack if pack in VARIANTES else None), f"PACK_TYPE, faute de section [VIP] reconnue ({source})"


def ajouter(tar: tarfile.TarFile, nom: str, data: bytes | None = None, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(nom)
    info.uid = info.gid = 0
    info.uname = info.gname = "root"
    info.mtime = int(time.time())
    if data is None:
        info.type = tarfile.DIRTYPE
        info.mode = 0o755
        tar.addfile(info)
    else:
        info.mode = mode
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))


def logos_du_paquet(dossier: Path) -> dict[str, bytes]:
    """Fichiers du dossier RCDLOGO d'une clé, pour son paquet d'installation : seulement ceux
    que nomme manifest.txt, sans les « ._* » que macOS ajoute sur les clés."""
    manifest = (dossier / "manifest.txt").read_bytes()
    contenu = {"import/manifest.txt": manifest}
    for ident in re.findall(r"^logo=(\w+)", manifest.decode("utf-8"), re.M):
        for e in "npa":
            nom = f"fm/{ident}_{e}.bin"
            contenu[f"import/{nom}"] = (dossier / nom).read_bytes()
    return contenu


def ko(octets: int) -> int:
    """Place prise par un fichier, en Ko, par blocs de 4 Ko."""
    return -(-octets // 4096) * 4


def construire_paquet(nom: str, sortie: Path, stdplus: bytes, variante: str, charge: dict[str, bytes], suite: str = "") -> Path:
    """Paquet de mise à jour de l'autoradio. Son dossier opt ne contient que stdplus.ini ; ce
    qu'il installe (la charge) est dans script/rcdlogo, que le script d'avant vérifie."""
    liste = "".join(f"{hashlib.md5(v).hexdigest()}  {k}\n" for k, v in sorted(charge.items())).encode()
    dossiers = sorted({str(d) for k in charge for d in PurePosixPath(k).parents if str(d) != "."})
    valeurs = {
        "PAQUET": nom,
        "VERSION": VERSION,
        "VARIANTE": variante,
        "AP_VER_PAQUET": AP_VER_PAQUETS,
        "HMI_MD5": HMI_MD5,
        "HMI_TAILLE": HMI_SIZE,
    }
    if charge:
        valeurs.update(
            NB_FICHIERS=len(charge),
            MD5_LISTE=hashlib.md5(liste).hexdigest(),
            KO_CHARGE=sum(ko(len(v)) for v in (liste, *charge.values())) + 4 * (len(dossiers) + 1),
            KO_LOGOS=sum(ko(len(v)) for k, v in charge.items() if k.startswith("import/fm/")),
            SUITE=suite,
        )
    entete = f"#!/bin/sh\n# rcdlogo {VERSION} : paquet {nom}, fabriqué par outil_pc/rcdlogo.py depuis appareil/paquet\n"
    entete += "".join(f"{k}={shlex.quote(str(v))}\n" for k, v in valeurs.items())
    scripts = ["\n".join([entete, *map(lire_script, ("commun.sh", *noms))]).encode("utf-8") for noms in PAQUETS[nom]]
    f = sortie / nom_paquet(nom)
    with tarfile.open(f, "w", format=tarfile.GNU_FORMAT) as tar:
        ajouter(tar, "config.txt", CONFIG_TXT.encode(), 0o755)
        ajouter(tar, "opt/")
        ajouter(tar, "opt/stdplus.ini", stdplus_du_paquet(stdplus, variante), 0o755)
        ajouter(tar, "script/")
        ajouter(tar, "script/before_app_update.sh", scripts[0], 0o755)
        ajouter(tar, "script/after_app_update.sh", scripts[1], 0o755)
        if charge:
            ajouter(tar, "script/rcdlogo/")
            for d in dossiers:
                ajouter(tar, f"script/rcdlogo/{d}/")
            ajouter(tar, "script/rcdlogo/LISTE", liste)
            for k, v in sorted(charge.items()):
                ajouter(tar, f"script/rcdlogo/{k}", v, 0o755 if k.endswith((".so", ".sh")) else 0o644)
    print(f"  {f.name}  ({f.stat().st_size // 1024} Ko, variante {variante})")
    return f


def charge_de_base(lib: str, lanceur: str) -> dict[str, bytes]:
    base = {
        "librcdlogo.so": Path(lib).read_bytes(),
        "lanceur.sh": Path(lanceur).read_bytes().replace(b"\r\n", b"\n"),
        "VERSION": f"rcdlogo {VERSION}\n".encode(),
    }
    if not base["librcdlogo.so"].startswith(b"\x7fELF") or b"rcdlogo" not in base["lanceur.sh"]:
        sys.exit("bibliothèque ou lanceur invalide")
    return base


SUITE_LOGOS = "Les logos se mettent en place au démarrage de la radio."
SUITE_SANS_LOGOS = "Préparez maintenant une clé de logos avec la commande exporter."
SUITE_SONDE = "Les présélections montrent T1 à T15."

# Rangé à côté des quatre paquets, pour celui qui ouvre le dossier sans savoir lequel prendre.
NOM_LISEZMOI_PAQUETS = "LISEZMOI_paquets.txt"
LISEZMOI_PAQUETS = """Paquets de mise à jour pour l'autoradio RCD330 (firmware FR 5614)

CES PAQUETS NE CONTIENNENT AUCUNE STATION. Ils sont donc les mêmes dans toutes les régions
et dans tous les pays : chacun ajoute ensuite ses stations, avec ses propres fréquences.

POUR INSTALLER, UN SEUL FICHIER SERT : LE PREMIER CI-DESSOUS.

{installation}
    Installe l'affichage des logos, ou le met à jour en gardant les logos déjà en place.

{desinstallation}
    Pour revenir en arrière : retire tout et remet le programme d'origine.

{diagnostic}
    En cas de problème : relève l'état de l'autoradio sur la clé, sans rien y modifier.

{sonde}
    Si les logos n'apparaissent pas : numérote les touches de T1 à T15, à leur place.

INSTALLER

1. Copier UN SEUL de ces .tar à la racine d'une clé USB en FAT32, sans le décompresser.
   Ne pas copier ce dossier entier : l'autoradio y choisirait un paquet lui-même.
2. Éjecter la clé, la brancher dans l'autoradio et lancer la mise à jour du logiciel.
3. Lire le compte rendu que l'autoradio écrit sur la clé, par exemple
   RCDLOGO_installation.txt. L'écran, lui, annonce toujours une mise à jour réussie.

AJOUTER SES STATIONS

1. Relever les fréquences affichées sur les touches de son autoradio.
2. Renommer chaque logo : la fréquence, puis le nom de la station, comme {exemple}
3. Préparer la clé avec la commande exporter, et la brancher autoradio allumé.

Le détail est dans LISEZMOI.md : « Préparer vos logos », puis « Changer les logos ensuite ».

Plus court pour une première fois : la commande preparer met d'un coup, sur la clé, le
paquet d'installation et ses logos.

Variante : {variante}. Si l'autoradio affiche « conflit de variantes », il n'a rien modifié :
refaire les paquets pour la sienne, avec l'option --variante.

Ne pas diffuser ces paquets : ils contiennent des éléments du firmware.
"""


def cmd_paquets(a: argparse.Namespace) -> None:
    stdplus = stdplus_d_origine(lire_firmware(Path(a.firmware).expanduser()) if a.firmware else None)
    base = charge_de_base(a.lib, a.lanceur)
    sortie = Path(a.sortie).expanduser()
    try:
        sortie.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        sys.exit(f"Dossier impossible à créer : {sortie} ({e.strerror}).\nSi c'est une clé, branchez-la d'abord.")
    print(f"Paquets écrits dans {sortie} :")
    for nom in [a.seulement] if a.seulement else PAQUETS:
        if nom == "installation":
            charge, suite = base, SUITE_SANS_LOGOS
        elif nom == "sonde":
            charge, suite = {**base, **fabriquer_sonde()}, SUITE_SONDE
        else:
            charge, suite = {}, ""
        construire_paquet(nom, sortie, stdplus, a.variante, charge, suite)
    if not a.seulement:
        noms = {nom: nom_paquet(nom) for nom in PAQUETS}
        texte = LISEZMOI_PAQUETS.format(variante=a.variante, exemple=EXEMPLE_IMAGE, **noms)
        # Avec BOM, pour que TextEdit et le Bloc-notes affichent les accents.
        (sortie / NOM_LISEZMOI_PAQUETS).write_text(texte, encoding="utf-8-sig")
        print(f"  {NOM_LISEZMOI_PAQUETS}  (à quoi sert chacun)")
    print("Un seul paquet à la fois sur la clé (l'autoradio prend le plus récent).")
    autres = autres_paquets(sortie, nom_paquet(a.seulement)) if a.seulement else []
    if autres:
        print("ATTENTION : si c'est une clé, supprimez-en ces autres paquets avant la mise à jour :")
        print("\n".join(f"  {f}" for f in autres))


# ----------------------------------------------------------- clé d'installation


def autres_paquets(racine: Path, sauf: str) -> list[Path]:
    """Autres paquets de mise à jour sur la clé. L'autoradio les cherche à la racine et dans
    les dossiers de premier niveau, et prend le plus récent."""
    trouves = []
    for dossier in [racine, *(d for d in racine.iterdir() if d.is_dir())]:
        try:
            noms = [f for f in dossier.iterdir() if f.name.lower().startswith(PREFIXE_PAQUET)]
        except OSError:  # .Trashes et .Spotlight-V100, fermés par macOS
            continue
        trouves += [f for f in noms if f.suffix.lower() == ".tar" and f != racine / sauf]
    return sorted(trouves)


def cmd_preparer(a: argparse.Namespace) -> None:
    racine = racine_cle(a.sortie)
    autres = autres_paquets(racine, nom_paquet("installation"))
    if autres:
        sys.exit(
            "Retirez d'abord de la clé ces paquets de mise à jour, l'autoradio pourrait en prendre un à la place :\n"
            + "\n".join(f"  {f}" for f in autres)
        )
    fichiers = lire_firmware(Path(a.firmware).expanduser()) if a.firmware else None
    stdplus = stdplus_d_origine(fichiers)
    if not ressources_presentes():
        if fichiers is None:
            sys.exit("Première utilisation : ajoutez --firmware <le .tar d'origine FR 5614>.")
        extraire_ressources(fichiers)
    base = charge_de_base(a.lib, a.lanceur)
    liste = Path(a.stations).expanduser() if a.stations else None
    dossier = exporter(Path(a.logos).expanduser(), liste, racine, a.mode, a.disposition, a.actif)
    print("Paquet d'installation :")
    construire_paquet("installation", racine, stdplus, a.variante, {**base, **logos_du_paquet(dossier)}, SUITE_LOGOS)
    (racine / "RCDLOGO_installation.txt").unlink(missing_ok=True)  # compte rendu d'une fois précédente
    print("\nLa clé est prête. Éjectez-la, branchez-la dans l'autoradio et lancez la mise à jour du logiciel.")
    print("L'écran annonce toujours une mise à jour réussie : c'est RCDLOGO_installation.txt, écrit sur la clé,")
    print("qui dit si tous les contrôles étaient bons et si l'installation a été faite.")


# ---------------------------------------------------------------- diagnostic


def commandes_requises() -> list[str]:
    """Commandes que le paquet d'installation vérifie sur l'autoradio."""
    return re.search(r'^COMMANDES="([^"]+)"', lire_script("installation_avant.sh"), re.M).group(1).split()


def sections_diagnostic(texte: str) -> dict[str, list[str]]:
    # Un fichier sans fin de ligne finale colle le titre suivant à sa dernière ligne : sur
    # l'autoradio, flag.ini donne « FLAG_UPDATE_HOST=== stdplus.ini ». Ce titre est remis
    # sur sa propre ligne.
    titres = "|".join(re.escape(t) for t in re.findall(r'echo "=== ([^"$]+)"', lire_script("diagnostic_avant.sh")))
    texte = re.sub(rf"(?m)(?<=[^\n])(=== (?:{titres})\r?)$", r"\n\1", texte)
    sections: dict[str, list[str]] = {}
    courante = None
    for ligne in texte.splitlines():
        if ligne.startswith("=== "):
            courante = ligne[4:].strip()
            sections.setdefault(courante, [])
        elif courante is not None:
            sections[courante].append(ligne)
    return sections


def espaces_libres(lignes: list[str]) -> dict[str, int]:
    """Ko disponibles par point de montage, d'après la sortie de df (lignes repliées comprises)."""
    libres: dict[str, int] = {}
    attente = None
    for ligne in lignes:
        f = ligne.split()
        if not f or f[0] == "Filesystem":
            continue
        if len(f) == 1:
            attente = f[0]
            continue
        if attente and len(f) == 5:
            f = [attente] + f
        attente = None
        if len(f) >= 6 and f[3].isdigit():
            libres[f[-1]] = int(f[3])
    return libres


def commandes(sections: dict[str, list[str]]) -> set[str]:
    noms: set[str] = set()
    for ligne in sections.get("outils", []):
        f = ligne.split()
        if len(f) >= 9 and f[0][:1] in "-l":
            noms.add(f[f.index("->") - 1] if "->" in f else f[-1])
    for ligne in sections.get("busybox", []):
        if ligne.strip() and not ligne.lstrip().startswith(("BusyBox", "Usage", "Currently", "Copyright")):
            noms.update(x for x in re.split(r"[\s,]+", ligne) if re.fullmatch(r"[\w\[.+-]+", x))
    return noms


def cmd_diagnostic(a: argparse.Namespace) -> None:
    d = racine_cle(a.cle) / "RCDLOGO_diagnostic"
    if not (d / "diagnostic.txt").is_file():
        sys.exit(f"{d / 'diagnostic.txt'} introuvable : le paquet de diagnostic a-t-il tourné ?")
    sections = sections_diagnostic((d / "diagnostic.txt").read_text(encoding="utf-8", errors="replace"))
    bloquants: list[str] = []

    def ok(texte: str) -> None:
        print(f"  OK         {texte}")

    def attention(texte: str) -> None:
        print(f"  ATTENTION  {texte}")

    def stop(texte: str) -> None:
        print(f"  STOP       {texte}")
        bloquants.append(texte)

    print(f"Diagnostic lu dans {d}")
    hmi = d / "hmi_ou_lanceur.bin"
    if hmi.is_file():
        data = hmi.read_bytes()
        if hashlib.md5(data).hexdigest() == HMI_MD5:
            ok("/opt/hmi est le HMI 5614 d'origine (MD5 recalculé sur l'ordinateur)")
        elif len(data) < 8192 and b"rcdlogo" in data:
            ok("/opt/hmi est le lanceur rcdlogo : rcdlogo est déjà installé")
        else:
            stop("/opt/hmi n'est pas le HMI 5614 analysé : rcdlogo refusera de s'installer")
    else:
        attention("copie de /opt/hmi absente de la clé (clé pleine ?) : MD5 non vérifié sur l'ordinateur")
    ini = lire_ini("\n".join(sections.get("stdplus.ini", [])))
    variante, source = variante_autoradio(ini)
    paquet = re.search(r"variante=(\S+)", "\n".join(sections.get("paquet", [])))
    variante_paquets = paquet.group(1) if paquet else "VW_PQ_PSS"
    if variante is None:
        stop(f"variante de l'autoradio illisible dans stdplus.ini ({source}) : sysupdate refuserait les paquets")
    elif variante == variante_paquets:
        ok(f"variante {variante} ({source}) : celle de ce paquet, il est accepté")
    else:
        stop(f"variante {variante} ({source}) : refaites la clé avec --variante {variante}")
    ap_ver = ini.get("Version", {}).get("AP_VER", "illisible")
    ok(f"version de l'autoradio (AP_VER) {ap_ver} ; les paquets rcdlogo portent {AP_VER_PAQUETS}, que sysupdate accepte toujours")
    libres = espaces_libres(sections.get("df", []))
    besoin = HMI_SIZE // 1024 + 1024
    if "/" not in libres:
        stop("espace libre de / illisible dans df : l'installation sera refusée")
    elif libres["/"] < besoin:
        stop(f"{libres['/']} Ko libres sur / (/opt), il en faut {besoin} : l'installation sera refusée")
    else:
        ok(f"{libres['/']} Ko libres sur / (/opt), minimum {besoin}")
    if "/pss2" not in libres:
        stop("espace libre de /pss2 illisible dans df : l'installation sera refusée")
    elif libres["/pss2"] < 2048 + 700:
        attention(f"seulement {libres['/pss2']} Ko libres sur /pss2 : peu de place pour les logos (≈ 63 Ko par station, 2 Mo gardés libres)")
    else:
        ok(f"{libres['/pss2']} Ko libres sur /pss2")
    noms = commandes(sections)
    if not noms:
        attention("liste des commandes illisible")
    else:
        requises = commandes_requises()
        manquants = [c for c in requises if c not in noms]
        if manquants:
            stop("commandes absentes de l'autoradio : " + ", ".join(manquants))
        else:
            ok("commandes nécessaires présentes : " + ", ".join(requises))
    print()
    if bloquants:
        print("N'allez pas plus loin : gardez ce dossier, il dit ce qui manque.")
        sys.exit(1)
    print("Rien ne s'oppose à l'installation.")


# -------------------------------------------------------------------- outils


def cmd_verifier(a: argparse.Namespace) -> None:
    data = Path(a.fichier).read_bytes()
    img = rle_decoder(data, a.largeur, a.hauteur)
    sortie = Path(a.fichier).with_suffix(".png")
    img.save(sortie)
    print(f"OK : {a.largeur}x{a.hauteur}, {len(data)} octets -> {sortie}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="commande", required=True)

    def options_logos(s: argparse.ArgumentParser) -> None:
        s.add_argument("--logos", required=True, help=f"dossier des images de logos, nommées comme « {EXEMPLE_IMAGE} »")
        s.add_argument("--stations", help="liste des stations, à la place du nom des images : .rtf (TextEdit), .txt ou .csv ; "
                       "inutile si elle est dans le dossier des logos")
        s.add_argument("--sortie", required=True, help="racine de la clé USB (le dossier RCDLOGO y est créé)")
        s.add_argument("--mode", choices=["frequence", "station"], default="frequence",
                       help="logo choisi par la fréquence (par défaut) ou par le nom RDS de la station, fréquence en secours")
        s.add_argument("--disposition", choices=["auto", "gauche", "dessous", "centre"], default="auto")
        s.add_argument("--actif", type=int, default=0, help="tuile dessinée comme active dans l'aperçu")

    def options_paquets(s: argparse.ArgumentParser) -> None:
        s.add_argument("--firmware", help="le .tar d'origine FR 5614 ; inutile une fois les ressources extraites")
        s.add_argument("--variante", choices=VARIANTES, default="VW_PQ_PSS",
                       help="variante annoncée par l'autoradio (VW_PQ_PSS par défaut ; voir « conflit de variantes » dans LISEZMOI.md)")
        s.add_argument("--lib", default=str(APPAREIL / "bin" / "librcdlogo.so"), help=argparse.SUPPRESS)
        s.add_argument("--lanceur", default=str(APPAREIL / "hmi_lanceur.sh"), help=argparse.SUPPRESS)

    s = sp.add_parser("preparer", help="première installation : préparer toute la clé (paquet et logos)")
    options_logos(s)
    options_paquets(s)
    s = sp.add_parser("exporter", help="changer de logos : préparer le dossier RCDLOGO d'une clé USB / carte SD")
    options_logos(s)
    for nom, aide in (("effacer", "effacer tous les logos"), ("restaurer", "remettre le jeu précédent"), ("desactiver", "désactiver rcdlogo")):
        s = sp.add_parser(nom, help=aide)
        s.add_argument("--sortie", required=True, help="racine de la clé USB")
    s = sp.add_parser("ressources", help="extraire les fonds de tuile et la police du firmware")
    s.add_argument("--firmware", required=True, help="std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar ou son dossier extrait")
    s = sp.add_parser("paquets", help="fabriquer les paquets de mise à jour, sans aucune station")
    options_paquets(s)
    s.add_argument("--seulement", choices=list(PAQUETS), help="ce paquet seulement (par défaut, les quatre)")
    s.add_argument("--sortie", required=True, help="dossier où les écrire")
    s = sp.add_parser("diagnostic", help="lire le rapport du paquet de diagnostic")
    s.add_argument("--cle", required=True, help="racine de la clé (contient RCDLOGO_diagnostic)")
    s = sp.add_parser("verifier", help="décoder un .bin du HMI")
    s.add_argument("fichier")
    s.add_argument("largeur", type=int)
    s.add_argument("hauteur", type=int)
    a = p.parse_args()
    if a.commande == "preparer":
        cmd_preparer(a)
    elif a.commande == "exporter":
        cmd_exporter(a)
    elif a.commande == "effacer":
        cmd_action(a, "effacer", "tous les logos seront effacés (le jeu actuel reste restaurable)")
    elif a.commande == "restaurer":
        cmd_action(a, "restaurer", "le jeu de logos précédent sera remis")
    elif a.commande == "desactiver":
        cmd_action(a, "desactiver", "rcdlogo sera désactivé ; réinstaller le paquet d'installation pour le réactiver")
    elif a.commande == "ressources":
        extraire_ressources(lire_firmware(Path(a.firmware).expanduser()))
    elif a.commande == "paquets":
        cmd_paquets(a)
    elif a.commande == "diagnostic":
        cmd_diagnostic(a)
    elif a.commande == "verifier":
        cmd_verifier(a)


if __name__ == "__main__":
    main()
