# titles/games/watch.py against a made-up mac: the clock, the windows and the log all follow a script,
# so a run of a minute takes no time
import json, os, runpy, shutil, subprocess, sys, tempfile, time, unittest, warnings
from unittest import mock

from helpers import REPO, read_json

GAME = {"id": 7, "pid": 50, "title": "Quake", "w": 1280, "h": 748, "onscreen": True}
SMALL = {"id": 8, "pid": 50, "title": "Loading", "w": 400, "h": 200, "onscreen": True}


class Mac:
    # windows(t) -> list of windows, log(t) -> text the game writes at that moment, text(t) -> lines on the screen
    def __init__(self, test, windows, log=lambda t: "", text=lambda t: [], alive=lambda t: True, **cfg):
        self.windows, self.log, self.text, self.alive = windows, log, text, alive
        self.now = 0.0
        self.keys = []
        self.run_dir = os.path.realpath(tempfile.mkdtemp(prefix="lab-test-"))
        test.addCleanup(shutil.rmtree, self.run_dir, ignore_errors=True)
        self.log_path = os.path.join(self.run_dir, "run.log")
        open(self.log_path, "w").close()
        self.cfg = dict({"pid": 50, "macwin": "macwin", "stack": "stack", "run": self.run_dir, "log": self.log_path,
                         "play": 6, "limit": 40, "menu": "", "keys": ""}, **cfg)

    def sleep(self, seconds):
        self.now += seconds
        if self.now > 1000:
            raise AssertionError("the watcher does not come to an end")
        with open(self.log_path, "a") as f:
            f.write(self.log(self.now))

    def call(self, args, **_):
        out = ""
        if args[:2] == ["macwin", "list"]:
            # the real tool does not escape anything but what json asks for
            out = "".join(json.dumps(w, ensure_ascii=False) + "\n" for w in self.windows(self.now))
        elif args[:2] == ["macwin", "text"]:
            out = "".join(json.dumps(dict({"x": 0.3, "y": 0.5}, text=t), ensure_ascii=False) + "\n" for t in self.text(self.now))
        elif args[:2] == ["macwin", "front"]:
            out = "99\n"
        elif args[:2] == ["macwin", "key"]:
            self.keys.append((round(self.now, 1), args[3]))
        elif args[0] == "lsof":
            out = "n%s/game\n" % self.run_dir
        elif args[0] == "ps":
            out = "/Applications/Terminal\n" if "comm=" in args else "S\n" if self.alive(self.now) else ""
        elif args[0] == "screencapture":
            open(args[-1], "w").close()
        return subprocess.CompletedProcess(args, 0, out, "")

    def watch(self):
        argv = ["watch.py"] + ["%s=%s" % kv for kv in self.cfg.items()]
        with mock.patch.object(time, "time", lambda: 1000 + self.now), mock.patch.object(time, "sleep", self.sleep), \
                mock.patch.object(subprocess, "run", self.call), mock.patch.object(subprocess, "Popen", self.call), \
                mock.patch.object(sys, "argv", argv), warnings.catch_warnings():
            # it reads the game's log until it ends, and leaves closing it to python
            warnings.simplefilter("ignore", ResourceWarning)
            runpy.run_path(os.path.join(REPO, "titles", "games", "watch.py"))
        return read_json(os.path.join(self.run_dir, "watch.json"))


def drawing(t, since=0, pid=50, first=0):
    return "2026-12-03 16:22:20.759 wine[%d:1] metal-HUD: %d,498.00,1085.02,8.33,1.38,\n" % (pid, first + (t - since) * 100)


class Watch(unittest.TestCase):
    def test_a_game_without_menus(self):
        mac = Mac(self, lambda t: [GAME] if t >= 2 else [], lambda t: drawing(t) if t >= 3 else "", keys="1:enter 3:right:500")
        r = mac.watch()
        self.assertEqual((r["state"], r["main_at"], r["ready_at"], r["shot_at"]), ("ran", 2.0, 5.0, 4.0))
        self.assertEqual(mac.keys, [(6.0, "enter"), (8.0, "right")])
        self.assertEqual((r["front_app"], r["in_front"]), ("Terminal", 0.0))

    def test_a_window_title_with_a_unicode_line_break(self):
        r = Mac(self, lambda t: [dict(GAME, title="Two\u2028lines\x85")], drawing).watch()
        self.assertEqual((r["state"], r["window"]["title"]), ("ran", "Two\u2028lines\x85"))

    def test_an_error_box_ends_the_run_and_a_splash_does_not(self):
        r = Mac(self, lambda t: [SMALL]).watch()
        self.assertEqual((r["state"], r["end"]), ("dialog", 20.5))
        # a splash at the start and a second small window much later, then the game
        def windows(t):
            return [SMALL] if t < 3 or 22 <= t < 26 else [GAME] if t >= 26 else []
        self.assertEqual(Mac(self, windows, drawing).watch()["state"], "ran")

    def test_a_game_that_starts_counting_after_its_launcher(self):
        # the launcher got to frame 90000 and stopped there
        def log(t):
            return drawing(t, first=90000, pid=49) if t < 5 else drawing(t, since=5)
        r = Mac(self, lambda t: [GAME] if t >= 5 else [], log).watch()
        self.assertEqual((r["state"], r["ready_at"]), ("ran", 5.0))

    def test_a_stalled_loading_screen_is_not_ready(self):
        r = Mac(self, lambda t: [GAME], lambda t: drawing(1)).watch()
        self.assertEqual((r["state"], r["ready_at"]), ("stalled", None))

    def test_ends_without_a_game(self):
        self.assertEqual(Mac(self, lambda t: []).watch()["state"], "no-window")
        self.assertEqual(Mac(self, lambda t: [], alive=lambda t: t < 4).watch()["state"], "exited")
        self.assertEqual(Mac(self, lambda t: [GAME] if t < 6 else [], drawing).watch()["state"], "window-gone")
        self.assertEqual(Mac(self, lambda t: [dict(GAME, onscreen=False)], drawing).watch()["state"], "hidden")

    def test_menus(self):
        def text(t):
            return ["NEW GAME"] if t < 12 else ["Loading"] if t < 20 else []
        r = Mac(self, lambda t: [GAME], drawing, text, menu="new game=space\nLoading=").watch()
        self.assertEqual((r["state"], r["waiting_for"]), ("ran", None))
        self.assertGreaterEqual(r["play_at"], 20)
        r = Mac(self, lambda t: [GAME], drawing, lambda t: ["NEW GAME"], menu="new game=space\nLoading=").watch()
        self.assertEqual((r["state"], r["waiting_for"]), ("menu-stuck", "Loading"))

    def test_knobs_that_do_not_parse_are_explained(self):
        for cfg in ({"menu": "NEW GAME"}, {"keys": "14enter"}, {"keys": "x:enter"}, {"keys": "nan:enter"}):
            with self.assertRaises(SystemExit) as got:
                Mac(self, lambda t: [GAME], drawing, **cfg).watch()
            self.assertIn(next(iter(cfg)).upper(), str(got.exception))


if __name__ == "__main__":
    unittest.main()
