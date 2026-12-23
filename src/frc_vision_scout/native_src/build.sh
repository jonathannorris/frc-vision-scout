#!/bin/sh
# Builds the kernels of frc_vision_scout/native.py into native_src/lib (experiment 106).
# Needs Blood 0.0.20 (blood-lang.org) on PATH. Everything it writes stays below this folder.
set -eu
cd "$(dirname "$0")"
mkdir -p lib
case "$(uname -s)" in Darwin) ext=dylib ;; *) ext=so ;; esac
cd blood && blood build kern --emit cdylib --opt 3 -o "../lib/libkern_blood.$ext"
