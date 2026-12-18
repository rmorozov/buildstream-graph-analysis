"""UX-1578: which expensive elements sit on the widest upstream, ranked by own duration x upstream building elements.

An element that takes an hour and has 80 upstream elements that build is a trigger for that hour 80 times over; a
short element with the widest closure is not. Stacks and other assembling kinds are not triggers: they rebuild in no
time and are not counted. Plane 1 only.
"""

from .graph.edg import compute_rebuild_triggers, element_order
from .sources import is_building_kind, split_by_kind

EXPOSURE_SHOWN = 3


def upstream_building(graph, uid: str, kinds: dict[str, str], upstream=None) -> int:
    """The elements upstream of `uid` over build edges that do real build work: each a trigger to rebuild it."""
    upstream = upstream if upstream is not None else compute_rebuild_triggers(graph)
    return split_by_kind(upstream.get(uid) or (), kinds)[0]


def upstream_exposure(
    graph, durations: dict[str, int], kinds: dict[str, str], limit: int = EXPOSURE_SHOWN
) -> list[dict]:
    """The top `limit` measured building elements by `duration x upstream building elements`."""
    if not (graph and graph.elements):
        return []
    upstream = compute_rebuild_triggers(graph)
    order = element_order(graph)  # ties in graph order, so renaming elements does not reorder them
    # Cheapest bound first: the duration times every upstream element, off the bitset so only survivors decode.
    bounded = sorted(
        (
            (duration * upstream.count(uid), uid)
            for uid, duration in durations.items()
            if duration and is_building_kind(kinds.get(uid))
        ),
        key=lambda row: (-row[0], order.get(row[1], len(order))),
    )
    rows: list[dict] = []
    for bound, uid in bounded:
        if len(rows) >= limit and bound < rows[limit - 1]['exposure_us']:
            break
        count = upstream_building(graph, uid, kinds, upstream)
        if count:
            rows.append(
                {
                    'element_uid': uid,
                    'duration_us': durations[uid],
                    'upstream_building': count,
                    'exposure_us': durations[uid] * count,
                }
            )
            rows.sort(key=lambda row: (-row['exposure_us'], order.get(row['element_uid'], len(order))))
    return rows[:limit]
