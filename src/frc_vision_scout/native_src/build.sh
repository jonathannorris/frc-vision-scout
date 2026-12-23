#!/bin/sh
# Builds the kernels of frc_vision_scout/native.py into native_src/lib (experiment 106).
#   build.sh c        needs clang or gcc
#   build.sh blood    needs Blood 0.0.20 (blood-lang.org) on PATH; its cache goes to native_src/blood/.blood
set -eu
cd "$(dirname "$0")"
mkdir -p lib
case "$(uname -s)" in Darwin) ext=dylib ;; *) ext=so ;; esac
case "${1:-}" in
  c)
    arch=""; [ "$(uname -m)" = x86_64 ] && arch="-march=x86-64-v3 -ffp-contract=fast"
    ${CC:-cc} -O3 -std=c11 $arch -shared -fPIC -o "lib/libkern_c.$ext" c/kern.c -lm ;;
  blood) cd blood && blood build kern --emit cdylib --opt 3 -o "../lib/libkern_blood.$ext" ;;
  *) echo "usage: build.sh c|blood" >&2; exit 2 ;;
esac
