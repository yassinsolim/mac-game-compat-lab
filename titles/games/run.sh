#!/bin/sh
# run a game from an owned library through one graphics path.
# writes results/<machine>/games/<game>-<path>.json, .jpg and .log
# usage: run.sh <game>-<path>, or run.sh list. the games are the recipes in titles/games/recipes.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/../.." && pwd)
. "$ROOT/lib/wine-env.sh"
HERE="$ROOT/titles/games"
SIKARUGIR_TREE=wine-sikarugir-11.0_1
# same default as tools/epic.sh. the clones made for each run go next to the games, outside the repo.
GAMES_DIR="${GAMES_DIR:-$HOME/Games/mac-game-compat-lab}"
MACWIN="$ROOT/cache/tools/macwin"

VARIANT=${1:-list}
if [ "$VARIANT" = list ]; then
    for recipe in "$HERE"/recipes/*.sh; do
        . "$recipe"
        for p in $game_paths; do
            echo "$(basename "$recipe" .sh)-$p"
        done
    done
    exit 0
fi
game=${VARIANT%%-*}
path=${VARIANT#*-}
if [ ! -f "$HERE/recipes/$game.sh" ]; then
    echo "unknown game $game. try: run.sh list" >&2
    exit 2
fi
# what a recipe may leave out
game_exe=
game_args=
game_online=
game_desktop=
game_limit=
game_menu=
game_keys=
game_seconds=40
game_facts=
game_expect=
game_log=
game_notes=
. "$HERE/recipes/$game.sh"
case " $game_paths " in
    *" $path "*) ;;
    *) echo "$game has no path $path. try: run.sh list" >&2; exit 2 ;;
esac

tree=$SIKARUGIR_TREE
icd=
dlls=
overrides=
mapc=
case "$path" in
    d3d11-dxmt) api=d3d11; tree=$SIKARUGIR_TREE-dxmt-0.80 ;;
    d3d11-dxvk | d3d11-dxvk-moltenvk)
        api=d3d11; icd=kosmickrisp
        dlls="$STACK/dxvk-3.2-sikarugir/dxvk-v3.2/x64"
        overrides="d3d11,dxgi,d3d10core=n,b" ;;
    vulkan | vulkan-moltenvk) api=vulkan; icd=kosmickrisp ;;
    # wine's own vkd3d. unreal needs KK=lab for it, see the lab patches.
    d3d12-vkd3d) api=d3d12; icd=kosmickrisp ;;
    # mapc's engine, started by mapc's own launcher. auto is the graphics layer its app picks for the game,
    # dxmt the one a user can switch to. the recipe still asks the game for its direct3d 11 renderer.
    mapc-auto | mapc-dxmt) api=d3d11; mapc=${path#mapc-} ;;
    *) echo "run.sh has no setup for the path $path" >&2; exit 2 ;;
esac
case "$path" in
    *-moltenvk) icd=moltenvk ;;
esac

reg_import() {
    # for recipes: load registry text from stdin into this run's prefix
    cat > "$RUN/setup.reg"
    "$WINEROOT/bin/wine" regedit /S "Z:$RUN/setup.reg" > "$RUN/setup.log" 2>&1
    "$WINEROOT/bin/wineserver" -w
}

MACHINE=$(sysctl -n hw.model)
OUT="$ROOT/results/$MACHINE/games"
# TAG=<word> goes into the result name, so a run that was changed with a knob does not replace the standard one
case "${TAG:-}" in
    *[!A-Za-z0-9_]*) echo "TAG may only have letters, digits and _" >&2; exit 2 ;;
esac
PLAY=${PLAY:-$game_seconds}
LIMIT=${LIMIT:-${game_limit:-120}}
lab_number PLAY "$PLAY"
lab_number LIMIT "$LIMIT"
if [ -z "$mapc" ]; then
    lab_wine_env "$tree" "$icd"
fi
# the whole path without links: the runner changes folders, and lsof shows open files by their real path
mkdir -p "$GAMES_DIR"
GAMES_DIR=$(CDPATH= cd -- "$GAMES_DIR" && pwd -P)
NAME="$VARIANT$RESULT_TAG${TAG:++$TAG}"
RUN="$GAMES_DIR/run/$NAME"
LOG="$OUT/$NAME.log"
mkdir -p "$OUT"
rm -rf "$RUN"
mkdir -p "$RUN"
if [ ! -x "$MACWIN" ] || [ "$ROOT/tools/macwin.m" -nt "$MACWIN" ]; then
    mkdir -p "$ROOT/cache/tools"
    clang -fobjc-arc -O1 -framework Cocoa -framework Vision -o "$MACWIN" "$ROOT/tools/macwin.m"
fi

# the store client knows where the game is, which exe starts it and which arguments it expects from the launcher.
# a recipe with game_online set gets a one-time sign-in code among them, for games that do not start without.
if ! sh "$ROOT/tools/epic.sh" info "$game_app" ${game_online:+online} > "$RUN/epic.json" 2> "$RUN/epic.log"; then
    echo "epic.sh info $game_app failed, see $RUN/epic.log" >&2
    exit 1
fi
python3 - "$RUN" << 'EOF'
import json, os, re, sys

run = sys.argv[1]
text = open(os.path.join(run, "epic.json")).read()
info = json.loads(text)
open(os.path.join(run, "game.txt"), "w").write(info["game_directory"] + "\n" + info["game_executable"] + "\n")
args = info["game_parameters"] + info["egl_parameters"] + info["user_parameters"]
open(os.path.join(run, "args.txt"), "w").write("".join(a + "\n" for a in args))
# only args.txt has the sign-in code now, and only until the shell has read it
open(os.path.join(run, "epic.json"), "w").write(re.sub(r'(-AUTH_PASSWORD=)[^"\s]*', r"\1", text))
EOF
src=$(sed -n 1p "$RUN/game.txt")
exe=${game_exe:-$(sed -n 2p "$RUN/game.txt")}
set --
while IFS= read -r arg; do
    set -- "$@" "$arg"
done < "$RUN/args.txt"
# the file stays with the run, the sign-in code does not
sed 's/^-AUTH_PASSWORD=.*/-AUTH_PASSWORD=/' "$RUN/args.txt" > "$RUN/args.new"
mv "$RUN/args.new" "$RUN/args.txt"

