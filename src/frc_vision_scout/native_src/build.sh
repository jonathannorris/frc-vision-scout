#!/bin/sh
# Builds the kernels of frc_vision_scout/native.py into native_src/lib (experiment 106).
#   build.sh rust     needs cargo (rustup.rs), 1.88 or newer
#   build.sh blood    needs Blood 0.0.20 (blood-lang.org) on PATH
# Everything they write stays below this folder (or CARGO_TARGET_DIR).
set -eu
cd "$(dirname "$0")"
mkdir -p lib
case "$(uname -s)" in Darwin) ext=dylib ;; *) ext=so ;; esac
case "${1:-}" in
  rust)
    # x86-64-v3 (AVX2, FMA; processors since 2013), as Blood uses: without it every fused multiply-add is a slow call
    [ "$(uname -m)" = x86_64 ] && export RUSTFLAGS="-C target-cpu=x86-64-v3 ${RUSTFLAGS:-}"
    export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$PWD/rust/target}"
    (cd rust && cargo build --release --offline --locked)
    cp "$CARGO_TARGET_DIR/release/libkern.$ext" "lib/libkern_rust.$ext" ;;
  blood) cd blood && blood build kern --emit cdylib --opt 3 -o "../lib/libkern_blood.$ext" ;;
  *) echo "usage: build.sh rust|blood" >&2; exit 2 ;;
esac
