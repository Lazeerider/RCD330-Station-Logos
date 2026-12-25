#!/bin/sh
# Test du lanceur (hmi_lanceur.sh, installé comme /opt/hmi) dans un dossier factice.
# Le « HMI d'origine » est remplacé par un script qui affiche LD_PRELOAD, ses arguments
# et son dossier courant. Chaque cas vérifie si la bibliothèque est chargée et ce que
# devient le compteur d'essais.
#
# Usage : test/tester_lanceur.sh <shell>
# « bash » est lancé sous le nom sh, comme /bin/sh sur l'autoradio diagnostiqué : bash suit
# alors les règles POSIX. Autres shells essayés : « busybox sh » et dash.
set -u
ICI=$(cd "$(dirname "$0")" && pwd)
SH=$1
W=$(mktemp -d)
trap 'rm -rf "$W"' EXIT
mkdir -p "$W/R" "$W/S"
if [ "$SH" = bash ]; then
    ln -s "$(command -v bash)" "$W/sh"
    SH=$W/sh
fi
sed -e "s#^R=/opt/rcdlogo\$#R=$W/R#" -e "s#^S=/pss2/rcdlogo\$#S=$W/S#" "$ICI/../hmi_lanceur.sh" > "$W/hmi"
grep -q "^R=$W/R\$" "$W/hmi" && grep -q "^S=$W/S\$" "$W/hmi" || { echo "chemins non redirigés"; exit 2; }
chmod 755 "$W/hmi"
printf '#!/bin/sh\necho "pre=[${LD_PRELOAD:-}] args=[$*] cwd=$(pwd)"\n' > "$W/R/hmi"
chmod 755 "$W/R/hmi"
: > "$W/R/librcdlogo.so"
ok=0
ko=0

# cas <description> <bibliothèque attendue : oui|non> <essais attendus : nombre|absent>
cas() {
    out=$(cd /tmp && $SH "$W/hmi" a1 "a 2" 2>"$W/err")
    if [ -f "$W/S/essais" ]; then n=$(grep -c x "$W/S/essais"); else n=absent; fi
    case "$out" in
        "pre=[$W/R/librcdlogo.so] args=[a1 a 2] cwd=/tmp") lib=oui ;;
        "pre=[] args=[a1 a 2] cwd=/tmp") lib=non ;;
        *) lib="sortie inattendue : $out" ;;
    esac
    if [ "$lib" = "$2" ] && [ "$n" = "$3" ]; then
        ok=$((ok + 1))
        echo "  OK     $1 (bibliothèque $lib, essais $n)"
    else
        ko=$((ko + 1))
        echo "  ÉCHEC  $1 : bibliothèque $lib (attendu $2), essais $n (attendu $3)"
    fi
}

cas "1er démarrage" oui 1
cas "2e démarrage non confirmé" oui 2
cas "3e démarrage non confirmé" oui 3
cas "après 3 démarrages non confirmés : sans bibliothèque, compteur remis à zéro" non 0
cas "démarrage suivant : la bibliothèque est réessayée" oui 1
: > "$W/S/essais"
cas "après confirmation (compteur vidé par la bibliothèque)" oui 1
touch "$W/S/desactive"
cas "desactive présent" non 1
rm "$W/S/desactive"
touch "$W/S/plantage"
cas "plantage présent" non 1
rm "$W/S/plantage"
: > "$W/S/essais"
chmod 444 "$W/S/essais"
if [ "$(id -u)" != 0 ]; then
    cas "compteur non inscriptible" non 0
    chmod 644 "$W/S/essais"
    printf 'x\nx\nx\n' > "$W/S/essais"
    chmod 444 "$W/S/essais"
    cas "3 démarrages non confirmés et compteur non inscriptible" non 3
fi
chmod 644 "$W/S/essais"
rm -rf "$W/S"
cas "/pss2/rcdlogo absent (reformaté) : recréé" oui 1
rm "$W/R/librcdlogo.so"
rm -rf "$W/S"
cas "bibliothèque absente : rien n'est créé" non absent
[ ! -e "$W/S" ] || { ko=$((ko + 1)); echo "  ÉCHEC  dossier d'état créé sans bibliothèque"; }
: > "$W/R/librcdlogo.so"
mkdir -p "$W/S"
printf 'x\nx\nx\nx\nx\n' > "$W/S/essais"
cas "compteur à 5" non 0
printf 'nimporte\n' > "$W/S/essais"
cas "contenu inattendu dans le compteur" oui 1
# La bibliothèque factice est un fichier vide : ld.so de l'hôte la refuse et le HMI
# démarre quand même. Sur l'autoradio, ld.so (glibc 2.13) se comporte de même.
cas "bibliothèque corrompue (fichier vide)" oui 2
if grep -q 'ignored' "$W/err"; then
    ok=$((ok + 1))
    echo "  OK     ld.so a ignoré la bibliothèque corrompue et le HMI a démarré"
else
    ko=$((ko + 1))
    echo "  ÉCHEC  message de ld.so attendu : $(cat "$W/err")"
fi
echo
echo "$ok cas réussi(s), $ko échec(s)"
[ "$ko" -eq 0 ]
