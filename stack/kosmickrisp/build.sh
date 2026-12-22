#!/bin/sh
# build kosmickrisp (mesa's vulkan driver for metal) from source for x86_64, with the lab's patches on top.
# output: cache/stack/kosmickrisp-lab-x86_64, used by the runners with KK=lab.
# needs: brew install meson ninja llvm spirv-tools spirv-llvm-translator
# KEEP_TREE=1 builds the mesa checkout as it is (for working on a patch) instead of the pinned commit plus patches.
# to try a change against another mesa version: KK_TREE=<a mesa checkout, built as it is> KK_NAME=<name>.
# that gives cache/stack/kosmickrisp-<name>-x86_64, used with KK=<name>.
# KK_BUILDTYPE=debugoptimized keeps mesa's asserts and its shader validation in the driver.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
HERE="$ROOT/stack/kosmickrisp"
# the mesa checkout and build trees live outside the repo folder, so editors that index the folder skip them
BUILD="${KK_BUILD_DIR:-$HOME/Library/Caches/mac-game-compat-lab/build}"
MESA="${KK_TREE:-$BUILD/mesa}"
NAME="${KK_NAME:-lab}"
OUT="$ROOT/cache/stack/kosmickrisp-$NAME-x86_64"
# every name but lab gets build folders of its own
SUFFIX=
if [ "$NAME" != lab ]; then
    SUFFIX="-$NAME"
fi
if [ -n "${KK_TREE:-}" ] && [ "$NAME" = lab ]; then
    echo "KK_TREE needs a KK_NAME, the name lab is for the pinned commit plus the lab's patches" >&2
    exit 2
fi
# mesa main on 2026-11-28. the sikarugir 20261128 build is based on the same commit.
MESA_COMMIT=674c54fd70e3c9b969075da767601254f826a447
# 26.0 is the oldest macos kosmickrisp supports. a newer target breaks its @available checks on macos 26.
export MACOSX_DEPLOYMENT_TARGET=26.0

mkdir -p "$BUILD"
if [ ! -x "$BUILD/venv/bin/python" ]; then
    python3 -m venv "$BUILD/venv"
fi
if ! "$BUILD/venv/bin/python" -c 'import mako, packaging, yaml' 2> /dev/null; then
    "$BUILD/venv/bin/pip" install --quiet --disable-pip-version-check mako packaging pyyaml
fi
# mesa's build scripts run under the first python3 on PATH
export PATH="$BUILD/venv/bin:$PATH"

if [ -z "${KK_TREE:-}" ] && [ ! -d "$MESA/.git" ]; then
    mkdir -p "$MESA"
    git -C "$MESA" init -q
    git -C "$MESA" remote add origin https://github.com/Sikarugir-App/mesa-mirror.git
fi
# asked for by commit and not by folder: a download that failed leaves the folder behind
if [ -z "${KK_TREE:-}" ] && ! git -C "$MESA" cat-file -e "$MESA_COMMIT^{commit}" 2> /dev/null; then
    git -C "$MESA" fetch --quiet --depth 1 origin "$MESA_COMMIT"
    git -C "$MESA" checkout --quiet FETCH_HEAD
fi
if [ -n "${KK_TREE:-}" ]; then
    # someone else's checkout: nothing is checked out or applied, and its own commit is the base
    MESA_COMMIT=$(git -C "$MESA" rev-parse HEAD)
elif [ -z "${KEEP_TREE:-}" ]; then
    # a throwaway branch: the pinned commit plus the lab's patches. other branches are left alone.
    # git may refuse to work on patches when it does not know who is doing it, so it is told a name
    lab_git() { git -C "$MESA" -c user.name=lab -c user.email=lab@localhost "$@"; }
    # a patch that did not apply last time leaves git in the middle of it
    lab_git am --quit 2> /dev/null || true
    lab_git checkout --quiet --force -B lab-build "$MESA_COMMIT"
    for p in "$HERE"/patches/*.patch; do
        [ -f "$p" ] || continue
        echo "applying ${p##*/}"
        lab_git am --quiet "$p"
    done
fi

COMMON="-Dplatforms=macos -Dvulkan-drivers=kosmickrisp -Dgallium-drivers= -Dopengl=false -Dzstd=disabled"

# shader tools that run on this machine during the driver build
TOOLS="$BUILD/kk-tools$SUFFIX"
if [ ! -f "$TOOLS/build.ninja" ]; then
    # $COMMON is a list of options, so it is left unquoted on purpose
    LLVM_CONFIG=/opt/homebrew/opt/llvm/bin/llvm-config meson setup "$TOOLS" "$MESA" --buildtype=release \
        -Dinstall-mesa-clc=true -Dinstall-precomp-compiler=true $COMMON
fi
meson compile -C "$TOOLS" mesa_clc vtn_bindgen2 kk_clc

TARGET="$BUILD/kk-x86_64$SUFFIX"
export PATH="$TOOLS/src/compiler/clc:$TOOLS/src/compiler/spirv:$TOOLS/src/kosmickrisp/clc:$PATH"
if [ ! -f "$TARGET/build.ninja" ]; then
    meson setup "$TARGET" "$MESA" --buildtype="${KK_BUILDTYPE:-release}" --cross-file "$HERE/cross-x86_64.ini" \
        --prefer-static -Dmesa-clc=system -Dprecomp-compiler=system -Dspirv-tools=disabled $COMMON
fi
meson compile -C "$TARGET" vulkan_kosmickrisp kosmickrisp_mesa_icd

mkdir -p "$OUT"
cp "$TARGET/src/kosmickrisp/vulkan/libvulkan_kosmickrisp.dylib" "$OUT/"
sed 's|"library_path": *"[^"]*"|"library_path": "./libvulkan_kosmickrisp.dylib"|' \
    "$TARGET/src/kosmickrisp/vulkan/kosmickrisp_mesa_icd.x86_64.json" > "$OUT/kosmickrisp_mesa_icd.json"
echo "$MESA_COMMIT" > "$OUT/mesa-commit.txt"
# one line per change on top of the pinned commit, the runners count them
git -C "$MESA" log --reverse --format=%s "$MESA_COMMIT..HEAD" > "$OUT/patches.txt"
if [ -n "$(git -C "$MESA" status --porcelain)" ]; then
    echo "uncommitted changes" >> "$OUT/patches.txt"
fi
echo "driver is in $OUT"
