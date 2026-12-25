#!/bin/sh
# Compile librcdlogo.so pour le RCD330 (i.MX6, Linux 3.0, glibc 2.13, ABI ARM EABI soft-float).
#
# Compilateur : zig cc (paquet PyPI « ziglang »), qui embarque clang et les en-têtes glibc :
#   python3 -m pip install ziglang       (ou : uv pip install ziglang)
#
# Options importantes :
#   -target arm-linux-gnueabi.2.13  ABI soft-float et symboles glibc ≤ 2.13 (contrôlé par
#                                   test/verifier_elf.py)
#   -mcpu=arm926ej_s                ARMv5TE sans FPU, comme le HMI (compilé pour ARMv5T)
#   -Wl,-z,lazy                     indispensable : avec la liaison immédiate (défaut de zig),
#                                   le ld.so 2.13 du firmware saute dans la PLT non résolue
set -eu
cd "$(dirname "$0")"
PY=${PYTHON:-python3}
ZIG="$PY -m ziglang"
mkdir -p bin
$ZIG cc -target arm-linux-gnueabi.2.13 -mcpu=arm926ej_s \
    -O2 -std=gnu11 -Wall -Wextra -Wno-unused-parameter \
    -fPIC -shared -fvisibility=hidden -fno-stack-protector -fno-sanitize=all \
    -Wl,-z,lazy -Wl,--strip-all -Wl,-soname,librcdlogo.so \
    -o bin/librcdlogo.so librcdlogo.c stations.c -lpthread
# Bibliothèque factice pour l'autotest sous qemu uniquement (jamais installée).
$ZIG cc -target arm-linux-gnueabi.2.13 -mcpu=arm926ej_s -O2 -fPIC -shared -fno-sanitize=all \
    -Wl,-z,lazy -Wl,--strip-all -Wl,-soname,libQtCore.so.4 \
    -o test/libQtCore.so.4 test/qtcore_stub.c
ls -l bin/librcdlogo.so
