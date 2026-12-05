# turn one game run into a result json. called by run.sh. arguments are key=value pairs.
import datetime, getpass, json, os, re, subprocess, sys, tempfile

cfg = dict(a.split("=", 1) for a in sys.argv[1:])
watch = json.load(open(cfg["watch"]))


def scrub(text):
    # results are committed, so keep the home folder and the user name out of anything taken from a log or the screen
    text = text.replace(os.path.expanduser("~"), "~").replace(os.path.expanduser("~").replace("/", "\\"), "~")
    # what the store's launcher passes on the command line: the account, and on an online start a sign-in code
    text = re.sub(r"(?i)(-AUTH_PASSWORD|-AUTH_LOGIN|-epicusername|-epicuserid)=[^\s\"'<]*", r"\1=", text)
    # ids of accounts, machines and store entries are 32 hex digits (unreal's crash reporter shows one)
    text = re.sub(r"\b[0-9a-fA-F]{32}\b", "<id>", text)
    # the windows side has its own user folder, C:\users\<name>
    return re.sub(r"(?i)(?<=[\\/])%s(?=[\\/\s\"']|$)" % re.escape(getpass.getuser()), "user", text, flags=re.M)


def read(path):
    if not path or not os.path.isfile(path):
        return ""
    return scrub(open(path, errors="replace").read())


def percentile(values, p):
    return round(values[min(len(values) - 1, int(len(values) * p))], 2)


def hud_frames(text, begin, end):
    # the metal hud writes a line like this a few times a second:
    #   2026-12-03 16:22:20.759 wine[3363:83125730] metal-HUD: 4011,498.00,1085.02,8.33,1.38,8.33,1.36,...
    # = number of the first frame listed, two memory sizes, then present interval and gpu time of the last ~96 frames.
    # the frame number counts presents. the intervals are what the display showed, so above the refresh rate they
    # say nothing about how fast the game renders. frames over time does (checked against unreal's own csv).
    rows = []
    for m in re.finditer(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\.\d+) .*metal-HUD: ([\d.,]+)", text, re.M):
        when = datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S.%f").timestamp()
        fields = m.group(2).split(",")
        rows.append((when, int(fields[0]), [float(x) for x in fields[4::2]]))
    measured = [r for r in rows if begin <= r[0] <= end]
    if len(measured) < 2:
        return len(rows), None
    rates = []
    gpu = []
    for (t0, n0, _), (t1, n1, times) in zip(measured, measured[1:]):
        if t1 > t0 and n1 > n0:
            rates.append((n1 - n0) / (t1 - t0))
            # lines overlap, only the frames since the line before are new
            gpu += times[-(n1 - n0):]
    seconds = measured[-1][0] - measured[0][0]
    count = measured[-1][1] - measured[0][1]
    if not rates or not count:
        return len(rows), None
    gpu.sort()
    return len(rows), {
        "seconds": round(seconds, 1), "presented": count,
        "fps": round(count / seconds, 1), "frame_ms": round(1000 * seconds / count, 2),
        # the slowest stretch between two hud lines, about a third of a second
        "fps_low": round(min(rates), 1),
        "gpu_ms_p50": percentile(gpu, 0.5), "gpu_ms_p95": percentile(gpu, 0.95),
    }


