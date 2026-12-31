#!/bin/sh
# epic games store from the command line (legendary). the tool and the login stay inside the lab cache.
#   epic.sh login           sign in: a browser page opens, you paste the code it shows
#   epic.sh list            windows games on the account, with their app names
#   epic.sh get <app name>  download the windows build into ~/Games/mac-game-compat-lab/epic
#   epic.sh info <app name> folder, program and arguments of an installed game, as json
#   epic.sh info <app name> online   the same, with a one-time sign-in code from the store in the arguments
# set GAMES_DIR to put the games somewhere else, for example on an external disk.
set -eu
usage() {
    echo "usage: epic.sh login | list | get <app name> | info <app name> [online]" >&2
    exit 2
}
# checked before the tool is installed, so a typo neither downloads anything nor reads a game the wrong way
case "${1:-}" in
    login | list) [ $# -eq 1 ] || usage ;;
    get) [ $# -eq 2 ] && [ -n "$2" ] || usage ;;
    info)
        [ $# -eq 2 ] || { [ $# -eq 3 ] && [ "$3" = online ]; } || usage
        [ -n "$2" ] || usage ;;
    *) usage ;;
esac

ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
VENV="$ROOT/cache/tools/venv"
# outside the repo folder, so editors that index the folder do not walk the game files
GAMES_DIR="${GAMES_DIR:-$HOME/Games/mac-game-compat-lab}"
# legendary remembers the folder of a game as it was given, so a relative one only works from the same place
case "$GAMES_DIR" in
    /*) ;;
    *) GAMES_DIR="$PWD/$GAMES_DIR" ;;
esac
# the login token stays in the git-ignored cache instead of ~/.config. legendary writes it readable for
# everyone, so the folder is closed to other users of the mac.
export LEGENDARY_CONFIG_PATH="$ROOT/cache/legendary"
mkdir -p "$LEGENDARY_CONFIG_PATH"
chmod 700 "$LEGENDARY_CONFIG_PATH"
if [ ! -x "$VENV/bin/legendary" ]; then
    python3 -m venv "$VENV"
    "$VENV/bin/pip" install --quiet --disable-pip-version-check legendary-gl
fi

case "$1" in
    login) exec "$VENV/bin/legendary" auth ;;
    list) exec "$VENV/bin/legendary" list --platform Windows ;;
    get) exec "$VENV/bin/legendary" install "$2" --platform Windows --base-path "$GAMES_DIR/epic" -y ;;
    info)
        if [ "${3:-}" = online ]; then
            # what the store's own launcher does: the game is signed in with the account. the json holds the code.
            exec "$VENV/bin/legendary" launch "$2" --skip-version-check --json --no-wine
        fi
        # offline, so the game gets the arguments it expects from the launcher but no login token
        exec "$VENV/bin/legendary" launch "$2" --offline --json --no-wine ;;
esac
