#!/bin/sh
# Simulation des paquets de mise à jour rcdlogo sur une arborescence factice.
#
# Reproduit ce que fait sysupdate avec un paquet. Au début de la mise à jour, il recopie
# /pss1/stdplus.ini dans /opt, puis IsPackageValid accepte ou refuse le paquet : variante
# (PACK_TYPE du paquet contre la section [VIP] de l'autoradio) et version (un AP_VER égal
# à celui de l'autoradio est refusé, sauf mise à jour en cours ; un AP_VER qui commence par
# 0 passe toujours). Un refus affiche « conflit de variantes » et ne change rien. Ensuite
# StartUpdate et HostAppUpdate : extraction de script/ dans /sysupdate/system,
# before_app_update.sh, drapeau FLAG_UPDATE_HOST_ERROR, rm /pss1/stdplus.ini, extraction du
# dossier opt par-dessus /, chmod +x /opt/*, puis after_app_update.sh, seulement si
# l'extraction a réussi ; sinon le drapeau reste à FLAG_UPDATE_HOST_ERROR. Le redémarrage qui
# suit est modélisé : rcS recopie /opt/stdplus.ini dans /pss1 s'il manque (puis restaure la
# sauvegarde de sysupdate après un échec), et pwr_agent y remet la section [VIP] si elle
# manque.
# Les chemins absolus des scripts (OPT, PSS1, PSS2, MONTAGES, SYSUPD, LDSO, en tête de script)
# sont redirigés vers la racine factice, et les scripts tournent avec un PATH qui ne contient
# que des applets busybox. Le chargeur de bibliothèques est celui du firmware, exécuté par
# qemu. df est simulé pour tester les contrôles de place : comme l'ash de busybox exécute ses
# applets sans passer par le PATH, une fonction df est insérée en tête de chaque script.
#
# Usage : test/simuler_paquets.sh <paquets> <clé> <firmware extrait> <qemu-arm> <dossier de travail>
#   <paquets>  dossier de la commande paquets : les quatre paquets, sans aucune station
#   <clé>      clé de la commande preparer, de la même variante : l'installation y a des logos
# SIM_SH : shell des scripts. bash (par défaut) est lancé sous le nom sh, comme /bin/sh sur
# l'autoradio diagnostiqué ; « busybox » et « dash », pour un autoradio qui en aurait un autre.
# SIM_VIP_PLAT, SIM_VIP_BRAND, SIM_VIP_CAN : ce qu'annonce le microcontrôleur de l'autoradio
# simulé (par défaut PQ, -- et --, comme l'autoradio diagnostiqué le 20/12/2026), pour
# tester les paquets d'une autre variante.
# SIM_PAQUET_V1 : paquet d'installation de la version 1, pour rejouer aussi la mise à jour
# depuis le vrai paquet (s'il est de la variante simulée).
# PYTHON : interpréteur avec Pillow ; s'il est donné, l'outil PC lit aussi le rapport du
# diagnostic simulé.
set -u
OUTIL=$(cd "$(dirname "$0")/../../outil_pc" && pwd)/rcdlogo.py
P=$(cd "$1" && pwd)
SANS_STATION=$P/std_plus_pss-6.5inch_RCDLOGO_installation.tar
INSTALL=$(cd "$2" && pwd)/std_plus_pss-6.5inch_RCDLOGO_installation.tar
FW=$(cd "$3" && pwd)
QEMU=$4
W=$5
HMI=$FW/opt/hmi
BB=$(command -v busybox) || { echo "busybox introuvable"; exit 2; }
rm -rf "$W"
mkdir -p "$W/bin"
W=$(cd "$W" && pwd)
for a in sh cat cp mv rm ln mkdir chmod ls wc md5sum cut grep date sync tail head od tr du \
         uname ps dmesg sed echo test [ true false sleep busybox; do
    ln -s "$BB" "$W/bin/$a"
done
case "${SIM_SH:=bash}" in
    busybox) SH_SCRIPTS=$W/bin/sh ;;
    bash) mkdir "$W/bash" && ln -s "$(command -v bash)" "$W/bash/sh"; SH_SCRIPTS=$W/bash/sh ;;
    *) SH_SCRIPTS=$(command -v "$SIM_SH") ;;
