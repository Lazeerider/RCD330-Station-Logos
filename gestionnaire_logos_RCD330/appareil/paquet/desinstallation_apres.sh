# Remet le HMI d'origine à sa place, puis supprime tout ce que rcdlogo a écrit.
remettre_stdplus
trace "désinstallation : début"
if est_lanceur $OPT/hmi; then
    if est_hmi_origine $R/hmi; then
        mv -f $R/hmi $OPT/hmi
    else
        trace "ERREUR : HMI d'origine introuvable dans $R ; réinstallez le firmware d'origine"
        exit 0
    fi
fi
if est_hmi_origine $OPT/hmi; then
    trace "désinstallation : HMI d'origine en place, suppression de $R et $S"
    rm -f $OPT/hmi.rcdlogo
    rm -rf $R
    rm -rf $S
    sync
    SANS_JOURNAL=1
    trace "désinstallation : terminée"
else
    trace "ERREUR : $OPT/hmi n'est pas le HMI 5614 d'origine ; réinstallez le firmware d'origine"
fi
