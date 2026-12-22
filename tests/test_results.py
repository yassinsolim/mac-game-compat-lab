# the committed results: every file has the fields the readme and tools/summary.py rely on, and can be reproduced by name
import glob, os, re, unittest

from helpers import REPO, Lab, read_json

COMMON = {"variant", "verdict", "exit", "wine", "vulkan_driver"}
FIELDS = {
    "godot-smoke": COMMON | {"requested_driver", "probe"},
    "unreal-blocks": COMMON | {"seconds", "requested_rhi", "engine", "rhi", "adapter", "feature_level", "shader_platform",
                               "engine_initialized", "frames"},
    "games": COMMON | {"state", "game", "engine", "api", "window", "window_after_s", "ready_after_s", "frames", "image", "facts",
                       "keys", "in_front"},
}
VERDICTS = {
    "godot-smoke": {"pass", "fallback", "timeout", "fail"},
    "unreal-blocks": {"pass", "partial", "timeout", "fail"},
    "games": {"pass", "fallback", "blank", "frozen", "fail"},
}
GAME_FRAMES = {"seconds", "presented", "fps", "frame_ms", "fps_low", "gpu_ms_p50", "gpu_ms_p95"}


class Results(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = [(os.path.basename(os.path.dirname(f)), f, read_json(f))
                     for f in sorted(glob.glob(os.path.join(REPO, "results", "*", "*", "*.json")))]

    def each(self, wanted=None):
        self.assertTrue(self.files)
        for title, path, r in self.files:
            if wanted in (None, title):
                with self.subTest(os.path.relpath(path, REPO)):
                    yield title, path, r

    def test_fields_and_verdicts(self):
        for title, path, r in self.each():
            self.assertEqual(FIELDS[title] - set(r), set())
            self.assertIn(r["verdict"], VERDICTS[title])
            self.assertEqual(r["variant"] + ".json", os.path.basename(path))

    def test_every_variant_is_one_the_runner_knows(self):
        lab = Lab(self)
        known = {t: lab.run("sh", lab.path("titles", t, "run.sh"), "list").stdout.split() for t in FIELDS}
        for title, path, r in self.each():
            self.assertIn(r["variant"].split("+")[0], known[title])

    def test_numbers_fit_together(self):
        for title, path, r in self.each("games"):
            f = r["frames"]
            if f:
                self.assertEqual(set(f), GAME_FRAMES)
                self.assertAlmostEqual(f["presented"] / f["seconds"], f["fps"], delta=0.01 * f["fps"])
                self.assertAlmostEqual(1000 / f["frame_ms"], f["fps"], delta=0.01 * f["fps"])
                self.assertLessEqual(f["fps_low"], f["fps"])
                self.assertLessEqual(f["gpu_ms_p50"], f["gpu_ms_p95"])
            if r["image"]:
                self.assertEqual(len(r["image"]["grid"]), 32)
        for title, path, r in self.each("unreal-blocks"):
            f = r["frames"]
            self.assertEqual(r["verdict"] in ("pass", "partial"), bool(f))
            for c in ("FrameTime", "GPUTime"):
                if f and c + "_p50_ms" in f:
                    self.assertLessEqual(f[c + "_p50_ms"], f[c + "_p95_ms"])
                    self.assertLessEqual(f[c + "_p95_ms"], f[c + "_max_ms"])
        for title, path, r in self.each("godot-smoke"):
            if r["verdict"] in ("pass", "fallback"):
                self.assertEqual(r["verdict"] == "pass", r["probe"]["driver"] == r["requested_driver"])
                self.assertLessEqual(r["probe"]["p50_ms"], r["probe"]["p95_ms"])

    def test_nothing_personal(self):
        for title, path, r in self.each():
            with open(path) as f:
                text = f.read()
            self.assertNotRegex(text, r"(?i)[\\/]Users[\\/]+(?!user\b|crossover\b|Public\b)\w")
            self.assertNotRegex(text, r"(?i)-(AUTH_PASSWORD|AUTH_LOGIN|epicusername|epicuserid)=\w")

    def test_pictures_belong_to_a_result(self):
        for path in glob.glob(os.path.join(REPO, "results", "*", "*", "*.jpg")):
            self.assertTrue(os.path.exists(re.sub(r"\.jpg$", ".json", path)), path)


if __name__ == "__main__":
    unittest.main()