esac
[ -x "$SH_SCRIPTS" ] || { echo "shell introuvable : $SIM_SH"; exit 2; }
R=$W/racine
CLE=$R/sysupdate/mntPoint
CHARGE=$R/sysupdate/system/script/rcdlogo
export SIM_RACINE="$R"
cat > "$W/bin/df" <<'FIN'
#!/usr/bin/busybox sh
# df simulé, au format relevé sur l'autoradio. SIM_DF_LIBRE et SIM_DF_PSS2 : place libre (Ko) ;
# SIM_DF=illisible : aucune sortie ; SIM_DF=replie : noms de périphériques longs, qui mettent
# la suite sur la ligne suivante. Avec un chemin en argument, seule la ligne de son système
# de fichiers est affichée, comme le vrai df.
[ "${SIM_DF:-}" = illisible ] && exit 1
echo "Filesystem           1K-blocks      Used Available Use% Mounted on"
for chemin; do :; done
case "${chemin:-}" in
    "$SIM_RACINE"/pss2*) echo "ubi2:pss2                 5960       324 ${SIM_DF_PSS2:-5296}   6% $SIM_RACINE/pss2"; exit 0 ;;
    /*) echo "ubi0:rootfs             182808    143016 ${SIM_DF_LIBRE:-35240}  80% /"; exit 0 ;;
esac
if [ "${SIM_DF:-}" = replie ]; then
    echo "/dev/un_nom_de_peripherique_tres_long"
    echo "                        182808    143016 ${SIM_DF_LIBRE:-35240}  80% /"
    echo "/dev/un_autre_nom_de_peripherique"
    echo "                          5960       324 ${SIM_DF_PSS2:-5296}   6% $SIM_RACINE/pss2"
    exit 0
fi
echo "ubi0:rootfs             182808    143016 ${SIM_DF_LIBRE:-35240}  80% /"
echo "mdev                    216320         0    216320   0% /dev"
echo "ubi2:pss2                 5960       324 ${SIM_DF_PSS2:-5296}   6% /pss2"
echo "ubi2:pss2                 5960       324 ${SIM_DF_PSS2:-5296}   6% $SIM_RACINE/pss2"
FIN
chmod +x "$W/bin/df"

MD5=$(md5sum "$HMI" | cut -c1-32)
ok=0
ko=0

verifier() {
    d=$1
    shift
    if "$@"; then
        ok=$((ok + 1))
        echo "  OK     $d"
    else
        ko=$((ko + 1))
        echo "  ÉCHEC  $d"
    fi
}
ino() { stat -c %i "$1" 2>/dev/null; }
md5() { md5sum "$1" 2>/dev/null | cut -c1-32; }
absent() { [ ! -e "$1" ]; }
contient() { grep -qF -- "$2" "$1" 2>/dev/null; }
sans() { ! grep -qF -- "$2" "$1" 2>/dev/null; }
est_lanceur() { cmp -s "$R/opt/hmi" "$R/opt/rcdlogo/lanceur.sh" && [ -x "$R/opt/hmi" ]; }
# Tout ce qui est écrit dans la mémoire de l'autoradio : noms, droits, tailles, liens, inodes
# et contenus. stdplus.ini est comparé par son seul contenu : sysupdate le récrit toujours.
empreinte() {
    (cd "$R" && find opt pss1 pss2 ! -name stdplus.ini ! -path opt ! -path pss1 -printf '%p %y %m %s %n %i\n' | LC_ALL=C sort
     cd "$R" && find opt pss1 pss2 -type f -exec md5sum {} + | LC_ALL=C sort)
}

monter() { # options de /, options de /pss2 (vide : non monté)
    {
        echo "rootfs / rootfs rw 0 0"
        echo "ubi0:rootfs / ubifs $1,relatime 0 0"
        [ -z "$2" ] || echo "ubi2:pss2 $R/pss2 ubifs $2,sync,relatime 0 0"
        echo "/dev/sda1 $R/sysupdate/mntPoint vfat rw,relatime 0 0"
    } > "$R/mounts"
}

STDPLUS_FW=$FW/opt/stdplus.ini
[ -f "$STDPLUS_FW" ] && [ -f "$HMI" ] || { echo "firmware extrait incomplet : $FW"; exit 2; }

# Ce que le microcontrôleur (VIP) annonce ; pwr_agent l'écrit dans /pss1/stdplus.ini, au
# format relevé sur l'autoradio le 20/12/2026 (fins de ligne LF). Par défaut, les valeurs
# de cet autoradio : marque et bus CAN non reconnus (« -- »), sysupdate prend alors la
# variante dans le PACK_TYPE.
VIP_PLAT=${SIM_VIP_PLAT:-PQ}
VIP_BRAND=${SIM_VIP_BRAND:---}
VIP_CAN=${SIM_VIP_CAN:---}
section_vip() {
    printf '[VIP]\nVIPAP_VER=5.5.6.2\nVIPBL_VER=2.0.4.0\nBAP_VER=V2.25.337.12\nPLAT=%s\nBRAND=%s\nCANSPEED=%s\nPARTSTR="6RF035187F "\nBT_VER=C210\n' \
        "$VIP_PLAT" "$VIP_BRAND" "$VIP_CAN"
}

# Drapeau de sysupdate, qui l'écrit sans fin de ligne
drapeau() { printf %s "$1" > "$R/sysupdate/flag.ini"; }

# Autoradio au repos après l'installation du FR 5614 : /opt/stdplus.ini du firmware,
# /pss1/stdplus.ini avec la section [VIP], drapeau FLAG_UPDATE_SUCCESS. La copie de
# référence sert à vérifier que les paquets n'y changent rien.
nouvelle_racine() {
    rm -rf "$R"
    mkdir -p "$R/opt" "$R/pss1" "$R/pss2/app_data" "$CLE"
    cp "$HMI" "$R/opt/hmi"
    chmod 755 "$R/opt/hmi"
    { cat "$STDPLUS_FW"; section_vip; } > "$R/pss1/stdplus.ini"
    cp "$R/pss1/stdplus.ini" "$R/opt/stdplus.ini"
    chmod 755 "$R/opt/stdplus.ini"
    cp "$R/pss1/stdplus.ini" "$W/stdplus_appareil.ini"
    drapeau FLAG_UPDATE_SUCCESS
    monter rw rw
    INO0=$(ino "$R/opt/hmi")
}

# stdplus.ini de l'autoradio inchangé (/pss1 et /opt) et copie temporaire effacée
stdplus_intact() {
    cmp -s "$R/pss1/stdplus.ini" "$W/stdplus_appareil.ini" \
        && cmp -s "$R/opt/stdplus.ini" "$W/stdplus_appareil.ini" \
        && [ ! -e "$R/sysupdate/rcdlogo_stdplus.ini" ]
}

# Valeur d'une clé, comme ini_gets de minIni (sections et clés sans casse, espaces ôtés)
ini() { # fichier section clé
    [ -f "$1" ] || { echo NA; return; }
    awk -v s="$2" -v k="$3" '
        { sub(/\r$/, "") }
        /^[ \t]*\[/ { l = $0; gsub(/^[ \t]*\[|\].*$/, "", l); sec = tolower(l); next }
        sec == tolower(s) && index($0, "=") {
            c = substr($0, 1, index($0, "=") - 1); v = substr($0, index($0, "=") + 1)
            gsub(/^[ \t]+|[ \t]+$/, "", c); gsub(/^[ \t]+|[ \t]+$/, "", v)
            if (tolower(c) == tolower(k)) { print v; trouve = 1; exit }
        }
        END { if (!trouve) print "NA" }' "$1"
}

# GetVarietyFromUpdateFolder (0x12224) : PACK_TYPE du paquet
code_paquet() {
    case "$1" in
        VW_PQ_PSS_HS) echo 6 ;; VW_PQ_PSS) echo 1 ;; VW_MQB_PSS) echo 2 ;;
        SKODA_MQB_PSS) echo 3 ;; SKODA_PQ_PSS) echo 4 ;; UPDATE_BT_ONLY) echo 5 ;; *) echo 0 ;;
    esac
}

# GetVarietyFromFileSys (0x1242c) : [VIP] de /opt/stdplus.ini, sinon son PACK_TYPE
variete_autoradio() {
    f=$R/opt/stdplus.ini
    m=$(ini "$f" VIP BRAND)_$(ini "$f" VIP PLAT)
    if [ "$m" = VW_PQ ] && [ "$(ini "$f" VIP CANSPEED)" = HS ]; then
        echo 6
        return
    fi
    case "$m" in
        VW_PQ) echo 1 ;; VW_MQB) echo 2 ;; SKODA_MQB) echo 3 ;; SKODA_PQ) echo 4 ;;
        *) c=$(code_paquet "$(ini "$f" Upgrade PACK_TYPE)"); [ "$c" = 5 ] && c=0; echo "$c" ;;
    esac
}

# CompareVersion (0x11ed4) : 1 égales, 2 paquet plus récent ou AP_VER commençant par 0,
# 3 paquet plus ancien (composante après le dernier point commun)
comparer_versions() { # AP_VER de l'autoradio, AP_VER du paquet
    awk -v c="$1" -v n="$2" 'BEGIN {
        if (substr(n, 1, 1) == "0") { print 2; exit }
        i = 1; point = 0
        while (1) {
            a = substr(n, i, 1); b = substr(c, i, 1)
            if (a == "" && b == "") { print 1; exit }
            if (a == "" || b == "" || a != b) break
            i++
            if (substr(c, i, 1) == ".") point = i
        }
        x = substr(n, point + 1); sub(/\..*/, "", x)
        y = substr(c, point + 1); sub(/\..*/, "", y)
        print ((x + 0) > (y + 0)) ? 2 : 3
    }'
}

