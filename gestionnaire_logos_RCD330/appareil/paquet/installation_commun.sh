# Commun aux deux scripts d'un paquet qui installe rcdlogo (installation, sonde).
#
# Les fichiers à installer (la charge) voyagent dans script/rcdlogo du paquet : sysupdate les
# extrait dans son dossier de travail avant de lancer le premier script, donc rien n'arrive
# dans /opt avant les contrôles. LISTE donne le MD5 de chacun ; MD5_LISTE, celui de LISTE.
CHARGE=$SYSUPD/system/script/rcdlogo
# Laissé par le script d'avant si tous les contrôles sont bons ; sans lui, le script d'après
# n'installe rien. Le dossier de travail de sysupdate est refait à chaque mise à jour.
ACCORD=$SYSUPD/system/rcdlogo_accord

# 0 si tous les fichiers de LISTE sont dans le dossier $1, intacts. Sinon DEFAUT dit lequel non.
fichiers_intacts() {
    if [ "$(md5_de "$1/LISTE")" != "$MD5_LISTE" ]; then
        DEFAUT="la liste des fichiers"
        return 1
    fi
    while read -r md5 nom; do
        if [ "$(md5_de "$1/$nom")" != "$md5" ]; then
            DEFAUT=$nom
            return 1
        fi
    done < "$1/LISTE"
    return 0
}

nettoyer() {
    rm -rf "$CHARGE"
    rm -f $ACCORD
    sync
}
