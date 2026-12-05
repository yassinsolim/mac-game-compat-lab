#!/bin/sh
# run the godot probe through one graphics path.
# writes results/<machine>/godot-smoke/<variant>.json and .log
# usage: run.sh <variant>, or run.sh list
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
. "$ROOT/lib/wine-env.sh"
PROJECT="$ROOT/titles/godot-smoke/project"
WINE_TREE=wine-devel-11.21
VULKAN_DRIVER=none
GODOT_WIN="$STACK/godot-4.5-win64/Godot_v4.5-stable_win64.exe"
GODOT_MAC="$STACK/godot-4.5-macos/Godot.app/Contents/MacOS/Godot"
SIKARUGIR_TREE=wine-sikarugir-11.0_1
VARIANTS="native-metal wine-vulkan-moltenvk wine-vulkan-kosmickrisp wine-d3d12-vkd3d wine-d3d12-vkd3dproton wine-angle-wined3d wine-angle-dxvk wine-angle-dxvkupstream wine-angle-dxmt wine-opengl sikarugir-vulkan-kosmickrisp sikarugir-d3d12-vkd3d sikarugir-angle-dxvk sikarugir-angle-dxvk-mshlsl sikarugir-angle-dxmt sikarugir-angle-dxmt-mshlsl sikarugir-opengl"

VARIANT=${1:-list}
if [ "$VARIANT" = list ]; then
    echo "$VARIANTS" | tr ' ' '\n'
    exit 0
fi

driver=vulkan
method=forward_plus
icd=
dlls=
overrides=
# hlsl=ms puts microsoft's d3dcompiler_47 next to the exe, like most games do
hlsl=
case "$VARIANT" in
    *-mshlsl) hlsl=ms ;;
esac
case "${VARIANT%-mshlsl}" in
    native-metal) driver=metal ;;
    wine-vulkan-moltenvk) icd=moltenvk ;;
    wine-vulkan-kosmickrisp) icd=kosmickrisp ;;
    wine-d3d12-vkd3d) driver=d3d12; icd=kosmickrisp ;;
    wine-d3d12-vkd3dproton)
        driver=d3d12; icd=kosmickrisp
        dlls="$STACK/vkd3d-proton-3.1/vkd3d-proton-3.1/x64"
        overrides="d3d12,d3d12core=n,b" ;;
    wine-angle-wined3d) driver=opengl3_angle; method=gl_compatibility ;;
    wine-angle-dxvk)
        driver=opengl3_angle; method=gl_compatibility; icd=kosmickrisp
        dlls="$STACK/dxvk-3.2-sikarugir/dxvk-v3.2/x64"
        overrides="d3d11,dxgi,d3d10core=n,b" ;;
    wine-angle-dxvkupstream)
        driver=opengl3_angle; method=gl_compatibility; icd=kosmickrisp
        dlls="$STACK/dxvk-3.2-upstream/dxvk-3.2/x64"
        overrides="d3d11,dxgi,d3d10core=n,b" ;;
    wine-angle-dxmt)
        driver=opengl3_angle; method=gl_compatibility
        WINE_TREE=wine-devel-11.21-dxmt-0.80 ;;
    wine-opengl) driver=opengl3; method=gl_compatibility ;;
    sikarugir-vulkan-kosmickrisp) icd=kosmickrisp; WINE_TREE=$SIKARUGIR_TREE ;;
    sikarugir-d3d12-vkd3d) driver=d3d12; icd=kosmickrisp; WINE_TREE=$SIKARUGIR_TREE ;;
    sikarugir-angle-dxvk)
        driver=opengl3_angle; method=gl_compatibility; icd=kosmickrisp
        WINE_TREE=$SIKARUGIR_TREE
        dlls="$STACK/dxvk-3.2-sikarugir/dxvk-v3.2/x64"
        overrides="d3d11,dxgi,d3d10core=n,b" ;;
    sikarugir-angle-dxmt)
        driver=opengl3_angle; method=gl_compatibility
        WINE_TREE=$SIKARUGIR_TREE-dxmt-0.80 ;;
    sikarugir-opengl) driver=opengl3; method=gl_compatibility; WINE_TREE=$SIKARUGIR_TREE ;;
    *) echo "unknown variant $VARIANT. try: run.sh list" >&2; exit 2 ;;