# Début de la mise à jour (UPDATE_INTERNAL_MSG_ENTRY_CMD) et IsPackageValid (0x14760) :
# 0 si sysupdate accepte le paquet, sinon le motif dans MOTIF
accepte() {
    [ -f "$R/pss1/stdplus.ini" ] && cp "$R/pss1/stdplus.ini" "$R/opt/stdplus.ini"
    rm -rf "$R/sysupdate/system"
    mkdir -p "$R/sysupdate/system"
    if ! "$BB" tar -xf "$1" -C "$R/sysupdate/system" opt/stdplus.ini 2>/dev/null; then
        MOTIF="code 3 : opt/stdplus.ini absent du paquet"
        return 1
    fi
    nouveau=$R/sysupdate/system/opt/stdplus.ini
    pkg=$(code_paquet "$(ini "$nouveau" Upgrade PACK_TYPE)")
    fs=$(variete_autoradio)
    if [ "$pkg" != 5 ] && { [ "$pkg" != "$fs" ] || [ "$fs" = 0 ]; }; then
        MOTIF="code 6, conflit de variantes : variante $pkg du paquet, $fs de l'autoradio"
        return 1
    fi
    v=$(comparer_versions "$(ini "$R/opt/stdplus.ini" Version AP_VER)" "$(ini "$nouveau" Version AP_VER)")
    if [ "$v" != 2 ] && [ "$v" != 3 ]; then
        case "$(head -n 1 "$R/sysupdate/flag.ini")" in
            FLAG_UPDATE_HOST|FLAG_UPDATE_HOST_ERROR|FLAG_UPDATE_BT|FLAG_UPDATE_VIP) ;;
            *) MOTIF="code 6, conflit de variantes : même AP_VER que l'autoradio"; return 1 ;;
        esac
    fi
    return 0
}

# Redémarrage après la mise à jour : rcS recopie /opt/stdplus.ini dans /pss1 s'il manque ;
# après un échec (FLAG_UPDATE_HOST_ERROR), il restaure ensuite la sauvegarde de sysupdate.
# Sinon la fin de la mise à jour remet FLAG_UPDATE_SUCCESS et efface /sysupdate/system, et
# pwr_agent écrit la section [VIP] dans /pss1/stdplus.ini si elle y manque.
redemarrer() {
    [ -f "$R/pss1/stdplus.ini" ] || cp "$R/opt/stdplus.ini" "$R/pss1/stdplus.ini"
    if grep -q FLAG_UPDATE_HOST_ERROR "$R/sysupdate/flag.ini"; then
        cp "$R/sysupdate/sauvegarde_stdplus.ini" "$R/opt/stdplus.ini"
        return
    fi
    drapeau FLAG_UPDATE_SUCCESS
    rm -rf "$R/sysupdate/system"
    grep -q '^\[VIP\]' "$R/pss1/stdplus.ini" || section_vip >> "$R/pss1/stdplus.ini"
}

