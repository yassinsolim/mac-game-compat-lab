# shared wine setup for the title runners. source this after setting ROOT.
STACK="$ROOT/cache/stack"
# KK picks the kosmickrisp build: 20261102 (default), 20261128 (needs a shim before macos 27), 20261128_1
# (its rebuild, no shim needed) or lab (built from source by stack/kosmickrisp/build.sh with the lab's patches)
KK="${KK:-20261102}"
KK_DIR="$STACK/kosmickrisp-$KK-x86_64"
# added to result file names when a run does not use the default driver
RESULT_TAG=
# set by lab_wine_env and lab_mapc_env. empty in a run without wine, or without mapc.
WINEROOT=
MAPC_ENGINE=

lab_number() {
    # lab_number <name> <value>: whole numbers only. the shell's -ge fails on anything else, and a time limit
    # whose check fails never ends a run.
    case "$2" in
        "" | *[!0-9]*) echo "$1 has to be a whole number, not \"$2\"" >&2; exit 2 ;;
    esac
}

lab_gone() {
    # lab_gone <pid>: wait up to five seconds for a process to end
    for i in 1 2 3 4 5; do
        kill -0 "$1" 2> /dev/null || return 0
        sleep 1
    done
    ! kill -0 "$1" 2> /dev/null
}

lab_stop() {
    # lab_stop <pid>: end what a runner started. the wine server takes all programs of its prefix along.
    # the signals are for a process that is not wine, or that does not go: waiting for it would never end.
    if [ -n "$WINEROOT" ]; then
        "$WINEROOT/bin/wineserver" -k || true
        lab_gone "$1" && return 0
    fi
    kill "$1" 2> /dev/null || true
    lab_gone "$1" || kill -9 "$1" 2> /dev/null || true
}

lab_wine_env() {
    # lab_wine_env <wine tree> <vulkan driver: moltenvk, kosmickrisp or empty>
    GCENX_ROOT="$STACK/wine-devel-11.21/root"
    WINE_TREE=$1
    WINEROOT="$STACK/$WINE_TREE/root"
    VULKAN_DRIVER=none
    export WINEPREFIX="$ROOT/cache/prefixes/$WINE_TREE"
    export WINEDEBUG="${WINEDEBUG:-fixme-all}"
    # wine cannot map every host time zone to a windows one (america/edmonton in 2026 is one it cannot),
    # and old mono then throws on every DateTime.Now. utc always maps. set TZ yourself to test another zone.
    export TZ="${TZ:-UTC}"
    # where wine finds lab-open-link, the stand-in for a browser that lab_wine_prefix sets up
    export PATH="$ROOT/tools:$PATH"
    # the sikarugir engine has no vulkan loader, freetype or gnutls of its own
    export DYLD_FALLBACK_LIBRARY_PATH="$GCENX_ROOT/lib:/usr/lib"
    # the sikarugir engine quits with status 1 and no message unless this is set.
    # its own launcher sets it. running the engine outside that launcher is not supported by them.
    export SikarugirAppWine11=1
    case "$2" in
        moltenvk)
            VULKAN_DRIVER=moltenvk-1.4.0
            export VK_DRIVER_FILES="$GCENX_ROOT/share/vulkan/icd.d/MoltenVK_icd.json" ;;
        kosmickrisp)
            VULKAN_DRIVER=kosmickrisp-$KK
            export VK_DRIVER_FILES="$KK_DIR/kosmickrisp_mesa_icd.json"
            if [ "$KK" != 20261102 ]; then
                RESULT_TAG="+kk-$KK"
            fi
            if [ -f "$KK_DIR/mesa-commit.txt" ]; then
                # a build from stack/kosmickrisp/build.sh says which mesa commit it is and what is on top
                VULKAN_DRIVER="kosmickrisp-$KK-$(cut -c1-8 "$KK_DIR/mesa-commit.txt")+$(wc -l < "$KK_DIR/patches.txt" | tr -d ' ')patches"
            fi
            # the 20261128 build needs a shim before macos 27. it has to be set here:
            # macos drops DYLD_ variables when /bin/sh starts, so setting it outside the runner does nothing.
            if [ "$KK" = 20261128 ] && [ "$(sw_vers -productVersion | cut -d. -f1)" -lt 27 ]; then
                VULKAN_DRIVER="$VULKAN_DRIVER+minlod-shim"
                export DYLD_INSERT_LIBRARIES="$STACK/shims/kk-minlod.dylib"
            fi ;;
    esac
    # wine starts without the driver too, and the result would then blame a driver that was never there
    if [ -n "$2" ] && [ ! -f "$VK_DRIVER_FILES" ]; then
        echo "no vulkan driver at $VK_DRIVER_FILES. is the stack fetched, or KK misspelled?" >&2
        return 1
    fi
}

