# the three run.sh files from start to end, with a stand-in for wine and for the title
import json, os, signal, subprocess, time, unittest

from helpers import Lab, read_json, script, write

PROBE = {"driver": "vulkan", "adapter": "Apple M5", "api_version": "1.4.368", "frames": 300, "p50_ms": 1.875, "p95_ms": 7.94}
DONE = "SMOKE_DONE " + json.dumps(PROBE)
STUBBORN = "trap '' TERM\necho started\nwhile :; do sleep 0.2; done"


def running(pid):
    # Z is a dead process that nobody has collected yet
    state = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdout=subprocess.PIPE, text=True).stdout.strip()
    return state != "" and not state.startswith("Z")


class Runner(unittest.TestCase):
    runner = title = None

    def setUp(self):
        self.lab = Lab(self)
        self.lab.add_wine("wine-devel-11.21", "wine-sikarugir-11.0_1", "wine-sikarugir-11.0_1-dxmt-0.80")
        self.lab.add_kosmickrisp("20261102")
        self.run_sh = self.lab.path("titles", self.title, "run.sh")
        self.addCleanup(self.end_leftovers)

    def result(self, name):
        return read_json(self.lab.results(self.title, name + ".json"))

    def pids(self):
        with open(os.path.join(self.lab.tmp, "pids")) as f:
            return [int(line) for line in f]

    def end_leftovers(self):
        # a game that a runner failed to stop would go on for good
        if os.path.exists(os.path.join(self.lab.tmp, "pids")):
            for pid in filter(running, self.pids()):
                os.kill(pid, signal.SIGKILL)

    def check_interrupt(self, variant, **env):
        # ctrl-c, or closing the terminal, must not leave the game running
        run = self.lab.start("sh", self.run_sh, variant, **env)
        self.addCleanup(run.kill)
        until = time.time() + 20
        while not os.path.exists(os.path.join(self.lab.tmp, "pids")) and time.time() < until:
            time.sleep(0.1)
        time.sleep(0.5)
        run.send_signal(signal.SIGTERM)
        out, err = run.communicate(timeout=40)
        self.assertEqual(run.returncode, 130, out + err)
        self.assertEqual([p for p in self.pids() if running(p)], [])


class Godot(Runner):
    title = "godot-smoke"

    def setUp(self):
        super().setUp()
        write(self.lab.path("cache", "stack", "godot-4.5-win64", "Godot_v4.5-stable_win64.exe"), "exe")

    def go(self, variant="sikarugir-vulkan-kosmickrisp", **env):
        return self.lab.run("sh", self.run_sh, variant, **env)

    def native(self, body):
        script(self.lab.path("cache", "stack", "godot-4.5-macos", "Godot.app", "Contents", "MacOS", "Godot"),
               'echo $$ >> "$LAB_TMP/pids"\n' + body)

    def test_pass_and_fallback(self):
        self.lab.game("echo SMOKE_READY\necho '%s'" % DONE)
        got = self.go()
        self.assertEqual(got.returncode, 0, got.stderr)
        r = self.result("sikarugir-vulkan-kosmickrisp")
        self.assertEqual((r["verdict"], r["exit"], r["probe"]), ("pass", 0, PROBE))
        self.assertNotIn("log_tail", r)
        self.go("sikarugir-d3d12-vkd3d")
        self.assertEqual(self.result("sikarugir-d3d12-vkd3d")["verdict"], "fallback")

    def test_a_cut_off_result_line_is_a_failed_run_not_a_crash(self):
        self.lab.game("echo '%s'\nexit 3" % DONE[:60])
        got = self.go()
        self.assertEqual(got.returncode, 0, got.stderr)
        r = self.result("sikarugir-vulkan-kosmickrisp")
        self.assertEqual((r["verdict"], r["exit"], r["probe"]), ("fail", 3, None))
        self.assertEqual(r["log_tail"], [DONE[:60]])

    def test_godots_own_log_is_used_when_the_terminal_misses_the_result(self):
        self.lab.game("log=${3#Z:}\necho SMOKE_READY | tee \"$log\"\necho '%s' >> \"$log\"" % DONE)
        self.go()
        self.assertEqual(self.result("sikarugir-vulkan-kosmickrisp")["verdict"], "pass")

    def test_a_native_run_that_hangs_is_stopped(self):
        # a WINEPREFIX of the caller has nothing to do with a run without wine
        self.native(STUBBORN)
        got = self.go("native-metal", LIMIT=1, WINEPREFIX=self.lab.tmp)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(self.result("native-metal")["verdict"], "timeout")
        self.assertEqual([p for p in self.pids() if running(p)], [])

    def test_a_time_limit_that_is_no_number_is_refused(self):
        self.lab.game("sleep 5")
        for limit in ("2m", "1.5", "-1"):
            got = self.go(LIMIT=limit)
            self.assertEqual(got.returncode, 2, got.stderr)
            self.assertIn("LIMIT", got.stderr)

    def test_the_result_does_not_carry_the_home_folder_or_user_name(self):
        name = self.lab.run("id", "-un").stdout.strip()
        # printf and not echo, which takes the \t of \temp for a tab in some shells
        self.lab.game("printf '%%s\\n' 'cannot open %s/x.txt' 'C:\\users\\%s\\Temp'\nexit 1" % (self.lab.home, name))
        self.go()
        self.assertEqual(self.result("sikarugir-vulkan-kosmickrisp")["log_tail"],
                         ["cannot open ~/x.txt", "C:\\users\\user\\Temp"])

    def test_interrupt(self):
        self.lab.game(STUBBORN)
        self.check_interrupt("sikarugir-vulkan-kosmickrisp")


