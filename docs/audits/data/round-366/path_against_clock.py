"""path_against_clock.py RUN...: of each run directory, the critical path against the time tasks ran, T_C against LB, and the
neighbours on the path that ran at the same time (UX-4468)."""

import logging
import sys
from pathlib import Path

from bga.analyzer import BuildEfficiencyAnalyzer

logging.disable(50)
for run in sys.argv[1:]:
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(Path(run))
    result = analyzer.analyze()
    path = [row["element_uid"] for row in result.signals["critical_path_detail"]]
    spans = {}
    for task in analyzer.normalized_tasks:
        if task.task_key.task_kind.value in ("BUILD", "PULL"):
            spans.setdefault(task.task_key.element_uid, (task.start_us, task.finish_us))
    ran = [uid for uid in path if uid in spans and spans[uid][1] > spans[uid][0]]
    together = [(a, b) for a, b in zip(ran, ran[1:]) if spans[b][0] < spans[a][1]]
    first = min(task.start_us for task in analyzer.normalized_tasks)
    last = max(task.finish_us for task in analyzer.normalized_tasks)
    floors = result.floors
    share, over_floor = floors["t_infinity_observed"] / (last - first), floors["t_c"] / floors["lb"]
    print(
        f"{run:40.40} path/time {share:.3f}  T_C/LB {over_floor:.3f}  elements {len(path):3}  ran together {together}"
    )
