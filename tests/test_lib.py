# lib/fetch.sh, lib/wine-env.sh and tools/lab-open-link
import hashlib, io, os, shutil, tarfile, unittest

from helpers import Lab, script, write


def tar_bytes(name="hello.txt", data=b"hello"):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as t:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))
    return out.getvalue()


class Fetch(unittest.TestCase):
    def setUp(self):
        self.lab = Lab(self)
        self.server = os.path.join(self.lab.tmp, "server")
        # curl -fL --retry 3 -sS -o <file> <url>
        script(os.path.join(self.lab.bin, "curl"), 'echo "$7" >> "$LAB_TMP/fetched"\nexec /bin/cp "$LAB_TMP/server" "$6"')

    def fetch(self, code):
        return self.lab.sh('UNPACK_BASE="$ROOT/cache/stack"\n. "$ROOT/lib/fetch.sh"\n' + code)

    def test_a_good_download_is_fetched_once(self):
        write(self.server, b"right")
        code = "get %s https://example.org/dir/file.bin" % hashlib.sha256(b"right").hexdigest()
        self.assertEqual(self.fetch(code).returncode, 0)
        self.assertEqual(self.fetch(code).returncode, 0)
        with open(os.path.join(self.lab.tmp, "fetched")) as f:
            self.assertEqual(f.read(), "https://example.org/dir/file.bin\n")

    def test_a_bad_download_is_refused_and_does_not_block_the_next_try(self):
        code = "get %s https://example.org/file.bin\necho went on" % hashlib.sha256(b"right").hexdigest()
        write(self.server, b"an error page")
        first = self.fetch(code)
        self.assertNotEqual(first.returncode, 0)
        self.assertIn("hash mismatch", first.stderr)
        self.assertNotIn("went on", first.stdout)
        write(self.server, b"right")
        second = self.fetch(code)
        self.assertEqual(second.returncode, 0, second.stderr)

    @unittest.skipUnless(shutil.which("zstd"), "needs zstd")
    def test_a_damaged_zst_is_not_taken_for_unpacked(self):
        write(os.path.join(self.lab.tmp, "a.tar"), tar_bytes())
        archive = self.lab.path("cache", "dl", "a.tar.zst")
        os.makedirs(os.path.dirname(archive))
        self.lab.run("zstd", "-q", "--check", os.path.join(self.lab.tmp, "a.tar"), "-o", archive)
        with open(archive, "rb") as f:
            good = f.read()
        # the checksum at the end is wrong: zstd writes everything out and only then fails
        write(archive, good[:-1] + bytes([good[-1] ^ 1]))
        self.assertNotEqual(self.fetch("unpack a.tar.zst a").returncode, 0)
        self.assertFalse(os.path.exists(self.lab.path("cache", "stack", "a")))
        write(archive, good)
        self.assertEqual(self.fetch("unpack a.tar.zst a").returncode, 0)
        self.assertTrue(os.path.exists(self.lab.path("cache", "stack", "a", "hello.txt")))
        self.assertEqual(os.listdir(self.lab.path("cache", "stack")), ["a"])
        self.assertEqual(os.listdir(self.lab.path("cache", "dl")), ["a.tar.zst"])

    def test_a_half_unpacked_folder_is_replaced(self):
        write(self.lab.path("cache", "dl", "a.tar"), tar_bytes())
        write(self.lab.path("cache", "stack", "x", "a.tmp", "old.txt"), "left over")
        self.assertEqual(self.fetch("unpack a.tar x/a").returncode, 0)
        self.assertEqual(os.listdir(self.lab.path("cache", "stack", "x", "a")), ["hello.txt"])


