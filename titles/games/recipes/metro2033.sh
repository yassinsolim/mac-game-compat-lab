# metro 2033 redux (4a games), 4a engine. the build on the epic store has direct3d 11 and direct3d 12.
# does not get into its menu yet, on any path tried.
# started offline it shows no window: it asks the system to open epic's page for confirming a sign-in with a
# code and waits for that. so this recipe starts it online, signed in with the store account. the first time
# it asks for the page all the same: SIGNIN=1 lets that one page through to the browser, to confirm the code
# while the game waits. the runner keeps the sign-in for later runs. without one the game gives up after ten
# minutes and goes on, so a first run needs the limit below.
# signed in or not, it then crashes within a second of opening its window. it creates a direct3d 11 device
# and then a direct3d 12 device, and uses each without checking that it got one.
# no path here gives it both: dxmt has no direct3d 12, and wine's own direct3d 11 gets no device on a mac.
game_title="Metro 2033 Redux"
game_engine="4A Engine"
game_app=Petunia
game_paths="d3d11-dxmt d3d11-dxvk d3d12-vkd3d mapc-auto"
game_online=1
# the ten minutes it waits for the sign-in
game_limit=700
# a first start goes full screen at the size of the desktop. until the settings that stop that are known,
# the game stays inside a wine desktop window.
game_desktop=1
game_seconds=45
game_args="-forcelog -logflush"

game_setup() {
    # the game takes "-cfg <file>" and runs it as console commands. r_api is its renderer setting.
    # 0 and 1 were tried on the dxmt path, and no file at all: the game asks for both devices each time,
    # so whether these lines do anything is not known yet.
    renderer=1
    if [ "$api" = d3d12 ]; then
        renderer=2
    fi
    printf 'r_api %s\nr_fullscreen off\nr_res_hor 1280\nr_res_vert 720\nr_vsync off\n' "$renderer" > "$exedir/lab.cfg"
    game_args="$game_args -cfg lab.cfg"
}
