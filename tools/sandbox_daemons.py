"""UX-2440: the CPU `buildbox-casd` and `buildbox-fuse` burn under a capture, outside every element's process tree.

A thread reads each daemon's own utime+stime from `/proc` and writes one row per `(pid, start)` into the CPU samples
file through the element sampler's `_write`; `attach` reduces the rows to `cpu_time.sandbox_daemons`. It only watches:
every read is best-effort, the thread owns the state, the final read included, and the exit joins it with a bound."""

import json
import os
import threading
import time
from typing import NamedTuple, Optional

CASD, FUSE = "buildbox-casd", "buildbox-fuse"
SANDBOX = ("buildbox-run", "bwrap")  # by prefix: what runs under these is an element's, or a nested action's
TICK_US = 1_000_000 // os.sysconf("SC_CLK_TCK")
READ_S = 0.1
WALK_S, SHARE = 0.01, 10  # a walk under WALK_S runs on every read, a longer one a tenth of the time
JOIN_S = 2.0


class Stat(NamedTuple):
    comm: str
    start: int
    own_us: int
    reaped_us: int


GONE = Stat("", -1, 0, 0)  # told apart by identity


def stat(pid) -> Optional[Stat]:
    """`Stat`; GONE once the pid is, None when only this read failed."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as handle:
            head, _, tail = handle.read().rpartition(b")")
        word = tail.split()
        own, reaped = int(word[11]) + int(word[12]), int(word[13]) + int(word[14])
        comm = head.partition(b"(")[2].decode("utf-8", "replace")
        return Stat(comm, int(word[19]), own * TICK_US, reaped * TICK_US)
    except (FileNotFoundError, ProcessLookupError):
        return GONE
    except (OSError, ValueError, IndexError):
        return None


def children(pid) -> tuple:
    """`(pids, failed reads)` over every thread of `pid`; one that is gone has none."""
    pids, failed = [], 0
    try:
        tids = os.listdir(f"/proc/{pid}/task")
    except (FileNotFoundError, ProcessLookupError):
        return pids, failed
    except OSError:
        return pids, 1
    for tid in tids:
        try:
            with open(f"/proc/{pid}/task/{tid}/children", "rb") as handle:
                pids += map(int, handle.read().split())
        except (FileNotFoundError, ProcessLookupError):
            pass
        except (OSError, ValueError):
            failed += 1
    return pids, failed


def view_of(pid) -> str:
    """The staging directory's name, buildbox-fuse's last argument; "" when unread."""
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as handle:
            words = handle.read().split(b"\0")
    except OSError:
        return ""
    last = words[-2] if len(words) > 1 else b""  # every argument ends in NUL
    return os.path.basename(last.decode("utf-8", "replace").rstrip("/"))


class Daemons:
    """The daemons under `root`; one seen is re-read by `(pid, start)` without the walk."""

    def __init__(self, root: int, write, skip=lambda: ()):
        self.root, self.write, self.skip = root, write, skip
        self.live: dict = {}
        self.gone_us: dict = {}  # per casd: what its gone fuses were last read at
        self.reads = self.faults = 0
        self.found: Optional[float] = None
        self.first = self.last = self.find_at = self.longest = self.longest_find = 0.0

    def _stat(self, pid):
        got = stat(pid)
        self.faults += got is None
        return got

    def _children(self, pid) -> list:
        pids, failed = children(pid)
        self.faults += failed
        return pids

    def _keep(self, pid, got, casd) -> None:
        row = self.live.setdefault((pid, got.start), {"casd": casd, "view": "", "own": 0, "reaped": 0, "unread": None})
        row["casd"] = row["casd"] or casd
        self._note(pid, row, got)

    def _note(self, pid, row, got) -> None:
        row.update(comm=got.comm, own=max(got.own_us, row["own"]), reaped=max(got.reaped_us, row["reaped"]))
        if got.comm == FUSE and not row["view"]:
            row["view"] = view_of(pid)

    def _find(self) -> None:
        skip, todo = self.skip(), [self.root]  # (pid, start) pairs, never a bare pid
        while todo:
            pid = todo.pop()
            got = self._stat(pid)
            if got is None or got is GONE or (pid, got.start) in skip or got.comm.startswith(SANDBOX):
                continue
            if got.comm == CASD:
                self._keep(pid, got, None)
            else:
                todo += self._children(pid)

    def tick(self) -> None:
        now = time.monotonic()
        if not self.reads:
            self.first = now
        else:
            self.longest = max(self.longest, now - self.last)
        self.last, self.reads = now, self.reads + 1
        if now >= self.find_at:
            self._find()
            took = time.monotonic() - now
            self.longest_find = max(self.longest_find, now - (self.found if self.found is not None else now))
            self.found, self.find_at = now, 0.0 if took < WALK_S else now + SHARE * took
        for casd in [key for key, row in self.live.items() if row["comm"] == CASD]:
            for pid in self._children(casd[0]):
                got = self._stat(pid)
                if got is not None and got is not GONE and not got.comm.startswith(SANDBOX):
                    self._keep(pid, got, casd)
        for key in [key for key, row in self.live.items() if row["comm"] != CASD]:
            self._reread(key)
        for casd in [key for key, row in self.live.items() if row["comm"] == CASD]:
            self._settle(casd)

    def _settle(self, casd) -> None:
        """casd, then its fuses again: one gone in between is in casd's reaped CPU, so casd is read once more."""
        for _ in range(3):
            if self._reread(casd) is not True:
                return
            looks = [self._reread(key) for key, row in list(self.live.items()) if row["casd"] == casd]
            if None in looks:
                return
            if False not in looks:
                row = self.live[casd]
                row["unread"] = max(0, row["reaped"] - self.gone_us.get(casd, 0))
                return

    def _reread(self, key):
        """True: read. False: gone, and its row written. None: this read failed, so nothing is known."""
        got = self._stat(key[0])
        if got is None:
            return None
        if got is GONE or got.start != key[1]:
            self._leave(key)
            return False
        self._note(key[0], self.live[key], got)
        return True

    def _leave(self, key) -> None:
        row = self.live.pop(key)
        if row["casd"] and row["comm"] == FUSE:  # only what `fuse_cpu_us` holds is taken from the unread
            self.gone_us[row["casd"]] = self.gone_us.get(row["casd"], 0) + row["own"]
        self._put(key, row)

    def _put(self, key, row) -> None:
        if row["comm"] in (CASD, FUSE):  # "daemon_pid": the element readers take any "pid" row as theirs
            self.write(
                {"daemon": row["comm"], "daemon_pid": key[0], "start": key[1], "view": row["view"],
                 "cpu_us": row["own"], "unread_us": row["unread"]}
            )  # fmt: skip

    def safely(self) -> None:
        try:
            self.tick()
        except Exception:
            self.faults += 1

    def close(self) -> None:
        """The final read and the last rows."""
        self.safely()
        for key, row in list(self.live.items()):
            self._put(key, row)
        gaps = self.reads - 1
        self.write(
            {"daemon_reads": self.reads,
             "mean_gap_us": int(1e6 * (self.last - self.first) / gaps) if gaps > 0 else None,
             "longest_gap_us": int(1e6 * self.longest), "longest_find_gap_us": int(1e6 * self.longest_find),
             "read_faults": self.faults}
        )  # fmt: skip


