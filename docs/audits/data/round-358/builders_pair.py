"""UX-1405: what the pairs of `builders-pair.yml` measured, beside the replay of their own capture with 4 builders.

`builders_pair.py DIR OUT.json`: DIR/NAME/arms as the workflow packs them. OUT is the fixture the guard reads.
"""

import json
import sys
from pathlib import Path

from bga.analyzer import BuildEfficiencyAnalyzer
from bga.ingest.models import TaskKind
from bga.replay.core_wait import outside_cores, waited_us


def arm(path: Path) -> tuple[float, list, dict, float]:
    clock = json.loads((path / "run/run-context.json").read_text())["wall_clock"]
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(path / "run")
    analyzer.normalize()
    builds = [t for t in analyzer.replay_scheduler.tasks if t.task_key.task_kind == TaskKind.BUILD]
    report = json.loads((path / "plane2.json").read_text())
    outside = outside_cores(analyzer.read_host_samples(), report)
    rows = report["cpu_time"]["per_element"]
    names = {t.task_key.element_uid for t in builds}
    kept = {u: {k: r.get(k) for k in ("cpu_us", "runq_us", "runq_cpu_us")} for u, r in rows.items() if u in names}
    return (clock["end_us"] - clock["start_us"]) / 1e6, builds, kept, outside


def main(folder: Path, out: Path) -> None:
    pairs = {}
    for pair in sorted(folder.glob("*/arms")):
        walls, crowded = {}, []
        for path in sorted(pair.glob("[0-9]-builders-*")):
            builders = int(path.name[-1])
            wall, builds, rows, outside = arm(path)
            walls.setdefault(builders, []).append(round(wall))
            if builders == 4:
                crowded.append(
                    {
                        "spans": [[t.task_key.element_uid, t.start_us, t.dur_us] for t in builds],
                        "cpu": rows,
                        "outside": outside,
                    }
                )
                measured = sum(t.dur_us for t in builds) / 1e6
                less = measured - sum(waited_us(builds, {"cpu_time": {"per_element": rows}}, 4, outside).values()) / 1e6
                print(
                    f"{pair.parent.name} {path.name}: {len(builds)} elements, summed {measured:.0f} s, less the wait {less:.0f} s, load outside {outside:.2f} cores"
                )
        measured = ", ".join(f"{count} builders {walls[count]} s" for count in sorted(walls))
        print(f"{pair.parent.name} measured: {measured}")
        pairs[pair.parent.name] = {"walls_s": walls, "crowded": crowded}
    out.write_text(json.dumps({"cores": 4, "pairs": pairs}, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
