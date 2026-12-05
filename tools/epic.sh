#!/bin/sh
# epic games store from the command line (legendary). the tool and the login stay inside the lab cache.
#   epic.sh login           sign in: a browser page opens, you paste the code it shows
#   epic.sh list            windows games on the account, with their app names
#   epic.sh get <app name>  download the windows build into ~/Games/mac-game-compat-lab/epic
#   epic.sh info <app name> folder, program and arguments of an installed game, as json
#   epic.sh info <app name> online   the same, with a one-time sign-in code from the store in the arguments
# set GAMES_DIR to put the games somewhere else, for example on an external disk.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
VENV="$ROOT/cache/tools/venv"
# outside the repo folder, so editors that index the folder do not walk the game files
GAMES_DIR="${GAMES_DIR:-$HOME/Games/mac-game-compat-lab}"
if [ ! -x "$VENV/bin/legendary" ]; then
    python3 -m venv "$VENV"
    "$VENV/bin/pip" install --quiet --disable-pip-version-check legendary-gl
fi
# the login token stays in the git-ignored cache instead of ~/.config
export LEGENDARY_CONFIG_PATH="$ROOT/cache/legendary"

case "${1:-}" in
    get|info)
        if [ -z "${2:-}" ]; then
            echo "usage: epic.sh $1 <app name>, see epic.sh list" >&2
            exit 2
        fi ;;
esac
case "${1:-}" in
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
    *)
        echo "usage: epic.sh login | list | get <app name> | info <app name> [online]" >&2
        exit 2 ;;
esac
