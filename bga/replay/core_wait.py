"""UX-1405: how long each build would have taken with the cores to itself, from its wait for a core.

Building alone an element takes `dur / (1 + wait / cpu)`, never under its CPU over the host's cores, and never less than
the time it did build alone. A wait read for under half of the element's CPU is no reading: the run's own ratio stands in.
Of the wait only the siblings' share comes off: their CPU beside that of load outside the build. With no host samples every
core the build did not use counts as such load.
"""

from typing import Optional

#: A process with threads has its wait read for its first thread only, so rustc's reads 3% of its CPU.
_READ_SHARE = 0.5

#: Of the cores: bst, the kernel and the sampler used 3% to 6% on six quiet runners, and no element's figure holds it.
_OWN_OVERHEAD = 0.1


def outside_cores(host_samples: Optional[dict], native_report: Optional[dict]) -> Optional[float]:
    """The cores that load outside the build kept busy, from the host's counters; `None` where they were not read."""
    read = [s for s in (host_samples or {}).get('samples') or [] if s.get('affine_total_jiffies') is not None]
    cpu = (native_report or {}).get('cpu_time') or {}
    if len(read) < 2 or cpu.get('total_cpu_us') is None:
        return None
    first, last = read[0], read[-1]
    ticks = last['affine_total_jiffies'] - first['affine_total_jiffies']
    span_us = (last['t'] - first['t']) * 1e6
    if ticks <= 0 or span_us <= 0:
        return None
    cores = last['affine_cores']
    busy = (last['affine_busy_jiffies'] - first['affine_busy_jiffies']) / ticks * cores
    missed = sum(row.get('missed_cpu_us') or 0 for row in (cpu.get('per_element') or {}).values())
    ours = cpu['total_cpu_us'] + missed + ((cpu.get('sandbox_daemons') or {}).get('cpu_us') or 0)
    return max(0.0, busy - ours / span_us - _OWN_OVERHEAD * cores)


def _beside(spans: list[tuple[int, int]], rates: list[float]) -> tuple[list[int], list[float]]:
    """Per `(start, end)` span, the time no other was open, and the cores the others used on average while it was."""
    edges = sorted({edge for span in spans for edge in span})
    at = {edge: i for i, edge in enumerate(edges)}
    opened, closed = [[] for _ in edges], [[] for _ in edges]
    for i, (start, end) in enumerate(spans):
        if end > start:
            opened[at[start]].append(i)
            closed[at[end]].append(i)
    alone, active = [0] * len(spans), set()
    used, rate, before = [0.0], 0.0, {}
    for k, edge in enumerate(edges):
        if k:
            used.append(used[-1] + rate * (edge - edges[k - 1]))
        active.difference_update(closed[k])
        active.update(opened[k])
        before.update((i, used[-1]) for i in opened[k])
        rate += sum(rates[i] for i in opened[k]) - sum(rates[i] for i in closed[k])
        if len(active) == 1:
            alone[next(iter(active))] += edges[k + 1] - edge
    others = [
        max(0.0, (used[at[end]] - before[i]) / (end - start) - rates[i]) if end > start else 0.0
        for i, (start, end) in enumerate(spans)
    ]
    return alone, others


def waited_us(
    tasks: list, native_report: Optional[dict], cores: Optional[int], outside: Optional[float] = None
) -> dict:
    """`{task key: us}` each BUILD attempt would lose at 1 builder; only elements with CPU read, and none where 0."""
    rows = ((native_report or {}).get('cpu_time') or {}).get('per_element') or {}
    read = {uid: row for uid, row in rows.items() if row.get('runq_us') is not None and row.get('runq_cpu_us')}
    cpu_read = sum(row['runq_cpu_us'] for row in read.values())
    if not cpu_read or not cores:
        return {}
    whole = sum(row['runq_us'] for row in read.values()) / cpu_read
    spent: dict[str, int] = {}
    for task in tasks:
        spent[task.task_key.element_uid] = spent.get(task.task_key.element_uid, 0) + task.dur_us
    lost = {}
    cpus = [
        ((rows.get(t.task_key.element_uid) or {}).get('cpu_us') or 0) * t.dur_us / (spent[t.task_key.element_uid] or 1)
        for t in tasks
    ]
    rates = [cpu / task.dur_us if task.dur_us else 0.0 for task, cpu in zip(tasks, cpus)]
    alone, others = _beside([(t.start_us, t.start_us + t.dur_us) for t in tasks], rates)
    for i, task in enumerate(tasks):
        if not cpus[i] or not others[i]:
            continue
        row = rows[task.task_key.element_uid]
        known = row.get('runq_us') is not None and (row.get('runq_cpu_us') or 0) >= _READ_SHARE * (
            row['cpu_us'] - (row.get('forks_cpu_us') or 0)
        )
        ratio = row['runq_us'] / row['runq_cpu_us'] if known else whole
        idle = max(0.0, cores - rates[i] - others[i])
        theirs = others[i] / (others[i] + (idle if outside is None else min(outside, idle)))
        gone = task.dur_us - round(max(task.dur_us / (1 + ratio * theirs), alone[i], cpus[i] / cores))
        if gone > 0:
            lost[task.task_key] = gone
    return lost
