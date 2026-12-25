# Avant l'extraction : les contrôles. Ils ne changent rien à l'autoradio et tous doivent être
# bons. Ce qui ne peut pas être vérifié compte comme un échec.
SANS_JOURNAL=1
ECHECS=0
COMMANDES="cat chmod cp cut date df du grep head ln md5sum mkdir mv rm sed sync tr wc"

bon() {
    trace "  OK      $1"
}

mauvais() { # constat, quoi faire
    ECHECS=$((ECHECS + 1))
    trace "  ÉCHEC   $1"
    trace "          $2"
}

# Place libre (Ko) sur le système de fichiers monté en $1, lue dans le tableau de df ; rien si
# elle est illisible. Un nom de périphérique long met la suite de la ligne sur la suivante.
espace_libre_ko() {
    v=$(df -k 2>/dev/null | while read -r a b c d e f; do
        if [ "$f" = "$1" ]; then
            echo "$d"
        elif [ -z "$f" ] && [ "$e" = "$1" ]; then
            echo "$c"
        fi
    done | head -n 1)
    case "$v" in
        ''|*[!0-9]*) return 1 ;;
    esac
    echo "$v"
}

# Valeur d'une clé d'une section de stdplus.ini, sans les espaces ni les CR.
ini() { # section, clé
    tr -d ' \t\r' < $INI | sed -n "/^\[$1\]/,/^\[/s/^$2=//p" | head -n 1
}

# Variante de l'autoradio, déterminée comme le fait sysupdate (GetVarietyFromFileSys) : marque,
# plateforme et bus CAN annoncés par le microcontrôleur, sinon PACK_TYPE.
variante_autoradio() {
    case "$(ini VIP BRAND)_$(ini VIP PLAT)" in
        VW_PQ) if [ "$(ini VIP CANSPEED)" = HS ]; then echo VW_PQ_PSS_HS; else echo VW_PQ_PSS; fi ;;
        VW_MQB) echo VW_MQB_PSS ;;
        SKODA_PQ) echo SKODA_PQ_PSS ;;
        SKODA_MQB) echo SKODA_MQB_PSS ;;
        *) ini Upgrade PACK_TYPE ;;
    esac
}

controle_commandes() {
    manque=
    for c in $COMMANDES; do
        command -v $c >/dev/null 2>&1 || manque="$manque $c"
    done
    if [ -z "$manque" ]; then
        bon "commandes nécessaires présentes"
    else
        mauvais "commandes absentes de l'autoradio :$manque" \
            "Cet autoradio diffère de celui analysé : lancez le paquet diagnostic et gardez son rapport."
    fi
}

controle_hmi() {
    if est_hmi_origine $OPT/hmi; then
        bon "HMI : version 5614 d'origine"
    elif est_lanceur $OPT/hmi && est_hmi_origine $R/hmi; then
        v=$(head -n 1 $R/VERSION 2>/dev/null)
        bon "HMI : version 5614, ${v:-rcdlogo} déjà installé (mise à jour)"
    elif est_lanceur $OPT/hmi; then
        mauvais "HMI : lanceur rcdlogo en place, mais le HMI d'origine manque dans $R" \
            "Réinstallez d'abord le firmware d'origine FR 5614."
    else
        mauvais "HMI : ce n'est pas la version 5614 (taille $(wc -c < $OPT/hmi 2>/dev/null), MD5 $(md5_de $OPT/hmi), AP_VER $(ini Version AP_VER))" \
            "rcdlogo ne fonctionne qu'avec le firmware std_plus_pss-6.5inch_FR_5614."
    fi
}

controle_variante() {
    v=$(variante_autoradio)
    if [ "$v" = "$VARIANTE" ]; then
        bon "variante : $v"
    else
        mauvais "variante : ${v:-illisible} pour l'autoradio, $VARIANTE pour ce paquet" \
            "Refaites la clé avec l'option --variante ${v:-(voir LISEZMOI)}."
    fi
}

controle_fichiers() {
    if fichiers_intacts $CHARGE; then
        bon "fichiers du paquet : $NB_FICHIERS, tous présents et intacts"
    else
        mauvais "fichiers du paquet : $DEFAUT est absent ou abîmé" \
            "Refaites la clé, et éjectez-la proprement avant de la retirer."
    fi
}

