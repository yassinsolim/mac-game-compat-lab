# print the results of one machine as markdown tables.
# usage: python3 tools/summary.py [machine], default is this mac's model id
import glob, json, os, subprocess, sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
machine = sys.argv[1] if len(sys.argv) > 1 else subprocess.check_output(["sysctl", "-n", "hw.model"], text=True).strip()

damaged = []


def load(title):
    found = []
    for path in sorted(glob.glob(os.path.join(root, "results", machine, title, "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                found.append(json.load(f))
        except ValueError as e:
            damaged.append(path)
            print("left out %s: %s" % (path, e), file=sys.stderr)
    return found


def table(header, rows):
    print("| " + " | ".join(header) + " |")
    print("|" + "|".join("---" for _ in header) + "|")
    for row in rows:
        print("| " + " | ".join("" if c is None else str(c) for c in row) + " |")
    print()


def stack(r):
    wine = r["wine"].replace("wine-", "", 1)
    if r["vulkan_driver"] != "none":
        wine += ", " + r["vulkan_driver"].replace("-x86_64", "")
    return wine


print("godot-smoke on %s\n" % machine)
rows = []
for r in load("godot-smoke"):
    p = r["probe"] or {}
    rows.append([r["variant"], r["verdict"], stack(r), str(p.get("api_version", ""))[:28], p.get("p50_ms"), p.get("p95_ms")])
table(["variant", "verdict", "wine, vulkan driver", "api", "p50 ms", "p95 ms"], rows)

print("unreal-blocks on %s\n" % machine)
rows = []
for r in load("unreal-blocks"):
    f = r["frames"] or {}
    rows.append([r["variant"], r["verdict"], stack(r), r["rhi"], r["feature_level"], r.get("engine_tier"),
                 f.get("FrameTime_p50_ms"), f.get("FrameTime_p95_ms"), f.get("GPUTime_p50_ms")])
table(["variant", "verdict", "wine, vulkan driver", "rhi", "feature level", "tier", "frame p50 ms", "frame p95 ms", "gpu p50 ms"], rows)

print("games on %s\n" % machine)
games = {}
for r in load("games"):
    games.setdefault(r["variant"].split("-")[0], []).append(r)
rows = []
for runs in games.values():
    # dxmt is the reference: its pictures were right in every title checked by eye so far.
    # a run that did not pass has no picture to compare with, and then the column stays empty.
    reference = next((r for r in runs if r["variant"].endswith("-d3d11-dxmt") and r["verdict"] == "pass"), None)
    for r in runs:
        f = r["frames"] or {}
        a, b = (r["image"] or {}).get("grid"), ((reference or {}).get("image") or {}).get("grid")
        picture = "reference" if r is reference else None
        # a failed run's capture is an error box or nothing, not the game's picture
        if picture is None and a and b and r["verdict"] != "fail":
            picture = round(sum(abs(x - y) for x, y in zip(a, b)) / len(a), 1)
        # only games with menu steps have a time for getting through them
        menus = r.get("play_after_s") if r.get("play_after_s") != r["ready_after_s"] else None
        rows.append([r["variant"], r["verdict"], stack(r), r["ready_after_s"], menus, f.get("fps"), f.get("fps_low"),
                     f.get("gpu_ms_p50"), picture])
table(["variant", "verdict", "wine, vulkan driver", "ready after s", "in game after s", "fps", "fps low", "gpu p50 ms",
       "picture"], rows)
print("picture: brightness difference to the reference run, 0 to 255, averaged over an 8x4 grid of the screenshot.")
sys.exit(1 if damaged else 0)