class Watch:
    """The thread beside the build; `sampler` is the element sampler, whose `_write` and file it shares."""

    def __init__(self, sampler, show=None, root: Optional[int] = None):
        self.sampler, self.show, self.root = sampler, show, root
        self.daemons: Optional[Daemons] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._shows: dict = {}

    def _show_pairs(self):
        """The show beside bst is bga's own cost; its pair is taken while its `Popen` has not reaped it."""
        proc = getattr(self.show, "proc", None)
        if proc is not None and proc.pid not in self._shows and proc.returncode is None:
            got = stat(proc.pid)
            if got is not None and got is not GONE:
                self._shows[proc.pid] = (proc.pid, got.start)
        return set(self._shows.values())

    def __enter__(self):
        write = getattr(self.sampler, "_write", None)
        if write is None:
            return self
        try:
            root = self.root or os.getpid()
            with open(f"/proc/{root}/task/{root}/children", "rb"):
                pass
            self.daemons = Daemons(root, write, self._show_pairs)
            write({"daemon_sampler": "started"})
            thread = threading.Thread(target=self._run, args=(self.daemons,), name="bga-sandbox-daemons", daemon=True)
            thread.start()
            self._thread = thread
        except Exception as error:
            write({"daemon_sampler": "failed", "why": f"the sandbox daemon sampler could not start: {error}"})
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(JOIN_S)
        return False

    def _run(self, daemons: Daemons) -> None:
        while not self._stop.is_set():
            began = time.monotonic()
            daemons.safely()
            self._stop.wait(max(READ_S - (time.monotonic() - began), 0.01))
        daemons.close()


def _parsed(line: str) -> Optional[dict]:
    try:
        row = json.loads(line)
    except ValueError:  # torn
        return None
    return row if isinstance(row, dict) else None


def read_rows(path: str) -> Optional[list]:
    """The samples file's daemon rows; None when the file was not read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            found = [_parsed(line) for line in handle if '"daemon' in line]
    except OSError:
        return None
    return [row for row in found if row is not None]


def _owners(invocations, resolved) -> dict:
    """`{view: elements bound from it}`, an element named by `resolved` first, then the row's `dir_tag`."""
    owners: dict = {}
    for row in invocations or ():
        if not isinstance(row, dict) or not row.get("view"):
            continue
        named = owners.setdefault(row["view"], set())
        element = (resolved or {}).get(str(row.get("invocation_id"))) or row.get("dir_tag")
        if element:
            named.add(element)
    return owners


