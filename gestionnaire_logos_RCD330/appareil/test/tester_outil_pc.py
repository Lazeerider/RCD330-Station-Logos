"""Tests de l'outil PC (outil_pc/rcdlogo.py), dont les cas propres à macOS.

Usage : python3 test/tester_outil_pc.py <firmware extrait ou .tar> <dossier de travail>
Ne demande que Python et Pillow. Le dossier de travail doit être neuf : le test le vide.

- listes de stations : RTF de TextEdit, texte UTF-8 aux accents décomposés (macOS), CSV
  d'Excel en Mac Roman (séparateur ;, virgule décimale, fins de ligne CR) et CSV UTF-8
  avec BOM ;
- sans liste : stations d'après le nom des images, « 98.0 Ma radio.png », dans toutes les
  écritures et sur toute la bande FM mondiale (65 à 108 MHz) ;
- fréquence au pas de 50 kHz, logo nommé avec une autre casse ou des accents décomposés ;
- fréquence qui n'est pas FM, image illisible, aucun logo : refus sans toucher à la clé ;
- fichiers cachés que macOS écrit sur les clés (._*, .DS_Store, .Spotlight-V100) : ni
  pris pour une liste, ni copiés dans le paquet d'installation ; LISEZMOI.txt du dossier des
  logos : pas pris pour une liste non plus ;
- chemin de clé inexistant : refus sans rien créer ;
- mode station : noms RDS de la liste, noms ajoutés d'office, stations sans fréquence ou de
  même fréquence, manifest au format 2 ; en mode frequence, manifest inchangé ;
- commande preparer : paquet et logos sur la clé, autre paquet présent refusé ;
- paquets : AP_VER 0.1.0.0 que sysupdate accepte toujours, variante, charge dans
  script/rcdlogo avec la liste de ses MD5, rien d'autre que stdplus.ini dans opt ;
- aucune station dans les quatre paquets, ni dans le texte rangé à côté, qui les nomme tous ;
- variante de l'autoradio lue dans le rapport de diagnostic, y compris tel que l'autoradio
  l'écrit (flag.ini sans fin de ligne).

Les ressources (fonds de tuile, police) sont extraites du firmware si elles manquent.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
import tarfile
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw

ICI = Path(__file__).resolve().parent
OUTIL = ICI.parent.parent / "outil_pc" / "rcdlogo.py"
sys.path.insert(0, str(OUTIL.parent))
import rcdlogo  # noqa: E402

FW = Path(sys.argv[1])
W = Path(sys.argv[2])
NFD = unicodedata.normalize("NFD", "Chérie.png")
# Noms comparés sans casse ni forme d'accent : les disques du Mac ne les distinguent pas.
ATTENDU = [(1, 10430, "rmc.png"), (2, 9270, "chérie.png"), (3, 10420, "test.png")]
APPLEDOUBLE = b"\x00\x05\x16\x07\x00\x02\x00\x00Mac OS X        ".ljust(4096, b"\x00")

ok = ko = 0


def verifier(texte: str, condition: bool) -> None:
    global ok, ko
    if condition:
        ok += 1
        print(f"  OK     {texte}")
    else:
        ko += 1
        print(f"  ÉCHEC  {texte}")


def nom_normalise(chemin: Path | None) -> str | None:
    return unicodedata.normalize("NFC", chemin.name).casefold() if chemin else None


def outil(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(OUTIL), *args], capture_output=True, text=True)


def logo(chemin: Path, couleur: str) -> None:
    img = Image.new("RGBA", (240, 120), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((10, 10, 230, 110), 16, fill=couleur)
    d.text((40, 50), chemin.stem, fill="white")
    img.save(chemin)


# RTF tel que l'écrit TextEdit : chaque ligne finit par « \ » suivi d'un saut de ligne.
ENTETE_RTF = (
    r"{\rtf1\ansi\ansicpg1252\cocoartf2909" "\n"
    r"\cocoatextscaling0\cocoaplatform0{\fonttbl\f0\fswiss\fcharset0 Helvetica;}" "\n"
    r"{\colortbl;\red255\green255\blue255;}" "\n"
    r"{\*\expandedcolortbl;;}" "\n"
    r"\paperw11900\paperh16840\margl1440\margr1440\vieww11520\viewh8400\viewkind0" "\n"
    r"\pard\tx566\tx1133\pardirnatural\partightenfactor0" "\n\n"
)
LIGNES_RTF = [
    r"\f0\fs24 \cf0 Tuile 1",
    r"Nom\'a0de la radio: RMC",
    r"Nom du fichier: RMC.png\'a0\'bb",
    r"Fr\'e9quence de la station: 104.3MHz",
    "",
    "Tuile 2",
    r"Nom\'a0de la radio: Ch\'e9rie FM",
    r"Nom du fichier: Ch\'e9rie.png",
    r"Fr\'e9quence de la station: 92,7 MHz",
    "",
    "Tuile 3",
    r"Nom de la radio: Radio \uc0\u8217 Test",
    "Nom du fichier: test.PNG",
    r"Fr\'e9quence de la station: 104.25 MHz",
]
RTF = ENTETE_RTF + "\\\n".join(LIGNES_RTF) + "\\\n}\n"
TXT = unicodedata.normalize(
    "NFD",
    "Tuile 1\r\nNom de la radio : RMC\r\nNom du fichier : RMC.png\r\nFréquence de la station : 104.3 MHz\r\n\r\n"
    "Tuile 2\r\nNom de la radio : Chérie FM\r\nNom du fichier : Chérie.png\r\nFréquence de la station : 92.7MHz\r\n\r\n"
    "Tuile 3\r\nNom de la radio : Radio Test\r\nNom du fichier : test.PNG\r\nFréquence de la station : 104.25\r\n",
)
CSV_MAC = "Tuile;Nom;Fréquence;Logo\r1;RMC;104,3;RMC.png\r2;Chérie FM;92,7;Chérie.png\r3;Radio Test;104,25;test.PNG\r"
CSV_UTF8 = "tuile,nom,frequence,logo\r\n1,RMC,104.3,RMC.png\r\n2,Chérie FM,92.7,Chérie.png\r\n3,Radio Test,104.25,test.PNG\r\n"

MARQUE = ".tester_outil_pc"
if W.exists() and any(W.iterdir()) and not (W / MARQUE).exists():
    sys.exit(f"{W} existe et n'est pas un dossier de ce test : donnez un dossier neuf.")
shutil.rmtree(W, ignore_errors=True)
W.mkdir(parents=True)
(W / MARQUE).write_text("dossier de travail de tester_outil_pc.py\n", encoding="utf-8")
if not (rcdlogo.RESSOURCES / "n_bg.png").exists():
    r = outil("ressources", "--firmware", str(FW))
    if r.returncode:
        sys.exit("ressources : " + r.stdout + r.stderr)

logos = W / "logos"
logos.mkdir()
logo(logos / "RMC.png", "#d00000")
logo(logos / NFD, "#c0007a")
logo(logos / "test.png", "#0050b0")
(logos / "._RMC.png").write_bytes(APPLEDOUBLE)
(logos / ".DS_Store").write_bytes(b"\x00\x00\x00\x01Bud1".ljust(6148, b"\x00"))

print("Listes de stations")
variantes = {
    "liste.rtf": RTF.encode("ascii"),
    "liste.txt": TXT.encode("utf-8"),
    "excel_mac.csv": CSV_MAC.encode("mac_roman"),
    "excel_utf8.csv": CSV_UTF8.encode("utf-8-sig"),
}
for nom, contenu in variantes.items():
    f = W / nom
    f.write_bytes(contenu)
    stations = rcdlogo.lire_stations(f, logos)
    lu = [(s.tuile, s.freq, nom_normalise(s.logo)) for s in stations]
    verifier(f"{nom} : tuiles, fréquences et logos", lu == ATTENDU)
    verifier(f"{nom} : logos trouvés sur le disque", all(s.logo and s.logo.is_file() for s in stations))
    verifier(f"{nom} : nom avec accent", len(stations) > 1 and stations[1].nom == "Chérie FM")
verifier("RTF : caractère Unicode de TextEdit", rcdlogo.lire_stations(W / "liste.rtf", logos)[2].nom == "Radio \u2019Test")

print("Liste rangée avec les logos")
(logos / "._radios.rtf").write_bytes(APPLEDOUBLE)
shutil.copy(W / "liste.rtf", logos / "radios.rtf")
verifier("les fichiers ._* de macOS ne comptent pas comme liste", rcdlogo.trouver_liste(logos).name == "radios.rtf")
(logos / "LISEZMOI.txt").write_text("Exemple\nTuile 9\nNom de la radio: X\nFréquence de la station: 99.9MHz\n", encoding="utf-8-sig")
verifier("LISEZMOI.txt non plus, même s'il montre une fiche d'exemple", rcdlogo.trouver_liste(logos).name == "radios.rtf")
cle = W / "RCD330"
(cle / ".Spotlight-V100").mkdir(parents=True)
(cle / ".fseventsd").mkdir()
(cle / "._RCDLOGO").write_bytes(APPLEDOUBLE)
(cle / "RCDLOGO" / "fm").mkdir(parents=True)
(cle / "RCDLOGO" / "fm" / "._9999_n.bin").write_bytes(APPLEDOUBLE)
(cle / "RCDLOGO" / "fm" / "9999_n.bin").write_bytes(b"ancien")
r = outil("exporter", "--logos", str(logos), "--sortie", str(cle))
verifier("export sans --stations", r.returncode == 0)
verifier("avertissement pour 104.25 MHz", "104.25 MHz s'affiche « 104.2 »" in r.stdout)
manifest = (cle / "RCDLOGO" / "manifest.txt").read_text(encoding="utf-8")
verifier("manifest : les 3 fréquences", [ligne.split()[0] for ligne in manifest.splitlines() if ligne.startswith("logo=")]
         == ["logo=10430", "logo=9270", "logo=10420"])
fm = sorted(p.name for p in (cle / "RCDLOGO" / "fm").iterdir())
verifier("anciens fichiers du dossier fm retirés, ._* compris",
         fm == sorted(f"{f}_{e}.bin" for f in (10430, 9270, 10420) for e in "npa"))
(logos / "liste2.csv").write_bytes(CSV_UTF8.encode("utf-8"))
r = outil("exporter", "--logos", str(logos), "--sortie", str(cle))
verifier("deux listes : refus clair", r.returncode != 0 and "Plusieurs listes" in r.stderr)
(logos / "liste2.csv").unlink()

print("Sans liste : stations d'après le nom des images")
images = W / "images"
images.mkdir()
for nom in ("104.3 RMC.png", unicodedata.normalize("NFD", "92,7 Chérie FM.png"), "98.0_Ma_Radio.PNG", "76.1 MHz - 東京.png",
            "104.25MHz Radio Test.webp", "88.0.png", "100% Radio.png", "NRJ.png"):
    logo(images / nom, "#208040")
(images / "._104.3 RMC.png").write_bytes(APPLEDOUBLE)
(images / "99.9 Logo.svg").write_text("<svg/>", encoding="utf-8")
(images / "LISEZMOI.txt").write_text("98.0 Ma radio.png\n", encoding="utf-8-sig")
verifier("fréquence puis nom, dans toutes les écritures ; sans fréquence, le nom seul",
         [(s.tuile, s.freq, s.nom) for s in rcdlogo.stations_des_images(images)]
         == [(1, 7610, "東京"), (2, 8800, ""), (3, 9270, "Chérie FM"), (4, 9800, "Ma Radio"), (5, 10420, "Radio Test"),
             (6, 10430, "RMC"), (7, 0, "100% Radio"), (8, 0, "NRJ")])
cle_i = W / "cle_images"
cle_i.mkdir()


def exporter_images(*options: str) -> tuple[subprocess.CompletedProcess, list[str]]:
    r = outil("exporter", "--logos", str(images), "--sortie", str(cle_i), *options)
    return r, re.findall(r"^logo=(\w+)", (cle_i / "RCDLOGO" / "manifest.txt").read_text(encoding="utf-8"), re.M)


r, idents = exporter_images()
verifier("export sans liste : les six stations qui ont une fréquence",
         r.returncode == 0 and "le nom des images" in r.stdout and idents == ["7610", "8800", "9270", "9800", "10420", "10430"])
verifier("ce qui manque est dit : fréquence absente, format non lu, pas de 50 kHz",
         "NRJ.png sans fréquence" in r.stdout and "99.9 Logo.svg : format d'image non lu" in r.stdout
         and "104.25 MHz s'affiche « 104.2 »" in r.stdout)
r, idents = exporter_images("--mode", "station")
verifier("mode station : un nom court se passe de fréquence", r.returncode == 0 and idents[-2:] == ["s07", "s08"]
         and "rds=s08 NRJ" in (cle_i / "RCDLOGO" / "manifest.txt").read_text(encoding="utf-8").splitlines())
(images / "stations.txt").write_text(
    "Tuile 1\nNom de la radio: RMC\nNom du fichier: 104.3 RMC.png\nFréquence de la station: 101.1MHz\n", encoding="utf-8")
r, idents = exporter_images()
verifier("une liste dans le dossier remplace le nom des images", "stations.txt" in r.stdout and idents == ["10110"])
for titre, liste, motif in (
    ("fréquence sans son point décimal", "1043", "« 1043 » n'est pas une fréquence FM"),
    ("fréquence AM", "810 kHz", "tuile 1 (RMC) : « 810 kHz » n'est pas une fréquence FM"),
):
    (images / "stations.txt").write_text(f"Tuile 1\nNom de la radio: RMC\nFréquence: {liste}\n", encoding="utf-8")
    r, idents = exporter_images()
    verifier(f"{titre} : refus clair, clé inchangée", r.returncode != 0 and motif in r.stderr and idents == ["10110"])
(images / "stations.txt").unlink()
(images / "97.0 Page web.png").write_text("<html>", encoding="utf-8")
avant = {f.name: f.read_bytes() for f in (cle_i / "RCDLOGO" / "fm").iterdir()}
r, idents = exporter_images()
verifier("image illisible : elle est nommée, clé inchangée",
         r.returncode != 0 and "97.0 Page web.png : image illisible" in r.stderr and idents == ["10110"]
         and avant == {f.name: f.read_bytes() for f in (cle_i / "RCDLOGO" / "fm").iterdir()})
for f in rcdlogo.fichiers_visibles(images):
    if f.name[0].isdigit() and not f.name.startswith("100%"):
        f.unlink()
r, idents = exporter_images()
verifier("aucune fréquence : refus avec un exemple, clé inchangée",
         r.returncode != 0 and "98.0 Ma radio.png" in r.stderr and idents == ["10110"])

print("Clé absente")
absente = W / "Volumes" / "PASLA"
r = outil("exporter", "--logos", str(logos), "--sortie", str(absente))
verifier("export refusé avec un message", r.returncode != 0 and "Support introuvable" in r.stderr)
verifier("rien créé à la place de la clé", not absente.exists())
r = outil("desactiver", "--sortie", str(absente))
verifier("clé « désactiver » refusée de même", r.returncode != 0 and not absente.exists())
r = outil("diagnostic", "--cle", str(absente))
verifier("diagnostic : message clair", r.returncode != 0 and "Support introuvable" in r.stderr)

print("Mode station : noms RDS")


def ligne_station(tuile: int, nom: str, freq: str = "", rds: str = "", image: str = "RMC.png") -> str:
    return (f"Tuile {tuile}\nNom de la radio : {nom}\nNom du fichier : {image}\n"
            + (f"Fréquence de la station : {freq}\n" if freq else "") + (f"Nom RDS : {rds}\n" if rds else ""))


(W / "station.txt").write_text(
    ligne_station(1, "RMC", "104.3 MHz", "RMC, RMC SPOR; Talk*")
    + ligne_station(2, "France Inter", "95.9", "France Inter, INTER")
    + ligne_station(3, "Rire et Chansons", "106.1")
    + ligne_station(4, "Jazz Radio", "106.1", "jazz-rad")
    + ligne_station(5, "Chérie FM")
    + ligne_station(6, "Radio sans repère")
    + ligne_station(7, "R.M.C", "88.0"),
    encoding="utf-8",
)
stations = rcdlogo.lire_stations(W / "station.txt", logos)
verifier("noms séparés par « , » ou « ; », mis en forme, « * » gardé", stations[0].rds == ["RMC", "RMCSPOR", "TALK*"])
verifier("nom de plus de 8 caractères écarté", stations[1].rds == ["INTER"])
verifier("station sans fréquence lue", (stations[4].freq, stations[4].ou) == (0, "sans fréquence"))
(W / "rds.csv").write_bytes("tuile;nom;frequence;logo;nom rds\n1;RMC;104,3;RMC.png;RMC,RMC INFO\n".encode("cp1252"))
verifier("colonne « nom rds » d'un CSV", rcdlogo.lire_stations(W / "rds.csv", logos)[0].rds == ["RMC", "RMCINFO"])
verifier("RTF : ligne « Nom RDS » distincte du nom de la radio",
         rcdlogo.stations_texte("Tuile 1\nNom RDS: ICI*\nNom de la radio: ici Azur") == [{"tuile": "1", "rds": "ICI*", "nom": "ici Azur"}])
cle_s = W / "cle_station"
cle_s.mkdir()
r = outil("exporter", "--logos", str(logos), "--stations", str(W / "station.txt"), "--mode", "station", "--sortie", str(cle_s))
verifier("export en mode station", r.returncode == 0)
manifest = (cle_s / "RCDLOGO" / "manifest.txt").read_text(encoding="utf-8").splitlines()
verifier("manifest au format 2, mode station", "format=2" in manifest and "mode=station" in manifest)
verifier("identifiants : fréquence, sinon rang dans la liste",
         [x for x in manifest if x.startswith("logo=")]
         == ["logo=10430 RMC", "logo=9590 France Inter", "logo=10610 Rire et Chansons", "logo=s04 Jazz Radio",
             "logo=s05 Chérie FM", "logo=8800 R.M.C"])
verifier("noms RDS : ceux de la liste, et le nom complet s'il tient en 8 caractères",
         [x for x in manifest if x.startswith("rds=")]
         == ["rds=10430 RMC", "rds=10430 RMCSPOR", "rds=10430 TALK*", "rds=9590 INTER", "rds=s04 JAZZRAD", "rds=s05 CHERIEFM"])
verifier("mots du nom sans accents", "mots=s05 CHERIE FM" in manifest and "mots=8800 R M C" in manifest)
verifier("deux stations de même nom RDS : la première le garde", "« RMC » est déjà celui de « RMC »" in r.stdout)
verifier("station que rien ne ferait reconnaître : écartée, avec le remède",
         "Radio sans repère) n'a ni fréquence à elle ni nom RDS" in r.stdout and not any("sans rep" in x for x in manifest))
verifier("trois images par station, et elles seules",
         sorted(f.name for f in (cle_s / "RCDLOGO" / "fm").iterdir())
         == sorted(f"{i}_{e}.bin" for i in ("10430", "9590", "10610", "s04", "s05", "8800") for e in "npa"))
r = outil("exporter", "--logos", str(logos), "--stations", str(W / "station.txt"), "--sortie", str(cle_s))
manifest = (cle_s / "RCDLOGO" / "manifest.txt").read_text(encoding="utf-8")
verifier("mode frequence par défaut : manifest de la version 1",
         r.returncode == 0 and "format=1" in manifest and not re.search(r"^(mode|mots|rds)=|^logo=s", manifest, re.M))
verifier("mode frequence : une seule station par fréquence, sans fréquence ignorée",
         re.findall(r"^logo=(\d+)", manifest, re.M) == ["10430", "9590", "10610", "8800"])

print("Clé d'installation préparée en une commande, depuis une clé écrite par un Mac")
(cle / "RCDLOGO" / "fm" / "._10430_n.bin").write_bytes(APPLEDOUBLE)
(cle / "RCDLOGO" / "._manifest.txt").write_bytes(APPLEDOUBLE)
INSTALLATION = "std_plus_pss-6.5inch_RCDLOGO_installation.tar"
(cle / f"._{INSTALLATION}").write_bytes(APPLEDOUBLE)
r = outil("preparer", "--logos", str(logos), "--sortie", str(cle))
verifier("clé préparée sans --firmware (ressources déjà extraites)", r.returncode == 0 and (cle / INSTALLATION).is_file())
if r.returncode:
    print(r.stdout + r.stderr)


def contenu_tar(f: Path) -> dict[str, bytes]:
    with tarfile.open(f) as tar:
        return {m.name: tar.extractfile(m).read() for m in tar if m.isfile()}


paquet = contenu_tar(cle / INSTALLATION)
charge = {n[len("script/rcdlogo/"):]: v for n, v in paquet.items() if n.startswith("script/rcdlogo/")}
verifier("opt ne contient que stdplus.ini", [n for n in paquet if n.startswith("opt/")] == ["opt/stdplus.ini"])
verifier("charge : bibliothèque, lanceur, version, manifest et 9 images, sans fichier ._*",
         sorted(charge) == sorted(["LISTE", "VERSION", "lanceur.sh", "librcdlogo.so", "import/manifest.txt"]
                                  + [f"import/fm/{f}_{e}.bin" for f in (10430, 9270, 10420) for e in "npa"]))
liste = dict(reversed(x.split("  ")) for x in charge["LISTE"].decode().splitlines())
verifier("LISTE : le MD5 de chaque fichier",
         liste == {n: hashlib.md5(v).hexdigest() for n, v in charge.items() if n != "LISTE"})
scripts = {s: paquet[f"script/{s}_app_update.sh"].decode() for s in ("before", "after")}
verifier("MD5 de LISTE dans les deux scripts",
         all(f"\nMD5_LISTE={hashlib.md5(charge['LISTE']).hexdigest()}\n" in s for s in scripts.values()))
verifier("logos du paquet et de la clé : le même export",
         charge["import/manifest.txt"] == (cle / "RCDLOGO" / "manifest.txt").read_bytes())
(cle / "sauvegarde").mkdir()
(cle / "sauvegarde" / "std_plus_pss-6.5inch_FR_5614_VW_PQ_ROW.tar").write_bytes(b"autre")
avant = (cle / "RCDLOGO" / "manifest.txt").read_bytes()
r = outil("preparer", "--logos", str(logos), "--sortie", str(cle))
verifier("autre paquet sur la clé, même dans un dossier : refus, clé inchangée",
         r.returncode != 0 and "FR_5614" in r.stderr and (cle / "RCDLOGO" / "manifest.txt").read_bytes() == avant)
r = outil("preparer", "--logos", str(logos), "--sortie", str(absente))
verifier("clé absente : refus sans rien créer", r.returncode != 0 and not absente.exists())

print("Paquets : acceptés par sysupdate")
origine = rcdlogo.lire_firmware(FW)["stdplus.ini"]


def lignes_hors(texte: bytes, cles: tuple[bytes, ...]) -> list[bytes]:
    return [x for x in texte.split(b"\r\n") if not x.startswith(cles)]


paquets = W / "paquets"
r = outil("paquets", "--firmware", str(FW), "--sortie", str(paquets))
verifier("paquets construits", r.returncode == 0)
tars = {f.name: contenu_tar(f) for f in sorted(paquets.glob("std_plus_pss-6.5inch_RCDLOGO_*.tar"))}
verifier("les 4 paquets", [n[len("std_plus_pss-6.5inch_RCDLOGO_"):-4] for n in tars]
         == ["desinstallation", "diagnostic", "installation", "sonde"])
verifier("AP_VER=0.1.0.0 et PACK_TYPE=VW_PQ_PSS dans les 4",
         all(b"\r\nAP_VER=0.1.0.0\r\n" in c["opt/stdplus.ini"] and b"\r\nPACK_TYPE=VW_PQ_PSS\r\n" in c["opt/stdplus.ini"]
             for c in tars.values()))
verifier("le reste du stdplus.ini du firmware inchangé (fins de ligne CRLF comprises)",
         all(lignes_hors(c["opt/stdplus.ini"], (b"AP_VER=", b"PACK_TYPE=")) == lignes_hors(origine, (b"AP_VER=", b"PACK_TYPE="))
             for c in tars.values()))
verifier("chaque script d'avant garde le stdplus.ini de l'autoradio, chaque script d'après le remet",
         all(re.search(rb"(?m)^(if ! )?garder_stdplus( |$)", c["script/before_app_update.sh"])
             and re.search(rb"(?m)^(if ! )?remettre_stdplus(;|$)", c["script/after_app_update.sh"]) for c in tars.values()))
verifier("fins de ligne LF dans tous les scripts",
         all(b"\r" not in v for c in tars.values() for n, v in c.items() if n.endswith(".sh")))
verifier("aucune station dans les 4 : pas de logos à importer", not any("/import/" in n for c in tars.values() for n in c))
texte = (paquets / rcdlogo.NOM_LISEZMOI_PAQUETS).read_text(encoding="utf-8-sig")
verifier("texte à côté des 4 paquets : il les nomme tous, l'installation en premier",
         sorted(re.findall(r"(?m)^std_plus_pss\S+\.tar$", texte)) == sorted(tars)
         and re.search(r"(?m)^std_plus_pss\S+\.tar$", texte).group() == INSTALLATION)
verifier("il donne la variante, et l'exemple pour seule fréquence",
         "Variante : VW_PQ_PSS." in texte and re.findall(r"\d+\.\d .*", texte) == [rcdlogo.EXEMPLE_IMAGE])
verifier("aucune accolade oubliée, lignes de 92 caractères au plus",
         not re.search(r"[{}]", texte) and max(map(len, texte.splitlines())) <= 92)
autres = W / "paquets_hs"
r = outil("paquets", "--variante", "VW_PQ_PSS_HS", "--seulement", "installation", "--sortie", str(autres))
hs = contenu_tar(autres / INSTALLATION) if (autres / INSTALLATION).is_file() else {}
verifier("--variante VW_PQ_PSS_HS --seulement installation : un paquet, variante partout",
         r.returncode == 0 and len(list(autres.iterdir())) == 1 and b"\r\nPACK_TYPE=VW_PQ_PSS_HS\r\n" in hs["opt/stdplus.ini"]
         and b"\nVARIANTE=VW_PQ_PSS_HS\n" in hs["script/before_app_update.sh"])
verifier("un seul paquet dans le dossier : aucun avertissement", "ATTENTION" not in r.stdout)
r = outil("paquets", "--variante", "VW_PQ_PSS_HS", "--seulement", "desinstallation", "--sortie", str(autres))
verifier("autre paquet déjà là : il est nommé", r.returncode == 0 and "ATTENTION" in r.stdout and INSTALLATION in r.stdout)
(W / "fichier").write_text("x")
r = outil("paquets", "--seulement", "diagnostic", "--sortie", str(W / "fichier" / "cle"))
verifier("dossier impossible à créer : message clair", r.returncode != 0 and "branchez-la" in r.stderr and "Traceback" not in r.stderr)
r = outil("paquets", "--variante", "AUDI_PQ", "--sortie", str(W / "paquets_x"))
verifier("variante inconnue refusée, rien écrit", r.returncode != 0 and not (W / "paquets_x").exists())

print("Variante de l'autoradio lue dans le rapport de diagnostic")


def rapport(cle_diag: Path, vip: str, variante_paquet: str = "VW_PQ_PSS",
            drapeau: str = "FLAG_UPDATE_HOST\n") -> subprocess.CompletedProcess:
    d = cle_diag / "RCDLOGO_diagnostic"
    d.mkdir(parents=True, exist_ok=True)
    texte = origine.decode().replace("\r\n", "\n") + vip
    (d / "diagnostic.txt").write_text(
        f"=== rcdlogo test\n=== paquet\nvariante={variante_paquet} AP_VER=0.1.0.0\n"
        "=== df\nFilesystem           1K-blocks      Used Available Use% Mounted on\n"
        "ubi0:rootfs             182808    143016     35240  80% /\n"
        "ubi2:pss2                 5960       324      5296   6% /pss2\n"
        f"=== flag.ini\n{drapeau}=== stdplus.ini\n{texte}=== fin\n",
        encoding="utf-8",
    )
    return outil("diagnostic", "--cle", str(cle_diag))


r = rapport(W / "cle_ls", "[VIP]\nPLAT=PQ\nBRAND=VW\nCANSPEED=LS\n")
verifier("VW, PQ, CAN LS : variante VW_PQ_PSS, celle des paquets",
         "OK         variante VW_PQ_PSS (microcontrôleur : marque VW, plateforme PQ, bus CAN LS)" in r.stdout)
verifier("AP_VER de l'autoradio affiché", "(AP_VER) 7.4.1.6" in r.stdout)
r = rapport(W / "cle_hs", "[VIP]\nPLAT=PQ\nBRAND=VW\nCANSPEED=HS\n")
verifier("VW, PQ, CAN HS : STOP, refaire la clé avec --variante VW_PQ_PSS_HS",
         "STOP       variante VW_PQ_PSS_HS" in r.stdout and "--variante VW_PQ_PSS_HS" in r.stdout)
r = rapport(W / "cle_hs2", "[VIP]\nPLAT=PQ\nBRAND=VW\nCANSPEED=HS\n", "VW_PQ_PSS_HS")
verifier("même autoradio, paquets VW_PQ_PSS_HS : OK", "OK         variante VW_PQ_PSS_HS" in r.stdout)
r = rapport(W / "cle_skoda", "[VIP]\nPLAT=PQ\nBRAND=SKODA\nCANSPEED=HS\n")
verifier("Skoda PQ (CAN ignoré) : SKODA_PQ_PSS", "variante SKODA_PQ_PSS" in r.stdout)
r = rapport(W / "cle_sans_vip", "")
verifier("sans section [VIP] : PACK_TYPE de l'autoradio", "OK         variante VW_PQ_PSS (PACK_TYPE" in r.stdout)
# Rapport de l'autoradio du 20/12/2026 : flag.ini sans fin de ligne (le titre suivant s'y
# colle), marque et bus CAN que pwr_agent écrit « -- » faute de les reconnaître.
s = rcdlogo.sections_diagnostic("=== flag.ini\nFLAG_UPDATE_HOST=== stdplus.ini\nAP_VER=7.4.1.6\n=== fin\n")
verifier("titre collé à un fichier sans fin de ligne : sections retrouvées",
         s == {"flag.ini": ["FLAG_UPDATE_HOST"], "stdplus.ini": ["AP_VER=7.4.1.6"], "fin": []})
r = rapport(W / "cle_autoradio", "[VIP]\nPLAT=PQ\nBRAND=--\nCANSPEED=--\n", drapeau="FLAG_UPDATE_HOST")
verifier("rapport de l'autoradio (marque et CAN « -- ») : PACK_TYPE, AP_VER lu, installation permise",
         "OK         variante VW_PQ_PSS (PACK_TYPE" in r.stdout and "(AP_VER) 7.4.1.6" in r.stdout
         and "STOP" not in r.stdout and "Rien ne s'oppose à l'installation" in r.stdout)
verifier("place libre lue dans le tableau de df", "35240 Ko libres sur /" in r.stdout and "5296 Ko libres sur /pss2" in r.stdout)

print()
print(f"{ok} vérification(s) réussie(s), {ko} échec(s) ; Python {sys.version.split()[0]}")
sys.exit(1 if ko else 0)
