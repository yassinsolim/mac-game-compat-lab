# watch one game run for run.sh: wait until the game draws steadily, get through its menus, send the recipe's keys,
# capture the window. writes <run>/watch.json and <run>/shot.png. arguments are key=value pairs.
import json, os, re, subprocess, sys, time

cfg = dict(a.split("=", 1) for a in sys.argv[1:])
pid = cfg["pid"]
run = cfg["run"]
play = float(cfg["play"])
limit = float(cfg["limit"])
# menu steps, one "text on the screen=key" per line, in this order: when the text shows, the key is pressed.
# a step without a key ("text=") only waits for the text to come and go, for a loading screen or an intro.
menu = [line.rsplit("=", 1) for line in cfg["menu"].splitlines() if line.strip()]
for step in menu:
    if len(step) != 2:
        sys.exit('MENU has a line without "=": %s' % step[0])
# "15:enter 28:right:6000" = seconds after the menu steps (or after the game began to draw steadily), key,
# optional hold time in ms
keys = []
for k in cfg["keys"].split():
    m = re.match(r"(\d+(?:\.\d+)?):(\w+)(?::(\d+))?$", k)
    if not m:
        sys.exit("KEYS has an entry that is not seconds:key or seconds:key:ms: %s" % k)
    keys.append((float(m.group(1)), m.group(2), m.group(3) or "80"))
keys.sort()


def macwin(*args):
    return subprocess.run([cfg["macwin"], *args], capture_output=True, text=True).stdout


def json_lines(text):
    # not splitlines: a window title can have other characters in it that python takes for line ends
    return [json.loads(line) for line in text.split("\n") if line.strip()]


run_folder = os.path.realpath(run) + "/"
mine = set()
asked = {}


def in_this_run(pid):
    # another lab run may be going on at the same time. a process of this run has files open in the run's
    # folder: the game's own folder and the prefix are both in there. one that has none yet is asked again.
    if pid not in mine and time.time() - asked.get(pid, 0) >= 3:
        asked[pid] = time.time()
        if run_folder in subprocess.run(["lsof", "-p", str(pid), "-Fn"], capture_output=True, text=True).stdout:
            mine.add(pid)
    return pid in mine


def windows():
    # the ones without a title are wine's own helper windows
    found = json_lines(macwin("list", cfg["stack"]))
    return [w for w in found if w["title"] and in_this_run(w["pid"])]


def alive():
    # the launcher shell may not have collected a dead process yet, ps then shows it as Z
    stat = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True).stdout.strip()
    return bool(stat) and not stat.startswith("Z")


def capture(w, name="shot.png"):
    png = os.path.join(run, name)
    subprocess.run(["screencapture", "-x", "-o", "-l", str(w["id"]), png])
    return png


def is_game(w):
    # anything smaller counts as a dialog
    return w["w"] >= 640 and w["h"] >= 400


def screen_text(png, game):
    # the lines of text in a capture, top to bottom. for a game window without the title bar and without
    # the metal hud, which sits in the top right corner.
    lines = []
    for t in json_lines(macwin("text", png)):
        if game and (t["y"] < 0.04 or (t["x"] > 0.72 and t["y"] < 0.40)):
            continue
        lines.append(t["text"])
    return lines


def lid_closed():
    out = subprocess.run(["ioreg", "-r", "-k", "AppleClamshellState", "-d", "1"], capture_output=True, text=True).stdout
    found = re.search(r'"AppleClamshellState" = (\w+)', out)
    return found.group(1) == "Yes" if found else None


def thermal_pressure():
    # macos's own measure of how much heat is making it hold the machine back. 0 = not at all.
    out = subprocess.run(["notifyutil", "-g", "com.apple.system.thermalpressurelevel"],
                         capture_output=True, text=True).stdout.split()
    return int(out[-1]) if out and out[-1].isdigit() else None


def app_name(app_pid):
    out = subprocess.run(["ps", "-o", "comm=", "-p", app_pid], capture_output=True, text=True).stdout.strip()
    return os.path.basename(out) or None


log = open(cfg["log"], errors="replace")


def frame_numbers():
    # per process, the number of the newest frame in the metal hud lines written since the last call
    return {p: int(n) for p, n in re.findall(r"(?:\[(\d+)[^\]\n]*\] )?metal-HUD: (\d+),", log.read())}


