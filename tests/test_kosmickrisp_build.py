# stack/kosmickrisp/build.sh up to the point where meson takes over, with a small local repository as mesa
import os, re, shutil, unittest

from helpers import Lab, script, write

# python3 -m venv <dir>. the module check only passes after a pip install that worked.
PYTHON3 = r'''
mkdir -p "$3/bin"
printf '#!/bin/sh\n[ -f "%s/modules" ]\n' "$3" > "$3/bin/python"
printf '#!/bin/sh\n[ ! -e "$LAB_TMP/pip-breaks" ] && : > "%s/modules"\n' "$3" > "$3/bin/pip"
chmod +x "$3/bin/python" "$3/bin/pip"
'''
MESON = r'''
if [ "$1" = setup ]; then mkdir -p "$2"; : > "$2/build.ninja"; exit 0; fi
[ -f "$LAB_TMP/venv-modules" ] || exit 1
d="$3/src/kosmickrisp/vulkan"
mkdir -p "$d"
: > "$d/libvulkan_kosmickrisp.dylib"
echo '{"ICD": {"library_path": "/abs/lib.dylib"}}' > "$d/kosmickrisp_mesa_icd.x86_64.json"
'''


@unittest.skipUnless(shutil.which("git"), "needs git")
class Build(unittest.TestCase):
    def setUp(self):
        self.lab = Lab(self)
        self.lab.env["GIT_CONFIG_GLOBAL"] = os.path.join(self.lab.tmp, "gitconfig")
        self.lab.env["GIT_CONFIG_NOSYSTEM"] = "1"
        # nobody has told this git who they are, as on a new mac
        write(self.lab.env["GIT_CONFIG_GLOBAL"], "[user]\n\tuseConfigOnly = true\n")
        self.mesa = os.path.join(self.lab.tmp, "upstream")
        self.build = os.path.join(self.lab.tmp, "build")
        self.patches = self.lab.path("stack", "kosmickrisp", "patches")
        shutil.rmtree(self.patches)
        write(os.path.join(self.mesa, "a.c"), "one\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "base")
        commit = self.git("rev-parse", "HEAD").strip()
        write(os.path.join(self.mesa, "a.c"), "two\n")
        self.git("commit", "-q", "-a", "-m", "kk: change a")
        self.good = self.git("format-patch", "--stdout", "-1")
        self.git("reset", "-q", "--hard", commit)
        script(os.path.join(self.lab.bin, "python3"), PYTHON3)
        script(os.path.join(self.lab.bin, "meson"), MESON.replace("$LAB_TMP/venv-modules", self.build + "/venv/modules"))
        self.script = self.lab.path("stack", "kosmickrisp", "build.sh")
        with open(self.script) as f:
            text = f.read()
        text = re.sub(r"(?m)^MESA_COMMIT=\w+$", "MESA_COMMIT=" + commit, text)
        write(self.script, re.sub(r"https://\S+mesa-mirror\.git", "file://" + self.mesa, text))

    def git(self, *args):
        got = self.lab.run("git", "-C", self.mesa, "-c", "user.name=a", "-c", "user.email=a@example.org", *args)
        self.assertEqual(got.returncode, 0, got.stderr)
        return got.stdout

    def go(self):
        return self.lab.run("sh", self.script, KK_BUILD_DIR=self.build)

    def check_built(self):
        got = self.go()
        self.assertEqual(got.returncode, 0, got.stderr)
        out = self.lab.path("cache", "stack", "kosmickrisp-lab-x86_64")
        with open(os.path.join(out, "patches.txt")) as f:
            self.assertEqual(f.read(), "kk: change a\n")
        with open(os.path.join(out, "kosmickrisp_mesa_icd.json")) as f:
            self.assertIn('"library_path": "./libvulkan_kosmickrisp.dylib"', f.read())

    def test_build_twice(self):
        write(os.path.join(self.patches, "0001.patch"), self.good)
        self.check_built()
        self.check_built()

    def test_after_a_failed_download(self):
        write(os.path.join(self.patches, "0001.patch"), self.good)
        os.rename(self.mesa, self.mesa + ".away")
        self.assertNotEqual(self.go().returncode, 0)
        os.rename(self.mesa + ".away", self.mesa)
        self.check_built()

    def test_after_a_patch_that_does_not_apply(self):
        write(os.path.join(self.patches, "0001.patch"), self.good.replace("-one", "-other"))
        self.assertNotEqual(self.go().returncode, 0)
        write(os.path.join(self.patches, "0001.patch"), self.good)
        self.check_built()

    def test_after_a_failed_pip(self):
        write(os.path.join(self.patches, "0001.patch"), self.good)
        write(os.path.join(self.lab.tmp, "pip-breaks"), "")
        self.assertNotEqual(self.go().returncode, 0)
        os.remove(os.path.join(self.lab.tmp, "pip-breaks"))
        self.check_built()


if __name__ == "__main__":
    unittest.main()
