"""UX-3041: how many jobs fit in this host's memory, whichever of a capture's jobs meet.

The reading is the largest J for which the J largest jobs fit together. How many of them ran at once in the capture is no
part of it: its pool, its builders and `make -j` set that, and the next build's differ. J is the pool's ceiling: the memory
gate cannot hold the pool to it before the largest job was seen. The slot size beside it is the one at which the gate, once
it saw that job, keeps the pool there (`UX-2667`'s sum).
"""

import itertools
from collections.abc import Iterable
from typing import Optional

from .units import GIB, KIB

#: A job the capture did not list is taken at the size under which it lists none.
UNLISTED_BYTES = 512 << 20
#: What the pool takes a slot at when no flag names it: `--jobserver-slot-memory`'s default.
DEFAULT_SLOT_BYTES = 4 * GIB
#: The part of the memory left to BuildStream's own processes, which start after it was read.
RESERVE = 1 / 32


def _fit(sizes: list[tuple[int, int]], memory: int) -> int:
    """How many of the largest jobs `memory` holds; `sizes` is `(bytes, jobs)`, largest first."""
    fit = 0
    for size, jobs in [*sizes, (UNLISTED_BYTES, memory)]:
        some = min(jobs, memory // size)
        fit, memory = fit + some, memory - some * size
        if some < jobs:
            break
    return fit


def advise(rows: list[dict], memory_bytes: Optional[int], slots: Optional[int]) -> Optional[dict]:
    """None where nothing was read, where a job is past the memory less the reserve, or where the default already leaves every slot."""
    if not rows or not memory_bytes or not isinstance(slots, int) or slots < 1:
        return None
    host_bytes, memory_bytes = memory_bytes, int(memory_bytes * (1 - RESERVE))
    largest, binary = rows[0]["size_kb"] * KIB, rows[0]["binary"]
    if largest >= memory_bytes:
        return None
    jobs = min(slots, _fit([(row["size_kb"] * KIB, row["jobs"]) for row in rows], memory_bytes))
    slot = min(largest, (memory_bytes - largest) // jobs)
    if jobs == slots and slot >= min(largest, DEFAULT_SLOT_BYTES):
        return None
    others = [(row["size_kb"] * KIB, row["jobs"]) for row in rows if row["binary"] != binary]
    return {
        "jobs_that_fit": jobs,
        "slot_memory_bytes": slot,
        "slots": slots,
        "host_memory_bytes": host_bytes,
        "largest_job_bytes": largest,
        "largest_job_binary": binary,
        "largest_job_at_most": rows[0]["at_most"],
        "largest_binary_jobs": sum(row["jobs"] for row in rows if row["binary"] == binary),
        "jobs_that_fit_with_one_of_it": min(slots, 1 + _fit(others, memory_bytes - largest)),
    }


def remembered(captures: Iterable[dict], slots: int) -> dict[str, list[int]]:
    """UX-3042: each element's `slots` largest jobs in KiB, its n-th the largest n-th of any capture.

    So a capture in which the element was cached, cut short or compiled remotely takes nothing from it, and one built
    many times is counted once. No pool runs more than `slots` jobs, so no more of an element's are kept.
    """
    most: dict[str, list[int]] = {}
    for sizes in captures:
        for element, rows in sizes.items():
            jobs = itertools.islice(itertools.chain.from_iterable(itertools.repeat(size, n) for size, n in rows), slots)
            pairs = itertools.zip_longest(most.get(element, ()), jobs, fillvalue=0)
            most[element] = [max(pair) for pair in pairs]
    return most


def ceiling(jobs: dict[str, list[int]], memory_bytes: int, slots: int) -> tuple[int, list[tuple[int, str]]]:
    """UX-3042: how many of `remembered`'s jobs fit together, at least one, and its jobs that no pool can hold, set aside."""
    each = sorted(((size * KIB, element) for element, sizes in jobs.items() for size in sizes), reverse=True)
    past = [(size, element) for size, element in each if size - size // 16 > memory_bytes]  # a size is rounded up
    fit = _fit([(size, 1) for size, _element in each[len(past) :]], int(memory_bytes * (1 - RESERVE)))
    return max(1, min(slots, fit)), past
