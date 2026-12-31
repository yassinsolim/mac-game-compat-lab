# a throwaway copy of the lab in which every mac tool is a small stand-in, so the real scripts run on any unix.
import json, os, shutil, stat, subprocess, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# what the scripts call and linux does not have, or has with other options
STUBS = {
    "sysctl": 'echo TestMac1,1',
    "sw_vers": 'echo 26.6.2',
    # cp -c is an apfs clone
    "cp": 'case "$1" in -Rc) shift; set -- -R "$@" ;; -c) shift ;; esac\nexec /bin/cp "$@"',
    "sips": 'for last; do :; done\nif [ -n "${FAKE_BMP:-}" ]; then /bin/cp "$FAKE_BMP" "$last"; else echo picture > "$last"; fi',
    "clang": 'for last; do :; done\nexit 1',
    # only ever answers for processes these tests started
    "lsof": 'if grep -qx "$2" "$LAB_TMP/pids" 2> /dev/null; then echo "n$LAB_RUN/"; fi',
}

# wine that makes a prefix, takes registry files, and otherwise runs the test's own "game"
WINE = r'''
echo "$1" >> "$LAB_TMP/wine-calls"
case "$1" in
    wineboot)
        mkdir -p "$WINEPREFIX/drive_c/users/$(id -un)"
        if [ -e "$LAB_TMP/wineboot-breaks" ]; then exit 1; fi
        : > "$WINEPREFIX/user.reg" ;;
    regedit) [ -f "$WINEPREFIX/user.reg" ] && cat "${3#Z:}" >> "$WINEPREFIX/user.reg" ;;
    reg) exit 1 ;;
    *)
        echo $$ >> "$LAB_TMP/pids"
        echo $$ > "$WINEPREFIX/game.pid"
        exec sh "$LAB_TMP/game.sh" "$@" ;;
esac
'''
WINESERVER = r'''
echo "$1" >> "$LAB_TMP/wineserver-calls"
if [ "$1" = -k ] && [ -f "$WINEPREFIX/game.pid" ]; then kill "$(cat "$WINEPREFIX/game.pid")" 2> /dev/null; fi
exit 0
'''


def script(path, body):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("#!/bin/sh\n" + body + "\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    return path


def read_json(path):
    def refuse(word):
        raise ValueError("%s in %s is not json" % (word, path))
    with open(path) as f:
        return json.load(f, parse_constant=refuse)


class Lab:
    def __init__(self, test):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="lab-test-"))
        test.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        # a space in the path, because a mac's folders often have one
        self.root = os.path.join(self.tmp, "the lab")
        for d in ("lib", "stack", "titles", "tools"):
            shutil.copytree(os.path.join(REPO, d), os.path.join(self.root, d),
                            ignore=shutil.ignore_patterns("__pycache__"))
        self.bin = os.path.join(self.tmp, "bin")
        for name, body in STUBS.items():
            script(os.path.join(self.bin, name), body)
        self.home = os.path.join(self.tmp, "home", "someone")
        os.makedirs(self.home)
        self.env = {"PATH": self.bin + ":/usr/local/bin:/usr/bin:/bin", "HOME": self.home, "LANG": "C.UTF-8", "TZ": "UTC",
                    "LAB_TMP": self.tmp, "PYTHONDONTWRITEBYTECODE": "1"}

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def results(self, *parts):
        return self.path("results", "TestMac1,1", *parts)

    def add_wine(self, *trees):
        for tree in trees:
            script(self.path("cache", "stack", tree, "root", "bin", "wine"), WINE)
            script(self.path("cache", "stack", tree, "root", "bin", "wineserver"), WINESERVER)

    def add_kosmickrisp(self, name):
        write(self.path("cache", "stack", "kosmickrisp-%s-x86_64" % name, "kosmickrisp_mesa_icd.json"), "{}")

    def game(self, body):
        # what "wine <exe> ..." runs. LAB_RUN is not known here, the runner's arguments are in "$@".
        write(os.path.join(self.tmp, "game.sh"), body)

    def command(self, *args, **env):
        full = dict(self.env, **{k: str(v) for k, v in env.items()})
        return dict(args=[str(a) for a in args], env=full, cwd=self.tmp, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, universal_newlines=True)

    def run(self, *args, **env):
        return subprocess.run(timeout=60, **self.command(*args, **env))

    def start(self, *args, **env):
        return subprocess.Popen(**self.command(*args, **env))

    def sh(self, code, **env):
        # a few lines of shell with ROOT set, for the helpers in lib/
        return self.run("sh", "-c", 'set -eu\nROOT="%s"\n%s' % (self.root, code), **env)

    def python(self, *args, **env):
        return self.run(sys.executable, *args, **env)