class WineEnv(unittest.TestCase):
    def setUp(self):
        self.lab = Lab(self)
        self.lab.add_wine("tree")
        self.lab.add_kosmickrisp("20261102")
        self.prefix = self.lab.path("cache", "prefixes", "tree")

    def env(self, code, **env):
        return self.lab.sh('. "$ROOT/lib/wine-env.sh"\n' + code, **env)

    def test_the_driver_name_and_result_tag_say_which_build_was_used(self):
        show = 'lab_wine_env tree kosmickrisp\necho "$VULKAN_DRIVER $RESULT_TAG"'
        self.assertEqual(self.env(show).stdout, "kosmickrisp-20261102 \n")
        self.lab.add_kosmickrisp("lab")
        folder = self.lab.path("cache", "stack", "kosmickrisp-lab-x86_64")
        write(os.path.join(folder, "mesa-commit.txt"), "674c54fd70e3c9b9\n")
        write(os.path.join(folder, "patches.txt"), "one\ntwo\n")
        self.assertEqual(self.env(show, KK="lab").stdout, "kosmickrisp-lab-674c54fd+2patches +kk-lab\n")

    def test_a_driver_that_is_not_there_is_not_measured(self):
        # wine would run without it, and the result would blame the driver
        for driver in ("kosmickrisp", "moltenvk"):
            got = self.env("lab_wine_env tree %s\necho went on" % driver, KK="typo")
            self.assertNotEqual(got.returncode, 0)
            self.assertNotIn("went on", got.stdout)
            self.assertIn("vulkan driver", got.stderr)

    def test_a_prefix_is_made_once_and_does_not_link_to_the_home_folder(self):
        code = 'lab_wine_env tree ""\nlab_wine_prefix "$LAB_TMP/log"\necho "$WINEPREFIX"'
        self.assertEqual(self.env(code).stdout.splitlines()[-1], self.prefix)
        user = os.path.join(self.prefix, "drive_c", "users", "someone")
        os.makedirs(user)
        os.symlink(self.lab.home, os.path.join(user, "Documents"))
        got = self.env(code)
        self.assertEqual(got.stdout, self.prefix + "\n", got.stderr)
        self.assertFalse(os.path.islink(os.path.join(user, "Documents")))
        self.assertTrue(os.path.isdir(os.path.join(user, "Documents")))
        self.assertTrue(os.path.isdir(self.lab.home))
        self.assertEqual(os.listdir(os.path.dirname(self.prefix)), ["tree"])

    def test_a_failed_wineboot_is_tried_again(self):
        code = 'lab_wine_env tree ""\nlab_wine_prefix "$LAB_TMP/log"\necho ready'
        write(os.path.join(self.lab.tmp, "wineboot-breaks"), "")
        self.assertNotEqual(self.env(code).returncode, 0)
        os.remove(os.path.join(self.lab.tmp, "wineboot-breaks"))
        got = self.env(code)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertIn("ready", got.stdout)
        self.assertEqual(os.listdir(os.path.dirname(self.prefix)), ["tree"])


class OpenLink(unittest.TestCase):
    def test_links_are_written_down_and_only_the_named_page_is_opened(self):
        lab = Lab(self)
        script(os.path.join(lab.tmp, "open"), 'echo "$@" >> "$LAB_TMP/opened"')
        tool = lab.path("tools", "lab-open-link")
        with open(tool) as f:
            text = f.read()
        self.assertIn("/usr/bin/open", text)
        write(tool, text.replace("/usr/bin/open", os.path.join(lab.tmp, "open")))
        page = "https://www.epicgames.com/activate"
        links = [page + "?userCode=AB", page + ".evil.example/?x", "https://example.org/a b?c=*"]
        for link in links:
            self.assertEqual(lab.run("sh", tool, link, WINEPREFIX=lab.tmp, LAB_OPEN_PREFIX=page).returncode, 0)
        lab.run("sh", tool, page + "?userCode=CD", WINEPREFIX=lab.tmp)
        with open(os.path.join(lab.tmp, "lab-links.txt")) as f:
            self.assertEqual(f.read().splitlines(), links + [page + "?userCode=CD"])
        with open(os.path.join(lab.tmp, "opened")) as f:
            self.assertEqual(f.read().splitlines(), links[:1])


if __name__ == "__main__":
    unittest.main()
