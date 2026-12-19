"""UX-1134: the pool's memory gate with no plan - measured RSS, not a
`--plan`'s `peak_rss_bytes`, decides whether one more token fits.

Finished peaks are the hook's END lines' `maxrss_kb` per `element=`,
read from the live trace log from a saved offset; live RSS is a
`/proc/*/stat` walk of each running sandbox's host-pid descendants,
the pid the shim writes into its decision row. Stdlib only.
"""

import json
import os
from typing import Callable, Optional

from ._jsonl import regular_file
from .shim_policy import JOBSERVER_PINNED

try:
    _PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")
except (ValueError, OSError, AttributeError):  # pragma: no cover
    _PAGE_SIZE = 4096

# Jobs' worth of memory kept free past the one being added: at 11 x 2.8 GB on 31 GB cc1 was OOM-killed.
# `bga.correlate.MEMORY_RESERVE_JOBS` is the advice's copy; a guard holds them equal.
MEMORY_RESERVE_JOBS = 1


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


def _working_set(directory: str, usage_name: str, inactive_key: str) -> int:
    """Usage minus reclaimable `inactive_file` page cache (the kubelet's working set), else plain usage."""
    usage = _read_int(os.path.join(directory, usage_name)) or 0
    try:
        with open(os.path.join(directory, "memory.stat"), encoding="utf-8") as handle:
            stat = dict(line.split()[:2] for line in handle if len(line.split()) >= 2)
        return max(0, usage - int(stat[inactive_key]))
    except (OSError, ValueError, KeyError):
        return usage


def _cgroup_caps(cgroup_root: str, self_cgroup: str) -> list[tuple[int, int]]:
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
                caps.append((limit, _working_set(directory, *names[1:])))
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
    meminfo: str = "/proc/meminfo", cgroup_root: str = "/sys/fs/cgroup", self_cgroup: str = "/proc/self/cgroup"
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
    headroom = [max(0, limit - usage) for limit, usage in _cgroup_caps(cgroup_root, self_cgroup)]
    if headroom and (available is None or min(headroom) < available):
        return min(headroom), "cgroup"
    return available, "meminfo"


def _end_fields(line: str) -> Optional[tuple[str, int]]:
    """`(element, maxrss_bytes)` from one hook END line, else `None`."""
    if not line.startswith("END "):
        return None
    head = line.split(" cmd=", 1)[0]
    fields = dict(token.split("=", 1) for token in head.split(" ")[1:] if "=" in token)
    try:
        return fields["element"], int(fields["maxrss_kb"]) * 1024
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


class MemoryGate:
    """`withhold(pool)` is `None` when one more token fits, else the
    `(cause, reason)` (`rss ...`) it is held for."""

    def __init__(
        self, trace_log: str, decisions: str, mem_available: Callable[[], Optional[int]], proc_root: str = "/proc"
    ):
        self.trace_log = trace_log
        self.decisions = decisions
        self.mem_available = mem_available
        self.proc_root = proc_root
        self.finished_peak: dict[str, int] = {}
        self._offset = 0
        self._unsettled: Optional[str] = None
        self._roots: dict[int, str] = {}  # UX-1524: the decision rows read so far, tailed from `_roots_offset`
        self._roots_offset = 0
        self._roots_inode: Optional[int] = None
        self._roots_last = b""  # the last bytes consumed, ending at `_roots_offset`
        self.tick_table: Optional[dict] = None  # UX-2140: the controller's one scan this tick, when it made one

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
            try:
                row = json.loads(line.decode("utf-8", "surrogateescape"))  # the pool's rule: `_jsonl.line_rows`
            except ValueError:
                continue
            if isinstance(row, dict) and isinstance(row.get("pid"), int) and row.get("element"):
                self._roots[row["pid"]] = row["element"]
        self._roots_offset += end
        self._roots_last = (self._roots_last + data[:end])[-_ROW_CHECK:]
        return data[end:]

    def _measure(self) -> Optional[tuple[int, int, int, int]]:
        """`(per_job, live jobs, available, live_total)`; `None` with nothing to read or a job unsettled (`_unsettled`)."""
        table = self.tick_table if self.tick_table is not None else _proc_table(self.proc_root)
        children: dict[int, list[int]] = {}
        for pid, (ppid, _rss) in table.items():
            children.setdefault(ppid, []).append(pid)
        live_max: dict[str, int] = {}
        live_total = 0
        for root, element in self._sandboxes().items():
            if root not in table:
                continue  # that sandbox has exited
            rss = [table[pid][1] for pid in _descendants(root, children)]
            live_total += sum(rss)
            live_max[element] = max([*rss, live_max.get(element, 0)])
        if not live_max:
            return None
        self._read_finished()
        self._unsettled = None
        for element in sorted(live_max):
            if live_max[element] > self.finished_peak.get(element, 0):
                self._unsettled = (
                    f"rss unsettled {element} live {live_max[element]}>finished {self.finished_peak.get(element, 0)}"
                )
                return None
        available = self.mem_available()
        if available is None:
            return None
        per_job = max(max(live_max[e], self.finished_peak.get(e, 0)) for e in live_max)
        return per_job, len(live_max), available, live_total

    def withhold(self, pool: int) -> Optional[tuple[str, str]]:
        """`(cause, reason)` when one more token does not fit, else `None`."""
        measured = self._measure()
        if measured is None:
            return ("rss_unsettled", self._unsettled) if self._unsettled else None
        per_job, live, available, live_total = measured
        jobs = pool + live + 1 + MEMORY_RESERVE_JOBS
        if per_job * jobs > available + live_total:
            return "rss_over", f"rss {per_job}x{jobs}>{available}+{live_total}"
        return None

    def over(self, pool: int) -> bool:
        """UX-1339: the tokens already out do not fit - the same sum as `withhold`, without the token being added."""
        measured = self._measure()
        if measured is None:
            return False
        per_job, live, available, live_total = measured
        return per_job * (pool + live + MEMORY_RESERVE_JOBS) > available + live_total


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
        except ValueError:
            continue
        if not isinstance(row, dict) or not isinstance(row.get(pid_key), int):
            continue
        element = row.get(element_key) or unnamed
        if element:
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
    except ValueError:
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
