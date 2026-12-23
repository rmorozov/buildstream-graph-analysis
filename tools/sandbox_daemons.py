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
_UNSET = type(None)
SHAPES = {  # the keys and types `summary` reads off each kind of daemon row
    "daemon_pid": {"daemon_pid": int, "start": int, "daemon": str, "view": str, "cpu_us": int,
                   "unread_us": (int, _UNSET)},
    "daemon_reads": {"daemon_reads": int, "mean_gap_us": (int, _UNSET), "longest_gap_us": int,
                     "longest_find_gap_us": int, "read_faults": int},
    "daemon_sampler": {"daemon_sampler": str, "why": (str, _UNSET)},
}  # fmt: skip


class Stat(NamedTuple):
    comm: str
    start: int
    own_us: int
    reaped_us: int
    zombie: bool = False


GONE = Stat("", -1, 0, 0)  # told apart by identity


def stat(pid) -> Optional[Stat]:
    """`Stat`; GONE once the pid is, None when only this read failed."""
    try:
        with open(f"/proc/{pid}/stat", "rb") as handle:
            head, _, tail = handle.read().rpartition(b")")
        word = tail.split()
        own, reaped = int(word[11]) + int(word[12]), int(word[13]) + int(word[14])
        comm = head.partition(b"(")[2].decode("utf-8", "replace")
        dead = word[0] in (b"Z", b"X") and int(word[17]) <= 1  # a leader that left its threads running reads Z too
        return Stat(comm, int(word[19]), own * TICK_US, reaped * TICK_US, dead)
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


