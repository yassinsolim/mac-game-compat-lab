# quake, the 2021 rerelease (kex engine). it has a direct3d 11 renderer and a vulkan renderer.
game_title="Quake (2021 rerelease)"
game_engine="KEX"
game_app=18161d3ef68e4166968036626d173f25
game_paths="d3d11-dxmt d3d11-dxvk d3d11-dxvk-moltenvk vulkan vulkan-moltenvk mapc-auto mapc-dxmt"
# stands still at the start of the first level, so every path draws the same view
game_args="+map e1m1"
game_facts="DirectX 11 Initialized|Vulkan Initialized|Adaptor Feature Level|Driver Version|Failed to initialize|Falling back"

game_setup() {
    renderer=d3d11
    game_expect="DirectX 11 Initialized"
    if [ "$api" = vulkan ]; then
        renderer=vulkan
        game_expect="Vulkan Initialized"
    fi
    saved="$WINEUSER/Saved Games/Nightdive Studios/Quake"
    mkdir -p "$saved"
    # the engine sets up video before it reads the command line, so these go in its config file.
    # the default config is left out on purpose: without it no key is bound, and with mouse look and
    # controllers off as well, someone typing or clicking in the window cannot move the view.
    cat > "$saved/kexengine.cfg" << EOF
seta v_windowed "1"
seta v_width "1280"
seta v_height "720"
seta v_vsync "0"
seta cl_engineFPS "1000"
seta g_showintromovie "0"
seta r_rhirenderfamily "$renderer"
seta m_yaw "0"
seta m_pitch "0"
seta in_nojoy "1"
EOF
    game_log="$saved/stdout.txt"
}
