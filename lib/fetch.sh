# download and unpack helpers for the fetch scripts. source this after setting ROOT and UNPACK_BASE.
DL="$ROOT/cache/dl"
mkdir -p "$DL" "$UNPACK_BASE"

get() {
    # get <sha256> <url> [local name]
    f="$DL/${3:-${2##*/}}"
    if [ ! -f "$f" ]; then
        echo "fetching ${f##*/}"
        curl -fL --retry 3 -sS -o "$f.part" "$2"
        mv "$f.part" "$f"
    fi
    got=$(shasum -a 256 "$f" | cut -d' ' -f1)
    if [ "$got" != "$1" ]; then
        echo "hash mismatch for $f: got $got, want $1" >&2
        exit 1
    fi
}

unpack() {
    # unpack <archive name> <dir under UNPACK_BASE>. macos tar also reads .cab files.
    d="$UNPACK_BASE/$2"
    if [ -d "$d" ]; then
        return 0
    fi
    rm -rf "$d.tmp"
    mkdir -p "$d.tmp"
    case "$1" in
        *.zip) unzip -q "$DL/$1" -d "$d.tmp" ;;
        *.tar.zst) zstd -dc "$DL/$1" | tar -xf - -C "$d.tmp" ;;
        *) tar -xf "$DL/$1" -C "$d.tmp" ;;
    esac
    mv "$d.tmp" "$d"
}