def daemon_of(comm: str) -> Optional[str]:
    """The figure a process under casd goes to, by any name holding a daemon's; "" for neither, None for a sandbox's.
    The kernel cuts `buildbox-casd.real` to 15 bytes and leaves the daemon's name whole."""
    if comm.startswith(SANDBOX):
        return None
    return CASD if CASD in comm else FUSE if FUSE in comm else ""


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
        self.gone_us: dict = {}  # per process: what the children it reaped were last read at
        self.left: dict = {}  # per process: the same of children seen gone since it was last read
        self.under: dict = {}  # per process: the rows it started, listed once a tick
        self.blind: set = set()  # parents whose children were not all listed this tick
        self.pending: list = []  # rows the file has not taken yet
        self.reads = self.faults = 0
        self.last = self.found = time.monotonic()
        self.first = self.find_at = self.read_cpu_s = self.longest = self.longest_find = 0.0

    def _stat(self, pid):
        got = stat(pid)
        self.faults += got is None
        return got

    def _children(self, pid, parent=None) -> list:
        pids, failed = children(pid)
        self.faults += failed
        if failed and parent:
            self._blind(parent)
        return pids

    def _blind(self, parent) -> None:
        self.blind.add(parent)
        self.live[parent]["unread"] = None

    def _keep(self, pid, got, casd) -> None:
        # `unread` starts at all it had reaped: none of its children is gone yet, so that bounds it.
        new = {"casd": casd, "view": "", "own": 0, "reaped": 0, "unread": got.reaped_us}
        row = self.live.setdefault((pid, got.start), new)
        row["casd"] = row["casd"] or casd
        self._note(pid, row, got)

    def _note(self, pid, row, got) -> None:
        row.update(comm=got.comm, own=max(got.own_us, row["own"]), reaped=max(got.reaped_us, row["reaped"]))
        left = self.left.pop((pid, got.start), 0)
        if left and not got.zombie:  # init may have reaped a zombie's children, and then they are not in what it reaped
            self.gone_us[(pid, got.start)] = self.gone_us.get((pid, got.start), 0) + left
        if row["unread"] is not None:
            row["unread"] = self._bound((pid, got.start), row)
        if daemon_of(got.comm) == FUSE and not row["view"]:
            row["view"] = view_of(pid)

    def _bound(self, key, row) -> int:
        """Too large when a child left since its last look."""
        return max(0, row["reaped"] - self.gone_us.get(key, 0))

    def _find(self) -> None:
        skip, todo = self.skip(), [self.root]  # (pid, start) pairs, never a bare pid
        while todo:
            pid = todo.pop()
            got = self._stat(pid)
            if got is None or got is GONE or (pid, got.start) in skip or got.comm.startswith(SANDBOX):
                continue
            if daemon_of(got.comm) == CASD:
                self._keep(pid, got, None)
            else:
                todo += self._children(pid)

    def tick(self) -> None:
        now, before = time.monotonic(), self.faults
        if now >= self.find_at:
            self._find()
            walk_s = time.monotonic() - now
            if self.faults == before:
                self.longest_find, self.found = max(self.longest_find, now - self.found), now
            self.find_at = 0.0 if walk_s < WALK_S else now + SHARE * walk_s
        began = time.thread_time()  # CPU, not wall: a blocked write or a busy host must not space the reads out
        self._list_children()
        followed, self.under = self._followed(), {}
        for key, row in self.live.items():
            self.under.setdefault(row["casd"], []).append(key)
        for key in [key for key in self.live if key not in followed]:
            self._reread(key)
        for key in followed:
            if key in self.live:  # one behind a wrapper, or not yet exec'd, may have left just now
                self._settle(key)
        self.read_cpu_s = time.thread_time() - began
        self._flush()
        if self.faults == before:  # a gap runs between reads with no fault
            self.longest = max(self.longest, now - self.last)
            self.first = self.first if self.reads else now
            self.last, self.reads = now, self.reads + 1

    def _list_children(self) -> None:
        todo = self._followed()
        seen, self.blind = set(todo), set()
        for parent in todo:  # grows: a wrapper's child is listed in the tick that first sees it
            if daemon_of(self.live[parent]["comm"]) is None:
                continue  # a sandbox by the name its own parent's listing just read
            for pid in self._children(parent[0], parent):
                got = self._stat(pid)
                if got is None:
                    self._blind(parent)
                if got is None or got is GONE:
                    continue
                key, sandbox = (pid, got.start), daemon_of(got.comm) is None
                if sandbox and key not in self.live:
                    continue
                self._keep(pid, got, parent)
                if not sandbox and key not in seen:  # by its name now, whatever it was called before
                    seen.add(key)
                    todo.append(key)

    def _followed(self) -> list:
        """Every casd and whatever runs under it, a fuse's own children included; not a sandbox."""
        return [key for key, row in self.live.items() if daemon_of(row["comm"]) is not None]

    def _settle(self, parent) -> None:
        """It, then its children again: one gone in between is in what it reaped, so it is read once more."""
        for _ in range(3):
            read = self._reread(parent)
            if read is not True:
                return  # gone: its last bound stands
            row = self.live[parent]
            row["unread"] = None if parent in self.blind else self._bound(parent, row)
            looks = [self._reread(key) for key in self.under.get(parent, ()) if key in self.live]
            if None in looks or False not in looks:
                return

    def _reread(self, key):
        """True: read. False: gone, and its row written. None: this read failed, so nothing is known."""
        got = self._stat(key[0])
        if got is None:  # its parent may have reaped it unread, so the bounds go until a settle succeeds
            row = self.live[key]
            row["unread"] = None
            if daemon_of(row["comm"]) in (FUSE, None) and row["casd"] in self.live:
                self.live[row["casd"]]["unread"] = None
            return None
        if got is GONE or got.start != key[1]:
            self._leave(key)
            return False
        self._note(key[0], self.live[key], got)
        return True

    def _leave(self, key) -> None:
        row, gone = self.live.pop(key), self.gone_us.pop(key, 0)
        self.left.pop(key, None)
        daemon = daemon_of(row["comm"])
        if row["casd"] in self.live:  # only what a row says is taken from the unread
            said = (row["unread"] or 0) if daemon is not None else 0  # a sandbox has no row
            held = min(row["reaped"], gone + said)
            held += row["own"] if daemon is not None else 0
            self.left[row["casd"]] = self.left.get(row["casd"], 0) + held  # its next read says whether it reaped this
        self._put(key, row)

    def _put(self, key, row) -> None:
        daemon, cpu, unread = daemon_of(row["comm"]), row["own"], row["unread"]
        if daemon is None:
            return
        if daemon == FUSE:
            self._row(key, row, FUSE, cpu, None)
        elif not daemon:  # neither daemon by name: what it used is casd's unread, never its figure
            unread = None if unread is None else unread + cpu
        if daemon == CASD or unread != 0:  # a bound is casd's to say, whoever it is of
            self._row(key, row, CASD, cpu if daemon == CASD else 0, unread)

    def _row(self, key, row, daemon, cpu, unread) -> None:
        # "daemon_pid": the element readers take any "pid" row as theirs
        self.pending.append(
            {"daemon": daemon, "daemon_pid": key[0], "start": key[1], "view": row["view"],
             "cpu_us": cpu, "unread_us": unread}
        )  # fmt: skip

    def _flush(self) -> None:
        while self.pending and self.write(self.pending[0]):  # a file that refuses one is not asked for the rest
            self.pending.pop(0)

    def safely(self) -> None:
        try:
            self.tick()
        except Exception:
            self.faults += 1
            for row in self.live.values():
                row["unread"] = None

    def close(self) -> None:
        """The final read and the last rows; no closing row while one of them is unwritten."""
        self.safely()
        for key, row in list(self.live.items()):
            self._put(key, row)
        self._flush()
        if self.pending:
            return
        gaps, end = self.reads - 1, time.monotonic()
        self.write(
            {"daemon_reads": self.reads,
             "mean_gap_us": int(1e6 * (self.last - self.first) / gaps) if gaps > 0 else None,
             "longest_gap_us": int(1e6 * max(self.longest, end - self.last)),
             "longest_find_gap_us": int(1e6 * max(self.longest_find, end - self.found)),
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
            # A dear re-read is spaced out as a dear walk is; the walk has its own spacing.
            self._stop.wait(max(READ_S - (time.monotonic() - began), SHARE * daemons.read_cpu_s, 0.01))
        daemons.close()


def _parsed(line: str) -> Optional[dict]:
    try:
        row = json.loads(line)
    except ValueError:  # torn
        return None
    return row if isinstance(row, dict) else None


def _daemon_row(line: str) -> Optional[dict]:
    """A parsed daemon row of the right types; None for anyone else's, a torn or a malformed one."""
    row = _parsed(line) or {}
    for kind, shape in SHAPES.items():
        if kind in row:
            return row if all(isinstance(row.get(key), types) for key, types in shape.items()) else None
    return None


def read_rows(path: str) -> Optional[list]:
    """The samples file's daemon rows; None when the file was not read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            found = [_daemon_row(line) for line in handle if '"daemon' in line]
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
    """`({(daemon, pid, start): row}, state rows, the closing row)`; a process's largest reading is kept, and a fuse's
    bound is a row of casd's beside its own."""
    procs, states, closing = {}, [], None
    for row in rows:
        if "daemon_sampler" in row:
            states.append(row)
        elif "daemon_reads" in row:
            closing = row
        elif "daemon_pid" in row:
            key = (row["daemon"], row["daemon_pid"], row["start"])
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


def _missing(casd: list, fuse: list, owners: dict, lost: int) -> Optional[str]:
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
    else:
        views = {row["view"] or row["daemon_pid"] for row in fuse}  # one with its argv unread is a view all the same
        unnamed = sum(view not in owners for view in views)
        shared = sum(view in owners and len(owners[view]) != 1 for view in views)
        missing += [f"{unnamed} of {len(views)} fuse views named by no sandbox record"] if unnamed else []
        missing += [f"{shared} of {len(views)} fuse views bound to no single element"] if shared else []
    if lost:
        missing.append(f"{lost} reads of /proc failed, so a daemon may be missing")
    return "; ".join(missing) or None


def summary(rows: Optional[list], invocations=(), resolved: Optional[dict] = None) -> dict:
    """`cpu_time.sandbox_daemons`: one reading per `(pid, start)`; None, never 0, for the unmeasured."""
    if rows is None:
        return {"available": False, "reason": "no CPU samples file was written"}
    procs, states, closing = _sorted_rows(rows)
    if closing is None:
        failed = next((row["why"] for row in states if row.get("why")), None)
        silent = "the final read was not taken or could not be written"
        silent = silent if rows else "the CPU samples hold no sandbox daemon rows"
        return {"available": False, "reason": failed or silent}
    casd = [row for row in procs.values() if row["daemon"] == CASD]
    fuse = [row for row in procs.values() if row["daemon"] == FUSE]
    if not casd and not fuse:
        faults = f"; {closing['read_faults']} reads of /proc failed" if closing["read_faults"] else ""
        closed = {key: closing[key] for key in SHAPES["daemon_reads"]}
        return {"available": False, "reason": f"no buildbox-casd was seen under the build command{faults}", **closed}
    owners = _owners(invocations, resolved)
    per = _per_element(fuse, owners)
    casd_us, fuse_us = sum(row["cpu_us"] for row in casd), sum(row["cpu_us"] for row in fuse)
    unread = [row["unread_us"] for row in casd]
    unread_us = None if not casd or None in unread else sum(unread)
    return {
        "available": True,
        "reason": _missing(casd, fuse, owners, closing["read_faults"]),
        "cpu_us": casd_us + fuse_us or None,
        "casd_cpu_us": casd_us or None,
        "fuse_cpu_us": fuse_us or None,
        "unattributed_fuse_cpu_us": fuse_us - sum(e["fuse_cpu_us"] for e in per.values()) if fuse_us else None,
        "unread_us": unread_us,
        "fuse_views": len({row["view"] for row in fuse if row["view"]}),
        "sandboxes": len(owners) or None,
        **{key: closing[key] for key in SHAPES["daemon_reads"]},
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