def image_check(png):
    # no image library on a stock mac python: let sips shrink the capture to a bmp and read that by hand
    if not os.path.isfile(png):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        bmp = os.path.join(tmp, "small.bmp")
        subprocess.run(["sips", "-s", "format", "bmp", "-z", "90", "160", png, "--out", bmp], capture_output=True)
        if not os.path.isfile(bmp):
            return None
        data = open(bmp, "rb").read()
    offset = int.from_bytes(data[10:14], "little")
    width = int.from_bytes(data[18:22], "little", signed=True)
    height = abs(int.from_bytes(data[22:26], "little", signed=True))
    step = int.from_bytes(data[28:30], "little") // 8
    stride = (width * step + 3) // 4 * 4
    # the middle of the picture: no title bar, and no hud, which sits in the top right corner.
    # top and bottom cut alike, so it does not matter which way up the bmp is stored.
    left, right, top, bottom = int(width * 0.05), int(width * 0.7), int(height * 0.15), int(height * 0.85)
    values = []
    # brightness in 8x4 cells, enough to tell later whether two paths drew the same picture
    cells = [[] for _ in range(32)]
    for y in range(top, bottom):
        for x in range(left, right):
            p = offset + y * stride + x * step
            v = sum(data[p:p + 3]) / 3
            values.append(v)
            cells[(y - top) * 4 // (bottom - top) * 8 + (x - left) * 8 // (right - left)].append(v)
    mean = sum(values) / len(values)
    spread = (sum((v - mean) ** 2 for v in values) / len(values)) ** 0.5
    # one flat colour, usually black: frames are presented but nothing is drawn into them
    return {"mean": round(mean, 1), "spread": round(spread, 1), "blank": spread < 2,
            "grid": [round(sum(c) / len(c)) for c in cells]}


log = read(cfg["log"])
game_log = read(cfg["game_log"])
begin = end = 0
if watch["ready_at"] is not None:
    # measured is the second half of the time after the menus (or after the game was ready when it has none).
    # the first half is warmup and the recipe's key presses.
    ready = watch["start"] + (watch["play_at"] or watch["ready_at"])
    end = watch["start"] + watch["end"]
    begin = ready + (end - ready) / 2
hud_lines, frames = hud_frames(log, begin, end)
image = image_check(cfg["shot"])
# the text in the captured picture: tells a menu from the game, and quotes an error box
screen = [scrub(line)[:100] for line in watch["screen_text"]][:16]
# what the game asked the system to open: a web page, a mail, a file. nothing was opened, see tools/lab-open-link.
# kept only up to the first ? or #, what follows can carry ids and tokens of the store account.
links = []
for line in read(cfg["links"]).splitlines():
    place = re.split(r"[?#]", line.strip(), maxsplit=1)[0][:160]
    if place and place not in links:
        links.append(place)
facts = []
if cfg["facts"]:
    for line in (game_log + "\n" + log).splitlines():
        if re.search(cfg["facts"], line):
            # drop a clock time in front, some engines stamp every line
            line = re.sub(r"^[\d:.]+\s+", "", line.strip())[:160]
            if line not in facts:
                facts.append(line)

# wine's crash dialog. the game's own window can stay up behind it, and the run then looks like it ran.
crashed = any(w["title"] == "Program Error" for w in watch["windows"])
if watch["state"] != "ran" or crashed:
    verdict = "fail"
elif cfg["expect"] and not re.search(cfg["expect"], game_log + "\n" + log):
    # the game runs, but not on the renderer this path asked for
    verdict = "fallback"
elif image and image["blank"]:
    verdict = "blank"
elif hud_lines and not frames:
    # it presented frames earlier in the run and then stopped
    verdict = "frozen"
else:
    verdict = "pass"
result = {
    "variant": cfg["name"], "verdict": verdict, "state": watch["state"], "exit": int(cfg["exit"]),
    "game": cfg["title"], "engine": cfg["engine"], "api": cfg["api"],
    "wine": cfg["wine"], "vulkan_driver": cfg["vulkan"],
    "window": watch["window"],
    # seconds from launch until the window showed, until frames came without a break, and until the menus were done
    "window_after_s": watch["main_at"] and round(watch["main_at"], 1),
    "ready_after_s": watch["ready_at"] and round(watch["ready_at"], 1),
    "play_after_s": watch["play_at"] and round(watch["play_at"], 1),
    "frames": frames, "image": image, "screen_text": screen, "facts": facts[:8], "keys": watch["keys"],
    "in_front": watch["in_front"],
    # frame rates taken with the lid closed or while macos reports thermal pressure (0 = none) are not the
    # same thing as ones from a cool, open machine. the app in front matters too, see watch.py.
    "machine": {"lid_closed": watch.get("lid_closed"), "thermal_pressure_max": watch.get("thermal_max"),
                "front_app": watch.get("front_app")},
}
if cfg["notes"]:
    result["notes"] = cfg["notes"]
if watch["waiting_for"]:
    result["waiting_for"] = watch["waiting_for"]
if links:
    result["links"] = links[:8]
if verdict != "pass":
    # what the translation layers themselves complained about. the game's own log often just ends in a stack trace.
    layers = []
    for line in log.splitlines():
        if re.match(r"(err|warn):\s|info:\s+Skipping: |\[mvk-(error|warn)", line) and line[:240] not in layers:
            layers.append(line[:240])
    result["layer_messages"] = layers[:12]
    result["windows"] = watch["windows"]
    result["log_tail"] = [l[:240] for l in log.splitlines()
                          if l.strip() and "metal-HUD" not in l and "try_map_free_area" not in l][-10:]
    result["game_log_tail"] = [l[:240] for l in game_log.splitlines() if l.strip()][-10:]
with open(cfg["out"], "w") as f:
    json.dump(result, f, indent=2)
    f.write("\n")
note = cfg["title"]
if frames:
    note += ", %(fps)s fps (low %(fps_low)s), gpu p50 %(gpu_ms_p50)s ms" % frames
if verdict != "pass":
    note += ", " + watch["state"] + "".join(", window: " + t for t in sorted({w["title"] for w in watch["windows"]}))
    if crashed:
        note += ", the game crashed (wine's crash dialog came up)"
    if watch["state"] == "hidden":
        note += ", its window was not on the visible desktop (is another app in full screen?)"
    if watch["waiting_for"]:
        note += ", waiting for the text: " + watch["waiting_for"]
    if screen:
        note += ", on screen: " + " / ".join(screen[:4])
if links:
    note += ", asked to open: " + links[0]
if watch.get("lid_closed"):
    note += ", lid closed"
if watch.get("thermal_max"):
    note += ", thermal pressure %d" % watch["thermal_max"]
if watch.get("front_app"):
    note += ", in front: " + watch["front_app"]
print(cfg["name"], verdict, note)