def _sorted_rows(rows: list) -> tuple:
    """`({(pid, start): row}, the sampler's state rows, the closing row)`; a process's largest reading is kept."""
    procs, states, closing = {}, [], None
    for row in rows:
        if "daemon_sampler" in row:
            states.append(row)
        elif "daemon_reads" in row:
            closing = row
        elif "daemon_pid" in row:
            key = (row["daemon_pid"], row["start"])
            if key not in procs or row["cpu_us"] >= procs[key]["cpu_us"]:
                procs[key] = row
    return procs, states, closing


def _per_element(fuse: list, owners: dict) -> dict:
    per: dict = {}
    for row in fuse:
        named = owners.get(row["view"]) or ()
        if row["cpu_us"] and len(named) == 1:
            entry = per.setdefault(next(iter(named)), {"fuse_cpu_us": 0, "views": set()})
            entry["fuse_cpu_us"] += row["cpu_us"]
            entry["views"].add(row["view"])
    return {
        element: {"fuse_cpu_us": entry["fuse_cpu_us"], "views": len(entry["views"])}
        for element, entry in sorted(per.items())
    }


def _missing(casd: list, fuse: list, owners: dict) -> Optional[str]:
    """What was not measured or not joined, though something was; None when nothing."""
    missing = [] if casd else ["no buildbox-casd was seen"]
    if casd and not any(row["cpu_us"] for row in casd):
        missing.append("buildbox-casd read under one clock tick")
    if not fuse:
        missing.append("no buildbox-fuse was seen")
    elif not any(row["cpu_us"] for row in fuse):
        missing.append("every buildbox-fuse read under one clock tick")
    elif not owners:
        missing.append("no sandbox record names a view, so no fuse joins an element")
    return "; ".join(missing) or None


def summary(rows: Optional[list], invocations=(), resolved: Optional[dict] = None) -> dict:
    """`cpu_time.sandbox_daemons`: one reading per `(pid, start)`; None, never 0, for the unmeasured."""
    if rows is None:
        return {"available": False, "reason": "no CPU samples file was written"}
    procs, states, closing = _sorted_rows(rows)
    if closing is None:
        failed = next((row["why"] for row in states if row.get("why")), None)
        silent = "final read not taken" if states else "the CPU samples hold no sandbox daemon rows"
        return {"available": False, "reason": failed or silent}
    casd = [row for row in procs.values() if row["daemon"] == CASD]
    fuse = [row for row in procs.values() if row["daemon"] == FUSE]
    if not casd and not fuse:
        faults = f"; {closing['read_faults']} reads of /proc failed" if closing["read_faults"] else ""
        return {"available": False, "reason": f"no buildbox-casd was seen under the build command{faults}", **closing}
    owners = _owners(invocations, resolved)
    per = _per_element(fuse, owners)
    casd_us, fuse_us = sum(row["cpu_us"] for row in casd), sum(row["cpu_us"] for row in fuse)
    unread = [row["unread_us"] for row in casd]
    return {
        "available": True,
        "reason": _missing(casd, fuse, owners),
        "cpu_us": casd_us + fuse_us or None,
        "casd_cpu_us": casd_us or None,
        "fuse_cpu_us": fuse_us or None,
        "unattributed_fuse_cpu_us": fuse_us - sum(e["fuse_cpu_us"] for e in per.values()) if fuse_us else None,
        "unread_us": None if not casd or None in unread else sum(unread),
        "fuse_views": len({row["view"] for row in fuse if row["view"]}),
        "sandboxes": len(owners) or None,
        **closing,
        "per_element": per,
    }


def attach(report: dict, path: Optional[str], invocations=(), resolved: Optional[dict] = None) -> None:
    """Nothing is published with no samples file named or no daemon row in it: the reader says it was not measured."""
    rows = read_rows(path) if path else []
    if rows != []:  # a samples file from before these rows says nothing, as a report with no file does
        report.setdefault("cpu_time", {})["sandbox_daemons"] = summary(rows, invocations, resolved)


def text_line(cpu_time: dict) -> str:
    """The terminal's one line for the block; an older report has none."""
    block = cpu_time.get("sandbox_daemons") or {}
    unread = block.get("unread_us")
    if block.get("cpu_us") is None:
        more = f", up to {unread / 1e6:.2f}s unread" if unread else ""
        why = block.get("reason") or "this report holds no reading of them"
        return f"Sandbox daemons' CPU: not measured - {why}{more}"
    more = "what else they spent is not known" if unread is None else f"up to {unread / 1e6:.2f}s more not read"
    why = f" ({block['reason']})" if block.get("reason") else ""
    return f"Sandbox daemons: {block['cpu_us'] / 1e6:.2f}s CPU outside every element, {more}{why}"