# Le chargeur de l'autoradio est lancé en mode trace, celui de ldd : il lit la bibliothèque et
# celles dont elle dépend, n'en exécute rien, et signale les versions ou fonctions absentes.
controle_bibliotheque() {
    l=$(LD_TRACE_LOADED_OBJECTS=1 LD_WARN=yes LD_BIND_NOW=yes $LDSO $CHARGE/librcdlogo.so 2>&1) || l=
    case "$l" in
        *"not found"*|*"not defined"*|*undefined*) l= ;;
    esac
    case "$l" in
        *"libc.so.6 =>"*) bon "bibliothèque acceptée par l'autoradio" ;;
        *) mauvais "bibliothèque refusée par le chargeur de l'autoradio" \
            "Cet autoradio diffère de celui analysé : lancez le paquet diagnostic et gardez son rapport." ;;
    esac
}

# Tant que rcdlogo est installé, le HMI d'origine est conservé dans /opt/rcdlogo. Réinstaller
# le firmware d'origine sans désinstaller d'abord écrit un nouveau HMI à côté : on garde donc
# libre au moins la taille du HMI, plus 1 Mo, en plus de la copie des fichiers du paquet.
controle_place_opt() {
    besoin=$((HMI_TAILLE / 1024 + 1024 + KO_CHARGE))
    libre=$(espace_libre_ko /)
    if ! monte_en_ecriture /; then
        mauvais "mémoire principale (/) fermée en écriture" "Relancez la mise à jour ; si l'échec revient, gardez ce fichier."
    elif [ -z "$libre" ]; then
        mauvais "place libre sur / illisible" "Lancez le paquet diagnostic et gardez son rapport."
    elif [ "$libre" -lt "$besoin" ]; then
        mauvais "place sur / : $libre Ko libres, il en faut $besoin" \
            "Le firmware d'origine en laisse environ 35000 : quelque chose d'autre a été installé."
    else
        bon "place sur / : $libre Ko libres, $besoin nécessaires"
    fi
}

# La bibliothèque garde 2 Mo libres sur /pss2 et y recopie les logos ; l'avant-dernier jeu de
# logos (fm.precedent) est effacé à ce moment-là, sa place compte donc comme libre.
controle_place_pss2() {
    besoin=$((KO_LOGOS + 2048 + 64))
    libre=$(espace_libre_ko $PSS2)
    ancien=$(du -sk $S/fm.precedent 2>/dev/null | cut -f1)
    case "$ancien" in
        ''|*[!0-9]*) ancien=0 ;;
    esac
    if ! monte_en_ecriture $PSS2; then
        mauvais "mémoire des réglages ($PSS2) absente ou fermée en écriture" "Relancez la mise à jour ; si l'échec revient, gardez ce fichier."
    elif [ -z "$libre" ]; then
        mauvais "place libre sur $PSS2 illisible" "Lancez le paquet diagnostic et gardez son rapport."
    elif [ $((libre + ancien)) -lt "$besoin" ]; then
        mauvais "place sur $PSS2 : $((libre + ancien)) Ko libres, il en faut $besoin" "Refaites la clé avec moins de logos."
    else
        bon "place sur $PSS2 : $((libre + ancien)) Ko libres, $besoin nécessaires"
    fi
}

for m in $(cles_usb); do
    rm -f "$m/RCDLOGO_$PAQUET.txt" # le compte rendu est celui de cette mise à jour seulement
done
rm -f $ACCORD
trace "rcdlogo $VERSION, paquet $PAQUET ($VARIANTE)"
trace ""
trace "Contrôles (rien n'est encore modifié)"
controle_commandes
if [ $ECHECS = 0 ]; then # les autres contrôles se servent de ces commandes
    controle_hmi
    controle_variante
    controle_fichiers
    controle_bibliotheque
    controle_place_opt
    controle_place_pss2
fi
garder_stdplus || mauvais "copie de sauvegarde de $INI impossible" "Relancez la mise à jour ; si l'échec revient, gardez ce fichier."
if [ $ECHECS = 0 ]; then
    echo "$PAQUET $VERSION" > $ACCORD
fi
