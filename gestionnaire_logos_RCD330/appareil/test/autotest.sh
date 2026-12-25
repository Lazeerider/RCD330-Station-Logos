#!/bin/sh
# Autotest de librcdlogo dans le vrai HMI 5614, émulé par qemu-arm (mode utilisateur).
#
# Le HMI d'origine est chargé avec toutes les bibliothèques du firmware (glibc 2.13,
# Qt, GAL...) sauf libQtCore.so.4, absente du .tar et remplacée par test/libQtCore.so.4
# (les seuls symboles de données que le HMI copie au chargement). La bibliothèque vérifie
# l'identité du binaire, modifie la vtable et les enregistrements d'image, importe un
# dossier RCDLOGO comme depuis une clé USB, puis appelle les entrées 62 et 63 de la vtable
# comme le ferait UpdatePresetsInfo, et contrôle les enregistrements. Il exécute ensuite
# le chargeur d'images du HMI (0x325afc) sur les enregistrements modifiés : ses appels
# OpenGL ES sont redirigés vers des fonctions de capture, et les pixels qu'il envoie à
# glTexImage2D doivent être identiques à ceux que l'outil PC a composés. Enfin il importe la
# même liste en mode station et passe au relais des messages du tuner fabriqués (stations et
# noms RDS). Le HMI lui-même (main) ne démarre pas : l'autotest se termine dans le
# constructeur de la bibliothèque.
#
# Usage : test/autotest.sh <firmware extrait> <qemu-arm> <dossier RCDLOGO> [<le même, en mode station>]
# Le dossier RCDLOGO, exporté en mode frequence, doit contenir des logos pour 104.3 MHz (RMC)
# et 96.4 MHz (RTL2), et aucun pour 101.1, 102.2 et 103.9 MHz.
# Le second dossier est la même liste exportée avec --mode station : la bibliothèque doit en
# importer toutes les stations. PYTHON : interpréteur avec Pillow (décodage des pixels attendus
# par l'outil PC).
set -eu
ICI=$(cd "$(dirname "$0")" && pwd)
FW=$(cd "$1" && pwd)
QEMU=$(command -v "$2") || { echo "qemu-arm introuvable : $2"; exit 2; }
case $QEMU in # chemin absolu : les tests changent de dossier
    /*) ;;
    *) QEMU=$(cd "$(dirname "$QEMU")" && pwd)/$(basename "$QEMU") ;;
esac
CLE=$(cd "$3" && pwd)
CLE_STATION=${4:+$(cd "$4" && pwd)}
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
mkdir -p "$T/etat" "$T/opt" "$T/cle"
cp -R "$CLE" "$T/cle/RCDLOGO"
LP=/opt/lib:/opt/lib/bt:/opt/lib/media:/opt/lib/mirrorlink:/usr/lib:/usr/local/lib:/lib:$ICI
# Pixels attendus : décodés par l'outil PC (qui vérifie à l'export que son encodage
# redonne exactement l'image composée) ; fonds d'origine du HMI ; fichier tronqué.
mkdir -p "$T/attendu"
"${PYTHON:-python3}" -I - "$ICI/../../outil_pc" "$CLE/fm" "$FW/opt/gresfiles" "$T/attendu" <<'FIN'
import sys
from pathlib import Path
outil, fm, gres, dest = map(Path, sys.argv[1:5])
sys.path.insert(0, str(outil))
from rcdlogo import ETATS, rle_decoder
for e in "npa":
    w, h = ETATS[e]
    logo = rle_decoder((fm / f"10430_{e}.bin").read_bytes(), w, h)
    (dest / f"10430_{e}.rgba").write_bytes(logo.tobytes())
    fond = rle_decoder((gres / f"img_btn_tuner_main_preset_01_{e}_bg_ovg.bin").read_bytes(), w, h)
    (dest / f"origine_{e}.rgba").write_bytes(fond.tobytes())
d = (fm / "10430_n.bin").read_bytes()
(dest / "tronque.bin").write_bytes(d[: len(d) // 2])
FIN
# La même liste en mode station, avec en plus une station sans fréquence (« s90 »), les deux
# bouts de la bande FM mondiale et une station du Japon.
S="$T/cle_station/RCDLOGO"
mkdir -p "$S"
cp -R "$CLE/fm" "$S/fm"
for i in s90 6500 7610 10800; do
    for e in n p a; do cp "$CLE/fm/10610_$e.bin" "$S/fm/${i}_$e.bin"; done
done
{
    echo "format=2"
    echo "id=autotest-station"
    echo "action=remplacer"
    echo "mode=station"
    sed -n 's/^logo=/logo=/p' "$CLE/manifest.txt"
    echo "mots=10430 RMC"
    echo "rds=10430 RMC"
    echo "mots=9640 RTL2"
    echo "rds=9640 RTL2"
    echo "logo=s90 Sans fréquence"
    echo "rds=s90 SANSFREQ"
    echo "logo=6500 Bas de la bande"
    echo "logo=7610 東京"
    echo "logo=10800 Haut de la bande"
} > "$S/manifest.txt"
# Le HMI tourne depuis /opt : ses chemins d'images « gresfiles/... » sont relatifs.
cd "$FW/opt"
rc=0
"$QEMU" -L "$FW" \
    -E LD_LIBRARY_PATH="$LP" \
    -E LD_PRELOAD="$ICI/../bin/librcdlogo.so" \
    -E RCDLOGO_AUTOTEST="$T/etat" \
    -E RCDLOGO_AUTOTEST_OPT="$T/opt" \
    -E RCDLOGO_AUTOTEST_USB="$T/cle/RCDLOGO" \
    -E RCDLOGO_AUTOTEST_ATTENDU="$T/attendu" \
    -E RCDLOGO_AUTOTEST_STATION="$S" \
    "$FW/opt/hmi" || rc=$?
echo "--- resultat.txt écrit par la bibliothèque :"
cat "$T/cle/RCDLOGO/resultat.txt"
echo "--- resultat.txt de la clé en mode station :"
cat "$S/resultat.txt"
echo "--- stations.txt (ce qui a été appris) :"
cat "$T/etat/stations.txt"
echo "--- journal.txt :"
cat "$T/etat/journal.txt"
echo "--- état /pss2/rcdlogo simulé :"
ls -la "$T/etat" "$T/etat/fm" | head -40
[ $rc -eq 0 ] || exit $rc

lignes() { # fichier, texte attendu (une ligne entière)
    grep -qxF -- "$2" "$1" || { echo "AUTOTEST ÉCHEC : « $2 » absent de $1"; exit 6; }
}
lignes "$S/resultat.txt" "  101.10 MHz  RMC       -> RMC"
lignes "$S/resultat.txt" "  103.90 MHz  RTL2      -> RTL2"
for nom in "Bas de la bande" 東京 "Haut de la bande"; do
    lignes "$S/resultat.txt" "  $nom : pas encore reconnue par son nom"
done
lignes "$T/etat/stations.txt" "recu 10110 RMC"
[ ! -e "$T/etat/stations.txt.tmp" ]
echo "AUTOTEST COMPTE RENDU OK"

lancer() { # dossier d'état, dossier de clé, variables en plus...
    etat=$1
    cle=$2
    shift 2
    "$QEMU" -L "$FW" -E LD_LIBRARY_PATH="$LP" -E LD_PRELOAD="$ICI/../bin/librcdlogo.so" \
        -E RCDLOGO_AUTOTEST="$etat" -E RCDLOGO_AUTOTEST_OPT="$T/opt" -E RCDLOGO_AUTOTEST_USB="$cle" \
        "$@" "$FW/opt/hmi" 2>&1
}

# Passage de la version 1 à la version 2 : jeu de logos déjà en place dans /pss2, avec l'index
# de la version 1 (« 10430 n 19326 »), et clé déjà traitée.
echo "--- jeu de logos laissé par la version 1 :"
mkdir -p "$T/etat1/fm"
cp "$CLE/fm/"*.bin "$T/etat1/fm/"
{
    echo "# rcdlogo 1.0 id=ancien"
    for f in "$CLE/fm/"*.bin; do
        b=$(basename "$f" .bin)
        echo "${b%_*} ${b#*_} $(($(wc -c < "$f")))"
    done
} > "$T/etat1/fm/index.txt"
sed -n 's/^id=//p' "$CLE/manifest.txt" | tr -d '\r\n' > "$T/etat1/dernier_import"
cp -R "$CLE" "$T/cle1"
lancer "$T/etat1" "$T/cle1" > "$T/v1.log" || { cat "$T/v1.log"; exit 7; }
grep -E 'actif|AUTOTEST :|AUTOTEST OK' "$T/v1.log"
grep -q 'déjà traité' "$T/cle1/resultat.txt"
echo "AUTOTEST INDEX VERSION 1 OK"

# Le dossier du paquet est relu à chaque démarrage : il ne doit pas remplacer les logos qu'une
# clé a changés après l'installation.
echo "--- logos du paquet, puis d'une clé, puis redémarrage :"
mkdir -p "$T/etat_suite" "$T/opt_suite"
cp -R "$CLE" "$T/opt_suite/import"
sed -i 's/^id=.*/id=autotest-paquet/' "$T/opt_suite/import/manifest.txt"
cp -R "$CLE" "$T/cle_suite"
id=$(sed -n 's/^id=//p' "$CLE/manifest.txt" | tr -d '\r\n')
for demarrage in 1 2; do
    lancer "$T/etat_suite" "$T/cle_suite" -E RCDLOGO_AUTOTEST_OPT="$T/opt_suite" > "$T/suite.log" \
        || { cat "$T/suite.log"; exit 9; }
    grep 'import depuis' "$T/etat_suite/journal.txt" | sed 's/.*: action/  action/' > "$T/imports"
    if [ "$(cat "$T/imports")" != "  action remplacer, id autotest-paquet
  action remplacer, id $id" ] || ! grep -q "id=$id\$" "$T/etat_suite/fm/index.txt"; then
        echo "AUTOTEST ÉCHEC : imports au démarrage $demarrage"
        cat "$T/imports"
        exit 9
    fi
done
cat "$T/imports"
echo "AUTOTEST PAQUET PUIS CLÉ OK : un import chacun, celui de la clé reste après redémarrage"

if [ -n "$CLE_STATION" ]; then
    echo "--- clé exportée en mode station par l'outil PC :"
    mkdir -p "$T/etat_station"
    cp -R "$CLE_STATION" "$T/cle_station_pc"
    lancer "$T/etat_station" "$T/cle_station_pc" > "$T/station.log" || { cat "$T/station.log"; exit 8; }
    n=$(grep -c '^logo=' "$CLE_STATION/manifest.txt")
    grep "jeu de logos chargé : $n logo(s), mode station" "$T/station.log" || { cat "$T/station.log"; exit 8; }
    # l'index redit tout ce que disait le manifest : noms, mots, noms RDS
    for c in logo mots rds; do
        sed -n "s/^$c=/$c /p" "$CLE_STATION/manifest.txt" > "$T/attendu_$c"
        grep "^$c " "$T/etat_station/fm/index.txt" | cmp - "$T/attendu_$c" || { echo "AUTOTEST ÉCHEC : lignes $c de l'index"; exit 8; }
    done
    echo "AUTOTEST CLÉ EN MODE STATION OK ($n stations)"
fi

# Plantage simulé du HMI juste après la pose des logos, puis dans le relais des messages. Le
# processus meurt de SIGSEGV ; le marqueur « plantage » doit exister ensuite.
for quoi in logo message; do
    echo "--- plantage simulé ($quoi) :"
    mkdir -p "$T/etat_$quoi"
    cp -R "$CLE" "$T/cle_$quoi"
    lancer "$T/etat_$quoi" "$T/cle_$quoi" -E RCDLOGO_AUTOTEST_PLANTAGE=$quoi | grep -v '^AUTOTEST tuile' || true
    if [ "$quoi" = logo ]; then attendu="plantage du HMI peu après la pose d'un logo"; else attendu="plantage dans rcdlogo"; fi
    if [ "$(cat "$T/etat_$quoi/plantage" 2>/dev/null)" = "$attendu" ]; then
        echo "AUTOTEST PLANTAGE ($quoi) OK : « $attendu »"
    else
        echo "AUTOTEST PLANTAGE ($quoi) ÉCHEC : marqueur absent ou différent"
        exit 5
    fi
done
