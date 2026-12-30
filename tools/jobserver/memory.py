"""UX-1134: the pool's memory gate with no plan - measured RSS, not a
`--plan`'s `peak_rss_bytes`, decides whether one more token fits.

Finished peaks are the hook's END lines' `maxrss_kb` per `element=`,
read from the live trace log from a saved offset; live RSS is a
`/proc/*/stat` walk of each running sandbox's host-pid descendants,
the pid the shim writes into its decision row. Stdlib only.
"""

import collections
import heapq
import itertools
import json
import os
import time
from typing import Callable, Optional, Union

from ._jsonl import decision_row, line_rows, regular_file
from .shim_policy import JOBSERVER_PINNED

try:
    _PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")
except (ValueError, OSError, AttributeError):  # pragma: no cover
    _PAGE_SIZE = 4096

# Jobs' worth of memory kept free past the one being added: at 11 x 2.8 GB on 31 GB cc1 was OOM-killed.
# `bga.correlate.MEMORY_RESERVE_JOBS` is the advice's copy; a guard holds them equal.
MEMORY_RESERVE_JOBS = 1

#: UX-2660: the most one job in reserve is taken at: an ordinary large one, the largest compile measured is 2.8 GB (`UX-1134`).
ORDINARY_JOB_BYTES = 3 << 30

#: UX-2664: a job growing past this is a large one, whose end is not known.
LARGE_JOB_BYTES = 512 << 20

#: UX-2667: the most a patched slot is taken to need for a job seen before; a running job past it counts at its own size.
SLOT_BYTES = 4 << 30

#: UX-2660: how long what ran at a tick short of memory counts.
RECENT_S = 60.0

#: v1 reports "no limit" as a page-rounded `LONG_MAX`; anything this large is no cap.
_V1_UNLIMITED = 1 << 62
_READ_CHUNK = 1 << 16  # UX-1524: a decision log already long at the first tick is read this much at a time
UNRECORDED = ".unrecorded"  # UX-2140: beside the decisions file, a shim whose row did not land touched it
_ROW_CHECK = 64  # the last bytes consumed, re-read to tell the same file from one truncated and rewritten


def _read_int(path: str) -> Optional[int]:
    try:
        with open(path, encoding="utf-8") as handle:
            text = handle.read().strip()
        return None if text == "max" else int(text)
    except (OSError, ValueError):
        return None


def _working_set(directory: str, usage_name: str, inactive_key: str, active: bool = False) -> int:
    """Usage minus reclaimable `inactive_file` page cache (the kubelet's working set), else plain usage. `active`: minus
    `active_file` too, which the kernel also gives back, and `MemAvailable` counts as free (`UX-2665`)."""
    usage = _read_int(os.path.join(directory, usage_name)) or 0
    try:
        with open(os.path.join(directory, "memory.stat"), encoding="utf-8") as handle:
            stat = dict(line.split()[:2] for line in handle if len(line.split()) >= 2)
        cache = int(stat[inactive_key]) + (
            int(stat.get(inactive_key.replace("inactive", "active"), 0)) if active else 0
        )
        return max(0, usage - cache)
    except (OSError, ValueError, KeyError):
        return usage


def _cgroup_caps(cgroup_root: str, self_cgroup: str, active: bool = False) -> list[tuple[int, int]]:
    """`(limit, working set)` bytes for every capped memory cgroup on this process's path, leaf to root."""
    try:
        with open(self_cgroup, encoding="utf-8") as handle:
            lines = handle.read().splitlines()
    except OSError:
        return []
    caps = []
    for line in lines:
        _hier, _, rest = line.partition(":")
        controllers, _, path = rest.partition(":")
        if controllers == "":
            base, names = cgroup_root, ("memory.max", "memory.current", "inactive_file")
        elif "memory" in controllers.split(","):
            base, names = (
                f"{cgroup_root}/memory",
                ("memory.limit_in_bytes", "memory.usage_in_bytes", "total_inactive_file"),
            )
        else:
            continue
        parts = [part for part in path.split("/") if part]
        for depth in range(len(parts), -1, -1):
            directory = os.path.join(base, *parts[:depth])
            limit = _read_int(os.path.join(directory, names[0]))
            if limit is not None and limit < _V1_UNLIMITED:
                caps.append((limit, _working_set(directory, *names[1:], active)))
    return caps