esac

MACHINE=$(sysctl -n hw.model)
OUT="$ROOT/results/$MACHINE/godot-smoke"
if [ "${VARIANT#native-}" != "$VARIANT" ]; then
    WINE_TREE=none
else
    lab_wine_env "$WINE_TREE" "$icd"
fi
NAME="$VARIANT$RESULT_TAG"
RUN="$ROOT/cache/run/$NAME"
LOG="$OUT/$NAME.log"
mkdir -p "$OUT"
rm -rf "$RUN"
mkdir -p "$RUN"
# fresh copy per run, so no variant inherits another one's shader cache
cp -R "$PROJECT" "$RUN/project"

if [ "$WINE_TREE" = none ]; then
    set -- "$GODOT_MAC" --log-file "$RUN/godot.log"
else
    export WINEDLLOVERRIDES="mscoree,mshtml=;$overrides"
    lab_wine_prefix "$OUT/prefix-$WINE_TREE.log"
    # the exe sits next to the layer dlls so wine loads them as native
    cp -c "$GODOT_WIN" "$RUN/godot.exe"
    if [ -n "$dlls" ]; then
        cp "$dlls"/*.dll "$RUN/"
    fi
    if [ "$hlsl" = ms ]; then
        cp "$STACK/ms-d3dcompiler-47/d3dcompiler_47.dll" "$RUN/"
        export WINEDLLOVERRIDES="$WINEDLLOVERRIDES;d3dcompiler_47=n,b"
    fi
    set -- "$WINEROOT/bin/wine" "$RUN/godot.exe" --log-file "Z:$RUN/godot.log"
fi

cd "$RUN/project"
"$@" --rendering-driver "$driver" --rendering-method "$method" --audio-driver Dummy > "$LOG" 2>&1 &
pid=$!
waited=0
state=done
while kill -0 "$pid" 2>/dev/null; do
    if [ "$waited" -ge "${LIMIT:-120}" ]; then
        state=timeout
        if [ -n "${WINEPREFIX:-}" ]; then
            "$WINEROOT/bin/wineserver" -k || true
        fi
        kill "$pid" 2>/dev/null || true
        break
    fi
    sleep 1
    waited=$((waited + 1))
done
code=0
wait "$pid" || code=$?
# a windows gui exe does not always reach the terminal, so fall back to godot's own log
if ! grep -q SMOKE_ "$LOG" && [ -f "$RUN/godot.log" ]; then
    cat "$RUN/godot.log" >> "$LOG"
fi

python3 - "$NAME" "$driver" "$state" "$code" "$LOG" "$OUT/$NAME.json" "$WINE_TREE" "$VULKAN_DRIVER" << 'EOF'
import json, sys

variant, want, state, code, log, out, wine, vulkan = sys.argv[1:]
probe = None
tail = []
for line in open(log, errors="replace"):
    line = line.rstrip()
    if line.startswith("SMOKE_DONE "):
        probe = json.loads(line[len("SMOKE_DONE "):])
    elif line:
        tail.append(line)
if state == "timeout":
    verdict = "timeout"
elif probe is None:
    verdict = "fail"
elif probe["driver"] != want:
    verdict = "fallback"
else:
    verdict = "pass"
result = {"variant": variant, "verdict": verdict, "exit": int(code), "wine": wine, "vulkan_driver": vulkan,
          "requested_driver": want, "probe": probe}
if verdict != "pass":
    result["log_tail"] = tail[-12:]
with open(out, "w") as f:
    json.dump(result, f, indent=2)
    f.write("\n")
note = "" if probe is None else "p50 %.3f ms, %s, %s" % (probe["p50_ms"], probe["adapter"], probe["api_version"])
print(variant, verdict, note)
EOF
