# Diagnostic : décrit l'autoradio sur la clé. N'écrit rien d'autre que la copie temporaire de
# stdplus.ini.
SANS_JOURNAL=1
trace "diagnostic : début"
garder_stdplus || trace "attention : stdplus.ini de l'autoradio non mis de côté"
for m in $(cles_usb); do
    D="$m/RCDLOGO_diagnostic"
    mkdir -p "$D" 2>/dev/null || continue
    {
        echo "=== rcdlogo $VERSION : diagnostic du $(date)"
        echo "=== paquet";           echo "variante=$VARIANTE AP_VER=$AP_VER_PAQUET"
        echo "=== uname";            uname -a
        echo "=== /proc/version";    cat /proc/version
        echo "=== /proc/cpuinfo";    cat /proc/cpuinfo
        echo "=== /proc/meminfo";    cat /proc/meminfo
        echo "=== df";               df; df -k
        echo "=== /proc/mounts";     cat /proc/mounts
        echo "=== /proc/mtd";        cat /proc/mtd
        echo "=== flag.ini";         cat $SYSUPD/flag.ini
        echo "=== stdplus.ini";      cat $INI
        echo "=== /pss1/stdplus.ini"; cat $PSS1/stdplus.ini
        echo "=== update_info.ini";  cat $SYSUPD/update_info.ini
        echo "=== /opt";             ls -la $OPT
        echo "=== /opt/rcdlogo";     ls -la $R
        echo "=== /pss1";            ls -la $PSS1
        echo "=== /pss2";            ls -la $PSS2
        echo "=== /pss2/rcdlogo";    ls -la $S $S/fm
        echo "=== HMI";              ls -la $OPT/hmi; wc -c $OPT/hmi
        if command -v md5sum >/dev/null 2>&1; then md5sum $OPT/hmi $R/hmi $R/librcdlogo.so; else echo "md5sum absent"; fi
        head -c 64 $OPT/hmi | od -c | head -5
        echo "=== outils";           ls -la /bin /sbin /usr/bin /usr/sbin
        echo "=== busybox";          busybox --list 2>/dev/null; busybox 2>&1 | head -80
        echo "=== ps";               ps
        echo "=== dmesg";            dmesg | tail -200
        echo "=== fin"
    } > "$D/diagnostic.txt" 2>&1
    cp $S/journal.txt $S/journal.1 $S/stations.txt "$D/" 2>/dev/null
    cp $OPT/hmi "$D/hmi_ou_lanceur.bin" 2>/dev/null
    sync
done
trace "diagnostic : fin (rien d'autre n'a été écrit sur l'autoradio)"
