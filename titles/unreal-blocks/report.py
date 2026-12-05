# turn one unreal run into a result json. called by run.sh.
import csv, json, os, re, sys

variant, want, state, code, seconds, wine, vulkan, wine_log, ue_log, csv_path, out = sys.argv[1:]


def read(path):
    if not path or not os.path.isfile(path):
        return ""
    data = open(path, "rb").read()
    # unreal writes utf-16 when the log has non-ascii text
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    return data.decode("utf-8", errors="replace")


def first(pattern, text):
    m = re.search(pattern, text, re.M)
    return m.group(1).strip() if m else None


def percentile(values, p):
    return round(values[min(len(values) - 1, int(len(values) * p))], 3)


log = read(ue_log)
engine = first(r"LogInit: Engine Version: (\S+)", log)
# the rhi the engine really brought up, which can differ from the one asked for
rhi = first(r"Log(D3D11|D3D12|Vulkan)RHI: ", log)
adapter = (first(r"RHI:\s+Adapter Name: (.+)", log) or first(r"RHI:\s+Description : (.+)", log)
           or first(r"LogRHI:\s+Name: (.+)", log))
feature_level = (first(r"\(Feature Level (\d+_\d)\)", log) or first(r"Max supported Feature Level (\d+_\d)", log)
                 or first(r"max allowed feature level: (\S+)", log))
# unreal 5 picks a shader model tier (SM5 or SM6) from what the adapter offers. nanite needs SM6.
engine_tier = first(r"RHI with Max Feature Level (\w+)", log)
shader_platform = first(r"ShaderArchive-Global-(\w+)\.ushaderbytecode", log) or first(r"Shader platform: (\S+)", log)
initialized = "Engine is initialized" in log
# keep the continuation lines too, unreal puts the failing call and the hresult on separate lines.
# plain "Error:" lines from other log categories also show up in runs that work, so they do not count.
lines = log.splitlines()
fatal = []
for i, l in enumerate(lines):
    if re.search(r"Fatal error|appError called|Assertion failed|Log(D3D11|D3D12|Vulkan)?RHI: Error: ", l):
        fatal.append(" ".join(x.strip() for x in lines[i:i + 3])[:400])
# the log prefix carries the frame counter modulo 1000, good enough to see how far a slow run got
frame_marks = re.findall(r"^\[[\d.:-]+\]\[ *(\d+)\]", log, re.M)
last_frame = int(frame_marks[-1]) if frame_marks else None

frames = None
rows = []
if csv_path and os.path.isfile(csv_path):
    # unreal 5 writes metadata rows far longer than the default field limit
    csv.field_size_limit(1 << 30)
    rows = list(csv.reader(open(csv_path, errors="replace")))
if rows:
    # unreal 5 adds columns while it captures and repeats the full header at the end,
    # so rows differ in length. the columns wanted here keep their place.
    header = [r for r in rows if "FrameTime" in r][-1]
    wanted = [c for c in ("FrameTime", "GameThreadTime", "RenderThreadTime", "GPUTime", "RHIThreadTime") if c in header]
    cols = [header.index(c) for c in wanted]
    data = {c: [] for c in wanted}
    for row in rows:
        if len(row) <= max(cols) or "FrameTime" in row:
            continue
        try:
            values = [float(row[i]) for i in cols]
        except ValueError:
            continue
        for c, v in zip(wanted, values):
            data[c].append(v)
    count = len(data.get("FrameTime", []))
    if count:
        # the first half includes level load and first-use shader work
        frames = {"recorded": count, "measured": count - count // 2}
        for c in wanted:
            tail = sorted(data[c][count // 2:])
            frames[c + "_p50_ms"] = percentile(tail, 0.5)
            frames[c + "_p95_ms"] = percentile(tail, 0.95)
            frames[c + "_max_ms"] = round(tail[-1], 3)

if frames and state != "timeout":
    verdict = "pass"
elif frames:
    # it renders, but the capture did not finish inside the time limit
    verdict = "partial"
elif fatal:
    # a fatal error can leave the process hanging until the runner kills it
    verdict = "fail"
elif state == "timeout":
    verdict = "timeout"
else:
    verdict = "fail"
result = {
    "variant": variant, "verdict": verdict, "exit": int(code), "seconds": int(seconds),
    "wine": wine, "vulkan_driver": vulkan, "requested_rhi": want,
    "engine": engine, "rhi": rhi, "adapter": adapter, "feature_level": feature_level, "engine_tier": engine_tier,
    "shader_platform": shader_platform, "engine_initialized": initialized, "frames": frames,
}
if verdict != "pass":
    result["last_frame"] = last_frame
    result["fatal"] = fatal[:6]
    result["ue_log_tail"] = [l[:240] for l in log.splitlines() if l.strip()][-10:]
    result["wine_log_tail"] = [l[:240] for l in read(wine_log).splitlines() if l.strip() and "try_map_free_area" not in l][-8:]
with open(out, "w") as f:
    json.dump(result, f, indent=2)
    f.write("\n")
note = ""
if frames:
    note = "frame p50 %.3f ms p95 %.3f ms" % (frames["FrameTime_p50_ms"], frames["FrameTime_p95_ms"])
print(variant, verdict, "%s, %s, %s" % (engine, rhi, adapter), note)
