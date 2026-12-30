"""The build over time (`UX-4481`): elements building, cores busy and the chain, on one axis."""

from ..ingest.models import TaskKind
from .envelope import intervals, wall_samples

#: Steps in each series: under four pixels each on a 900 px drawing.
STEPS = 240


def _spread(spans, start_us: int, end_us: int) -> tuple[list, list]:
    """`[(begin, end, value)]` over the window: the value-time and the covered time in each step."""
    width = (end_us - start_us) / STEPS
    held, covered = [0.0] * STEPS, [0.0] * STEPS
    for begin, end, value in spans:
        begin, end = max(begin, start_us), min(end, end_us)
        if end <= begin:
            continue
        first, last = int((begin - start_us) / width), min(int((end - start_us) / width), STEPS - 1)
        for step in range(first, last + 1):
            left = start_us + step * width
            overlap = min(end, left + width) - max(begin, left)
            if overlap > 0:
                held[step] += value * overlap
                covered[step] += overlap
    return held, covered


def compute(tasks, chain: list[str], samples, builders, cores) -> dict:
    """The two series and the chain's place on their axis, or `{}` where nothing was built."""
    builds = [t for t in tasks if t.task_key.task_kind == TaskKind.BUILD and t.finish_us > t.start_us]
    if not builds:
        return {}
    start_us = min(t.start_us for t in tasks)
    end_us = max(t.finish_us for t in tasks)
    span_us = end_us - start_us
    held, _ = _spread([(t.start_us, t.finish_us, 1) for t in builds], start_us, end_us)
    width = span_us / STEPS
    windows = [(w["start_us"], w["end_us"], w["busy_cores"]) for w in intervals(wall_samples(samples or {}))]
    busy, covered = _spread(windows, start_us, end_us)
    measured = sum(covered)
    on_chain = set(chain)
    return {
        "span_us": span_us,
        "builders": builders,
        "cores": cores,
        "elements_building": [round(value / width, 2) for value in held],
        "elements_building_mean": round(sum(held) / span_us, 2),
        # A step no sample covers is null, not idle.
        "busy_cores": [round(b / c, 2) if c else None for b, c in zip(busy, covered)] if measured else None,
        "busy_cores_mean": round(sum(busy) / measured, 2) if measured else None,
        "chain": [
            {
                "element_uid": t.task_key.element_uid,
                "start_offset_us": t.start_us - start_us,
                "duration_us": t.finish_us - t.start_us,
            }
            for t in sorted(builds, key=lambda t: t.start_us)
            if t.task_key.element_uid in on_chain
        ],
    }
