"""UX-3041: the memory sizes of a capture's jobs, for the number of jobs that fit in memory together.

One row a size and binary with its number of jobs. When a job ran is left out: that is the recorded pool's doing.
A process that left no size (killed, or a threaded `_exit`) is taken at the most any child of its nearest sized ancestor
held, which the kernel counts for the ancestor. `bga.slot_memory` turns the rows into flags, for a host's memory and slots.
"""

import os
import zlib
from array import array
from collections import Counter

#: A job under this is no reason to narrow a pool.
FLOOR_KB = 512 << 10


def _step(size: int) -> int:
    """`size` rounded up to five significant bits: sixteen sizes from one power of two to the next."""
    unit = 1 << max(0, size.bit_length() - 5)
    return -(-size // unit) * unit


class SlotMemory:
    """The jobs past `FLOOR_KB`, one record at a time."""

    def __init__(self):
        self.jobs: Counter = Counter()  # (size, whether that is a bound, binary)
        self.unsized: list[tuple[int, int, str]] = []  # (process, parent, binary), "" for no job
        self.sized = array("q")  # every process that says what its children held, 8 bytes each
        self.held: dict[int, int] = {}  # ... and of those the ones past the floor

    def add(self, record: dict, binary: str) -> None:
        size, name = record.get("max_rss_kb"), os.path.basename(binary)
        sandbox = zlib.crc32(str(record.get("invocation")).encode()) << 22  # above any pid
        process = sandbox | record["pid"]
        if size is None:
            # `src=self` is bga-token's own END: a small helper, though the link it ran is its child
            name = "" if record.get("end_source") == "self" else name
            self.unsized.append((process, sandbox | (record.get("ppid") or 0), name))
            return
        if size > FLOOR_KB:
            self.jobs[_step(size), False, name] += 1
        # a reaper's END holds the children in the one figure (UX-3044)
        children = size if record.get("end_source") == "reap" else record.get("children_max_rss_kb")
        if children is not None:
            self.sized.append(process)
            if children > FLOOR_KB:
                self.held[process] = max(children, self.held.get(process, 0))

    def absorb(self, other: "SlotMemory") -> None:
        self.jobs.update(other.jobs)
        self.unsized.extend(other.unsized)
        self.sized.extend(other.sized)
        for process, children in other.held.items():
            self.held[process] = max(children, self.held.get(process, 0))

    def _bounded(self) -> tuple[Counter, set[str]]:
        """The jobs with the unsized ones at their bound, and the binaries of those with none."""
        parents = {process: parent for process, parent, _name in self.unsized}
        ancestors = []
        for _process, at, name in (row for row in self.unsized if row[2]):
            seen = set()
            while at in parents and at not in seen:
                seen.add(at)
                at = parents[at]
            ancestors.append((at, name))
        wanted = {at for at, _name in ancestors}
        known = {process for process in self.sized if process in wanted}
        jobs = Counter(self.jobs)
        jobs.update((_step(self.held[at]), True, name) for at, name in ancestors if at in self.held)
        return jobs, {name for at, name in ancestors if at not in known}

    def report_keys(self) -> dict:
        """Largest first, a measured size before a bound."""
        jobs, unknown = self._bounded()
        rows = [
            {"size_kb": size, "at_most": bound, "binary": binary, "jobs": count}
            for (size, bound, binary), count in sorted(jobs.items(), key=lambda item: (-item[0][0], item[0][1:]))
        ]
        return {"job_sizes": rows, "unsized_binaries": sorted(unknown)} if rows else {}
