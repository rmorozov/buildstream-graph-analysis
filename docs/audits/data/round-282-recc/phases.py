"""phases.py RAW_LOG ELEMENT: wall seconds of each recc miss by phase, from the raw trace's START and END lines."""

import collections
import re
import statistics
import sys

runs = {}
for line in open(sys.argv[1], errors="replace"):
    found = re.match(r"(START|END) pid=(\d+) (.*)", line)
    if not found:
        continue
    kind, pid, rest = found.groups()
    head, _, cmd = rest.partition(" cmd=")
    fields = dict(word.split("=", 1) for word in head.split(" ") if "=" in word)
    key = (fields.get("inv"), pid)
    run = runs.get(key)
    if kind == "END":
        if run:
            run["end"] = float(fields["ts"])
    elif run and "end" not in run and run["ppid"] == fields.get("ppid"):
        run["cmd"] = cmd  # an exec in place keeps the first stamp
    else:
        runs[key] = {
            "ts": float(fields["ts"]),
            "ppid": fields.get("ppid"),
            "cmd": cmd,
            "element": fields.get("element"),
        }

children = collections.defaultdict(list)
for (inv, _), run in runs.items():
    if "end" in run:
        children[inv, run["ppid"]].append(run)
phases, misses = collections.defaultdict(list), 0
for key, run in runs.items():
    if run["element"] != sys.argv[2] or "end" not in run or not re.search(r"(^|/)recc(\s|\\x20|$)", run["cmd"][:400]):
        continue
    ran = sorted(children[key], key=lambda child: child["ts"])
    if len(ran) < 2:
        continue  # a hit runs the -M only
    deps, build = ran[0], ran[-1]
    misses += 1
    phases["recc before the -M"].append(deps["ts"] - run["ts"])
    phases["-M"].append(deps["end"] - deps["ts"])
    phases["between -M and the compile"].append(build["ts"] - deps["end"])
    phases["compile"].append(build["end"] - build["ts"])
    phases["after the compile (upload, AC)"].append(run["end"] - build["end"])
total = sum(map(sum, phases.values()))
print(sys.argv[2], misses, "misses")
for name, spans in phases.items():
    print(f"{name:32}{sum(spans):7.2f}{sum(spans) / total:7.0%}{statistics.median(spans) * 1000:7.0f}")