class Unreal(Runner):
    title = "unreal-blocks"

    def setUp(self):
        super().setUp()
        write(self.lab.path("cache", "titles", "ue4-blocks", "Blocks", "WindowsNoEditor", "Blocks", "Binaries", "Win64",
                            "Blocks.exe"), "exe")
        # wine Blocks.exe Blocks -d3d11 ... -abslog=Z:<log>. the working folder is the one of the exe.
        self.engine = '\n'.join([
            'for a; do case "$a" in -abslog=Z:*) log=${a#-abslog=Z:} ;; esac; done',
            'mkdir -p ../../Saved/Profiling/CSV ../../Saved/Screenshots/Windows',
            'echo shot > ../../Saved/Screenshots/Windows/a.png',
            'printf "FrameTime,GPUTime\\n9,5\\n9,5\\n4,2\\n4,2\\n" > ../../Saved/Profiling/CSV/a.csv', ''])

    def test_a_capture_that_ends_by_itself(self):
        self.lab.game(self.engine + 'echo "LogInit: Engine Version: 4.27.2-0" > "$log"')
        got = self.lab.run("sh", self.run_sh, "ue4-d3d11-dxmt", FRAMES=4)
        self.assertEqual(got.returncode, 0, got.stderr)
        r = self.result("ue4-d3d11-dxmt")
        self.assertEqual((r["verdict"], r["engine"], r["frames"]["FrameTime_p50_ms"]), ("pass", "4.27.2-0", 4.0))
        self.assertTrue(os.path.exists(self.lab.results("unreal-blocks", "ue4-d3d11-dxmt.jpg")))

    def test_the_end_of_the_capture_is_seen_in_a_utf_16_log(self):
        # unreal 4 stays open after the capture, and picks utf-16 for a log with non-ascii text
        write(os.path.join(self.lab.tmp, "ue.log"), "LogInit: J\u00fcrgen\r\nLogCsv: CSV finalize time : 0.1\r\n".encode("utf-16"))
        self.lab.game(self.engine + 'cp "$LAB_TMP/ue.log" "$log"\nexec sleep 30')
        got = self.lab.run("sh", self.run_sh, "ue4-d3d11-dxmt", FRAMES=4, LIMIT=8)
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(self.result("ue4-d3d11-dxmt")["verdict"], "pass")

    def test_numbers_are_checked(self):
        for env in ({"LIMIT": "soon"}, {"FRAMES": "1e3"}):
            self.assertEqual(self.lab.run("sh", self.run_sh, "ue4-d3d11-dxmt", **env).returncode, 2)

    def test_interrupt(self):
        self.lab.game(STUBBORN)
        self.check_interrupt("ue4-d3d11-dxmt")


WATCH = {
    "state": "ran", "start": 0, "main_at": 1.0, "ready_at": 2.0, "play_at": 2.0, "end": 10.0, "shot_at": 6.0,
    "window": {"title": "Quake", "w": 1280, "h": 748}, "windows": [], "keys": [], "waiting_for": None,
    "screen_text": [], "in_front": 0.0, "lid_closed": False, "thermal_max": 0, "front_app": "Terminal"}


