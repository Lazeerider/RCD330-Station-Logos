# Après l'extraction : installation, seulement si tous les contrôles étaient bons.
SANS_JOURNAL=1
N=$R/neuf

# Abandon en cours de route : l'autoradio retrouve l'état d'avant.
arreter() {
    rm -rf $N
    if est_hmi_origine $OPT/hmi; then
        rm -rf $R
        bilan="le HMI d'origine n'a pas changé et les fichiers rcdlogo sont retirés"
    else
        bilan="la version de rcdlogo déjà installée reste en place"
    fi
    nettoyer
    trace "  ERREUR  $1"
    trace "=> INSTALLATION ARRÊTÉE : $bilan."
    exit 0
}

trace ""
bilan="rien n'a été modifié sur l'autoradio"
if ! remettre_stdplus; then
    rm -f $ACCORD
    bilan="seul $INI a changé"
fi
if [ ! -f $ACCORD ]; then
    nettoyer
    trace "=> INSTALLATION ARRÊTÉE : $bilan."
    trace "   Suivez la ligne écrite sous chaque ÉCHEC, puis relancez la mise à jour."
    exit 0
fi
SANS_JOURNAL=
trace "Installation"

# 1. Copie dans /opt, relue et comparée avant toute mise en place.
mkdir -p $S || arreter "création de $S impossible"
rm -rf $N
mkdir -p $R && cp -R $CHARGE $N && fichiers_intacts $N || arreter "copie dans $R incomplète"
trace "  $NB_FICHIERS fichiers copiés et relus"

# 2. Le HMI d'origine reçoit un second nom par lien physique : même fichier, aucune place en plus.
if est_hmi_origine $OPT/hmi; then
    rm -f $R/hmi
    ln $OPT/hmi $R/hmi && est_hmi_origine $R/hmi || arreter "lien vers le HMI d'origine impossible"
    trace "  HMI d'origine conservé dans $R/hmi"
elif ! est_lanceur $OPT/hmi || ! est_hmi_origine $R/hmi; then
    arreter "le HMI a changé depuis les contrôles"
fi

# 3. Mise en place par renommage. Un paquet sans logos laisse ceux d'une installation précédente.
for f in librcdlogo.so lanceur.sh VERSION; do
    mv -f $N/$f $R/$f || arreter "mise en place de $f impossible"
done
rm -rf $R/sonde
for d in import sonde; do
    [ -d $N/$d ] || continue
    rm -rf "${R:?}/$d"
    mv $N/$d $R/$d || arreter "mise en place du dossier $d impossible"
    # Les logos du paquet seront importés au démarrage, même s'ils l'ont déjà été.
    [ $d != import ] || rm -f $S/import_paquet
done
rm -rf $N
chmod 755 $R/hmi $R/librcdlogo.so $R/lanceur.sh

# 4. /opt/hmi devient le lanceur, d'un coup (rename) : à aucun moment il n'est absent.
rm -f $OPT/hmi.rcdlogo
cp $R/lanceur.sh $OPT/hmi.rcdlogo && chmod 755 $OPT/hmi.rcdlogo && mv -f $OPT/hmi.rcdlogo $OPT/hmi
if ! est_lanceur $OPT/hmi; then
    rm -f $OPT/hmi.rcdlogo
    if ! est_hmi_origine $OPT/hmi; then
        ln $R/hmi $OPT/hmi.rcdlogo && mv -f $OPT/hmi.rcdlogo $OPT/hmi
    fi
    if ! est_hmi_origine $OPT/hmi; then
        nettoyer
        trace "=> ERREUR GRAVE : $OPT/hmi est abîmé. Réinstallez le firmware d'origine."
        exit 0
    fi
    arreter "lanceur non installé"
fi
trace "  lanceur en place"
rm -f $S/essais $S/plantage $S/desactive
nettoyer
trace "=> INSTALLATION TERMINÉE. $SUITE"
sync
