# tools/epic.sh, tools/lab-open-link and the path check in tools/macwin.m.
# runs without a mac, the store or a download: legendary and python3 are stand-ins that write down their arguments.
# usage: python3 tests/test_tools.py
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        f.write(text)


def script(path, body):
    write(path, "#!/bin/sh\n" + body + "\n")
    os.chmod(path, 0o755)


def read(path):
    if not os.path.exists(path):
        return ""
    with open(path) as f:
        return f.read()


class Case(unittest.TestCase):
    def setUp(self):
        # the real path: the temp folder of a mac is itself behind a symlink
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="lab test "))
        self.addCleanup(shutil.rmtree, self.tmp)

    def copy(self, *parts):
        target = os.path.join(self.tmp, "repo", *parts)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy(os.path.join(REPO, *parts), target)
        return target


class Epic(Case):
    def setUp(self):
        super().setUp()
        self.tool = self.copy("tools", "epic.sh")
        self.cache = os.path.join(self.tmp, "repo", "cache")
        self.calls = os.path.join(self.tmp, "calls")
        # python3 stands for the download: "python3 -m venv" is the first thing a missing legendary leads to
        script(os.path.join(self.tmp, "bin", "python3"), 'echo "python3 $*" >> "$CALLS"; exit 9')

    def install(self):
        script(os.path.join(self.cache, "tools", "venv", "bin", "legendary"),
               'printf "%s\\n" "$@" >> "$CALLS"')

    def epic(self, *args, cwd=None, **env):
        env = dict(os.environ, PATH=os.path.join(self.tmp, "bin") + os.pathsep + os.environ["PATH"],
                   CALLS=self.calls, HOME=os.path.join(self.tmp, "home"), **env)
        return subprocess.run(["sh", self.tool, *args], cwd=cwd or self.tmp, env=env,
                              capture_output=True, text=True, timeout=30)

    def test_a_wrong_command_downloads_nothing(self):
        for args in ([], ["instal", "App"], ["get"], ["get", ""], ["info"]):
            with self.subTest(args=args):
                got = self.epic(*args)
                self.assertEqual(got.returncode, 2, got.stderr)
                self.assertIn("usage: epic.sh", got.stderr)
                self.assertEqual(got.stdout, "")
                self.assertEqual(read(self.calls), "")

    def test_a_right_command_installs_the_tool_first(self):
        self.assertEqual(self.epic("list").returncode, 9)
        self.assertIn("python3 -m venv", read(self.calls))

    def test_a_misspelled_online_is_not_taken_for_offline(self):
        self.install()
        got = self.epic("info", "App", "onlin")
        self.assertEqual(got.returncode, 2, got.stderr)
        self.assertEqual(read(self.calls), "")

    def test_info_is_offline_unless_asked(self):
        self.install()
        self.assertEqual(self.epic("info", "App").returncode, 0)
        self.assertEqual(read(self.calls).split(), ["launch", "App", "--offline", "--json", "--no-wine"])
        os.remove(self.calls)
        self.assertEqual(self.epic("info", "App", "online").returncode, 0)
        self.assertEqual(read(self.calls).split(), ["launch", "App", "--skip-version-check", "--json", "--no-wine"])

    def base_path(self, **env):
        self.install()
        there = os.path.join(self.tmp, "some where")
        os.makedirs(there, exist_ok=True)
        got = self.epic("get", "App", cwd=there, **env)
        self.assertEqual(got.returncode, 0, got.stderr)
        args = read(self.calls).splitlines()
        return args[args.index("--base-path") + 1]

    def test_a_relative_games_folder_is_made_absolute(self):
        self.assertEqual(self.base_path(GAMES_DIR="my games"),
                         os.path.join(self.tmp, "some where", "my games", "epic"))

    def test_an_absolute_games_folder_is_kept(self):
        self.assertEqual(self.base_path(GAMES_DIR="/Volumes/Big Disk"), "/Volumes/Big Disk/epic")

    def test_other_users_cannot_reach_the_login(self):
        self.install()
        login = os.path.join(self.cache, "legendary")
        # as an earlier version of the script left it
        os.makedirs(login)
        os.chmod(login, 0o755)
        self.assertEqual(self.epic("login").returncode, 0)
        self.assertEqual(stat.S_IMODE(os.stat(login).st_mode), 0o700)


class OpenLink(Case):
    def test_a_line_break_does_not_split_a_link(self):
        tool = self.copy("tools", "lab-open-link")
        env = {k: v for k, v in os.environ.items() if k != "LAB_OPEN_PREFIX"}
        env["WINEPREFIX"] = self.tmp
        links = ["https://example.org/a?state=1\r\ntoken=secret", "https://example.org/caf\u00e9 b\\n%0A"]
        got = subprocess.run(["sh", tool, *links], env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(got.returncode, 0, got.stderr)
        with open(os.path.join(self.tmp, "lab-links.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read().splitlines(), ["https://example.org/a?state=1token=secret", links[1]])


@unittest.skipUnless(shutil.which("cc"), "needs a c compiler")
class RunsFrom(Case):
    # macwin.m needs a mac, this one function of it is plain c
    def setUp(self):
        super().setUp()
        with open(os.path.join(REPO, "tools", "macwin.m"), encoding="utf-8") as f:
            found = re.search(r"^static bool runs_from\(.*?^}\n", f.read(), re.S | re.M)
        self.assertIsNotNone(found, "macwin.m compares paths without resolving the folder")
        source = os.path.join(self.tmp, "check.c")
        write(source, "#include <limits.h>\n#include <stdbool.h>\n#include <stdlib.h>\n#include <string.h>\n"
              "#ifndef PATH_MAX\n#define PATH_MAX 4096\n#endif\n" + found.group()
              # asked twice, because the answer for the folder is remembered
              + "int main(int c, char **v) { return runs_from(v[1], v[2]) && runs_from(v[1], v[2]) ? 0 : 1; }\n")
        self.program = os.path.join(self.tmp, "check")
        subprocess.run(["cc", "-Wall", "-Werror", "-o", self.program, source], check=True)
        self.stack = os.path.join(self.tmp, "real", "stack")
        os.makedirs(self.stack)

    def inside(self, program, folder):
        return subprocess.run([self.program, program, folder], timeout=30).returncode == 0

    def test_programs_in_the_folder(self):
        self.assertTrue(self.inside(self.stack + "/wine/bin/wine", self.stack))
        self.assertTrue(self.inside(self.stack + "/wine/bin/wine", self.stack + "/"))

    def test_a_folder_behind_a_symlink(self):
        os.symlink(os.path.join(self.tmp, "real"), os.path.join(self.tmp, "link"))
        self.assertTrue(self.inside(self.stack + "/wine/bin/wine", os.path.join(self.tmp, "link", "stack")))

    def test_a_folder_that_only_starts_the_same_way(self):
        self.assertFalse(self.inside(self.stack + "-old/wine/bin/wine", self.stack))

    def test_a_missing_folder(self):
        self.assertFalse(self.inside(self.stack + "/wine", os.path.join(self.tmp, "nothing")))


if __name__ == "__main__":
    unittest.main()
