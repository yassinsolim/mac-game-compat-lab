# inside (playdead), unity 5.6. direct3d 11 only.
game_title="INSIDE"
game_engine="Unity 5.6.6"
game_app=Marigold
game_paths="d3d11-dxmt d3d11-dxvk d3d11-dxvk-moltenvk mapc-auto mapc-dxmt"
game_args="-force-d3d11"
game_seconds=45
# enter starts the game from the title screen (sent twice, the title takes a while to accept it),
# then walk right into the forest
game_keys="14:enter 20:enter 26:right:6000"
game_facts="Direct3D 11|Renderer:|VRAM:"
game_expect="Direct3D 11"

game_setup() {
    # unity keeps window settings in the registry. without the first value the game treats this as its first
    # start and goes full screen at the size of the desktop.
    # left alone, the game syncs to every fourth refresh, 30 fps on a 120 hz display. given 0 it settles on
    # every refresh, which leaves room to see a difference between paths.
    reg_import << 'EOF'
REGEDIT4

[HKEY_CURRENT_USER\Software\Playdead\INSIDE]
"Screen Initialized_h1571829541"=dword:00000001
"Screenmanager Is Fullscreen mode_h3981298716"=dword:00000000
"Screenmanager Resolution Width_h182942802"=dword:00000500
"Screenmanager Resolution Height_h2627697771"=dword:000002d0
"Vsync Count_h3365604887"=dword:00000000
EOF
    # INSIDE_CPU_SKINNING=1 turns unity's gpu skinning off in the clone's player settings (one byte),
    # to see what a path draws when the game does not use direct3d stream output
    if [ -n "${INSIDE_CPU_SKINNING:-}" ]; then
        python3 - "$GAME/INSIDE_Data/globalgamemanagers" << 'EOF'
import sys

path = sys.argv[1]
data = bytearray(open(path, "rb").read())
# the flag is the first byte after the mac app store category (25 letters, padded to 28) in the player settings
at = data.find(b"public.app-category.games\0\0\0") + 28
if at < 28 or data[at] != 1:
    sys.exit("inside: the player settings do not look as expected, nothing patched")
data[at] = 0
open(path, "wb").write(data)
EOF
        game_notes="unity gpu skinning turned off in the clone"
    fi
}
