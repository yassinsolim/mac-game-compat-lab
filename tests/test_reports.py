# the scripts that turn logs into numbers and verdicts: titles/*/report.py and tools/summary.py
import datetime, json, os, struct, unittest

from helpers import Lab, read_json, write

START = datetime.datetime(2026, 12, 3, 16, 0, 0, tzinfo=datetime.timezone.utc).timestamp()


def hud(at, first, *pairs, pid=3363, end="\n"):
    # one line of apple's metal hud, <at> seconds into the run
    when = datetime.datetime.fromtimestamp(START + at, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    numbers = ["%d" % first, "498.00", "1085.02"] + ["%.2f" % x for pair in pairs for x in pair]
    return "%s wine[%d:83125730] metal-HUD: %s%s" % (when, pid, ",".join(numbers), end)


def steady(begin, end, fps, first=1000, gpu=2.0, **kw):
    # a line every half second
    return "".join(hud(begin + i / 2, first + i * fps // 2, *[(8.33, gpu)] * 96, **kw) for i in range(int((end - begin) * 2) + 1))


def bmp(colour, width=160, height=90):
    # colour(x, y) -> brightness. rows are stored bottom up and padded to four bytes.
    stride = (width * 3 + 3) // 4 * 4
    rows = b"".join(b"".join(bytes([colour(x, y)] * 3) for x in range(width)).ljust(stride, b"\0")
                    for y in reversed(range(height)))
    return (b"BM" + struct.pack("<IHHI", 54 + len(rows), 0, 0, 54)
            + struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(rows), 0, 0, 0, 0) + rows)


class Games(unittest.TestCase):
    def setUp(self):
        self.lab = Lab(self)

    def report(self, log="", picture=None, check=True, **changes):
        tmp = self.lab.tmp
        # ready after 10 seconds, over after 50: seconds 30 to 50 are measured
        watch = {"state": "ran", "start": START, "main_at": 5.04, "ready_at": 10.0, "play_at": 10.0, "end": 50.0,
                 "shot_at": 38.0, "window": {"title": "Quake", "w": 1280, "h": 748}, "windows": [], "keys": [],
                 "waiting_for": None, "screen_text": [], "in_front": 0.0, "lid_closed": False, "thermal_max": 0,
                 "front_app": "Terminal"}
        cfg = {"name": "quake-d3d11-dxmt", "title": "Quake", "engine": "KEX", "api": "d3d11", "wine": "wine-x",
               "vulkan": "none", "exit": "0", "facts": "", "expect": "", "notes": "", "game_log": "", "links": ""}
        for k, v in changes.items():
            (watch if k in watch else cfg)[k] = v
        env = {}
        shot = os.path.join(tmp, "shot.png")
        if picture:
            write(shot, "png")
            env["FAKE_BMP"] = write(os.path.join(tmp, "picture.bmp"), picture)
        cfg.update(watch=write(os.path.join(tmp, "watch.json"), json.dumps(watch)), shot=shot,
                   log=write(os.path.join(tmp, "run.log"), log), out=os.path.join(tmp, "out.json"))
        got = self.lab.python(self.lab.path("titles", "games", "report.py"), *["%s=%s" % kv for kv in cfg.items()], **env)
        self.assertEqual(got.returncode, 0, got.stderr)
        return read_json(cfg["out"])

    def test_frames_over_time_in_the_measured_half(self):
        # the first half runs at another speed and must not count
        r = self.report(steady(10, 29.5, 60) + steady(30, 50, 200, first=9000))
        self.assertEqual(r["verdict"], "pass")
        self.assertEqual(r["frames"], {"seconds": 20.0, "presented": 4000, "fps": 200.0, "frame_ms": 5.0,
                                       "fps_low": 200.0, "gpu_ms_p50": 2.0, "gpu_ms_p95": 2.0})

    def test_only_new_frames_count_for_the_gpu_time(self):
        # 10 new frames in the second line, the other 86 were in the line before already
        lines = hud(30, 100, *[(8.33, 1.0)] * 96) + hud(31, 110, *[(8.33, 50.0)] * 86, *[(8.33, 3.0)] * 10)
        frames = self.report(lines + hud(49, 2000, *[(8.33, 3.0)] * 96))["frames"]
        self.assertEqual((frames["gpu_ms_p50"], frames["gpu_ms_p95"]), (3.0, 3.0))
        self.assertEqual(frames["fps_low"], 10.0)

    def test_damaged_hud_lines_are_left_out(self):
        good = steady(30, 50, 100)
        damaged = (hud(40.1, 3000)[:-10] + "\n"                     # stops inside the header numbers
                   + hud(40.3, 3000, (8.33, 2.0))[:-1] + ".7.1,\n"  # two writers in one line
                   + hud(40.4, 3000)[:-22] + ",,,,\n"               # no frame number left in front of it
                   + hud(49.9, 4)[:60])                             # the log ends in the middle of a line
        self.assertEqual(self.report(good + damaged)["frames"], self.report(good)["frames"])

    def test_a_line_that_lost_its_last_frames_still_tells_the_time(self):
        cut = hud(40.2, 2020, (8.33, 2.0))[:-5] + "\n"
        whole = steady(30, 50, 100)
        first_half = steady(30, 40, 100)
        self.assertEqual(self.report(first_half + cut + whole[len(first_half):])["frames"], self.report(whole)["frames"])

    def test_the_last_line_cut_in_its_frame_number(self):
        cut = hud(50, 123456, (8.33, 2.0)).split("3456")[0]
        r = self.report(steady(30, 49.5, 100) + cut)
        self.assertEqual((r["verdict"], r["frames"]["fps"]), ("pass", 100.0))

    def test_hud_lines_without_frames(self):
        r = self.report(hud(31, 100) + hud(49, 1900))
        self.assertEqual((r["frames"]["fps"], r["frames"]["gpu_ms_p50"]), (100.0, None))

    def test_a_frame_count_that_starts_over(self):
        r = self.report(steady(30, 39.5, 100, first=90000) + steady(40, 50, 100, first=0))
        self.assertEqual((r["verdict"], r["frames"]["fps"], r["frames"]["fps_low"]), ("pass", 100.0, 100.0))
        self.assertEqual(r["frames"]["presented"], 1950)

    def test_another_process_with_a_hud_is_kept_apart(self):
        game = steady(30, 50, 100)
        launcher = steady(30.25, 49.75, 10, first=500000, pid=99)
        mixed = "\n".join(sorted((game + launcher).splitlines())) + "\n"
        self.assertEqual(self.report(mixed)["frames"], self.report(game)["frames"])

    def test_a_game_that_stops_drawing_is_frozen(self):
        self.assertEqual(self.report(steady(10, 28, 60))["verdict"], "frozen")
        self.assertEqual(self.report(steady(10, 40, 60))["verdict"], "frozen")
        self.assertEqual(self.report(steady(10, 48, 60))["verdict"], "pass")

    def test_no_hud_is_not_frozen(self):
        r = self.report("nothing\n")
        self.assertEqual((r["verdict"], r["frames"]), ("pass", None))

    def test_picture(self):
        r = self.report(picture=bmp(lambda x, y: 0))
        self.assertEqual((r["verdict"], r["image"]["blank"]), ("blank", True))
        r = self.report(picture=bmp(lambda x, y: 200 if x < 60 else 20))
        self.assertEqual((r["verdict"], r["image"]["blank"]), ("pass", False))
        self.assertEqual(len(r["image"]["grid"]), 32)
        self.assertEqual((r["image"]["grid"][0], r["image"]["grid"][7]), (200, 20))

    def test_verdict_order(self):
        good = steady(10, 50, 60)
        box = [{"title": "Program Error", "w": 300, "h": 200, "at": 3}]
        self.assertEqual(self.report(good, windows=box)["verdict"], "fail")
        for state in ("dialog", "exited", "window-gone", "menu-stuck", "no-window", "stalled", "hidden"):
            self.assertEqual(self.report(good, state=state)["verdict"], "fail")
        self.assertEqual(self.report(good, expect="DirectX 11 Initialized")["verdict"], "fallback")
        self.assertEqual(self.report(good + "DirectX 11 Initialized\n", expect="DirectX 11 Initialized")["verdict"], "pass")

    def test_the_settings_a_game_wrote_in_utf_16(self):
        ini = os.path.join(self.lab.tmp, "GameUserSettings.ini")
        write(ini, "[Name]\r\nPlayer=J\u00fcrgen\r\nsg.ResolutionQuality=87\r\n".encode("utf-16"))
        self.assertEqual(self.report(facts=r"^sg\.", game_log=ini)["facts"], ["sg.ResolutionQuality=87"])

    def test_nothing_personal_gets_into_a_result(self):
        user = self.lab.run("id", "-un").stdout.strip()
        log = "\n".join([
            "a %s/Games/x" % self.lab.home,
            "b Z:%s\\Games" % self.lab.home.replace("/", "\\"),
            "c C:\\users\\%s, C:\\\\users\\\\%s\\\\x" % (user, user),
            "d %sbody/x" % self.lab.home,
            'e -epicusername="Some One" -epicuserid=abc -epiclocale=en',
            "f \"-epicusername=Some One\" -AUTH_PASSWORD=s3cret '-AUTH_LOGIN=me too' end",
            "g id 0123456789abcdef0123456789abcdef"]) + "\n"
        r = self.report(log, state="exited", screen_text=["%s/x" % self.lab.home])
        self.assertEqual(r["log_tail"], [
            "a ~/Games/x", "b Z:~\\Games", "c C:\\users\\user, C:\\\\users\\\\user\\\\x", "d %sbody/x" % self.lab.home,
            "e -epicusername= -epicuserid= -epiclocale=en",
            "f \"-epicusername=\" -AUTH_PASSWORD= '-AUTH_LOGIN=' end", "g id <id>"])
        self.assertEqual(r["screen_text"], ["~/x"])

    def test_links_lose_what_follows_the_address(self):
        links = write(os.path.join(self.lab.tmp, "links"), "https://a.example/x?token=1\nhttps://a.example/x#2\n\nmailto:b\n")
        self.assertEqual(self.report(links=links)["links"], ["https://a.example/x", "mailto:b"])


class Unreal(unittest.TestCase):
    def setUp(self):
        self.lab = Lab(self)

    def report(self, table, log="LogD3D11RHI: up\n", state="done", frames=4):
        tmp = self.lab.tmp
        path = "" if table is None else write(os.path.join(tmp, "a.csv"), table)
        out = os.path.join(tmp, "out.json")
        got = self.lab.python(self.lab.path("titles", "unreal-blocks", "report.py"), "ue4-d3d11-dxmt", "d3d11", state, "0", "7",
                              "wine-x", "none", write(os.path.join(tmp, "wine.log"), ""),
                              write(os.path.join(tmp, "ue.log"), log), path, str(frames), out)
        self.assertEqual(got.returncode, 0, got.stderr)
        return read_json(out)

    def test_second_half_is_measured(self):
        r = self.report("EVENTS,FrameTime,GPUTime\n,90,80\n,70,60\n,10,5\n,20,6\n")
        self.assertEqual(r["verdict"], "pass")
        self.assertEqual(r["frames"], {
            "recorded": 4, "measured": 2,
            "FrameTime_p50_ms": 20.0, "FrameTime_p95_ms": 20.0, "FrameTime_max_ms": 20.0,
            "GPUTime_p50_ms": 6.0, "GPUTime_p95_ms": 6.0, "GPUTime_max_ms": 6.0})

    def test_unreal_5_repeats_its_header_with_more_columns_at_the_end(self):
        r = self.report("EVENTS,FrameTime\n,1\n,1\n,2,9\n,2,9\nEVENTS,FrameTime,Late\n[Platform],Windows,[x],%s\n" % ("y" * 200000))
        self.assertEqual((r["verdict"], r["frames"]["recorded"], r["frames"]["FrameTime_max_ms"]), ("pass", 4, 2.0))

    def test_values_that_are_no_numbers_do_not_count(self):
        r = self.report("FrameTime,GPUTime\n1,1\nnan,1\n2,inf\nx,1\n2,1\n3\n3,1\n3,1\n", frames=4)
        self.assertEqual((r["verdict"], r["frames"]["recorded"], r["frames"]["FrameTime_max_ms"]), ("pass", 4, 3.0))

    def test_a_table_without_its_header_or_with_a_hole(self):
        self.assertIsNone(self.report("1,2\n3,4\n")["frames"])
        self.assertIsNone(self.report("\n")["frames"])
        self.assertIsNone(self.report(b"\0" * 64)["frames"])
        self.assertEqual(self.report(b"FrameTime,GPUTime\n1,1\n1,1\n" + b"\0" * 9)["frames"]["recorded"], 2)

    def test_pass_means_every_frame_was_rendered(self):
        half = "FrameTime\n1\n1\n"
        self.assertEqual(self.report(half)["verdict"], "partial")
        self.assertEqual(self.report(half, state="timeout")["verdict"], "partial")
        r = self.report(half, log="[2026.12.02-10.00.00:000][ 12]LogWindows: Error: x\nFatal error!\nGPU gone\n")
        self.assertEqual((r["verdict"], r["fatal"]), ("fail", ["Fatal error! GPU gone"]))
        self.assertEqual(r["last_frame"], 12)

    def test_without_frames(self):
        self.assertEqual(self.report(None)["verdict"], "fail")
        self.assertEqual(self.report(None, state="timeout")["verdict"], "timeout")
        self.assertEqual(self.report(None, log="Assertion failed: x\n", state="timeout")["verdict"], "fail")

    def test_what_the_engine_says_about_itself(self):
        r = self.report(None, log="LogInit: Engine Version: 5.8.2-1+++UE5\r\nLogD3D12RHI: up\r\n"
                                  "LogRHI: Using RHI with Max Feature Level SM5\r\nLogD3D12RHI:   Description : Apple M5\r\n"
                                  "LogD3D12RHI: Max supported Feature Level 11_0, \u00fc\r\nEngine is initialized\r\n")
        self.assertEqual((r["engine"], r["rhi"], r["adapter"], r["feature_level"], r["engine_tier"], r["engine_initialized"]),
                         ("5.8.2-1+++UE5", "D3D12", "Apple M5", "11_0", "SM5", True))

    def test_the_home_folder_stays_out(self):
        r = self.report(None, log="Fatal error: Z:%s/lab/x.pak\n" % self.lab.home)
        self.assertEqual((r["fatal"], r["ue_log_tail"]), (["Fatal error: Z:~/lab/x.pak"], ["Fatal error: Z:~/lab/x.pak"]))


class Summary(unittest.TestCase):
    def setUp(self):
        self.lab = Lab(self)

    def game(self, path, verdict="pass", grid=10):
        write(self.lab.results("games", "quake-%s.json" % path), json.dumps({
            "variant": "quake-" + path, "verdict": verdict, "wine": "wine-x", "vulkan_driver": "none", "ready_after_s": 5,
            "frames": None, "image": {"grid": [grid] * 32}}))

    def summary(self):
        return self.lab.python(self.lab.path("tools", "summary.py"), "TestMac1,1")

    def pictures(self):
        rows = [line for line in self.summary().stdout.splitlines() if line.startswith("| quake-")]
        return [line.split(" | ")[-1].strip(" |") for line in rows]

    def test_pictures_are_compared_with_dxmt(self):
        self.game("d3d11-dxmt")
        self.game("d3d11-dxvk", grid=14)
        self.game("vulkan", "fail", grid=99)
        self.assertEqual(self.pictures(), ["reference", "4.0", ""])

    def test_without_a_good_dxmt_run_there_is_nothing_to_compare_with(self):
        self.game("d3d11-dxvk", grid=14)
        self.game("vulkan")
        self.assertEqual(self.pictures(), ["", ""])
        # the capture of a failed run shows an error box
        self.game("d3d11-dxmt", "fail")
        self.assertEqual(self.pictures(), ["", "", ""])

    def test_a_damaged_result_is_named_and_the_rest_still_printed(self):
        self.game("d3d11-dxmt")
        write(self.lab.results("games", "quake-vulkan.json"), '{"variant": "quake-vul')
        got = self.summary()
        self.assertIn("| quake-d3d11-dxmt |", got.stdout)
        self.assertIn("quake-vulkan.json", got.stderr)
        self.assertNotIn("Traceback", got.stderr)
        self.assertEqual(got.returncode, 1)


if __name__ == "__main__":
    unittest.main()
