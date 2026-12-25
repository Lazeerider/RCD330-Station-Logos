#!/bin/sh
# Compile et lance tester_stations.c sur l'ordinateur, avec détection des erreurs de mémoire
# et des comportements indéfinis quand le compilateur la propose.
#
# Usage : test/tester_stations.sh [dossier de travail]
# CC : compilateur C (sinon gcc, clang ou « zig cc » du paquet ziglang, par PYTHON).
set -eu
cd "$(dirname "$0")"
T=${1:-$(mktemp -d)}
mkdir -p "$T"
if [ -z "${CC:-}" ]; then
    if command -v gcc >/dev/null 2>&1; then CC=gcc
    elif command -v clang >/dev/null 2>&1; then CC=clang
    else CC="${PYTHON:-python3} -m ziglang cc"; fi
fi
OPT="-std=gnu11 -O1 -g -Wall -Wextra"
if ! $CC $OPT -fsanitize=address,undefined -fno-sanitize-recover=all \
    -o "$T/tester_stations" tester_stations.c ../stations.c 2>"$T/cc.log"; then
    $CC $OPT -fsanitize=undefined -fno-sanitize-recover=all \
        -o "$T/tester_stations" tester_stations.c ../stations.c
fi
"$T/tester_stations"
