#!/bin/sh
# run a packaged unreal engine build through one graphics path.
# writes results/<machine>/unreal-blocks/<variant>.json and .log
# usage: run.sh <variant>, or run.sh list. variant = <ue4|ue5>-<path>
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
. "$ROOT/lib/wine-env.sh"
TITLES="$ROOT/cache/titles"
SIKARUGIR_TREE=wine-sikarugir-11.0_1
# neither build was packaged with unreal's vulkan renderer, so there is no vulkan path here
PATHS="d3d11-dxmt d3d11-dxvk d3d12-vkd3d d3d12-vkd3d-moltenvk d3d12-vkd3dproton"
# frames the engine's csv profiler records before it quits. the first half is treated as warmup.
FRAMES=${FRAMES:-1200}

VARIANT=${1:-list}
if [ "$VARIANT" = list ]; then
    for g in ue4 ue5; do
        for p in $PATHS; do
            echo "$g-$p"
        done
    done
    exit 0
fi

case "$VARIANT" in
    ue4-*) title="$TITLES/ue4-blocks/Blocks/WindowsNoEditor" ;;
    ue5-*) title="$TITLES/ue5-blocks/Windows" ;;
    *) echo "unknown variant $VARIANT. try: run.sh list" >&2; exit 2 ;;
esac

tree=$SIKARUGIR_TREE
icd=
dlls=
overrides=
case "${VARIANT#ue?-}" in
    d3d11-dxmt) rhi=dx11; tree=$SIKARUGIR_TREE-dxmt-0.80 ;;
    d3d11-dxvk)
        rhi=dx11; icd=kosmickrisp
        dlls="$STACK/dxvk-3.2-sikarugir/dxvk-v3.2/x64"
        overrides="d3d11,dxgi,d3d10core=n,b" ;;
    d3d12-vkd3d) rhi=dx12; icd=kosmickrisp ;;
    d3d12-vkd3d-moltenvk) rhi=dx12; icd=moltenvk ;;
    d3d12-vkd3dproton)
        rhi=dx12; icd=kosmickrisp
        dlls="$STACK/vkd3d-proton-3.1/vkd3d-proton-3.1/x64"
        overrides="d3d12,d3d12core=n,b" ;;
    *) echo "unknown variant $VARIANT. try: run.sh list" >&2; exit 2 ;;
esac
LIMIT=${LIMIT:-240}
lab_number LIMIT "$LIMIT"
lab_number FRAMES "$FRAMES"

MACHINE=$(sysctl -n hw.model)
OUT="$ROOT/results/$MACHINE/unreal-blocks"
lab_wine_env "$tree" "$icd"
NAME="$VARIANT$RESULT_TAG"
RUN="$ROOT/cache/run/unreal-$NAME"
LOG="$OUT/$NAME.log"
mkdir -p "$OUT"
rm -rf "$RUN"
mkdir -p "$RUN"
# apfs clone of the whole game, so every run starts clean and keeps its own Saved folder
cp -Rc "$title" "$RUN/game"
BIN="$RUN/game/Blocks/Binaries/Win64"

export WINEDLLOVERRIDES="mscoree,mshtml=;$overrides"
lab_wine_prefix "$OUT/prefix-$WINE_TREE.log"
if [ -n "$dlls" ]; then
    cp "$dlls"/*.dll "$BIN/"
fi
# without a sim mode airsim opens a "car or quadrotor?" dialog and waits for a click
mkdir -p "$WINEPREFIX/drive_c/users/$(id -un)/Documents/AirSim"
echo '{"SettingsVersion": 2.0, "SimMode": "ComputerVision"}' > "$WINEPREFIX/drive_c/users/$(id -un)/Documents/AirSim/settings.json"

cd "$BIN"
# the outer Blocks.exe is only a launcher that wants to install redistributables, so start the real one.
# Shot makes the engine save one screenshot of its own back buffer early in the run.
"$WINEROOT/bin/wine" Blocks.exe Blocks "-$rhi" -windowed -ResX=1280 -ResY=720 -nosound -nosplash -unattended \
    -novsync "-csvCaptureFrames=$FRAMES" -csvExitOnCompletion -ExecCmds=Shot "-abslog=Z:$RUN/ue.log" > "$LOG" 2>&1 &
pid=$!
waited=0
state=done
trap 'trap "" INT TERM HUP; lab_stop "$pid"; exit 130' INT TERM HUP
while kill -0 "$pid" 2>/dev/null; do
    # 4.27 ignores -csvExitOnCompletion, so stop the game once the capture is on disk.
    # without its zero bytes a utf-16 log can be searched like any other.
    if [ -f "$RUN/ue.log" ] && LC_ALL=C tr -d '\000' < "$RUN/ue.log" | grep -a -q "CSV finalize time"; then
        sleep 2
        lab_stop "$pid"
        break
    fi
    if [ "$waited" -ge "$LIMIT" ]; then
        state=timeout
        lab_stop "$pid"
        break
    fi
    sleep 1
    waited=$((waited + 1))
done
code=0
wait "$pid" || code=$?
trap - INT TERM HUP
"$WINEROOT/bin/wineserver" -w || true
rm -f "$OUT/$NAME.ue.log"
if [ -f "$RUN/ue.log" ]; then
    cp "$RUN/ue.log" "$OUT/$NAME.ue.log"
fi
csv=$(find "$RUN/game" -path "*Profiling/CSV/*.csv" | head -1)
shot=$(find "$RUN/game" -path "*Saved/Screenshots/*.png" | head -1)
rm -f "$OUT/$NAME.jpg"
if [ -n "$shot" ]; then
    sips -s format jpeg -s formatOptions 70 -Z 960 "$shot" --out "$OUT/$NAME.jpg" > /dev/null 2>&1 || true
fi

python3 "$ROOT/titles/unreal-blocks/report.py" "$NAME" "$rhi" "$state" "$code" "$waited" "$WINE_TREE" "$VULKAN_DRIVER" \
    "$LOG" "$RUN/ue.log" "$csv" "$FRAMES" "$OUT/$NAME.json"
