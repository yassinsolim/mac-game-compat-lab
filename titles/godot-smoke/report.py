# turn one run of the godot probe into a result json. called by run.sh.
import json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib"))
from results import read_log, write_result

variant, want, state, code, log, out, wine, vulkan = sys.argv[1:]
probe = None
tail = []
for line in read_log(log).split("\n"):
    line = line.rstrip()
    if line.startswith("SMOKE_DONE "):
        try:
            probe = json.loads(line[len("SMOKE_DONE "):])
            continue
        except ValueError:
            # the probe was stopped while it wrote the line, so there is no result in it
            pass
    if line:
        tail.append(line)
if state == "timeout":
    verdict = "timeout"
elif probe is None:
    verdict = "fail"
elif probe["driver"] != want:
    verdict = "fallback"
else:
    verdict = "pass"
result = {"variant": variant, "verdict": verdict, "exit": int(code), "wine": wine, "vulkan_driver": vulkan,
          "requested_driver": want, "probe": probe}
if verdict != "pass":
    result["log_tail"] = tail[-12:]
write_result(out, result)
note = "" if probe is None else "p50 %.3f ms, %s, %s" % (probe["p50_ms"], probe["adapter"], probe["api_version"])
print(variant, verdict, note)
