#!/bin/sh
# download the unreal test builds into cache/titles. safe to re-run.
# both are the "Blocks" level from the airsim simulators: small, free, and packaged like a game.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
UNPACK_BASE="$ROOT/cache/titles"
. "$ROOT/lib/fetch.sh"

# unreal engine 4.27, development build, d3d11 and d3d12 (sm5 shaders only).
# github has no digest for this old asset, the hash is from my own download on 2026-12-02.
get 47c526a5f0acff42c211d2479b9de9f10286a8162678ef19adc09040a23ca1db \
    https://github.com/microsoft/AirSim/releases/download/v1.8.1-windows/Blocks.zip \
    airsim-1.8.1-windows-Blocks.zip
unpack airsim-1.8.1-windows-Blocks.zip ue4-blocks

# unreal engine 5.8.2
get aadd8c82af9f33f3726bf694e69d7ae11f8f664e91f2a8fcbdacb69e3f1461ae \
    https://github.com/Cosys-Lab/Cosys-AirSim/releases/download/5.8-v3.5.0/Blocks_packaged_Windows_58_350.zip
unpack Blocks_packaged_Windows_58_350.zip ue5-blocks

echo "titles are in $UNPACK_BASE"
