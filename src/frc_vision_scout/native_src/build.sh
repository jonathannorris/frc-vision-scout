#!/bin/sh
# Builds the kernels of frc_vision_scout/native.py into native_src/lib (experiment 106).
#   build.sh          for this machine; needs Blood 0.0.20 (blood-lang.org) on PATH, on Linux also Clang 16 or newer
#   build.sh linux    the x86-64 Linux library, also from a Mac; needs besides Blood llvm-ar and ld.lld (LLVM_BIN: their
#                     folder). It runs with glibc 2.34 or newer on processors since 2013 (AVX2), without Blood or Clang there.
# Everything it writes stays below this folder.
set -eu
cd "$(dirname "$0")"
mkdir -p lib
lib="$PWD/lib"
cd blood
if [ "${1:-}" != linux ]; then
  case "$(uname -s)" in Darwin) ext=dylib ;; *) ext=so ;; esac
  exec blood build kern --emit cdylib --opt 3 -o "$lib/libkern_blood.$ext"
fi
bin="${LLVM_BIN:?the folder of llvm-ar and ld.lld}"
tmp=$(mktemp -d "$lib/tmp.XXXXXX")
trap 'rm -rf "${tmp:?}"' EXIT
BLOOD_LLVM_BIN="$bin" blood build kern --emit staticlib --opt 3 --target x86_64-unknown-linux-gnu -o "$tmp/libkern.a"
# empty stand-ins for the C library: they only put its name into the file, the real one is found when it is loaded
printf '' | "${CC:-clang}" --target=x86_64-linux-gnu -c -x assembler - -o "$tmp/empty.o"
for so in libm.so.6 libc.so.6; do "$bin/ld.lld" -shared -soname "$so" "$tmp/empty.o" -o "$tmp/$so"; done
"$bin/ld.lld" -shared --gc-sections -z relro -z now -soname libkern_blood.so --no-as-needed --whole-archive "$tmp/libkern.a" --no-whole-archive \
  "$tmp/libm.so.6" "$tmp/libc.so.6" -o "$lib/libkern_blood.so"