start = time.time()
lid = lid_closed()
thermal = thermal_pressure()   # the highest level seen during the run
seen = {}
main = None       # the game window as last seen
main_at = None
ready_at = None   # when the game began to present frames without a break
play_at = None    # when the menu steps were done. the timed keys, the capture and the run length count from here.
step_at = None    # when the menu steps last got anywhere
shown = False     # the text of the current menu step has been on screen
hidden_at = None  # since when the game window is not on the visible desktop
looked_at = 0
pressed_at = None
gone = 0
hud = False
frames = {}       # per process: the newest frame number
progress = []     # per loop turn: did the frame number move
small_at = None
missing = 0
dead = 0
in_front = 0
front = {}        # per app: loop turns it was the active app during the measured time
turns = 0
sent = []
shot_at = None
state = None
while state is None:
    time.sleep(0.5)
    now = time.time() - start
    wins = windows()
    for w in wins:
        seen.setdefault((w["title"], w["w"], w["h"]), round(now, 1))
    newest = frame_numbers()
    hud = hud or bool(newest)
    # per process: a game counts from zero again after its launcher has drawn thousands of frames
    progress.append(any(n != frames.get(p) for p, n in newest.items()))
    frames.update(newest)
    if len(progress) % 10 == 0:
        level = thermal_pressure()
        if level is not None:
            thermal = max(thermal or 0, level)
    games = [w for w in wins if is_game(w)]
    if games:
        main = max(games, key=lambda w: w["w"] * w["h"])
        game_pid = str(main["pid"])
        missing = 0
        if main_at is None:
            main_at = now
        # with another app in full screen the game's desktop is not showing. it then gets no frames on screen,
        # takes no keys, and nothing about the run can be measured.
        if main["onscreen"]:
            hidden_at = None
        else:
            hidden_at = hidden_at or now
        if ready_at is None:
            # ready = new frames in each of the last three seconds. a loading screen that stalls is not ready.
            # a path that never reaches metal's hud (opengl) has no frame numbers, give it ten seconds instead.
            last = progress[-6:]
            steady = len(last) == 6 and (last[0] or last[1]) and (last[2] or last[3]) and (last[4] or last[5])
            if steady or (not hud and now - main_at >= 10):
                ready_at = now
            elif now - main_at >= limit:
                state = "stalled"
    else:
        hidden_at = None
    if games and ready_at is not None and play_at is None and hidden_at is None:
        step_at = step_at or ready_at
        if not menu:
            play_at = now
        elif now - step_at >= limit:
            state = "menu-stuck"
        elif now - looked_at >= (2 if menu[0][1] else 0.5):
            # reading the screen takes about a second of one core, so only every other second and only in the menus.
            # more often while waiting for a text that needs no key: it may only show for a few seconds.
            text = " ".join(screen_text(capture(main, "look.png"), True)).lower()
            looked_at = time.time() - start
            here = menu[0][0].lower() in text
            if pressed_at is not None:
                # the step is done when the next step's text shows or its own text is gone.
                # one look without the text is not enough for that, a fade can hide it.
                gone = 0 if here else gone + 1
                if (len(menu) > 1 and menu[1][0].lower() in text) or gone >= 2:
                    menu.pop(0)
                    pressed_at = None
                    shown = False
                    step_at = now
                    here = bool(menu) and menu[0][0].lower() in text
                elif here and menu[0][1] and now - pressed_at >= 6:
                    # a menu that is still fading in ignores keys, so press again
                    pressed_at = None
            if here and pressed_at is None:
                if menu[0][1]:
                    subprocess.Popen([cfg["macwin"], "key", game_pid, menu[0][1]])
                    sent.append({"at": round(now - ready_at, 1), "key": menu[0][1], "on": menu[0][0]})
                else:
                    sent.append({"at": round(now - ready_at, 1), "seen": menu[0][0]})
                pressed_at = now
                gone = 0
                if not shown:
                    # pressing again is not getting anywhere: a menu that never takes its key has to run out
                    shown = True
                    step_at = now
            if not menu:
                play_at = looked_at
    if games and play_at is not None:
        t = now - play_at
        turns += 1
        ahead = macwin("front").strip()
        in_front += ahead == game_pid
        front[ahead] = front.get(ahead, 0) + 1
        while keys and keys[0][0] <= t:
            _, key, ms = keys.pop(0)
            # the key goes to the game's process, so it arrives whether or not the game is in front
            subprocess.Popen([cfg["macwin"], "key", game_pid, key, ms])
            sent.append({"at": round(now - ready_at, 1), "key": key})
        if shot_at is None and t >= play - 2:
            capture(main)
            shot_at = round(t, 1)
        if t >= play:
            state = "ran"
    elif not games and main_at is not None:
        missing += 1
        if missing >= 10:
            state = "window-gone"
    elif not games and wins:
        # an error box stays, a splash screen does not
        small_at = small_at or now
        if now - small_at >= 20:
            state = "dialog"
    if games or not wins:
        small_at = None
    if state is None and main_at is None and now >= limit:
        state = "no-window"
    # a launcher exe may exit before the game it started has a window, so give it a few seconds
    dead = 0 if wins or alive() else dead + 1
    if dead >= 10:
        state = "exited"
    # decided last, so no other end state replaces it
    if hidden_at is not None and now - hidden_at >= 10:
        state = "hidden"

end = time.time() - start
shot = main
if shot_at is None:
    # keep a picture of whatever was on screen, an error box says more than a log
    wins = windows()
    shot = max(wins, key=lambda w: w["w"] * w["h"]) if wins else None
    if shot:
        capture(shot)
# the app that was in front for most of the measured time. it matters: with a browser in front, a game
# window that is not in front was held to the display's refresh rate.
front_app = None
if front:
    most = max(front, key=front.get)
    front_app = "the game" if most == game_pid else app_name(most)
result = {
    "state": state, "start": start, "main_at": main_at, "ready_at": ready_at, "play_at": play_at, "end": end,
    "shot_at": shot_at, "window": main and {"title": main["title"], "w": main["w"], "h": main["h"]},
    "windows": [{"title": t, "w": w, "h": h, "at": at} for (t, w, h), at in seen.items()],
    "keys": sent,
    # the text the run was waiting for when it ended in a menu
    "waiting_for": (menu[1] if pressed_at is not None and len(menu) > 1 else menu[0])[0] if menu else None,
    # what the captured picture says. the game is past its measured time by now, so reading it costs nothing.
    "screen_text": screen_text(os.path.join(run, "shot.png"), is_game(shot)) if shot else [],
    # share of the run with the game as the active app: the person at the mac may have clicked or typed in it
    "in_front": round(in_front / turns, 2) if turns else None,
    "lid_closed": lid, "thermal_max": thermal, "front_app": front_app,
}
with open(os.path.join(run, "watch.json"), "w") as f:
    json.dump(result, f, indent=2)