# Paquet modifié : extrait un paquet dans $W/modif, puis le reforme (avec sa liste de MD5
# recalculée si « liste » est donné).
extraire_paquet() {
    rm -rf "$W/modif"
    mkdir -p "$W/modif"
    tar -xf "$1" -C "$W/modif"
}
reformer_paquet() { # sortie [liste]
    if [ "${2:-}" = liste ]; then
        c=$W/modif/script/rcdlogo
        (cd "$c" && find . -type f ! -name LISTE | sed 's|^\./||' | LC_ALL=C sort | while read -r n; do
            echo "$(md5 "$n")  $n"
        done > "$W/LISTE" && cp "$W/LISTE" LISTE)
        sed -i "s/^MD5_LISTE=.*/MD5_LISTE=$(md5 "$c/LISTE")/" "$W"/modif/script/*.sh
    fi
    (cd "$W/modif" && tar -cf "$1" config.txt opt script)
}
paquet_modifie() { # paquet, sortie, expression sed sur opt/stdplus.ini
    extraire_paquet "$1"
    sed -i "$3" "$W/modif/opt/stdplus.ini"
    reformer_paquet "$2"
}

lancer() {
    PATH=$W/bin "$SH_SCRIPTS" "$1" >> "$W/sortie.txt" 2>&1
}

# Chemins des scripts redirigés vers la racine factice. SIM_INJECTION : code ajouté en tête
# (commande en échec, par exemple).
rediriger() {
    for s in "$R"/sysupdate/system/script/*.sh; do
        sed -i -e "s|^OPT=/opt\$|OPT=$R/opt|" -e "s|^PSS1=/pss1\$|PSS1=$R/pss1|" \
            -e "s|^PSS2=/pss2\$|PSS2=$R/pss2|" \
            -e "s|^MONTAGES=/proc/mounts\$|MONTAGES=$R/mounts|" \
            -e "s|^SYSUPD=/sysupdate\$|SYSUPD=$R/sysupdate|" \
            -e "s|^LDSO=/lib/ld-linux.so.3\$|LDSO=\"$QEMU -L $FW $FW/lib/ld-linux.so.3\"|" "$s"
        if ! grep -q "^SYSUPD=$R/sysupdate\$" "$s" || grep -q "^LDSO=/" "$s"; then
            echo "chemins non redirigés : $s"
            exit 2
        fi
        sed -i "1a df() { \"$W/bin/df\" \"\$@\"; }" "$s"
        [ -z "${SIM_INJECTION:-}" ] || sed -i "2a $SIM_INJECTION" "$s"
        reste=$(grep -n '/opt\|/pss1\|/pss2\|/proc/mounts\|/sysupdate' "$s" | grep -v '^[0-9]*:[[:space:]]*#' \
            | grep -v "$R" | grep -v '^[0-9]*:.*echo "===')
        [ -z "$reste" ] || { echo "chemin absolu non redirigé dans $s :"; echo "$reste"; exit 2; }
        # system() lance les scripts directement : ils doivent être exécutables
        [ -x "$s" ] || { echo "script non exécutable : $s"; exit 2; }
    done
}

# Reproduit la mise à jour avec un paquet rcdlogo : installation (celle de la clé, avec des
# logos), desinstallation, diagnostic ou sonde. Un refus de sysupdate compte comme un échec, sauf
# REFUS_ATTENDU=1.
appliquer() {
    case $1 in
        installation) appliquer_tar "$INSTALL" "$1" ;;
        *) appliquer_tar "$P/std_plus_pss-6.5inch_RCDLOGO_$1.tar" "$1" ;;
    esac
}

# SIM_TAR_ECHEC=1 : l'extraction de opt échoue (place épuisée) avant stdplus.ini, et le script
# d'après n'est pas lancé. SIM_COUPURE=1 : coupure de courant juste après l'extraction de opt.
appliquer_tar() { # paquet, nom
    f=$1
    [ -f "$f" ] || { echo "paquet absent : $f"; exit 2; }
    echo "=== $2" >> "$W/sortie.txt"
    if ! accepte "$f"; then
        echo "  (refusé par sysupdate, $MOTIF)" >> "$W/sortie.txt"
        REFUSE=1
        if [ -z "${REFUS_ATTENDU:-}" ]; then
            ko=$((ko + 1))
            echo "  ÉCHEC  paquet $2 refusé par sysupdate ($MOTIF)"
        fi
        return 0
    fi
    REFUSE=0
    "$BB" tar -xf "$f" -C "$R/sysupdate/system" script/ 2>/dev/null \
        || "$BB" tar -xf "$f" -C "$R/sysupdate/system" script
    rediriger
    empreinte > "$W/avant.txt"
    lancer "$R/sysupdate/system/script/before_app_update.sh"
    empreinte > "$W/apres_avant.txt"
    # Aucun script d'avant ne doit écrire dans la mémoire de l'autoradio (celui de la version 1
    # y tenait un journal)
    if [ -n "${AVANT_ECRIT:-}" ] || cmp -s "$W/avant.txt" "$W/apres_avant.txt"; then
        ok=$((ok + 1))
    else
        ko=$((ko + 1))
        echo "  ÉCHEC  le script d'avant du paquet $2 a modifié l'autoradio"
        diff "$W/avant.txt" "$W/apres_avant.txt" | head -5
    fi
    # HostAppUpdate : sauvegarde (stdplus.ini compris) sauf si déjà en erreur, drapeau
    # FLAG_UPDATE_HOST_ERROR, puis rm /pss1/stdplus.ini avant d'extraire opt
    grep -q FLAG_UPDATE_HOST_ERROR "$R/sysupdate/flag.ini" \
        || cp "$R/opt/stdplus.ini" "$R/sysupdate/sauvegarde_stdplus.ini"
    drapeau FLAG_UPDATE_HOST_ERROR
    rm -f "$R/pss1/stdplus.ini"
    if [ -n "${SIM_TAR_ECHEC:-}" ]; then
        # HostAppUpdate renvoie 0 : StartUpdate s'arrête sans lancer le script d'après
        echo "  (tar en échec : script d'après non lancé)" >> "$W/sortie.txt"
        redemarrer
        return 0
    fi
    "$BB" tar -xf "$f" -C "$R" opt
    chmod +x "$R"/opt/* 2>/dev/null
    drapeau FLAG_UPDATE_HOST
    if [ -n "${SIM_COUPURE:-}" ]; then
        # au démarrage suivant, rcS recopie stdplus.ini dans /pss1 et sysupdate reprend
        cp "$R/opt/stdplus.ini" "$R/pss1/stdplus.ini"
        echo "  (coupure de courant avant le script d'après)" >> "$W/sortie.txt"
        return 0
    fi
    lancer "$R/sysupdate/system/script/after_app_update.sh"
    CHARGE_RESTANTE=$([ -e "$CHARGE" ] && echo oui || echo non)
    redemarrer
}

# Effet d'une réinstallation du firmware d'origine sur /opt/hmi : tar supprime le
# fichier en place et en écrit un nouveau (nouvel inode).
reinstaller_origine() {
    cp "$HMI" "$R/opt/hmi.tar$$"
    chmod 755 "$R/opt/hmi.tar$$"
    rm -f "$R/opt/hmi"
    mv "$R/opt/hmi.tar$$" "$R/opt/hmi"
}

RAPPORT=$CLE/RCDLOGO_installation.txt
TERMINEE="=> INSTALLATION TERMINÉE."
ARRETEE="=> INSTALLATION ARRÊTÉE"

est_refus() { # motif
    contient "$RAPPORT" "ÉCHEC   $1" && contient "$RAPPORT" "$ARRETEE : rien n'a été modifié" && sans "$RAPPORT" "TERMINÉE"
}

# Installation qui doit être refusée par ses propres contrôles : motif écrit sur la clé, et
# mémoire de l'autoradio strictement inchangée.
refus() { # titre, motif attendu, nombre d'échecs, [paquet]
    empreinte > "$W/avant_refus.txt"
    if [ -n "${4:-}" ]; then appliquer_tar "$4" "$1"; else appliquer installation; fi
    verifier "$1 : installation refusée, motif écrit sur la clé" est_refus "$2"
    verifier "$1 : $3 échec(s) dans le compte rendu" [ "$(grep -c '^  ÉCHEC' "$RAPPORT")" = "$3" ]
    empreinte > "$W/apres_refus.txt"
    verifier "$1 : mémoire de l'autoradio inchangée" cmp -s "$W/avant_refus.txt" "$W/apres_refus.txt"
    verifier "$1 : fichiers du paquet effacés du dossier de travail" [ "$CHARGE_RESTANTE" = non ]
}

echo "1. Installation sur un autoradio neuf"
nouvelle_racine
echo "ancien compte rendu" > "$RAPPORT"
appliquer installation
verifier "tous les contrôles bons" [ "$(grep -c '^  OK' "$RAPPORT")" = 7 ]
verifier "aucun échec, ancien compte rendu remplacé" sans "$RAPPORT" "ÉCHEC"
verifier "ancien compte rendu remplacé" sans "$RAPPORT" "ancien compte rendu"
verifier "fin annoncée sur la clé" contient "$RAPPORT" "$TERMINEE"
verifier "/opt/hmi est le lanceur, exécutable" est_lanceur
verifier "HMI d'origine conservé par lien physique (même fichier)" [ "$(ino "$R/opt/rcdlogo/hmi")" = "$INO0" ]
verifier "HMI d'origine intact (MD5)" [ "$(md5 "$R/opt/rcdlogo/hmi")" = "$MD5" ]
verifier "aucun fichier temporaire" sh -c "[ ! -e '$R/opt/hmi.rcdlogo' ] && [ ! -e '$R/opt/rcdlogo/neuf' ]"
extraire_paquet "$INSTALL"
rm -f "$W/modif/script/rcdlogo/LISTE"
rm -rf "$W/installe"
cp -R "$R/opt/rcdlogo" "$W/installe"
rm -f "$W/installe/hmi"
verifier "fichiers installés : ceux du paquet, rien d'autre" diff -r "$W/modif/script/rcdlogo" "$W/installe"
verifier "journal dans /pss2/rcdlogo" contient "$R/pss2/rcdlogo/journal.txt" "INSTALLATION TERMINÉE"
verifier "stdplus.ini de l'autoradio remis (AP_VER 7.4.1.6, section [VIP])" stdplus_intact
verifier "fichiers du paquet effacés du dossier de travail" [ "$CHARGE_RESTANTE" = non ]
verifier "drapeau revenu à FLAG_UPDATE_SUCCESS" contient "$R/sysupdate/flag.ini" "FLAG_UPDATE_SUCCESS"

echo "2. Même paquet une seconde fois"
echo x > "$R/pss2/rcdlogo/essais"
echo x > "$R/pss2/rcdlogo/plantage"
echo x > "$R/pss2/rcdlogo/desactive"
appliquer installation
verifier "version déjà installée reconnue" contient "$RAPPORT" "déjà installé (mise à jour)"
verifier "installation faite" contient "$RAPPORT" "$TERMINEE"
verifier "/opt/hmi est toujours le lanceur" est_lanceur
verifier "HMI d'origine toujours le même fichier" [ "$(ino "$R/opt/rcdlogo/hmi")" = "$INO0" ]
verifier "essais, plantage et desactive remis à zéro" sh -c "[ ! -e '$R/pss2/rcdlogo/essais' ] && [ ! -e '$R/pss2/rcdlogo/plantage' ] && [ ! -e '$R/pss2/rcdlogo/desactive' ]"
verifier "stdplus.ini de l'autoradio inchangé" stdplus_intact

echo "3. Désinstallation"
appliquer desinstallation
verifier "/opt/hmi est de nouveau le fichier d'origine (même inode qu'au départ)" [ "$(ino "$R/opt/hmi")" = "$INO0" ]
verifier "/opt/hmi intact (MD5)" [ "$(md5 "$R/opt/hmi")" = "$MD5" ]
verifier "aucun reste dans /opt ni /pss2" sh -c "[ ! -e '$R/opt/rcdlogo' ] && [ ! -e '$R/pss2/rcdlogo' ]"
verifier "trace sur la clé" contient "$CLE/RCDLOGO_desinstallation.txt" "désinstallation : terminée"
verifier "stdplus.ini de l'autoradio inchangé" stdplus_intact

echo "4. Mise à jour depuis la version 1 de rcdlogo"
nouvelle_racine
mkdir -p "$R/opt/rcdlogo/import/fm" "$R/opt/rcdlogo/sonde" "$R/pss2/rcdlogo/fm" "$R/pss2/rcdlogo/fm.precedent"
ln "$R/opt/hmi" "$R/opt/rcdlogo/hmi"
printf '#!/bin/sh\n# rcdlogo, version 1\nexec /opt/rcdlogo/hmi "$@"\n' > "$R/opt/rcdlogo/lanceur.sh"
rm "$R/opt/hmi"
cp "$R/opt/rcdlogo/lanceur.sh" "$R/opt/hmi"
chmod 755 "$R/opt/hmi"
echo "rcdlogo 1.0" > "$R/opt/rcdlogo/VERSION"
echo ancienne > "$R/opt/rcdlogo/librcdlogo.so"
echo ancien > "$R/opt/rcdlogo/import/fm/9999_n.bin"
echo ancien > "$R/opt/rcdlogo/sonde/index.txt"
echo "10430 n 19326" > "$R/pss2/rcdlogo/fm/index.txt"
echo 20261223-000000-abcdef > "$R/pss2/rcdlogo/import_paquet"
appliquer installation
verifier "version 1 reconnue" contient "$RAPPORT" "rcdlogo 1.0 déjà installé (mise à jour)"
verifier "installation faite" contient "$RAPPORT" "$TERMINEE"
verifier "lanceur de la version 2" est_lanceur
verifier "bibliothèque de la version 2" cmp -s "$R/opt/rcdlogo/librcdlogo.so" "$W/modif/script/rcdlogo/librcdlogo.so"
verifier "HMI d'origine : le même fichier" [ "$(ino "$R/opt/rcdlogo/hmi")" = "$INO0" ]
verifier "anciens logos à importer et sonde retirés" sh -c "[ ! -e '$R/opt/rcdlogo/import/fm/9999_n.bin' ] && [ ! -e '$R/opt/rcdlogo/sonde' ]"
verifier "logos de /pss2 laissés à la bibliothèque" [ -f "$R/pss2/rcdlogo/fm/index.txt" ]
verifier "logos du paquet à importer même s'ils l'ont déjà été" absent "$R/pss2/rcdlogo/import_paquet"
nouvelle_racine
if [ -n "${SIM_PAQUET_V1:-}" ] && accepte "$SIM_PAQUET_V1"; then # sinon, autre variante
    nouvelle_racine
    AVANT_ECRIT=1
    appliquer_tar "$SIM_PAQUET_V1" "3_installation, version 1"
    AVANT_ECRIT=
    verifier "vrai paquet de la version 1 installé" [ "$(ino "$R/opt/rcdlogo/hmi")" = "$INO0" ]
    appliquer installation
    verifier "puis celui-ci : version 1 reconnue" contient "$RAPPORT" "rcdlogo 1.0 déjà installé (mise à jour)"
    verifier "installation faite, HMI d'origine : le même fichier" \
        sh -c "grep -qF '$TERMINEE' '$RAPPORT' && [ '$(ino "$R/opt/rcdlogo/hmi")' = '$INO0' ]"
    verifier "stdplus.ini de l'autoradio inchangé" stdplus_intact
    AVANT_ECRIT=1
    appliquer_tar "$SIM_PAQUET_V1" "3_installation, version 1"
    AVANT_ECRIT=
    verifier "retour à la version 1 par-dessus celle-ci : HMI d'origine, le même fichier" \
        sh -c "[ '$(cat "$R/opt/rcdlogo/VERSION")' = 'rcdlogo 1.0' ] && [ '$(ino "$R/opt/rcdlogo/hmi")' = '$INO0' ]"
    appliquer installation
    appliquer desinstallation
    verifier "puis désinstallation : HMI d'origine, aucun reste" \
        sh -c "[ '$(ino "$R/opt/hmi")' = '$INO0' ] && [ ! -e '$R/opt/rcdlogo' ] && [ ! -e '$R/pss2/rcdlogo' ]"
fi

echo "5. Sonde, puis installation"
nouvelle_racine
appliquer sonde
verifier "sonde en place : 45 tuiles numérotées" [ "$(ls "$R/opt/rcdlogo/sonde" | grep -c '^T[0-9][0-9]_[npa]\.bin$')" = 45 ]
verifier "/opt/hmi est le lanceur" est_lanceur
verifier "compte rendu propre à la sonde" contient "$CLE/RCDLOGO_sonde.txt" "$TERMINEE"
appliquer installation
verifier "sonde retirée par l'installation" absent "$R/opt/rcdlogo/sonde"
verifier "HMI d'origine toujours le même fichier" [ "$(ino "$R/opt/rcdlogo/hmi")" = "$INO0" ]
appliquer sonde
verifier "sonde par-dessus une installation : logos à importer gardés" [ -f "$R/opt/rcdlogo/import/manifest.txt" ]
verifier "stdplus.ini de l'autoradio inchangé après trois paquets" stdplus_intact

echo "6. Contrôles : chaque condition non remplie arrête l'installation"
nouvelle_racine
printf 'x' >> "$R/opt/hmi"
refus "HMI d'un autre firmware" "HMI : ce n'est pas la version 5614" 1
nouvelle_racine
printf 'XXXX' | dd of="$R/opt/hmi" bs=1 seek=5000000 conv=notrunc 2>/dev/null
refus "HMI de même taille, contenu différent" "HMI : ce n'est pas la version 5614" 1
nouvelle_racine
rm "$R/opt/hmi"
refus "HMI absent" "HMI : ce n'est pas la version 5614" 1
nouvelle_racine
appliquer installation
rm -f "$R/opt/rcdlogo/hmi"
refus "lanceur en place, HMI d'origine perdu" "HMI : lanceur rcdlogo en place" 1
nouvelle_racine
extraire_paquet "$INSTALL"
sed -i 's/^VARIANTE=.*/VARIANTE=AUTRE_VARIANTE/' "$W"/modif/script/*.sh
reformer_paquet "$W/variante.tar"
refus "variante du paquet différente de l'autoradio" "variante : " 1 "$W/variante.tar"
export SIM_DF_LIBRE=9000
nouvelle_racine
refus "place insuffisante sur /" "place sur / : 9000 Ko libres, il en faut" 1
unset SIM_DF_LIBRE
export SIM_DF_PSS2=2500
nouvelle_racine
refus "place insuffisante sur /pss2" "place sur $R/pss2 : 2500 Ko libres, il en faut" 1
unset SIM_DF_PSS2
export SIM_DF=illisible
nouvelle_racine
refus "place illisible" "place libre sur / illisible" 2
unset SIM_DF
nouvelle_racine
monter rw ""
refus "/pss2 non monté" "mémoire des réglages ($R/pss2) absente" 1
nouvelle_racine
monter rw ro
refus "/pss2 en lecture seule" "mémoire des réglages ($R/pss2) absente ou fermée" 1
nouvelle_racine
monter ro rw
refus "/ en lecture seule" "mémoire principale (/) fermée en écriture" 1
nouvelle_racine
extraire_paquet "$INSTALL"
rm "$W/modif/script/rcdlogo/VERSION"
reformer_paquet "$W/manque.tar"
refus "fichier absent du paquet" "fichiers du paquet : VERSION est absent" 1 "$W/manque.tar"
nouvelle_racine
extraire_paquet "$INSTALL"
printf 'x' >> "$W/modif/script/rcdlogo/lanceur.sh"
reformer_paquet "$W/abime.tar"
refus "fichier abîmé dans le paquet" "fichiers du paquet : lanceur.sh est absent ou abîmé" 1 "$W/abime.tar"
nouvelle_racine
extraire_paquet "$INSTALL"
sed -i 1d "$W/modif/script/rcdlogo/LISTE"
reformer_paquet "$W/liste.tar"
refus "liste des fichiers abîmée" "fichiers du paquet : la liste des fichiers est absent" 1 "$W/liste.tar"
nouvelle_racine
extraire_paquet "$INSTALL"
rm -rf "$W/modif/script/rcdlogo"
reformer_paquet "$W/vide.tar"
refus "charge du paquet absente" "fichiers du paquet : la liste des fichiers" 2 "$W/vide.tar"
nouvelle_racine
extraire_paquet "$INSTALL"
LC_ALL=C sed -i 's/strtok_r/strtok_X/' "$W/modif/script/rcdlogo/librcdlogo.so"
reformer_paquet "$W/biblio.tar" liste
refus "bibliothèque qui demande une fonction absente" "bibliothèque refusée par le chargeur" 1 "$W/biblio.tar"
nouvelle_racine
extraire_paquet "$INSTALL"
sed -i 's/^COMMANDES="/COMMANDES="commande_absente /' "$W"/modif/script/before_app_update.sh
reformer_paquet "$W/commande.tar"
refus "commande absente de l'autoradio" "commandes absentes de l'autoradio : commande_absente" 1 "$W/commande.tar"
export SIM_DF_LIBRE=9000 SIM_DF_PSS2=2500
nouvelle_racine
printf 'x' >> "$R/opt/hmi"
refus "plusieurs conditions à la fois : toutes signalées" "place sur / : 9000 Ko" 3
unset SIM_DF_LIBRE SIM_DF_PSS2

echo "7. Contrôles : cas limites acceptés"
nouvelle_racine
export SIM_DF=replie
appliquer installation
unset SIM_DF
verifier "tableau de df aux lignes repliées : place lue" contient "$RAPPORT" "place sur / : 35240 Ko libres"
verifier "installation faite" contient "$RAPPORT" "$TERMINEE"
nouvelle_racine
mkdir -p "$R/pss2/rcdlogo/fm.precedent"
head -c 1200000 /dev/urandom > "$R/pss2/rcdlogo/fm.precedent/10430_n.bin"
export SIM_DF_PSS2=2500
appliquer installation
unset SIM_DF_PSS2
verifier "avant-dernier jeu de logos compté comme place libre sur /pss2" contient "$RAPPORT" "$TERMINEE"
nouvelle_racine
appliquer_tar "$SANS_STATION" "installation sans station"
verifier "paquet sans station, autoradio neuf : installé, aucun logo à importer" \
    sh -c "grep -qF '$TERMINEE' '$RAPPORT' && [ ! -e '$R/opt/rcdlogo/import' ]"
verifier "il dit d'apporter ses logos par une clé" contient "$RAPPORT" "clé de logos avec la commande exporter"
appliquer installation
appliquer_tar "$SANS_STATION" "installation sans station"
verifier "paquet sans station, logos déjà là : installé, logos gardés" \
    sh -c "grep -qF '$TERMINEE' '$RAPPORT' && [ -f '$R/opt/rcdlogo/import/manifest.txt' ]"
echo 20261223-111111-abcdef > "$R/pss2/rcdlogo/import_paquet"
appliquer_tar "$SANS_STATION" "installation sans station"
verifier "paquet sans station : les logos venus d'une clé restent en place" [ -f "$R/pss2/rcdlogo/import_paquet" ]

echo "8. Échec pendant l'installation : retour à l'état d'avant"
nouvelle_racine
SIM_INJECTION='ln() { return 1; }'
appliquer installation
verifier "lien physique impossible : abandon expliqué" contient "$RAPPORT" "$ARRETEE : le HMI d'origine n'a pas changé"
verifier "HMI d'origine en place, inchangé" [ "$(ino "$R/opt/hmi")" = "$INO0" ]
verifier "fichiers rcdlogo retirés" absent "$R/opt/rcdlogo"
verifier "stdplus.ini de l'autoradio remis" stdplus_intact
nouvelle_racine
SIM_INJECTION='mv() { case "$*" in *hmi.rcdlogo*hmi) return 1 ;; esac; command mv "$@"; }'
appliquer installation
verifier "remplacement de /opt/hmi impossible : abandon expliqué" contient "$RAPPORT" "ERREUR  lanceur non installé"
verifier "HMI d'origine en place, inchangé, rien d'autre" \
    sh -c "[ '$(ino "$R/opt/hmi")' = '$INO0' ] && [ ! -e '$R/opt/rcdlogo' ] && [ ! -e '$R/opt/hmi.rcdlogo' ]"
nouvelle_racine
SIM_INJECTION='cp() { command cp "$@" || return 1; case "$*" in *neuf) : > "$3/lanceur.sh" ;; esac; }'
appliquer installation
verifier "copie abîmée dans /opt : détectée à la relecture" contient "$RAPPORT" "ERREUR  copie dans"
verifier "HMI d'origine en place, fichiers retirés" sh -c "[ '$(ino "$R/opt/hmi")' = '$INO0' ] && [ ! -e '$R/opt/rcdlogo' ]"
SIM_INJECTION=
appliquer installation
verifier "nouvelle tentative réussie" contient "$RAPPORT" "$TERMINEE"
SIM_INJECTION='cp() { command cp "$@" || return 1; case "$*" in *neuf) : > "$3/lanceur.sh" ;; esac; }'
appliquer installation
SIM_INJECTION=
verifier "échec d'une mise à jour : la version en place reste" contient "$RAPPORT" "$ARRETEE : la version de rcdlogo déjà installée reste en place"
verifier "elle fonctionne toujours (lanceur, HMI d'origine, bibliothèque)" \
    sh -c "cmp -s '$R/opt/hmi' '$R/opt/rcdlogo/lanceur.sh' && [ '$(ino "$R/opt/rcdlogo/hmi")' = '$INO0' ] && [ -s '$R/opt/rcdlogo/librcdlogo.so' ]"

echo "9. Coupures"
nouvelle_racine
SIM_COUPURE=1
appliquer installation
SIM_COUPURE=
verifier "coupure avant l'installation : HMI d'origine en place" [ "$(ino "$R/opt/hmi")" = "$INO0" ]
appliquer installation
verifier "mise à jour reprise : installation faite" contient "$RAPPORT" "$TERMINEE"
verifier "stdplus.ini de l'autoradio retrouvé (et non celui du paquet)" cmp -s "$R/opt/stdplus.ini" "$W/stdplus_appareil.ini"
nouvelle_racine
SIM_TAR_ECHEC=1
appliquer installation
SIM_TAR_ECHEC=
verifier "extraction en échec : aucune fin annoncée sur la clé" sans "$RAPPORT" "INSTALLATION"
verifier "HMI d'origine en place, rien dans /opt" sh -c "[ '$(ino "$R/opt/hmi")' = '$INO0' ] && [ ! -e '$R/opt/rcdlogo' ]"
verifier "drapeau resté à FLAG_UPDATE_HOST_ERROR" contient "$R/sysupdate/flag.ini" FLAG_UPDATE_HOST_ERROR
appliquer installation
verifier "nouvelle tentative réussie" contient "$RAPPORT" "$TERMINEE"
verifier "stdplus.ini de l'autoradio inchangé" stdplus_intact

echo "10. Réinstallation directe du firmware d'origine par-dessus rcdlogo"
nouvelle_racine
appliquer installation
reinstaller_origine
verifier "ancienne copie du HMI laissée dans /opt/rcdlogo (place occupée)" [ -f "$R/opt/rcdlogo/hmi" ]
appliquer desinstallation
verifier "désinstallation : ancienne copie supprimée, HMI d'origine en place" \
    sh -c "[ ! -e '$R/opt/rcdlogo' ] && [ ! -e '$R/pss2/rcdlogo' ] && [ '$(md5 "$R/opt/hmi")' = '$MD5' ]"
nouvelle_racine
appliquer installation
reinstaller_origine
I1=$(ino "$R/opt/hmi")
appliquer installation
verifier "nouvelle installation : lanceur en place" est_lanceur
verifier "le nouveau HMI d'origine est conservé" [ "$(ino "$R/opt/rcdlogo/hmi")" = "$I1" ]

echo "11. Désinstallation : autres cas"
nouvelle_racine
appliquer desinstallation
verifier "sans installation préalable : HMI inchangé, aucun reste" \
    sh -c "[ '$(ino "$R/opt/hmi")' = '$INO0' ] && [ ! -e '$R/opt/rcdlogo' ] && [ ! -e '$R/pss2/rcdlogo' ]"
nouvelle_racine
appliquer installation
rm -f "$R/opt/rcdlogo/hmi"
appliquer desinstallation
verifier "HMI d'origine perdu : refus expliqué, lanceur laissé" sh -c "grep -q introuvable '$CLE/RCDLOGO_desinstallation.txt' && [ -s '$R/opt/hmi' ]"

echo "12. Diagnostic"
nouvelle_racine
appliquer diagnostic
verifier "HMI inchangé (même fichier)" [ "$(ino "$R/opt/hmi")" = "$INO0" ]
verifier "rapport écrit sur la clé" [ -s "$CLE/RCDLOGO_diagnostic/diagnostic.txt" ]
verifier "copie du HMI sur la clé identique à l'original" [ "$(md5 "$CLE/RCDLOGO_diagnostic/hmi_ou_lanceur.bin")" = "$MD5" ]
verifier "rien écrit dans /pss2 ni /opt/rcdlogo" sh -c "[ \"\$(ls -A '$R/pss2')\" = app_data ] && [ ! -e '$R/opt/rcdlogo' ]"
verifier "trace sur la clé" contient "$CLE/RCDLOGO_diagnostic.txt" "diagnostic : fin"
verifier "le rapport contient df et la section [VIP]" \
    sh -c "grep -q Available '$CLE/RCDLOGO_diagnostic/diagnostic.txt' && grep -q 'CANSPEED=$VIP_CAN' '$CLE/RCDLOGO_diagnostic/diagnostic.txt'"
verifier "stdplus.ini de l'autoradio inchangé, copie temporaire effacée" stdplus_intact
if [ -n "${PYTHON:-}" ]; then
    mkdir -p "$W/cle_diagnostic"
    cp -R "$CLE/RCDLOGO_diagnostic" "$W/cle_diagnostic/"
    "$PYTHON" -I "$OUTIL" diagnostic --cle "$W/cle_diagnostic" > "$W/analyse_diagnostic.txt" 2>&1
    verifier "outil PC : variante lue dans le rapport" contient "$W/analyse_diagnostic.txt" "OK         variante "
    verifier "outil PC : installation permise" contient "$W/analyse_diagnostic.txt" "Rien ne s'oppose à l'installation"
fi

echo "13. Contrôle d'acceptation de sysupdate : même AP_VER que l'autoradio"
nouvelle_racine
paquet_modifie "$INSTALL" "$W/meme_version.tar" 's/^AP_VER=.*/AP_VER=7.4.1.6\r/'
REFUS_ATTENDU=1
appliquer_tar "$W/meme_version.tar" "AP_VER 7.4.1.6"
REFUS_ATTENDU=
verifier "paquet en 7.4.1.6 refusé (erreur vue sur l'autoradio)" [ "$REFUSE" = 1 ]
verifier "motif : même AP_VER" sh -c "echo \"$MOTIF\" | grep -q 'même AP_VER'"
verifier "rien n'a été lancé ni changé" sh -c "[ ! -e '$RAPPORT' ] && [ '$(ino "$R/opt/hmi")' = '$INO0' ]"
verifier "/pss1/stdplus.ini inchangé" cmp -s "$R/pss1/stdplus.ini" "$W/stdplus_appareil.ini"
paquet_modifie "$INSTALL" "$W/vcb.tar" 's/^AP_VER=.*/AP_VER=5.5.9.9\r/'
verifier "AP_VER 5.5.9.9 (VariantConflictByPass) accepté" accepte "$W/vcb.tar"
verifier "AP_VER 0.1.0.0 des paquets rcdlogo accepté" accepte "$INSTALL"
drapeau FLAG_UPDATE_HOST_ERROR
verifier "même AP_VER accepté si une mise à jour a échoué (reprise)" accepte "$W/meme_version.tar"
verifier "versions : 7.4.1.6 contre 5.5.9.9 = plus récent" [ "$(comparer_versions 5.5.9.9 7.4.1.6)" = 2 ]
verifier "versions : 7.4.1.5 contre 7.4.1.6 = plus ancien" [ "$(comparer_versions 7.4.1.6 7.4.1.5)" = 3 ]
verifier "versions : 7.4.1.6 contre 7.4.1.6 = égales" [ "$(comparer_versions 7.4.1.6 7.4.1.6)" = 1 ]
verifier "versions : 0.1.0.0 contre 7.4.1.6 = toujours plus récent" [ "$(comparer_versions 7.4.1.6 0.1.0.0)" = 2 ]

echo "14. Autoradio d'une autre variante"
# Les paquets testés visent l'autoradio simulé ; un autoradio qui annonce une autre
# plateforme (MQB si les paquets visent PQ, PQ sinon) doit les refuser.
tar -xOf "$INSTALL" opt/stdplus.ini > "$W/stdplus_paquet.ini"
VARIANTE=$(ini "$W/stdplus_paquet.ini" Upgrade PACK_TYPE)
PLAT0=$VIP_PLAT
MARQUE0=$VIP_BRAND
if [ "$VIP_PLAT" = PQ ]; then VIP_PLAT=MQB; else VIP_PLAT=PQ; fi
# marque reconnue, sinon sysupdate prend le PACK_TYPE de l'autoradio et ignore la plateforme
case "$VIP_BRAND" in VW|SKODA) ;; *) VIP_BRAND=VW ;; esac
nouvelle_racine
REFUS_ATTENDU=1
appliquer installation
REFUS_ATTENDU=
verifier "paquets $VARIANTE refusés par un autoradio $VIP_BRAND $VIP_PLAT" [ "$REFUSE" = 1 ]
verifier "motif : conflit de variantes" sh -c "echo \"$MOTIF\" | grep -q 'conflit de variantes : variante'"
case "$VIP_BRAND $VIP_PLAT $VIP_CAN" in
    "VW PQ HS") AUTRE=VW_PQ_PSS_HS ;;
    "VW PQ "*) AUTRE=VW_PQ_PSS ;;
    "VW MQB "*) AUTRE=VW_MQB_PSS ;;
    "SKODA PQ "*) AUTRE=SKODA_PQ_PSS ;;
    *) AUTRE=SKODA_MQB_PSS ;;
esac
extraire_paquet "$INSTALL"
sed -i "s/^PACK_TYPE=.*/PACK_TYPE=$AUTRE\r/" "$W/modif/opt/stdplus.ini"
sed -i "s/^VARIANTE=.*/VARIANTE=$AUTRE/" "$W"/modif/script/*.sh
reformer_paquet "$W/autre.tar"
appliquer_tar "$W/autre.tar" "installation $AUTRE"
verifier "même paquet en $AUTRE accepté et installé" contient "$RAPPORT" "$TERMINEE"
verifier "stdplus.ini de l'autoradio inchangé" stdplus_intact
VIP_PLAT=$PLAT0
VIP_BRAND=$MARQUE0

echo
echo "$ok vérification(s) réussie(s), $ko échec(s) ; sorties des scripts : $W/sortie.txt"
[ "$ko" -eq 0 ]
