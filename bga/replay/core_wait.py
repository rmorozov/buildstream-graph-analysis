"""UX-1405: how long each build would have taken with the cores to itself, from its wait for a core.

Building alone an element takes `dur / (1 + wait / cpu)`, never under its CPU over the host's cores, and never less than
the time it did build alone. A wait read for under half of the element's CPU is no reading: the run's own ratio stands in.
"""

from typing import Optional

#: A process with threads has its wait read for its first thread only, so rustc's reads 3% of its CPU.
_READ_SHARE = 0.5


def _alone_us(spans: list[tuple[int, int]]) -> list[int]:
    """Per `(start, end)` span, the time no other span was open."""
    edges = sorted({edge for span in spans for edge in span})
    at = {edge: i for i, edge in enumerate(edges)}
    opened, closed = [[] for _ in edges], [[] for _ in edges]
    for i, (start, end) in enumerate(spans):
        if end > start:
            opened[at[start]].append(i)
            closed[at[end]].append(i)
    alone, active = [0] * len(spans), set()
    for k, edge in enumerate(edges):
        active.difference_update(closed[k])
        active.update(opened[k])
        if len(active) == 1:
            alone[next(iter(active))] += edges[k + 1] - edge
    return alone


def waited_us(tasks: list, native_report: Optional[dict], cores: Optional[int]) -> dict:
    """`{task key: us}` each BUILD attempt would lose at 1 builder; only elements with CPU read, and none where 0."""
    rows = ((native_report or {}).get('cpu_time') or {}).get('per_element') or {}
    read = {uid: row for uid, row in rows.items() if row.get('runq_us') is not None and row.get('runq_cpu_us')}
    cpu_read = sum(row['runq_cpu_us'] for row in read.values())
    if not cpu_read:
        return {}
    whole = sum(row['runq_us'] for row in read.values()) / cpu_read
    spent: dict[str, int] = {}
    for task in tasks:
        spent[task.task_key.element_uid] = spent.get(task.task_key.element_uid, 0) + task.dur_us
    lost = {}
    for task, alone in zip(tasks, _alone_us([(t.start_us, t.start_us + t.dur_us) for t in tasks])):
        row = rows.get(task.task_key.element_uid) or {}
        cpu = row.get('cpu_us') or 0
        if not cpu or not task.dur_us:
            continue
        known = (row.get('runq_cpu_us') or 0) >= _READ_SHARE * cpu and row.get('runq_us') is not None
        ratio = row['runq_us'] / row['runq_cpu_us'] if known else whole
        share = task.dur_us / spent[task.task_key.element_uid]
        floor = max(alone, cpu * share / cores if cores else 0)
        gone = task.dur_us - round(max(task.dur_us / (1 + ratio), floor))
        if gone > 0:
            lost[task.task_key] = gone
    return lost
