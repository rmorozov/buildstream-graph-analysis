"""UX-3041: how many jobs fit in this host's memory, whichever of a capture's jobs meet.

The reading is the largest J for which the J largest jobs fit together. How many of them ran at once in the capture is no
part of it: its pool, its builders and `make -j` set that, and the next build's differ. J is the pool's ceiling: the memory
gate cannot hold the pool to it before the largest job was seen. The slot size beside it is the one at which the gate, once
it saw that job, keeps the pool there (`UX-2667`'s sum).
"""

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
