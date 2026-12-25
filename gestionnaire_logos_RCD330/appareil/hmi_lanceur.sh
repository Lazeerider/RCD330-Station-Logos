#!/bin/sh
# Lanceur du HMI installé par rcdlogo (gestionnaire de logos FM du RCD330).
# pwr_agent exécute « ./hmi » depuis /opt : ce script prend la place de /opt/hmi et
# démarre le HMI d'origine (/opt/rcdlogo/hmi), avec la bibliothèque des logos si
# tout va bien, sans elle sinon. Toute anomalie mène au HMI d'origine seul.
#
# /pss2/rcdlogo/essais     une ligne par démarrage avec la bibliothèque ; vidé par la
#                          bibliothèque après 30 s de fonctionnement. Trois démarrages
#                          non confirmés : démarrage suivant sans la bibliothèque.
# /pss2/rcdlogo/desactive  présent : jamais de bibliothèque (clé USB « désactiver »)
# /pss2/rcdlogo/plantage   présent : plantage noté par la bibliothèque (dans son code, ou
#                          du HMI peu après la pose d'un logo), jamais de bibliothèque
# Ces fichiers disparaissent à la réinstallation du paquet. Si /pss2 a été reformaté par
# rcS, le dossier est recréé et la bibliothèque réimporte les logos de /opt/rcdlogo/import.
R=/opt/rcdlogo
S=/pss2/rcdlogo
B=$R/hmi

if [ -f $R/librcdlogo.so ] && [ ! -d $S ]; then
    mkdir $S 2>/dev/null
fi
if [ -f $R/librcdlogo.so ] && [ -d $S ] && [ ! -f $S/desactive ] && [ ! -f $S/plantage ]; then
    n=0
    if [ -f $S/essais ]; then
        n=`grep -c x $S/essais 2>/dev/null`
    fi
    case "$n" in
        0|1|2)
            if echo x 2>/dev/null >> $S/essais; then
                LD_PRELOAD=$R/librcdlogo.so
                export LD_PRELOAD
                exec $B "$@"
            fi
            ;;
        *)
            # « true », pas « : » : si le fichier ne peut pas être écrit, l'échec d'une commande
            # spéciale comme « : » arrêterait ce script, et le HMI ne démarrerait pas.
            true 2>/dev/null > $S/essais
            ;;
    esac
fi
exec $B "$@"