if [ -n "$mapc" ]; then
    # mapc looks at the game's files before it picks an engine
    lab_mapc_env "$mapc" "$src"
fi
lab_wine_prefix "$OUT/prefix-$WINE_TREE.log"
# every run gets its own apfs clone of the prefix and of the game, so no settings or saves carry over
cp -Rc "$WINEPREFIX" "$RUN/prefix"
export WINEPREFIX="$RUN/prefix"
if [ -n "$mapc" ]; then
    # mapc keeps its engines and one windows environment per store under a home folder. this run gets a home
    # of its own: the engine from the stack, and the run's prefix as the epic environment.
    # the engine folder has to be a real folder, mapc does not list a linked one. its wine tree can be a link.
    MH="$RUN/mapc-home"
    mkdir -p "$MH/Engines/$MAPC_ENGINE" "$MH/Bottles"
    cp "$MAPC_HOME/Engines/$MAPC_ENGINE/ENGINE.json" "$MH/Engines/$MAPC_ENGINE/"
    ln -s "$WINEROOT" "$MH/Engines/$MAPC_ENGINE/wine"
    ln -s "$RUN/prefix" "$MH/Bottles/epic"
fi
# links the game asks the system to open land in this file instead of in a browser, see tools/lab-open-link
rm -f "$WINEPREFIX/lab-links.txt"
cp -Rc "$src" "$RUN/game"
GAME="$RUN/game"
# the windows user has the mac user's name, except in wine built from codeweavers' source: "crossover"
WINEUSER="$WINEPREFIX/drive_c/users/$(id -un)"
if [ ! -d "$WINEUSER" ]; then
    WINEUSER="$WINEPREFIX/drive_c/users/crossover"