def read_cgroup_limit_bytes(
    cgroup_root: str = "/sys/fs/cgroup", self_cgroup: str = "/proc/self/cgroup"
) -> Optional[int]:
    """The tightest memory limit over this process's cgroup and every ancestor, else `None`."""
    caps = _cgroup_caps(cgroup_root, self_cgroup)
    return min(limit for limit, _usage in caps) if caps else None


def opening_share(
    meminfo: str = "/proc/meminfo", cgroup_root: str = "/sys/fs/cgroup", self_cgroup: str = "/proc/self/cgroup"
) -> float:
    """UX-1339: `min(1, cgroup limit / MemTotal)`; `1.0` with no cap or no `MemTotal`."""
    limit = read_cgroup_limit_bytes(cgroup_root, self_cgroup)
    try:
        with open(meminfo, encoding="utf-8") as handle:
            total = next(int(line.split()[1]) * 1024 for line in handle if line.startswith("MemTotal:"))
    except (OSError, ValueError, IndexError, StopIteration):
        return 1.0
    return 1.0 if limit is None or total <= 0 else min(1.0, limit / total)


def read_build_memory(
    meminfo: str = "/proc/meminfo",
    cgroup_root: str = "/sys/fs/cgroup",
    self_cgroup: str = "/proc/self/cgroup",
    active: bool = False,
) -> tuple[Optional[int], str]:
    """`(bytes, bound_by)`: the lower of `MemAvailable` and the tightest cgroup limit minus working set."""
    available = None
    try:
        with open(meminfo, encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemAvailable:"):
                    available = int(line.split()[1]) * 1024
                    break
    except (OSError, ValueError, IndexError):
        available = None
    headroom = [max(0, limit - usage) for limit, usage in _cgroup_caps(cgroup_root, self_cgroup, active)]
    if headroom and (available is None or min(headroom) < available):
        return min(headroom), "cgroup"
    return available, "meminfo"


def _end_fields(line: str) -> Optional[tuple[str, int]]:
    """`(element, maxrss_bytes)` from one hook END line, else `None`; `src=leave` sizes no job here (UX-4321)."""
    if not line.startswith("END "):
        return None
    head = line.split(" cmd=", 1)[0]
    fields = dict(token.split("=", 1) for token in head.split(" ")[1:] if "=" in token)
    if fields.get("src") == "leave":
        return None
    try:
        peak = int(fields["maxrss_kb"]) * 1024
        return (fields["element"], peak) if peak < 2**62 else None  # a sandbox can write the line
    except (KeyError, ValueError):
        return None


def _proc_table(proc_root: str, starts: Optional[dict] = None) -> dict[int, tuple[int, int]]:
    """`{pid: (ppid, rss_bytes)}` over every readable `<proc_root>/<pid>/stat`; `starts` gets each one's starttime."""
    table: dict[int, tuple[int, int]] = {}
    try:
        names = os.listdir(proc_root)
    except OSError:
        return table
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open(os.path.join(proc_root, name, "stat"), encoding="utf-8", errors="replace") as handle:
                stat = handle.read()
            fields = stat[stat.rindex(")") + 2 :].split()
            table[int(name)] = (int(fields[1]), int(fields[21]) * _PAGE_SIZE)
            if starts is not None:
                starts[int(name)] = int(fields[19])
        except (OSError, ValueError, IndexError):
            continue
    return table


def _descendants(root: int, children: dict[int, list[int]]) -> list[int]:
    found, stack = [], list(children.get(root, ()))
    while stack:
        pid = stack.pop()
        found.append(pid)
        stack.extend(children.get(pid, ()))
    return found


def _largest_live(live: dict[str, list[int]]) -> tuple[str, int]:
    return max(((element, rss[0]) for element, rss in live.items()), key=lambda item: item[1], default=("", 0))


class MemoryGate:
    """`withhold(pool)` is `None` when one more token fits, else the
    `(cause, reason)` (`rss ...`) it is held for. `patched` (UX-2610): a build's pool token is its make's implicit
    slot, so `pool + 1` jobs run whatever is live; stock, each live element runs one no token names."""

    clock = staticmethod(time.monotonic)  # a guard scripts it

    def __init__(
        self,
        trace_log: str,
        decisions: str,
        mem_available: Callable[[], Optional[int]],
        proc_root: str = "/proc",
        patched: bool = False,
        opened: int = 0,
        slot_bytes: int = SLOT_BYTES,
    ):
        self.patched = patched
        self.slot_bytes = slot_bytes
        self.trace_log = trace_log
        self.decisions = decisions
        self.mem_available = mem_available
        self.proc_root = proc_root
        self.finished_peak: dict[str, int] = {}
        self._offset = 0
        self._unsettled: Optional[str] = None
        self._roots: dict[int, str] = {}  # UX-1524: the decision rows read so far, tailed from `_roots_offset`
        self._root_starts: dict[int, Optional[int]] = {}  # UX-2663: each one's starttime, None on a row with none
        self._roots_offset = 0
        self._roots_inode: Optional[int] = None
        self._roots_last = b""  # the last bytes consumed, ending at `_roots_offset`
        self.tick_table: Optional[dict] = None  # UX-2140: the controller's one scan this tick, when it made one
        self.tick_starts: dict[int, int] = {}  # that scan's starttimes
        self._recent: collections.deque = (
            collections.deque()
        )  # UX-2660: `(at, sizes, bytes besides, largest)` of the short ones
        self._width: tuple[int, float] = (-1, 0.0)  # UX-2664: the pool last asked about, and since when
        self._widest = opened  # UX-2664: the widest it has been, from the width it opened at
        self._pressed: frozenset = frozenset()  # UX-2670: of the elements live at the last memory pressure, those still
        self._tight = False  # the pool's jobs, each the largest seen, do not fit
        self._wide = False  # UX-2667: nor at `slot_bytes` at most
        self.lacks_builds = False  # UX-2658: `_may_return` waits for `pool + 1` builds alone, and over half of them run
        self.blamed: dict[
            str, tuple[str, int]
        ] = {}  # UX-3040: by cause, the element and job this tick's sum was made of
        self._builds = 0  # UX-2664: the most sandboxes live at one tick since it is this wide

    def _read_finished(self) -> None:
        try:
            with open(self.trace_log, "rb", opener=regular_file) as handle:
                handle.seek(self._offset)
                chunk = handle.read()
        except OSError:
            return
        complete = chunk[: chunk.rfind(b"\n") + 1]
        self._offset += len(complete)
        for raw in (line.decode("utf-8", "surrogateescape") for line in complete.split(b"\n")):
            parsed = _end_fields(raw)
            if parsed:
                element, peak = parsed
                self.finished_peak[element] = max(peak, self.finished_peak.get(element, 0))

    def _sandboxes(self) -> dict[int, str]:
        try:
            with open(self.decisions, "rb", opener=regular_file) as handle:
                if not self._same_decisions(handle):  # replaced, or truncated and maybe rewritten: its rows went
                    self._roots, self._roots_offset, self._roots_last = {}, 0, b""
                    self._root_starts = {}
                self._roots_inode = os.fstat(handle.fileno()).st_ino
                handle.seek(self._roots_offset)
                carry = b""
                while chunk := handle.read(_READ_CHUNK):
                    carry = self._take_roots(carry + chunk)
        except OSError:
            return {}
        return dict(self._roots)

    def _same_decisions(self, handle) -> bool:
        stat = os.fstat(handle.fileno())
        if (self._roots_inode is not None and stat.st_ino != self._roots_inode) or stat.st_size < self._roots_offset:
            return False
        handle.seek(self._roots_offset - len(self._roots_last))
        return handle.read(len(self._roots_last)) == self._roots_last

    def _take_roots(self, data: bytes) -> bytes:
        """Apply `data`'s complete rows; a torn last row is returned, to be read again with the rest of it."""
        end = data.rfind(b"\n") + 1
        for line in data[:end].split(b"\n"):
            for row in filter(None, map(decision_row, line_rows(line))):  # UX-3087: a sandbox can write one
                if row.get("pid") is not None and row["element"]:
                    self._roots[row["pid"]] = row["element"]
                    self._root_starts[row["pid"]] = row.get("start")
        self._roots_offset += end
        self._roots_last = (self._roots_last + data[:end])[-_ROW_CHECK:]
        return data[end:]

    def _live(self) -> dict[str, list[int]]:
        """`{live element: its processes' RSS now, largest first}`."""
        starts: dict[int, int] = self.tick_starts
        table = self.tick_table
        if table is None:
            starts = {}
            table = _proc_table(self.proc_root, starts)
        children: dict[int, list[int]] = {}
        for pid, (ppid, _rss) in table.items():
            children.setdefault(ppid, []).append(pid)
        live: dict[str, list[int]] = {}
        for root, element in self._sandboxes().items():
            start = self._root_starts.get(root)
            if root not in table or (self.patched and start is not None and starts.get(root, start) != start):
                continue  # that sandbox has exited; UX-2663: its pid may be another process's by now
            live.setdefault(element, []).extend(table[pid][1] for pid in _descendants(root, children))
        return {element: sorted(rss, reverse=True) or [0] for element, rss in live.items()}

    def _measure(self) -> Optional[tuple[dict[str, list[int]], dict[str, int], int]]:
        """`(live, seen, available)`: `_live`, each live element's largest job finished or running, and the bytes free;
        `None` with nothing to read. `_unsettled` names the first element with a live job above every finished one."""
        live = self._live()
        if not live:
            return None
        self._read_finished()
        self._unsettled = None
        seen = {}
        for element, rss in sorted(live.items()):
            finished = self.finished_peak.get(element, 0)
            seen[element] = max(rss[0], finished)
            if rss[0] > finished:
                if not self._unsettled:
                    self.blamed["rss_unsettled"] = element, rss[0]
                self._unsettled = self._unsettled or f"rss unsettled {element} live {rss[0]}>finished {finished}"
        self.blamed["rss_over"] = self.blamed["rss_over_width"] = max(seen.items(), key=lambda item: item[1])
        available = self.mem_available()
        return None if available is None else (live, seen, available)

    def withhold(self, pool: int) -> Optional[tuple[str, str]]:
        """`(cause, reason)` when one more token does not fit, else `None`."""
        if self.patched:
            return self._withhold_patched(pool)
        measured = self._measure()
        if measured is None:
            return ("rss_unsettled", self._unsettled) if self._unsettled else None
        live, seen, available = measured
        if self._unsettled:
            return "rss_unsettled", self._unsettled
        per_job, jobs, held = max(seen.values()), pool + len(live) + 1 + MEMORY_RESERVE_JOBS, _total(live)
        return ("rss_over", f"rss {per_job}x{jobs}>{available}+{held}") if per_job * jobs > available + held else None

    def over(self, pool: int) -> Union[bool, str]:
        """UX-1339: the tokens already out do not fit - the same sum as `withhold`, without the token being added.
        Patched, that sum is for an "unread" token only, which costs no build; a "held" one goes for a short tick."""
        if self.patched:
            live, _seen, available = self._reading(pool)
            if short := self._short(live, available, pool):
                self.blamed["rss_over_width"] = short
                return "held"
            return "unread" if self._wide and not self._unsettled else False
        measured = self._measure()
        if measured is None or self._unsettled:
            return False
        live, seen, available = measured
        return max(seen.values()) * (pool + len(live) + MEMORY_RESERVE_JOBS) > available + _total(live)

    def _reading(self, pool: int) -> tuple[dict[str, list[int]], dict[str, int], Optional[int]]:
        """`_measure`, with nothing live an empty one. Kept: how long the pool has been `pool`, and what ran if this tick
        was short, with less free than one more job like the largest running, at most an ordinary large one."""
        now = self.clock()
        live, seen, available = self._measure() or ({}, {}, self.mem_available())
        while self._recent and now - self._recent[0][0] > RECENT_S:
            self._recent.popleft()
        spare = min(max((rss[0] for rss in live.values()), default=0), ORDINARY_JOB_BYTES) * MEMORY_RESERVE_JOBS
        if available is not None and available < spare:
            sizes = heapq.nlargest(pool + 1, itertools.chain.from_iterable(live.values()))
            largest = _largest_live(live)
            self._recent.append(
                (now, sizes, _total(live) - sum(sizes) + spare, largest)
            )  # the rest leaves with no token
        if self._width[0] != pool:
            self._width, self._widest, self._builds = (pool, now), max(pool, self._widest), 0
        self._builds = max(self._builds, len(live))
        jobs = pool + 1 + MEMORY_RESERVE_JOBS
        held = _total(live)
        self._tight = available is not None and jobs * max(seen.values(), default=0) > available + held
        self._wide = available is not None and self._need(live, seen, jobs) > available + held
        self._pressed &= frozenset(live)
        fits = available is not None and self._no_room(live, seen, available, pool) is None
        self.lacks_builds = fits and self._all_small(live) and 2 * len(live) > pool + 1
        return live, seen, available

    def binds(self, pressure: bool) -> bool:
        """UX-2670: memory is what bounds the pool: its sum does not fit, or an element that ran under the last memory
        `pressure`, which the sum cannot see, still does."""
        if pressure:
            self._pressed = frozenset(self._live())
        return self._tight or bool(self._pressed)

    def _need(self, live, seen, jobs: int) -> int:
        """UX-2667: what `jobs` slots may come to: `slot_bytes` at most for each, the largest seen for one of them, and what
        every other running job holds past its slot. Never more than every slot at the largest."""
        largest = max(seen.values(), default=0)
        slot = min(largest, self.slot_bytes)
        past = sorted(rss - slot for rss in itertools.chain.from_iterable(live.values()) if rss > slot)
        return min(slot * jobs + (largest - slot) + sum(past[:-1]), largest * jobs)

    def _short(self, live, available: Optional[int], pool: int) -> Optional[tuple[str, int]]:
        """UX-2660: a tick of the last minute was short, and with only its `pool + 1` largest jobs it would be so again in
        the memory there is now. So a shortage someone else made is that tick's, and RSS alone never makes one. That tick's largest running job."""
        budget = None if available is None else available + _total(live)
        short = (
            big for _, sizes, rest, big in self._recent if budget is not None and sum(sizes[: pool + 1]) + rest > budget
        )
        return next(short, None)

    def _withhold_patched(self, pool: int) -> Optional[tuple[str, str]]:
        """UX-2610: a build's token is its make's implicit slot, so `pool + 1` jobs run, not a further one per element."""
        live, seen, available = self._reading(pool)
        if available is None:
            return None
        return self._no_room(live, seen, available, pool) or (
            ("rss_unsettled", self._unsettled)
            if live and self._unsettled and not self._may_return(live, pool)
            else None
        )

    def _no_room(self, live, seen, available: int, pool: int) -> Optional[tuple[str, str]]:
        """The add's sum: `(cause, reason)` when one more token's job does not fit, else `None`."""
        jobs, held = pool + 2 + MEMORY_RESERVE_JOBS, _total(live)
        largest = max(seen.values(), default=0)
        running = _largest_live(live)
        next_job = max(min(largest, self.slot_bytes), running[1])
        if next_job * (1 + MEMORY_RESERVE_JOBS) > available:
            if running[1] == next_job:
                self.blamed["rss_over"] = running
            return "rss_over", f"rss {next_job}x{1 + MEMORY_RESERVE_JOBS}>{available}"
        if short := self._short(live, available, pool + 1):
            self.blamed["rss_over"] = short
            return "rss_over", f"rss short in the last {RECENT_S:.0f} s at {pool + 2} jobs"
        if (need := self._need(live, seen, jobs)) > available + held:
            return "rss_over", f"rss {-(-need // jobs)}x{jobs}>{available}+{held}"
        return None

    def _may_return(self, live, pool: int) -> bool:
        """UX-2664: beside a small job still growing a token taken comes back, within the add's sum, one a minute, if since
        the pool moved `pool + 1` builds ran at once: a giant still configuring beside a few is given none."""
        if not pool < min(self._widest, self._builds) or self.clock() - self._width[1] < RECENT_S:
            return False
        return self._all_small(live)

    def _all_small(self, live) -> bool:
        return all(rss[0] <= max(self.finished_peak.get(e, 0), LARGE_JOB_BYTES) for e, rss in live.items())


def _total(live: dict[str, list[int]]) -> int:
    return sum(map(sum, live.values()))


def _task_children(pid: int, proc_root: str) -> Optional[list[int]]:
    """`pid`'s children from `task/*/children`; `None` where the kernel has no such file."""
    try:
        kids: list[int] = []
        for tid in os.listdir(f"{proc_root}/{pid}/task"):
            with open(f"{proc_root}/{pid}/task/{tid}/children", encoding="utf-8") as handle:
                kids.extend(int(token) for token in handle.read().split())
    except (OSError, ValueError):
        return None
    return kids


class _TaskChildren:
    """`_descendants`' `children` mapping, read from `task/*/children` one pid at a time."""

    def __init__(self, proc_root: str):
        self.proc_root = proc_root

    def get(self, pid: int, default=()):
        kids = _task_children(pid, self.proc_root)
        return default if kids is None else kids


def sandbox_children(root: int, proc_root: str = "/proc"):
    """UX-1314: the children mapping a tick walks - `task/*/children` where `root` has it, else one ppid scan."""
    if _task_children(root, proc_root) is not None:
        return _TaskChildren(proc_root)
    children: dict[int, list[int]] = {}
    for pid, (ppid, _rss) in _proc_table(proc_root).items():
        children.setdefault(ppid, []).append(pid)
    return children


def sandbox_tree(root: int, children) -> list[int]:
    """`root` and its host descendants, root first."""
    return [root, *_descendants(root, children)]


def follow_sandbox_roots(
    decisions: str, offset: int, pid_key: str = "pid", element_key: str = "element", unnamed: Optional[str] = None
) -> tuple[dict[int, str], int]:
    """UX-1314: `({host root pid: element}, offset)` from the decision rows past `offset`; a partial last line waits.

    UX-1358: the keys are parameters so the always-written invocation log (`invocation_id`, `dir_tag`) names
    roots without `--jobserver`; `unnamed` is the element a row without one is filed under, else it is skipped.
    """
    try:
        with open(decisions, "rb", opener=regular_file) as handle:
            handle.seek(offset)
            chunk = handle.read()
    except OSError:
        return {}, offset
    complete = chunk[: chunk.rfind(b"\n") + 1]
    roots: dict[int, str] = {}
    for line in complete.split(b"\n"):
        try:
            row = json.loads(line.decode("utf-8", "surrogateescape"))
        except (ValueError, RecursionError):
            continue
        if not isinstance(row, dict) or not isinstance(row.get(pid_key), int):
            continue
        element = row.get(element_key) or unnamed
        if isinstance(element, str):  # UX-1976: a sandbox can write a row
            roots[row[pid_key]] = element
    return roots, offset + len(complete)


def joined_load(decisions: str, starts: dict, capacity: int) -> Optional[list[int]]:
    """UX-2140: each live unpinned sandbox's `max_jobs` (`capacity` for none); None (own unknown) on a row it cannot
    judge or a torn tail. Live: the row's root pid has its `start` in `starts` (one `_proc_table` scan), both raw
    starttimes on one time namespace's clock - the shim runs in bst's, a descendant of this process (as the broker)."""
    if os.path.exists(decisions + UNRECORDED):
        return None
    try:
        with open(decisions, "rb", opener=regular_file) as handle:
            data = handle.read()
    except FileNotFoundError:
        return []
    except OSError:
        return None
    if data and not data.endswith(b"\n"):  # a row its writer counted landed may lack only its newline
        return None
    load = []
    for line in data.split(b"\n"):
        judged = _judged(line, starts, capacity) if line.strip() else 0
        if judged is None:
            return None
        load += [judged] if judged else []
    return load


def _judged(line: bytes, starts: dict, capacity: int) -> Optional[int]:
    """One decision row: its `max_jobs` if live and unpinned, 0 if not counted, None if it cannot be judged."""
    try:
        row = json.loads(line.decode("utf-8", "surrogateescape"))
    except (ValueError, RecursionError):
        return None
    if not isinstance(row, dict) or not isinstance(row.get("decision"), str):
        return None
    if row["decision"] == JOBSERVER_PINNED:
        return 0
    pid, start, max_jobs = row.get("pid"), row.get("start"), row.get("max_jobs")
    if not (isinstance(pid, int) and isinstance(start, int)):
        return None
    if starts.get(pid) != start:
        return 0  # exited, or its pid reused: not counted, whatever else it says
    if max_jobs is None:  # no -j: nothing bounds its want, so it never puts own past target
        return capacity
    return max_jobs if isinstance(max_jobs, int) and max_jobs >= 1 else None
