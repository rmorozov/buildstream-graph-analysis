"""What each finished build took per element, wall and CPU seconds, out of the job logs of both series (UX-4220). It wrote `element_times.json`.

    element_times.py OUT.json {SERIES.json LOGS UNPACKED}...      LOGS/NAME.log, and UNPACKED is what `rehearsal.py unpack` wrote

CPU is the capture's own report, "597s CPU over 375s wall": every process of the element's sandbox.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from bga import by_element


def reports(log):
    """One `{element: CPU seconds}` for each capture in the log."""
    out = [{}]
    for uid, cpu in re.findall(r"Z +(\S+\.bst) +([\d.]+)s CPU over", log.read_text()):
        if uid in out[-1]:
            out.append({})
        out[-1][uid] = float(cpu)
    return out


def arm(run, cpu):
    wall = by_element.times_of(str(run))
    return {uid: [round(us / 1e6, 1), cpu.get(uid)] for uid, us in sorted(wall.items()) if us >= 2e6}


def main(out, *args):
    rows = []
    for at, (series, logs, unpacked) in enumerate(zip(*[iter(map(Path, args))] * 3), 1):
        asked = json.loads(series.read_text())
        for wave in ("history", "reviews"):
            for job in asked[wave]:
                own, host = unpacked / job["name"], unpacked / job["name"] / "host.txt"
                if job.get("fault") in ("fail", "cancel") or "build success" not in (
                    host.read_text() if host.exists() else ""
                ):
                    continue
                cpu = reports(logs / f"{job['name']}.log")
                row = {"series": at, "name": job["name"], "wave": wave, "type": job.get("type", "review")}
                row["model"] = re.search(r"model name\s*: (.*)", host.read_text()).group(1).strip()
                row["slowed"] = job.get("fault")
                row["run"] = arm(own / "run", cpu[-1])
                if (own / "probe").is_dir():
                    row["before"] = arm(own / "probe", cpu[0])
                rows.append(row)
    Path(out).write_text("[\n" + ",\n".join(json.dumps(row) for row in rows) + "\n]\n")
    print(len(rows), "builds")


main(*sys.argv[1:])