fi
# a recipe writes the game's settings into that folder, and wine links some of its folders to the mac's
# home until lab_wine_prefix takes the links out. without either, do not start anything.
if [ ! -d "$WINEUSER" ] || [ -n "$(find "$WINEPREFIX/drive_c/users" -maxdepth 2 -type l)" ]; then
    echo "$WINEPREFIX has no user folder the runner knows, or still links to the mac's home folders" >&2
    exit 1
fi
exedir=$(dirname "$GAME/$exe")
export WINEDLLOVERRIDES="mscoree,mshtml=;$overrides"
if [ -n "$dlls" ]; then
    cp "$dlls"/*.dll "$exedir/"
fi
if command -v game_setup > /dev/null; then
    game_setup
fi
# anything that makes this run differ from the standard one goes into the result
notes=$game_notes
if [ -n "${KEYS+set}" ]; then
    notes="${notes:+$notes; }keys replaced with: ${KEYS:-none}"
fi
if [ -n "${MENU+set}" ]; then
    notes="${notes:+$notes; }menu steps replaced with: ${MENU:-none}"
fi
if [ -n "$game_online" ]; then
    notes="${notes:+$notes; }started online, signed in with the store account"
fi
# a run that is broken off takes the game along, and does not leave a sign-in behind in its prefix
pid=
trap 'trap "" INT TERM HUP
    lab_stop "$pid"
    if [ -n "$game_online" ]; then rm -rf "$RUN/prefix" "$RUN/signin.reg"; fi
    exit 130' INT TERM HUP
# a game that was signed in once keeps what it needs for its next start in the windows credential store,
# and a run's prefix is a fresh copy. so the store is saved after an online run and put back before the next.
# the file is as good as a login for that game. it stays in cache/, which is not committed.
kept="$ROOT/cache/signin/$game.reg"
if [ -n "$game_online" ] && [ -f "$kept" ]; then
    "$WINEROOT/bin/wine" regedit /S "Z:$kept" > "$RUN/signin.log" 2>&1 || true
    "$WINEROOT/bin/wineserver" -w
    notes="${notes:+$notes; }the sign-in kept from an earlier run was put back first"
fi
# DESKTOP=1 keeps the game inside a 1280x720 wine desktop window, so one that insists on full screen cannot
# take the display. for a first look at a game whose settings are not known yet, not for measuring.
# a recipe asks for it with game_desktop=1, and DESKTOP= turns that off again.
desktop=${DESKTOP-$game_desktop}
if [ -n "$desktop" ]; then
    notes="${notes:+$notes; }ran inside a wine desktop window"
fi
# SIGNIN=1 lets one kind of link through to the mac's browser: epic's page for confirming a sign-in with a code.
# a game asks for it when the account has not approved that game yet. confirm it there while the game waits.
if [ -n "${SIGNIN:-}" ]; then
    export LAB_OPEN_PREFIX="https://www.epicgames.com/activate"
    notes="${notes:+$notes; }epic's sign-in page was let through to the browser"
fi

# apple's metal hud logs every presented frame to stderr, which gives frame counts on any path that ends in metal
export MTL_HUD_ENABLED=1 MTL_HUD_LOG_ENABLED=1
cd "$exedir"
if [ -n "$desktop" ]; then
    set -- explorer /desktop=lab,1280x720 "$(basename "$exe")" "$@"
else
    set -- "$(basename "$exe")" "$@"
fi
watchlog=$LOG
if [ -n "$mapc" ]; then
    # mapc builds wine's environment itself and lets only a few of our variables through, so the ones the
    # runner needs are named here. wine's output goes into a log file of mapc's.
    # game_args is split on spaces on purpose
    MACADE_HOME="$MH" "$MAPC" run --bottle epic --backend "$mapc" --game "$GAME" --hud \
        --env MTL_HUD_LOG_ENABLED=1 --env "TZ=$TZ" \
        ${LAB_OPEN_PREFIX:+--env "LAB_OPEN_PREFIX=$LAB_OPEN_PREFIX"} \
        "$@" $game_args > "$RUN/mapc.out" 2>&1 &
    pid=$!
    watchlog=
    for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
        watchlog=$(find "$MH/Logs" -type f -name '*.log' 2> /dev/null | head -1)
        [ -n "$watchlog" ] && break
        sleep 0.5
    done
    # no log file means mapc did not get as far as starting wine. what it said is the log then.
    watchlog=${watchlog:-$RUN/mapc.out}
else
    # game_args is split on spaces on purpose
    "$WINEROOT/bin/wine" "$@" $game_args > "$LOG" 2>&1 &
    pid=$!
fi
# KEYS replaces the recipe's key presses and MENU its menu steps, KEYS= and MENU= send none.
# a recipe whose game takes long to show a window says so with game_limit.
python3 "$HERE/watch.py" "pid=$pid" "macwin=$MACWIN" "stack=$STACK" "run=$RUN" "log=$watchlog" \
    "play=$PLAY" "limit=$LIMIT" "menu=${MENU-$game_menu}" "keys=${KEYS-$game_keys}" || true
if [ -n "$game_online" ]; then
    # the export fails when the game stored nothing. a file from an earlier run then stays as it is.
    if "$WINEROOT/bin/wine" reg export 'HKCU\Software\Wine\Credential Manager' "Z:$RUN/signin.reg" /y \
        > /dev/null 2>&1 && [ -s "$RUN/signin.reg" ]; then
        mkdir -p "$ROOT/cache/signin"
        chmod 700 "$ROOT/cache/signin"
        # written under a umask so nobody else on the mac can read it
        if (umask 077 && cat "$RUN/signin.reg" > "$kept.new") && mv "$kept.new" "$kept"; then
            # one copy is enough: the run's prefix stays around after the run
            "$WINEROOT/bin/wine" reg delete 'HKCU\Software\Wine\Credential Manager' /f > /dev/null 2>&1 || true
        fi
    fi
    rm -f "$RUN/signin.reg"
fi
lab_stop "$pid"
code=0
wait "$pid" || code=$?
trap - INT TERM HUP
"$WINEROOT/bin/wineserver" -w || true
if [ "$watchlog" != "$LOG" ]; then
    cp "$watchlog" "$LOG"
fi
# seen once: the wine server was gone and every process of the run, the game included, was still there.
# so stop whatever still has files of this run open. other wine prefixes on the mac are not touched.
left=0
for p in $(ps -Ao pid=,comm= | grep -E '[A-Z]:\\|\.exe$|wine' | awk '{print $1}'); do
    if lsof -p "$p" 2> /dev/null | grep -q -F "$RUN/"; then
        kill -9 "$p" 2> /dev/null && left=$((left + 1))
    fi
done
if [ "$left" -gt 0 ]; then
    notes="${notes:+$notes; }$left wine processes outlived the wine server and were stopped"
fi
if [ ! -f "$RUN/watch.json" ]; then
    # python said why above. there is nothing to report on, and an earlier result of this run stays as it is.
    echo "no result: the watcher stopped early. the game's log is $LOG" >&2
    exit 1
fi

rm -f "$OUT/$NAME.jpg" "$OUT/$NAME.game.log"
if [ -n "$game_log" ] && [ -f "$game_log" ]; then
    cp "$game_log" "$OUT/$NAME.game.log"
fi
if [ -f "$RUN/shot.png" ]; then
    sips -s format jpeg -s formatOptions 70 -Z 960 "$RUN/shot.png" --out "$OUT/$NAME.jpg" > /dev/null 2>&1 || true
fi
if [ -n "$mapc" ]; then
    # the first line of mapc's log names the engine and the graphics layer it picked
    game_facts="${game_facts:+$game_facts|}^\[MaPC\] Launch"
fi
python3 "$HERE/report.py" "name=$NAME" "title=$game_title" "engine=$game_engine" "api=$api" "wine=$WINE_TREE" \
    "vulkan=$VULKAN_DRIVER" "exit=$code" "log=$LOG" "game_log=$OUT/$NAME.game.log" "watch=$RUN/watch.json" \
    "shot=$RUN/shot.png" "facts=$game_facts" "expect=$game_expect" "notes=$notes" \
    "links=$WINEPREFIX/lab-links.txt" "out=$OUT/$NAME.json"
