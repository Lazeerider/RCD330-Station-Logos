# Chemins et fonctions communs aux scripts des paquets rcdlogo.
#
# L'outil PC place devant ce fichier « #!/bin/sh » et les valeurs du paquet (PAQUET, VERSION,
# VARIANTE, AP_VER_PAQUET, HMI_MD5, HMI_TAILLE...), et derrière lui le script du paquet.
# sysupdate exécute le tout en root, en mode mise à jour, avec /bin/sh. Celui de l'autoradio
# diagnostiqué est bash (en mode POSIX), les autres commandes viennent de busybox 1.20.2 ; les
# scripts restent en sh standard, un autre autoradio peut avoir un autre shell.
#   before_app_update.sh  avant d'extraire le dossier opt du paquet par-dessus /
#   after_app_update.sh   après cette extraction, si elle a réussi
OPT=/opt
PSS1=/pss1
PSS2=/pss2
MONTAGES=/proc/mounts
SYSUPD=/sysupdate
LDSO=/lib/ld-linux.so.3
R=$OPT/rcdlogo
S=$PSS2/rcdlogo
INI=$OPT/stdplus.ini
COPIE_INI=$SYSUPD/rcdlogo_stdplus.ini

# Une ligne dans le compte rendu de la clé (RCDLOGO_<paquet>.txt), et dans le journal de
# l'autoradio sauf si SANS_JOURNAL est rempli.
trace() {
    echo "rcdlogo: $*"
    if [ -z "${SANS_JOURNAL:-}" ] && monte_en_ecriture $PSS2; then
        mkdir -p $S 2>/dev/null && echo "$(date '+%Y-%m-%d %H:%M:%S') paquet $PAQUET : $*" >> $S/journal.txt
    fi
    for m in $(cles_usb); do
        echo "$*" >> "$m/RCDLOGO_$PAQUET.txt" 2>/dev/null
    done
}

# 0 si $1 est un point de montage ouvert en écriture (le dernier montage à cet endroit compte).
monte_en_ecriture() {
    ferme=1
    while read -r dev mnt type options reste; do
        [ "$mnt" = "$1" ] || continue
        case "$options" in
            rw|rw,*) ferme=0 ;;
            *) ferme=1 ;;
        esac
    done < "$MONTAGES"
    return $ferme
}

# Point(s) de montage de la clé : pendant la mise à jour, sysupdate la monte sur
# /sysupdate/mntPoint.
cles_usb() {
    while read -r dev mnt reste; do
        case "$mnt" in
            "$SYSUPD"/mntPoint|"$SYSUPD"/mntPoint/*) echo "$mnt" ;;
        esac
    done < "$MONTAGES"
}

md5_de() {
    md5sum "$1" 2>/dev/null | cut -c1-32
}

# 0 si le fichier est le HMI 5614 d'origine. Sans md5sum, sa taille seule est comparée.
est_hmi_origine() {
    [ -f "$1" ] || return 1
    t=$(wc -c < "$1" 2>/dev/null)
    [ "$t" -eq "$HMI_TAILLE" ] 2>/dev/null || return 1
    if command -v md5sum >/dev/null 2>&1; then
        [ "$(md5_de "$1")" = "$HMI_MD5" ] || return 1
    fi
    return 0
}

# 0 si le fichier est notre lanceur : un petit script qui contient le mot rcdlogo.
est_lanceur() {
    [ -f "$1" ] || return 1
    t=$(wc -c < "$1" 2>/dev/null)
    [ "$t" -lt 8192 ] 2>/dev/null || return 1
    grep -q 'rcdlogo' "$1"
}

# L'extraction du paquet remplace /opt/stdplus.ini par celui du paquet, dont l'AP_VER sert
# seulement à le faire accepter. Le script d'avant garde donc celui de l'autoradio (que
# sysupdate vient d'y recopier depuis /pss1), et le script d'après le remet : version, codage
# et section [VIP] restent ceux de l'autoradio.
garder_stdplus() {
    # Mise à jour reprise après une coupure : /opt/stdplus.ini est déjà celui du paquet, la
    # copie faite la première fois est la bonne.
    if [ -s $COPIE_INI ] && grep -q "^AP_VER=$AP_VER_PAQUET" $INI; then
        return 0
    fi
    if [ -s $INI ] && grep -q 'AP_VER' $INI && cp $INI $COPIE_INI.tmp && mv -f $COPIE_INI.tmp $COPIE_INI; then
        sync
        return 0
    fi
    rm -f $COPIE_INI.tmp
    return 1
}

remettre_stdplus() {
    if [ -s $COPIE_INI ] && grep -q 'AP_VER' $COPIE_INI && cp $COPIE_INI $INI.rcdlogo && mv -f $INI.rcdlogo $INI; then
        rm -f $COPIE_INI
        sync
        return 0
    fi
    rm -f $INI.rcdlogo
    trace "attention : stdplus.ini de l'autoradio non remis, celui du paquet reste (AP_VER $AP_VER_PAQUET)"
    return 1
}
