#!/bin/sh
# download the pinned stack into cache/ and refuse a hash mismatch. safe to re-run.
# hashes are the sha256 digests github reported for each release asset on 2026-12-02, unless a comment says otherwise.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
STACK="$ROOT/cache/stack"
UNPACK_BASE="$STACK"
. "$ROOT/lib/fetch.sh"

link_root() {
    # link_root <wine tree> <dir inside it that holds bin/ and lib/>
    if [ ! -e "$STACK/$1/root" ]; then
        ln -s "$2" "$STACK/$1/root"
    fi
}

dxmt_tree() {
    # dxmt_tree <wine tree>: apfs clone of the tree with dxmt as the builtin d3d10/d3d11, so it costs no space
    t="$STACK/$1-dxmt-0.80"
    if [ -d "$t" ]; then
        return 0
    fi
    rm -rf "$t.tmp"
    cp -Rc "$STACK/$1" "$t.tmp"
    w="$t.tmp/root/lib/wine"
    cp "$STACK/dxmt-0.80/v0.80/x86_64-unix/winemetal.so" "$w/x86_64-unix/"
    cp "$STACK"/dxmt-0.80/v0.80/x86_64-windows/*.dll "$w/x86_64-windows/"
    cp "$STACK"/dxmt-0.80/v0.80/i386-windows/*.dll "$w/i386-windows/"
    mv "$t.tmp" "$t"
}

# wine, upstream development branch, x86_64 (runs under rosetta 2)
get 9909b486657e10ab66c7279371ae1f990345b596b3b1b3a0cf21f28af24fa0ce \
    https://github.com/Gcenx/macOS_Wine_builds/releases/download/11.21/wine-devel-11.21-macos-x64.tar.xz
unpack wine-devel-11.21-macos-x64.tar.xz wine-devel-11.21
link_root wine-devel-11.21 "Wine Devel.app/Contents/Resources/wine"

# wine 11.0 with the sikarugir patches. unlike upstream it exports what dxmt needs from winemac.drv.
# it ships no vulkan loader or freetype, the runner borrows those from the tree above.
get 67e29fb3d74f363af39c69ba11f9b13a79812c5db07cf4748672658e4a200a0e \
    https://github.com/Sikarugir-App/Engines/releases/download/v1.0/WS12WineSikarugir11.0_1.tar.xz
unpack WS12WineSikarugir11.0_1.tar.xz wine-sikarugir-11.0_1
link_root wine-sikarugir-11.0_1 wswine.bundle

# kosmickrisp (mesa vulkan on metal 4), x86_64 build so the rosetta wine process can load it.
# 20261128 was built with minos 27.2 and crashes on macos 26. 20261128_1 is its rebuild for 26.0,
# with the hash github reported on 2026-12-05. 20261102 stays the default.
get e58a6defe95de16072c59cc0dbbd6776d6799bb44e24f1c6a7d6b51c0ea29802 \
    https://github.com/Sikarugir-App/mesa-kosmickrisp/releases/download/20261128/kosmickrisp-x86_64.zip \
    kosmickrisp-20261128-x86_64.zip
unpack kosmickrisp-20261128-x86_64.zip kosmickrisp-20261128-x86_64
get 9b9243d2ddbb1ad33604123cf83ea0470efd2febbfa0c3ee2c8157f9d2a6ba72 \
    https://github.com/Sikarugir-App/mesa-kosmickrisp/releases/download/20261128_1/kosmickrisp-x86_64.zip \
    kosmickrisp-20261128_1-x86_64.zip
unpack kosmickrisp-20261128_1-x86_64.zip kosmickrisp-20261128_1-x86_64
get 535aef591214c262531e69cc13feefc335086a3ff2c498a8e9eed18cefc4d035 \
    https://github.com/Sikarugir-App/mesa-kosmickrisp/releases/download/20261102/kosmickrisp-x86_64.zip \
    kosmickrisp-20261102-x86_64.zip
unpack kosmickrisp-20261102-x86_64.zip kosmickrisp-20261102-x86_64

# shim that lets the 20261128 build run on macos 26, see the comment in the source
mkdir -p "$STACK/shims"
if [ ! -f "$STACK/shims/kk-minlod.dylib" ] || [ "$ROOT/stack/shims/kk-minlod.c" -nt "$STACK/shims/kk-minlod.dylib" ]; then
    clang -arch x86_64 -arch arm64 -mmacosx-version-min=14.0 -O1 -dynamiclib -framework Metal -lobjc \
        -o "$STACK/shims/kk-minlod.dylib" "$ROOT/stack/shims/kk-minlod.c"
fi

# dxvk 3.2 with the macos patches (d3d8 to d3d11 on vulkan)
get 9ca5443315ccb6092bd15946db72b27c1df75a05abe2ec07582eff5ecb7f22c5 \
    https://github.com/Sikarugir-App/dxvk/releases/download/v3.2/dxvk-v3.2.tar.gz
unpack dxvk-v3.2.tar.gz dxvk-3.2-sikarugir

# dxvk 3.2 as upstream ships it, to see what still needs the fork
get 17449ed21602377971289eb2984750699825ac1bac3bbfa2426b2bba0f355692 \
    https://github.com/doitsujin/dxvk/releases/download/v3.2/dxvk-3.2.tar.gz
unpack dxvk-3.2.tar.gz dxvk-3.2-upstream

# vkd3d-proton 3.1 as upstream ships it (d3d12 on vulkan)
get b85ea8219b71093a3924913dd7aae6172333dc0c069983ed510816d67f02120b \
    https://github.com/HansKristian-Work/vkd3d-proton/releases/download/v3.1/vkd3d-proton-3.1.tar.zst
unpack vkd3d-proton-3.1.tar.zst vkd3d-proton-3.1

# dxmt 0.80 (d3d10 and d3d11 straight to metal)
get 8f260e36b5739e68f3bad613381441385c4dc7b85b78ba8de653d5a6a264529d \
    https://github.com/3Shain/dxmt/releases/download/v0.80/dxmt-v0.80-builtin.tar.gz
unpack dxmt-v0.80-builtin.tar.gz dxmt-0.80
dxmt_tree wine-devel-11.21
dxmt_tree wine-sikarugir-11.0_1

# mapc's two engines, the way its app downloads them. addresses and hashes are from
# https://mapc.games/engine-manifest.json on 2026-12-04. 1.0.1 is wine staging with dxvk on moltenvk,
# 2.0.2 is wine built from codeweavers' source with dxmt.
get f46ead65cb2ed6a381c8093c60312365cafe42e9f84ec280647821516ca9517b \
    https://github.com/abduzeedo/mapc-site/releases/download/engine-1.0.1/mapc-engine-1.0.1.tar.xz
unpack mapc-engine-1.0.1.tar.xz mapc/Engines/1.0.1
get e04aa8531d6e29a62f9420686fb7911373750ceef797022a7f09f9b485a7463f \
    https://github.com/abduzeedo/mapc-site/releases/download/engine-2.0.2/mapc-engine-2.0.2.tar.xz
unpack mapc-engine-2.0.2.tar.xz mapc/Engines/2.0.2

# mapc's open command line tool starts a program the way the app does. built from source, needs swift.
# the checkout lives outside the repo folder like the mesa one.
MAPC_COMMIT=dde8eaa33f83d3e2925ea030253cae1e8993632f
MAPC_SRC="${KK_BUILD_DIR:-$HOME/Library/Caches/mac-game-compat-lab/build}/mapc-engine"
if [ ! -x "$ROOT/cache/tools/mapc" ]; then
    if [ ! -d "$MAPC_SRC/.git" ]; then
        mkdir -p "$MAPC_SRC"
        git -C "$MAPC_SRC" init -q
        git -C "$MAPC_SRC" remote add origin https://github.com/abduzeedo/mapc-engine.git
    fi
    git -C "$MAPC_SRC" fetch --quiet --depth 1 origin "$MAPC_COMMIT"
    git -C "$MAPC_SRC" checkout --quiet FETCH_HEAD
    swift build --package-path "$MAPC_SRC" -c release --product mapc
    mkdir -p "$ROOT/cache/tools"
    cp "$MAPC_SRC/.build/release/mapc" "$ROOT/cache/tools/mapc"
fi

# microsoft's d3dcompiler_47 (x64) out of the windows sdk installer, the same source winetricks uses.
# most games ship this dll next to their exe. wine 11.0's builtin hlsl compiler cannot build angle's shaders.
# this hash is from my own download on 2026-12-02, microsoft does not publish one.
get f736e161547095bb8d98c636b85fdfeb4070fefeee3c3745db3ce88f6eb1d9de \
    https://download.microsoft.com/download/B/0/C/B0C80BA3-8AD6-4958-810B-6882485230B5/standalonesdk/Installers/61d57a7a82309cd161a854a6f4619e52.cab \
    windows-sdk-d3dcompiler-x64.cab
unpack windows-sdk-d3dcompiler-x64.cab ms-d3dcompiler-47
if [ ! -f "$STACK/ms-d3dcompiler-47/d3dcompiler_47.dll" ]; then
    cp "$STACK/ms-d3dcompiler-47/fil3585cb2ea5db13cc0838f8d06b5c9679" "$STACK/ms-d3dcompiler-47/d3dcompiler_47.dll"
fi

# godot 4.5 editors: windows build is the test subject, macos build is the native control
get 303206071cb8be502cfa5b1e2b37b848c280347c03f78dcc2eb8a630857f7d10 \
    https://github.com/godotengine/godot/releases/download/4.5-stable/Godot_v4.5-stable_win64.exe.zip
unpack Godot_v4.5-stable_win64.exe.zip godot-4.5-win64
get abb7cabe99fead0bd63ce03bd8c611734b2941f9b90051e8e3b5c6691527954d \
    https://github.com/godotengine/godot/releases/download/4.5-stable/Godot_v4.5-stable_macos.universal.zip
unpack Godot_v4.5-stable_macos.universal.zip godot-4.5-macos

echo "stack is in $STACK"
