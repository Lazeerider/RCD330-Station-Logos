#!/bin/sh
# Enchaîne tous les tests faits hors de l'autoradio.
#
# Usage : test/tout_tester.sh <firmware extrait> <qemu-arm> [<dossier de travail>]
#   <firmware extrait>    contenu du .tar FR 5614 extrait (opt/, usr/, lib/...)
#   <qemu-arm>            qemu-arm-static (paquet Debian/Ubuntu qemu-user-static)
# L'outil PC fabrique d'abord les logos d'essai, les deux clés (mode frequence, mode station) et,
# pour chacune des cinq variantes, les paquets et une clé d'installation avec ces logos. Puis les
# tests tournent en parallèle, autant à la fois qu'il y a de processeurs.
# PYTHON : interpréteur avec Pillow et pyelftools (python3 par défaut). bash, busybox, dash et
# qemu-arm-static n'existent que sous Linux : ces tests se lancent sous Linux ou WSL, pas sous
# macOS. SIM_PAQUET_V1 : voir simuler_paquets.sh.
set -eu
ICI=$(cd "$(dirname "$0")" && pwd)
OUTIL=$ICI/../../outil_pc/rcdlogo.py
FW=$(cd "$1" && pwd)
QEMU=$(command -v "$2") || { echo "qemu-arm introuvable : $2"; exit 2; }
case $QEMU in # chemin absolu : les tests changent de dossier
    /*) ;;
    *) QEMU=$(cd "$(dirname "$QEMU")" && pwd)/$(basename "$QEMU") ;;
esac
PY=${PYTHON:-python3}
export PYTHON="$PY"
if [ $# -ge 3 ]; then
    W=$3
    [ ! -e "$W" ] || { echo "$W existe déjà : donnez un dossier neuf"; exit 2; }
    mkdir -p "$W"
else
    W=$(mktemp -d)
fi
W=$(cd "$W" && pwd)
mkdir -p "$W/taches" "$W/cle_frequence" "$W/cle_station"

echo "Préparation : logos d'essai, clés et paquets"
{
    "$PY" -I "$ICI/logos_essai.py" "$W/logos"
    for mode in frequence station; do
        "$PY" -I "$OUTIL" preparer --firmware "$FW" --logos "$W/logos" --mode $mode --sortie "$W/cle_$mode"
    done
    for v in VW_PQ_PSS VW_PQ_PSS_HS VW_MQB_PSS SKODA_PQ_PSS SKODA_MQB_PSS; do
        "$PY" -I "$OUTIL" paquets --variante $v --sortie "$W/paquets_$v"
        mkdir "$W/cle_$v"
        "$PY" -I "$OUTIL" preparer --logos "$W/logos" --mode station --variante $v --sortie "$W/cle_$v"
    done
} > "$W/preparation.log" 2>&1 || { cat "$W/preparation.log"; exit 1; }

n=0
tache() { # titre, puis la commande et ses arguments
    n=$((n + 1))
    t=$W/taches/$(printf %02d $n)
    echo "$1" > "$t.titre"
    shift
    for x in "$@"; do
        printf "'%s' " "$x"
    done > "$t.sh"
}
simulation() { # shell, variante, plateforme, marque, bus CAN
    tache "paquets $2, scripts sous $1, autoradio « $4 $3 $5 »" \
        env SIM_SH="$1" SIM_VIP_PLAT="$3" SIM_VIP_BRAND="$4" SIM_VIP_CAN="$5" \
        sh "$ICI/simuler_paquets.sh" "$W/paquets_$2" "$W/cle_$2" "$FW" "$QEMU" "$W/sim_$2"
}

# Les plus longs d'abord. La première simulation est celle de l'autoradio diagnostiqué le
# 20/12/2026 : son /bin/sh est bash, et il annonce « -- » pour la marque et le bus CAN.
simulation bash VW_PQ_PSS PQ -- --
simulation busybox VW_PQ_PSS_HS PQ VW HS
simulation dash VW_MQB_PSS MQB VW HS
simulation bash SKODA_PQ_PSS PQ SKODA LS
simulation busybox SKODA_MQB_PSS MQB SKODA HS
tache "autotest dans le vrai HMI 5614 sous qemu" \
    sh "$ICI/autotest.sh" "$FW" "$QEMU" "$W/cle_frequence/RCDLOGO" "$W/cle_station/RCDLOGO"
tache "outil PC" "$PY" -I "$ICI/tester_outil_pc.py" "$FW" "$W/outil_pc"
tache "logique des stations" sh "$ICI/tester_stations.sh" "$W/stations"
tache "bibliothèque chargeable par la glibc 2.13" "$PY" -I "$ICI/verifier_elf.py" "$ICI/../bin/librcdlogo.so" "$FW"
tache "lanceur /opt/hmi sous bash" sh "$ICI/tester_lanceur.sh" bash
tache "lanceur /opt/hmi sous busybox" sh "$ICI/tester_lanceur.sh" "busybox sh"
tache "lanceur /opt/hmi sous dash" sh "$ICI/tester_lanceur.sh" dash

echo "Tests ($n, en parallèle)"
# shellcheck disable=SC2016
printf '%s\n' "$W"/taches/*.sh | xargs -P "$(nproc)" -n 1 sh -c \
    'if sh "$0" > "${0%.sh}.log" 2>&1; then echo 0; else echo 1; fi > "${0%.sh}.rc"'
echecs=0
for t in "$W"/taches/*.sh; do
    t=${t%.sh}
    if [ "$(cat "$t.rc")" = 0 ]; then
        echo "  OK     $(cat "$t.titre") : $(grep -v '^$' "$t.log" | tail -n 1 | sed 's/ ; sorties des scripts.*//')"
    else
        echecs=$((echecs + 1))
        echo "  ÉCHEC  $(cat "$t.titre")"
        grep 'ÉCHEC\|rreur' "$t.log" | head -n 20 | sed 's/^/           /'
    fi
done
echo
if [ $echecs -gt 0 ]; then
    echo "$echecs test(s) en échec ; sorties complètes dans $W/taches"
    exit 1
fi
echo "Tous les tests hors appareil sont passés."
[ $# -ge 3 ] || rm -rf "$W"
