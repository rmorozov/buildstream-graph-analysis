"""UX-3041: the memory sizes of a capture's jobs, for the number of jobs that fit in memory together.

One row a size and binary with its number of jobs. When a job ran is left out: that is the recorded pool's doing.
A process that left no size (killed, or a threaded `_exit`) is taken at the most any child of its nearest sized ancestor
held, which the kernel counts for the ancestor. `bga.slot_memory` turns the rows into flags, for a host's memory and slots.
"""

import bisect
import math
import zlib
from array import array
from collections import Counter
from typing import Optional

#: A job under this is no reason to narrow a pool.
FLOOR_KB = 512 << 10


def _step(size: int) -> int:
    """`size` rounded up to five significant bits: sixteen sizes from one power of two to the next."""
    unit = 1 << max(0, size.bit_length() - 5)
    return -(-size // unit) * unit


class _Lives:
    """The uses of each pid that a job's search passes, by start."""

    def __init__(self, pids):
        self.of: dict[int, list] = {
            pid: [] for pid in pids
        }  # (start, end, children or None, parent; -1 for a sized one)
        self.last: dict[int, list] = {}  # (the use that ends last of those up to each, the end of the one before it)
        self.above: dict[tuple[int, int], tuple[Optional[int], float]] = {}

    def sort(self) -> None:
        for pid, uses in self.of.items():
            uses.sort(key=lambda use: use[0])
            images: set[int] = set()  # a process that exec'd and was killed has an open record for each image
            uses[:] = [
                use for use in uses if use[1] < math.inf or use[3] < 0 or not (use[3] in images or images.add(use[3]))
            ]
            last, second, self.last[pid] = 0, -math.inf, []
            for at, use in enumerate(uses):
                if at and use[1] >= uses[last][1]:
                    last, second = at, uses[last][1]
                elif at:
                    second = max(second, use[1])
                self.last[pid].append((last, second))

    def _at(self, pid: int, start: float) -> Optional[int]:
        """The one use of `pid` alive at `start`; None where there is none, or two, which are of two pid namespaces."""
        uses = self.of[pid]
        at = bisect.bisect_right(uses, start, key=lambda use: use[0]) - 1
        if at < 0:
            return None
        last, second = self.last[pid][at]
        return last if second < start <= uses[last][1] else None

    def held(self, pid: int, start: float) -> Optional[int]:
        """The most a child of the nearest sized process above one that began at `start` held; None: the trace cannot say."""
        path, began, found = [], start, (None, math.inf)
        while (at := self._at(pid, began)) is not None:
            use = (pid, at)
            began, end, children, pid = self.of[pid][at]
            if pid < 0:
                found = children, end
                break
            if use in self.above:
                found = self.above[use]
                break
            path.append(use)
            self.above[use] = found  # a circle ends here
        self.above.update((use, found) for use in path)
        return found[0] if found[1] >= start else None  # one that ended first waited for something else


class SlotMemory:
    """The jobs past `FLOOR_KB`, one record at a time."""

    def __init__(self):
        self.jobs: Counter = Counter()  # (size, whether that is a bound, binary, element)
        #: (process, start, end, parent, binary, element), a binary of "" for no job, and an open end for one never seen to end
        self.unsized: list[tuple[int, float, float, int, str, str]] = []
        # every process with a size, 24 bytes each: a pid alone may be used twice
        self.sized, self.starts, self.ends = array("q"), array("d"), array("d")
        self.unknown: set[str] = set()  # the binaries of a settled fold's jobs with no bound
        self.held: dict[int, Optional[int]] = {}  # ... and what its children held, by place: past the floor, or unread

    def add(self, record: dict, binary: str) -> None:
        size, name = record.get("max_rss_kb"), binary.rpartition("/")[2]
        sandbox = zlib.crc32(str(record.get("invocation")).encode()) << 22  # above any pid
        process = sandbox | record["pid"]
        start, end = record.get("start_ts"), record.get("end_ts") or record.get("end_bound_ts")
        start, end = 0.0 if start is None else start, math.inf if end is None else end
        if size is None:
            # `src=self` is bga-token's own END: a small helper, though the link it ran is its child
            name = "" if record.get("end_source") == "self" else name
            element = record.get("element") or ""
            self.unsized.append((process, start, end, sandbox | (record.get("ppid") or 0), name, element))
            return
        if size > FLOOR_KB:
            self.jobs[_step(size), False, name, record.get("element") or ""] += 1
        # a reaper's END holds the children in the one figure (UX-3044)
        children = size if record.get("end_source") == "reap" else record.get("children_max_rss_kb")
        if children is None or children > FLOOR_KB:
            self.held[len(self.sized)] = children
        self.sized.append(process)
        self.starts.append(start)
        self.ends.append(end)

    def settle(self) -> None:
        """UX-3782: the bounds read now and every process dropped: a search never leaves its sandbox, so its shard."""
        self.jobs, self.unknown = self._bounded()
        self.unsized, self.held = [], {}
        self.sized, self.starts, self.ends = array("q"), array("d"), array("d")

    def absorb(self, other: "SlotMemory") -> None:
        self.jobs.update(other.jobs)
        self.unknown |= other.unknown
        self.unsized.extend(other.unsized)
        self.held.update((len(self.sized) + place, children) for place, children in other.held.items())
        self.sized.extend(other.sized)
        self.starts.extend(other.starts)
        self.ends.extend(other.ends)

    def _bounded(self) -> tuple[Counter, set[str]]:
        """The jobs with the unsized ones at their bound, and the binaries of those with none."""
        lives, jobs, unknown = _Lives(row[3] for row in self.unsized), Counter(self.jobs), set(self.unknown)
        for place, process in enumerate(self.sized):
            if process in lives.of:
                lives.of[process].append((self.starts[place], self.ends[place], self.held.get(place, 0), -1))
        for process, start, end, parent, _name, _element in self.unsized:
            if process in lives.of:
                lives.of[process].append((start, end, None, parent))
        lives.sort()
        for _process, start, _end, parent, name, element in (row for row in self.unsized if row[4]):
            children = lives.held(parent, start)
            if children is None:
                unknown.add(name)
            elif children:
                jobs[_step(children), True, name, element] += 1
        return jobs, unknown

    def report_keys(self) -> dict:
        """Largest first, a measured size before a bound; UX-3042: beside them each element's `[size, jobs]`."""
        each, unknown = self._bounded()
        jobs: Counter = Counter()
        elements: dict[str, Counter] = {}
        for (size, bound, binary, element), count in each.items():
            jobs[size, bound, binary] += count
            elements.setdefault(element, Counter())[size] += count
        rows = [
            {"size_kb": size, "at_most": bound, "binary": binary, "jobs": count}
            for (size, bound, binary), count in sorted(jobs.items(), key=lambda item: (-item[0][0], item[0][1:]))
        ]
        by_element = {
            name: [list(row) for row in sorted(sizes.items(), reverse=True)] for name, sizes in elements.items()
        }
        if not rows and not unknown:
            return {}
        return {
            "job_sizes": rows,
            "unsized_binaries": sorted(unknown),
            "element_job_sizes": dict(sorted(by_element.items())),
        }
