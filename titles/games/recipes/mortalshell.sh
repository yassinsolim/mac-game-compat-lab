# mortal shell (cold symmetry), unreal engine 4.25. direct3d 11, and direct3d 12 with -dx12.
game_title="Mortal Shell"
game_engine="Unreal 4.25"
game_app=0055e45ce7654c55aade646467349e83
game_paths="d3d11-dxmt d3d11-dxvk d3d12-vkd3d mapc-auto mapc-dxmt"
# the exe the store starts is a small launcher that wants to install redistributables first
game_exe="Dungeonhaven/Binaries/Win64/Dungeonhaven-Win64-Shipping.exe"
game_seconds=60
# a first start asks for the language, the brightness and a few game settings. then the main menu, where
# new game is the selected entry, and the save slots. space confirms everywhere, enter does nothing.
# after the last one the game loads and shows one line of text before the first area fades in.
# a slow path takes longer to load, so the run waits for that line: the character then lies on the ground,
# gets up within twenty seconds and stands in the first area, at the same time on every path.
game_menu="Set the game language=space
Adjust the brightness=space
Game Settings=space
NEW GAME=space
Empty Save Slot=space
Beyond the grip="
# the quality the run ended with, read from the game's settings file
game_facts='^sg\.|^LastGPUBenchmarkResult'

game_setup() {
    game_args="-windowed -ResX=1280 -ResY=720 -nosplash -dx11"
    if [ "$api" = d3d12 ]; then
        game_args="-windowed -ResX=1280 -ResY=720 -nosplash -dx12"
    fi
    # on its first start the game goes to exclusive full screen and switches the display mode.
    # the switches above do not stop that, its settings file does.
    saved="$WINEUSER/Documents/My Games/MortalShell/Dungeonhaven/Saved/Config/WindowsNoEditor"
    game_log="$saved/GameUserSettings.ini"
    mkdir -p "$saved"
    cat > "$saved/GameUserSettings.ini" << 'EOF'
[/Script/Engine.GameUserSettings]
bUseVSync=False
ResolutionSizeX=1280
ResolutionSizeY=720
LastUserConfirmedResolutionSizeX=1280
LastUserConfirmedResolutionSizeY=720
FullscreenMode=2
LastConfirmedFullscreenMode=2
PreferredFullscreenMode=2
EOF
    # a first start also times the gpu and picks the quality from the score. the score depends on the path:
    # 24 on vkd3d, 40 to 46 on dxvk with the stock driver, 78 to 91 on dxmt, 105 to 110 on dxvk with the lab
    # driver. unpinned runs got medium at 71% resolution (score 40), high at 87% (dxmt) and a mix of high and
    # epic (score 105). so the thresholds are replaced: any score gives high, which is what dxmt got on its
    # own every time. the facts of a run must then show a resolution quality of 87.
    {
        echo "[ScalabilitySettings]"
        for group in ResolutionQuality ViewDistanceQuality AntiAliasingQuality ShadowQuality PostProcessQuality \
            TextureQuality EffectsQuality FoliageQuality ShadingQuality; do
            echo "PerfIndexThresholds_$group=\"GPU 0 0 1000000\""
        done
    } > "$saved/Scalability.ini"
}
