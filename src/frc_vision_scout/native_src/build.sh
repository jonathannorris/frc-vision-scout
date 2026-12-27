#!/bin/sh
# Builds the kernels of frc_vision_scout/native.py into native_src/lib (experiment 106).
#   build.sh          for this machine; needs Blood 0.0.24 (blood-lang.org) on PATH, on Linux also Clang 16 or newer
#   build.sh linux    the x86-64 Linux library, also from a Mac; needs besides Blood llvm-ar and ld.lld (LLVM_BIN: their
#                     folder). It runs with glibc 2.34 or newer on processors since 2013 (AVX2), without Blood or Clang there.
# Both libraries are in git, so that every copy of the code has them: after a change of the sources build both and commit them.
# Blood keeps a cache of a few hundred MB in ~/.cache/blood; BLOOD_CACHE_DIR puts it elsewhere (Blood refuses a folder inside the checkout).
set -eu
cd "$(dirname "$0")"
mkdir -p lib
lib="$PWD/lib"
cd blood
# The language still changes from release to release: exactly this compiler, from an archive with one of these checksums (macOS
# arm64, Linux x86-64, Linux arm64; github.com/anomalyco/blood/releases v0.0.24). Another one: change this, run tests/test_native.py.
version='blood 0.0.24 ('
archives='092cfc0b1a1b47b59e237d0ccf419a0c39ccc57e2f88b348fea947490574fac7
e17a873659d8efbc8b772a50fdfda5d4caa34918f03d69b7bbc519028aceda94
668b100fa33ad18a6ecd06977bf758c0c24eccdcdf2ea8f813d37d83c7f483d9'
case "$(blood --version)" in "$version"*) ;; *) echo "build.sh wants $version...), not $(blood --version)" >&2; exit 3 ;; esac
home=$(dirname "$(command -v blood)")
from=$(cat "$home/.archive-sha256" "$home/../default/.archive-sha256" 2>/dev/null | head -n 1)
[ -n "$from" ] && echo "$archives" | grep -qx "$from" || { echo "build.sh: this Blood is not from a known archive ($from)" >&2; exit 3; }
if command -v sha256sum >/dev/null; then sum=sha256sum; else sum="shasum -a 256"; fi
mark() { LC_ALL=C; export LC_ALL; cat ./*.blood | $sum > "$lib/$1.sources"; }      # native.py refuses a library of other sources
if [ "${1:-}" != linux ]; then
  case "$(uname -s)" in Darwin) ext=dylib ;; *) ext=so ;; esac
  blood build kern --emit cdylib --opt 3 -o "$lib/libkern_blood.$ext"
  mark "libkern_blood.$ext"
  exit
fi
bin="${LLVM_BIN:?the folder of llvm-ar and ld.lld}"
tmp=$(mktemp -d "$lib/tmp.XXXXXX")
trap 'rm -rf "${tmp:?}"' EXIT
BLOOD_LLVM_BIN="$bin" blood build kern --emit staticlib --opt 3 --target x86_64-unknown-linux-gnu -o "$tmp/libkern.a"
# Two functions that glibc keeps out of its shared library, as its own static part has them, and empty stand-ins for the
# library: they only put its name into the file; the real one is found when it is loaded.
cat > "$tmp/glibc.s" <<'ASM'
.text
.globl atexit, pthread_atfork
.hidden atexit, pthread_atfork
atexit:
    xorl %esi, %esi
    leaq dso(%rip), %rdx
    jmp __cxa_atexit@PLT
pthread_atfork:
    leaq dso(%rip), %rcx
    jmp __register_atfork@PLT
.data
.balign 8
dso: .quad dso
.section .note.GNU-stack,"",@progbits
ASM
"${CC:-clang}" --target=x86_64-linux-gnu -c -x assembler "$tmp/glibc.s" -o "$tmp/glibc.o"
printf '' | "${CC:-clang}" --target=x86_64-linux-gnu -c -x assembler - -o "$tmp/empty.o"
for so in libm.so.6 libc.so.6; do "$bin/ld.lld" -shared -soname "$so" "$tmp/empty.o" -o "$tmp/$so"; done
"$bin/ld.lld" -shared --gc-sections -z relro -z now -soname libkern_blood.so --no-as-needed --whole-archive "$tmp/libkern.a" --no-whole-archive \
  "$tmp/glibc.o" "$tmp/libm.so.6" "$tmp/libc.so.6" -o "$lib/libkern_blood.so"
mark libkern_blood.so
