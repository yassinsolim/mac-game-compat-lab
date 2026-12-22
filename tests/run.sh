#!/bin/sh
# every check that needs neither a mac nor a download: shell syntax, then the unit tests. takes a bit over a minute.
# usage: sh tests/run.sh. needs bash and python3. the tests that need git or zstd are skipped without them.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
export PYTHONDONTWRITEBYTECODE=1
cd "$ROOT"
find lib stack titles tools tests -name '*.sh' -o -name lab-open-link | sort | while IFS= read -r f; do
    bash -n "$f"
    sh -n "$f"
done
echo "shell syntax ok"
python3 -m unittest discover -s tests