lab_mapc_env() {
    # lab_mapc_env <graphics: auto or dxmt> <game folder>
    # mapc's engine and launcher instead of a wine tree of the lab. its open command line tool says which
    # engine and graphics layer the app would pick for this game. the runner starts the game with it too.
    MAPC="$ROOT/cache/tools/mapc"
    MAPC_HOME="$STACK/mapc"
    pick=$(MACADE_HOME="$MAPC_HOME" "$MAPC" env --bottle epic --backend "$1" --game "$2" |
        sed -n '1s/^# engine \(.*\), backend \(.*\)$/\1 \2/p')
    if [ -z "$pick" ]; then
        echo "mapc did not name an engine. is the stack fetched? (sh stack/fetch.sh)" >&2
        return 1
    fi
    MAPC_ENGINE=${pick%% *}
    MAPC_BACKEND=${pick#* }
    WINE_TREE=mapc-engine-$MAPC_ENGINE
    WINEROOT="$MAPC_HOME/Engines/$MAPC_ENGINE/wine"
    if [ ! -x "$WINEROOT/bin/wine" ]; then
        # engine 1 keeps wine inside an app bundle
        WINEROOT=$(echo "$MAPC_HOME/Engines/$MAPC_ENGINE"/*.app/Contents/Resources/wine)
    fi
    VULKAN_DRIVER=none
    if [ "$MAPC_BACKEND" = DXVK ]; then
        VULKAN_DRIVER=moltenvk-mapc-$MAPC_ENGINE
    fi
    export WINEPREFIX="$ROOT/cache/prefixes/$WINE_TREE"
    export WINEDEBUG="${WINEDEBUG:-fixme-all}"
    export TZ="${TZ:-UTC}"
    export PATH="$ROOT/tools:$PATH"
    # engine 2 gives programs "crossover" as the windows user name without this, and mapc sets it for every
    # launch. the user's folder is called crossover either way.
    export CX_REPORT_REAL_USERNAME=1
}

lab_mapc_wineboot() {
    # lab_mapc_wineboot <new prefix>
    # what BottleManager.ensure does in mapc's source: wineboot under the environment mapc gives wine
    (
        while IFS= read -r line; do
            case "$line" in
                \#* | "") ;;
                *) export "$line" ;;
            esac
        done << EOF
$(MACADE_HOME="$MAPC_HOME" "$MAPC" env --bottle epic --engine "$MAPC_ENGINE")
EOF
        export WINEPREFIX="$1"
        "$WINEROOT/bin/wine" wineboot --init
        "$WINEROOT/bin/wine" reg add 'HKCU\Software\Wine\Mac Driver' /v LeftCommandIsCtrl /d y /f
    )
}

lab_wine_prefix() {
    # lab_wine_prefix <log file>: create the prefix on first use
    if [ ! -d "$WINEPREFIX" ]; then
        echo "creating prefix $WINEPREFIX"
        # wine does not create missing parent directories
        mkdir -p "$ROOT/cache/prefixes"
        # made under another name first. a prefix whose creation failed or was stopped halfway would
        # otherwise look finished to every later run.
        prefix=$WINEPREFIX
        WINEPREFIX="$prefix.new"
        rm -rf "$WINEPREFIX"
        # what counts is whether there is a registry afterwards, not the exit code
        if [ -n "$MAPC_ENGINE" ]; then
            lab_mapc_wineboot "$WINEPREFIX" > "$1" 2>&1 || echo "wineboot failed, see $1"
        else
            "$WINEROOT/bin/wine" wineboot -i > "$1" 2>&1 || echo "wineboot failed, see $1"
        fi
        "$WINEROOT/bin/wineserver" -w || true
        WINEPREFIX=$prefix
        if [ ! -f "$prefix.new/user.reg" ]; then
            rm -rf "$prefix.new"
            echo "wineboot made no prefix, see $1. not starting anything." >&2
            return 1
        fi
        mv "$prefix.new" "$prefix"
    fi
    # wine links these to the real home folders. keep test titles out of them.
    # every user folder is looked at: the windows user has the mac user's name in most builds, and is called
    # "crossover" in wine built from codeweavers' source (mapc's second engine).
    for u in "$WINEPREFIX"/drive_c/users/*; do
        for d in Desktop Documents Downloads Music Pictures Videos; do
            l="$u/$d"
            if [ -L "$l" ]; then
                rm "$l"
                mkdir "$l"
            fi
        done
    done
    # wine hands every link a title opens to /usr/bin/open, and the mac's own browser comes up.
    # tools/lab-open-link takes the browser's place: it opens nothing and writes the link down.
    # it is the only entry in the list, so when wine cannot find it nothing is opened either.
    if ! grep -q lab-open-link "$WINEPREFIX/user.reg" 2> /dev/null; then
        printf '%s\n' 'REGEDIT4' '' '[HKEY_CURRENT_USER\Software\Wine\WineBrowser]' \
            '"Browsers"="lab-open-link"' '"Mailers"="lab-open-link"' > "$WINEPREFIX/lab-links.reg"
        "$WINEROOT/bin/wine" regedit /S "Z:$WINEPREFIX/lab-links.reg" >> "$1" 2>&1 || true
        "$WINEROOT/bin/wineserver" -w || true
        if ! grep -q lab-open-link "$WINEPREFIX/user.reg" 2> /dev/null; then
            echo "could not replace the browser in $WINEPREFIX, see $1. not starting anything in it." >&2
            return 1
        fi
    fi
}