class Games(Runner):
    title = "games"

    def setUp(self):
        super().setUp()
        self.games = os.path.join(self.lab.tmp, "my games")
        src = os.path.join(self.lab.tmp, "store", "Quake")
        write(os.path.join(src, "bin", "quake.exe"), "exe")
        info = {"game_directory": src, "game_executable": "bin/quake.exe", "game_parameters": ["-one two"],
                "egl_parameters": ["-AUTH_PASSWORD=secret", "-epicusername=Some One"], "user_parameters": []}
        write(os.path.join(self.lab.tmp, "info.json"), json.dumps(info))
        script(self.lab.path("cache", "tools", "venv", "bin", "legendary"), 'cat "$LAB_TMP/info.json"')
        script(self.lab.path("cache", "tools", "macwin"), "exit 0")
        # the watcher has tests of its own
        write(os.path.join(self.lab.tmp, "watch.json"), json.dumps(WATCH))
        self.watcher("import shutil, sys, time\ntime.sleep(1)\n"
                     "shutil.copy('%s/watch.json', [a[4:] for a in sys.argv if a.startswith('run=')][0])" % self.lab.tmp)

    def watcher(self, body):
        write(self.lab.path("titles", "games", "watch.py"), body)

    def go(self, variant="quake-d3d11-dxmt", **env):
        return self.lab.run("sh", self.run_sh, variant, **dict({"GAMES_DIR": self.games}, **env))

    def test_a_run_from_start_to_end(self):
        self.lab.game('for a; do echo "arg <$a>"; done\necho "DirectX 11 Initialized"\nexec sleep 30')
        got = self.go()
        self.assertEqual(got.returncode, 0, got.stderr)
        r = self.result("quake-d3d11-dxmt")
        self.assertEqual((r["verdict"], r["game"], r["wine"]),
                         ("pass", "Quake (2021 rerelease)", "wine-sikarugir-11.0_1-dxmt-0.80"))
        with open(self.lab.results("games", "quake-d3d11-dxmt.log")) as f:
            args = [line.strip() for line in f if line.startswith("arg")]
        self.assertEqual(args, ["arg <quake.exe>", "arg <-one two>", "arg <-AUTH_PASSWORD=secret>",
                                "arg <-epicusername=Some One>", "arg <+map>", "arg <e1m1>"])
        self.assertEqual(self.secrets(), [])

    def secrets(self):
        return subprocess.run(["grep", "-rl", "secret", self.games], stdout=subprocess.PIPE,
                              universal_newlines=True).stdout.splitlines()

    def test_the_sign_in_code_does_not_stay_when_the_run_stops_early(self):
        write(os.path.join(self.lab.tmp, "wineboot-breaks"), "")
        self.assertNotEqual(self.go().returncode, 0)
        self.assertEqual(self.secrets(), [])

    def test_a_relative_games_folder(self):
        self.lab.game('echo "DirectX 11 Initialized"\nexec sleep 30')
        got = self.go(GAMES_DIR="relative")
        self.assertEqual(got.returncode, 0, got.stderr)
        self.assertEqual(self.result("quake-d3d11-dxmt")["verdict"], "pass")

    def test_an_earlier_result_stays_whole_when_the_watcher_stops_early(self):
        for end in (".json", ".jpg"):
            write(self.lab.results("games", "quake-d3d11-dxmt" + end), "earlier")
        self.watcher("raise SystemExit('macwin went away')")
        self.lab.game("exec sleep 30")
        got = self.go()
        self.assertNotEqual(got.returncode, 0)
        self.assertNotIn("Traceback", got.stderr)
        self.assertIn("no result", got.stderr)
        for end in (".json", ".jpg"):
            with open(self.lab.results("games", "quake-d3d11-dxmt" + end)) as f:
                self.assertEqual(f.read(), "earlier")
        self.assertEqual([p for p in self.pids() if running(p)], [])

    def test_knobs_are_checked_before_anything_starts(self):
        for env in ({"LIMIT": "x"}, {"PLAY": "nan"}, {"TAG": "a/b"}):
            self.assertEqual(self.go(**env).returncode, 2, env)
        self.assertFalse(os.path.exists(os.path.join(self.lab.tmp, "wine-calls")))

    def test_interrupt(self):
        self.watcher("import time\ntime.sleep(3)")
        self.lab.game(STUBBORN)
        self.check_interrupt("quake-d3d11-dxmt", GAMES_DIR=self.games)

    def test_every_listed_run_has_a_setup(self):
        listed = self.lab.run("sh", self.run_sh, "list").stdout.split()
        self.assertIn("quake-d3d11-dxmt", listed)
        self.lab.game("exit 1")
        for variant in listed:
            got = self.go(variant, TAG="a/b")
            self.assertIn("TAG may only", got.stderr, variant)


del Runner


if __name__ == "__main__":
    unittest.main()
