"""The scenario lab's per-tool cost table, read from BSD process accounting (UX-2277).

    python3 -m tools.vcpu.costs OUT/<topology> [--acct FILE]    writes runs[i]["tool_costs"] into lab.json
    python3 -m tools.vcpu.costs --probe                         says whether acct(2) is usable here
    python3 -m tools.vcpu.lab ... --acct                        runs `AccountedLab` under acct(2); without it, never

acct is machine-wide and opt-in: without `--acct` the host's acct state is untouched (a root start only turns off a
dead lab's own, when the record's file still grows) and the table is the hook's gross rows, `acct not requested`. With it a root lab
(CapEff bit 20) owns acct for the run and leaves it off after (`taken over` when a known pacct was growing):
flock(/run/bga-lab/acct.lock, O_RDONLY) held for the whole on-span and taken before the sweep's flock, an owner
record beside it, and a /bin/true sentinel around each run. A live owner is `Busy` and the run goes gross; a dead
owner's acct is turned off on the record alone. A sentinel missing from the file, or statvfs under 4%, means acct was
suspended: that run prints gross. A run's records are the struct acct_v3 rows whose (pid, btime) is a
sampled pid's (pid, start) within 1.01 s (widened by a measured CLOCK_BOOTTIME shift), and the rows chained to one by
ppid while the parent's life holds the child's btime. A tool's CPU is the kernel's at exit: sums print [sum, sum + count
x 20 ms] (a comp_t past 81.9 s rounds to 8 ticks, past 655 s to 64). bst, casd and the tracer read the sampler's last
/proc stat. A hook-off run (arm `off`) is read for acct only; its rows, net of the hook, are the table of the hook-on
run that matches it in every field but the hook; a pair whose control rows differ by more than one token is refused.
Elements: a record belongs to the element whose root pid it reaches by ppid; the rest is one `unattributed` row. With no
acct the rows are the hook's END lines, gross, `hook included`. Compile steps are `miniature`, counted, never summed.
Not read: the per-job idle rate needs a sample series lab.json does not carry (`undefined`).
"""

import argparse
import contextlib
import ctypes
import fcntl
import json
import math
import os
import pathlib
import re
import statistics
import struct
import subprocess
import sys
import tempfile
import threading
import time
from typing import NamedTuple, Optional

from tools.vcpu import checks, ident, lab, runcg

TICK_S = 1.0 / os.sysconf("SC_CLK_TCK")
AHZ = 100  # acct_v3's etime counts hundredths of a second
ACCT_V3 = struct.Struct("=BBHIIIIIIf8H16s")  # linux/acct.h struct acct_v3, 64 bytes
ACCT_VERSION = 3
BOUND_TICKS = 1  # one tick truncated off each of utime and stime: 20 ms a record
MIN_P50_TICKS = 2
JOIN_S = 1.01  # btime is floor(now) - floor(elapsed), within 1 s of the sampled start, plus one tick (P3: 400 of 400)
CHAIN_S = 2 * JOIN_S  # a parent's btime and its child's carry one floor each
MOVED_S = 0.1  # CLOCK_BOOTTIME - CLOCK_MONOTONIC moved by more than this: a suspend
RESUME_PCT = 4.0  # kernel.acct's resume level: statvfs below it, the kernel may have suspended acct
CAP_SYS_PACCT = 20
ACCT_DIR = os.path.join(os.sep, "run", "bga-lab")  # the lock and the owner record: one machine, one switch
NOT_REQUESTED = "acct not requested"
TAKEN_OVER = "taken over"
HOST_PACCT = ("/var/log/account/pacct", "/var/account/pacct", "/var/log/pacct")  # where accton writes on each distro
HOOK_INCLUDED = "hook included"
SAMPLED = {"bst": "bst", "buildbox-casd": "casd"}
MINIATURE = {"cc1", "cc1plus", "as", "collect2", "ld", "ld.bfd", "ld.gold", "ld.lld", "lld", "lto1", "ar", "ranlib"}
INTERPRETERS = ("sh", "bash", "dash", "zsh", "perl", "ruby", "python")
PAIR_FIELDS = ("kind", "n", "arm", "seed", "repeat", "affinity", "all_jobs", "route")


class Rec(NamedTuple):
    pid: int
    ppid: int
    comm: str
    ut: int  # decoded ticks
    st: int
    ut_w: int  # the decode's width in ticks
    st_w: int
    btime: int = 0  # whole seconds since the epoch, at the process's start
    etime: float = 0.0  # hundredths of a second it lived


def decode_comp_t(value: int):
    """comp_t: a 3-bit base-8 exponent over a 13-bit mantissa; (ticks, width in ticks)."""
    exp, mant = value >> 13, value & 0x1FFF
    return mant << (3 * exp), (BOUND_TICKS if exp == 0 else 8**exp)


def read_acct(path, offset: int = 0) -> list:
    rows = []
    try:
        with open(path, "rb") as handle:
            handle.seek(offset)
            blob = handle.read()
    except OSError:
        return rows
    for off in range(0, len(blob) - ACCT_V3.size + 1, ACCT_V3.size):
        f = ACCT_V3.unpack_from(blob, off)
        if f[1] & 0x0F != ACCT_VERSION:
            continue
        (ut, ut_w), (st, st_w) = decode_comp_t(f[10]), decode_comp_t(f[11])
        comm = f[18].split(b"\0", 1)[0].decode(errors="replace")
        rows.append(Rec(f[6], f[7], comm, ut, st, ut_w, st_w, f[8], f[9]))
    return rows


def _acct(path) -> Optional[str]:
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.acct(os.fsencode(path) if path else None) != 0:
        return os.strerror(ctypes.get_errno())
    return None


class Unavailable(lab.Refused):
    """This run has no acct (not root, the kernel refuses): it goes on, gross."""


class Busy(Unavailable):
    """Another bga lab holds accounting."""


def _root() -> bool:
    """CapEff bit 20 (CAP_SYS_PACCT): the only lab that touches acct, its lock or its owner record."""
    with open("/proc/self/status", encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("CapEff:"):
                return bool(int(line.split()[1], 16) >> CAP_SYS_PACCT & 1)
    return False


def _lock(wait: float) -> int:
    """flock(acct.lock), opened O_RDONLY (no write access needed), polled LOCK_NB for `wait` s: `Busy` past it."""
    os.makedirs(ACCT_DIR, mode=0o755, exist_ok=True)
    fd = os.open(os.path.join(ACCT_DIR, "acct.lock"), os.O_RDONLY | os.O_CREAT | os.O_CLOEXEC, 0o644)
    end = time.monotonic() + wait
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return fd
            except BlockingIOError:
                if time.monotonic() >= end:
                    raise Busy(f"no acct: busy: accounting is already in use ({ACCT_DIR}/acct.lock is held)") from None
                time.sleep(0.05)
    except BaseException:
        os.close(fd)
        raise


def _record() -> str:
    return os.path.join(ACCT_DIR, "acct.json")


def _owner() -> Optional[dict]:
    try:
        return json.loads(pathlib.Path(_record()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _owner_state(rec) -> str:
    """`alive`, `dead` or `other pid namespace`: the record's pid still has the record's start time, in this namespace."""
    try:
        if rec["pidns"] != os.stat("/proc/self/ns/pid").st_ino:
            return "other pid namespace"
        return "alive" if runcg._start(rec["pid"]) == rec["start"] else "dead"
    except (OSError, ValueError, IndexError, KeyError, TypeError):
        return "dead"


def sentinel() -> dict:
    """Run /bin/true to its end: acct writes its record in do_exit, before the wait returns. {pid, start (wall s)}."""
    with lab.critical():
        proc = subprocess.Popen(["/bin/true"])
        try:
            ticks = runcg._start(proc.pid)  # a zombie's stat is readable until it is waited
        finally:
            proc.wait()
    return {"pid": proc.pid, "start": round(ticks / lab.CLK_TCK + lab.wall_of_boot(), 3)}


def seen(recs, mark: dict) -> bool:
    """Whether the sentinel's record (its pid, its btime within JOIN_S of its start) is in `recs`."""
    return any(ident.host_join(r.pid, r.btime, mark["pid"], mark["start"], JOIN_S) for r in recs)


def free_pct(path) -> float:
    st = os.statvfs(path)
    return 100.0 * st.f_bavail / st.f_blocks if st.f_blocks else 100.0


class _Free(threading.Thread):
    """statvfs of the acct file's directory every 0.2 s; `take` gives the lowest reading since the last one."""

    def __init__(self, directory):
        super().__init__(daemon=True)
        self.directory, self.halt, self.low = str(directory), threading.Event(), free_pct(directory)

    def run(self) -> None:
        while not self.halt.is_set():
            with contextlib.suppress(OSError):
                self.low = min(self.low, free_pct(self.directory))
            self.halt.wait(0.2)

    def take(self) -> float:
        low = self.low
        with contextlib.suppress(OSError):
            self.low = free_pct(self.directory)
        return low


class Accounting:
    """`with Accounting(path):` every process exit in the kernel appends a record to `path`; off on every exit.

    Root only: any other uid raises `Unavailable` before the lock or the record is touched. `lock` takes the flock
    (`Busy` past `wait` s) and settles the owner record; `turn_on` writes the record and calls acct(2); `close` turns
    it off and releases, in one section, and may be called again. `step` is the lab's seam (`acct_on`, `acct_off`).
    """

    def __init__(self, path, wait: float = 0.0, step=None):
        self.path, self.wait, self.step = str(path), wait, step or (lambda name: None)
        self.held, self.on, self.watch, self.found = -1, False, None, None

    def __enter__(self):
        self.lock()
        self.turn_on()
        return self

    def __exit__(self, *_):
        self.close()

    def lock(self) -> "Accounting":
        if not _root():
            raise Unavailable("no acct: not root (CAP_SYS_PACCT); the rows print gross")
        self.held = _lock(self.wait)
        try:
            self._settle()
        except BaseException:
            self.close()
            raise
        return self

    def _settle(self) -> None:
        """Under the lock, on the record alone: a live owner is `Busy`; a dead one's acct is turned off (L4)."""
        rec = _owner()
        if rec is not None and (state := _owner_state(rec)) != "dead":
            raise Busy(f"no acct: busy: accounting is already in use by lab {rec.get('pid')} ({state})")
        if rec is not None:
            _acct(None)
            os.unlink(_record())
        self.found = _recording()

    def turn_on(self) -> None:
        path = pathlib.Path(self.path)
        try:
            with lab.critical():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
                ns, pid, start = runcg.identity()
                lab.write_json(_record(), {"pidns": ns, "pid": pid, "start": start, "path": str(path)})
                self.on = True  # before the syscall: a signal in its wake must still turn it off
                why = _acct(path)
                if why:
                    self.on = False
                    os.unlink(_record())
                    raise Unavailable(f"no acct: {why}")
                self.step("acct_on")
                with contextlib.suppress(OSError):
                    self.watch = _Free(path.parent)
                    self.watch.start()
        except BaseException:
            self.close()
            raise

    def sentinel(self) -> dict:
        return sentinel()

    def take_low(self) -> Optional[float]:
        """The lowest statvfs reading (percent free) since the last call."""
        return round(self.watch.take(), 2) if self.watch else None

    def close(self) -> None:
        with lab.critical():
            if self.held < 0:
                return
            try:
                if self.watch:
                    self.watch.halt.set()
                    self.watch = None
                if self.on:
                    self.step("acct_off")
                    if _acct(None) is None:  # a refusal leaves the record: the next root start decides it
                        self.on = False
                        with contextlib.suppress(OSError):
                            os.unlink(_record())
            finally:
                held, self.held = self.held, -1
                os.close(held)


def _recording() -> Optional[str]:
    """A known pacct that grows across a sentinel: the host's accounting was on, and `--acct` takes it over."""
    sizes = {}
    for path in HOST_PACCT:
        with contextlib.suppress(OSError):
            sizes[path] = os.path.getsize(path)
    if not sizes:
        return None
    sentinel()
    return next((p for p, n in sizes.items() if os.path.exists(p) and os.path.getsize(p) > n), None)


def _grows(path) -> bool:
    """Whether `path` grows across a sentinel: acct is writing into that very file."""
    try:
        before = os.path.getsize(path)
    except (OSError, TypeError):
        return False
    sentinel()
    with contextlib.suppress(OSError):
        return os.path.getsize(path) > before
    return False


def settle_dead() -> None:
    """Any root start: a dead lab's record whose own file still grows means its acct is on: off; the record goes either way."""
    if not os.path.exists(_record()) or not _root():
        return
    try:
        held = _lock(0.0)
    except Busy:
        return  # a live lab holds the switch and its record
    try:
        rec = _owner()
        if rec is not None and _owner_state(rec) == "dead":
            mine = _grows(rec.get("path"))  # an admin's accton since the death is not the dead lab's to turn off
            with lab.critical():
                if not mine or _acct(None) is None:
                    os.unlink(_record())
    finally:
        os.close(held)


def probe(wait: float = 0.0) -> Optional[str]:
    """None when acct(2) works here; else why not. Turns accounting off again: call it before a run, never during."""
    try:
        with tempfile.TemporaryDirectory(prefix="bgacct-") as tmp, Accounting(pathlib.Path(tmp, "probe"), wait):
            return None
    except Unavailable as why:
        return str(why)


class AccountedLab(checks.CheckedLab):
    """`checks.CheckedLab`, under acct(2) into OUT/<topology>/acct.v3 only with `acct=True`; lab.json carries `acct`."""

    def __init__(self, topo_dir, out, **opts):
        super().__init__(topo_dir, out, **opts)
        self.acct_on, self.acct_wait = bool(opts.get("acct")), opts.get("acct_wait", 0.0)
        self.acct_note = "off" if self.acct_on else NOT_REQUESTED
        self.handle: Optional[Accounting] = None

    def execute(self, specs: list) -> list:
        """acct.lock first, then `start`'s sweep flock (P9-6), then acct on; a refusal or a Busy run goes on, gross."""
        if not self.acct_on:
            settle_dead()  # the one acct(2) a default lab may make: undoing a dead lab's own takeover
            return super().execute(specs)
        saved = lab.install_handlers()  # TERM and HUP are the lab's own: nothing here installs a handler
        self.handle = Accounting(self.root / "acct.v3", wait=self.acct_wait, step=self._step)
        try:
            try:
                self.handle.lock()
                self.start()
                self.handle.turn_on()
                self.acct_note = TAKEN_OVER if self.handle.found else "on"
            except Unavailable as why:
                self.acct_note = str(why)
            return super().execute(specs)
        finally:
            try:
                self.teardown()  # a refusal before `Lab.execute` still removes what `start` made
            finally:
                try:
                    self.release()
                finally:
                    lab.restore_handlers(saved)

    def release(self) -> None:
        """Accounting closed whatever lands at close's entry: a signal there is raised after a second close."""
        landed = None
        while self.handle is not None and self.handle.held >= 0:
            try:
                self.handle.close()
            except BaseException as why:  # a signal's SystemExit at close's entry, raised again below
                landed = landed or why
        if landed is not None:
            raise landed

    def close(self) -> None:
        try:
            super().close()
        finally:
            self.release()

    def run_one(self, s: dict, **kw) -> dict:
        """A sentinel before and after the run, and the lowest statvfs reading between them."""
        live = self.handle if self.handle and self.handle.on else None
        before = live.sentinel() if live else None
        out = super().run_one(s, **kw)
        if live and live.on:
            out["acct_sentinels"], out["acct_free_min"] = [before, live.sentinel()], live.take_low()
        return out

    def document(self) -> dict:
        return {**super().document(), "acct": self.acct_note}


write_json = lab.write_json  # moved to lab.py (F7); annotate reuses it


# --- rows ----------------------------------------------------------------------------------------------------


def _field(ticks: int, width: int):
    return (ticks, ticks + width) if width == BOUND_TICKS else (max(0, ticks - width), ticks + width)


def interval(recs) -> list:
    """[low, high] seconds over the records: each field is truncated (comp_t past 81.9 s: rounded to its width)."""
    lo = hi = 0
    for r in recs:
        for ticks, width in ((r.ut, r.ut_w), (r.st, r.st_w)):
            a, b = _field(ticks, width)
            lo, hi = lo + a, hi + b
    return [lo * TICK_S, hi * TICK_S]


def percentile(values, share: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def acct_row(recs) -> dict:
    ticks = [r.ut + r.st for r in recs]
    row = {"count": len(recs), "cpu_s": interval(recs)}
    if ticks and percentile(ticks, 0.5) >= MIN_P50_TICKS:
        row["p50_s"], row["p95_s"] = percentile(ticks, 0.5) * TICK_S, percentile(ticks, 0.95) * TICK_S
    return row


def is_miniature(comm: str) -> bool:
    comm = comm.removesuffix("-real")  # the payload execs the real tool's `<name>-real` image
    return comm in MINIATURE or comm.startswith("clang")


def roots_of(pids: dict) -> set:
    return {int(p) for p, v in pids.items() if str(v.get("ppid")) not in pids}


def join(every, pids: dict, widen: float = 0.0) -> list:
    """The records that are the sampled pids' own - same pid, |btime - start| < JOIN_S + widen, so a stranger's reused
    pid never joins - and each record chained to one by ppid while its parent's [btime, btime + etime] holds its btime."""
    kids: dict = {}
    by_pid: dict = {}
    for i, r in enumerate(every):
        kids.setdefault(r.ppid, []).append(i)
        by_pid.setdefault(r.pid, []).append(i)
    todo = [
        i
        for pid, v in pids.items()
        if v.get("start") is not None
        for i in by_pid.get(int(pid), [])
        if ident.host_join(every[i].pid, every[i].btime, int(pid), v["start"], JOIN_S + widen)
    ]
    got: set = set()
    while todo:
        i = todo.pop()
        if i in got:
            continue
        got.add(i)
        p = every[i]
        lo, hi = p.btime - CHAIN_S - widen, p.btime + p.etime / AHZ + CHAIN_S + widen
        todo += [k for k in kids.get(p.pid, []) if k not in got and lo <= every[k].btime <= hi]
    return [every[i] for i in sorted(got)]


def by_comm(recs, roots=()) -> dict:
    """Tool classes of the records that are not bst, casd or the tracer: comm -> records."""
    out: dict = {}
    for r in recs:
        if r.pid not in roots and r.comm not in SAMPLED:
            out.setdefault(r.comm, []).append(r)
    return out


# --- elements: a measured join up the ppid chain -------------------------------------------------------------


def element_roots(trace, pids: dict) -> dict:
    """Map pid to element for the top process of each element's tree: the hook's START/END rows, then the sampler's.

    The keys meet acct's host pids in `element_finder`: a hook pid is a host pid only outside a pid namespace."""
    seen: dict = {}
    for r in trace:
        if r["element"]:
            seen.setdefault(r["element"], {})[r["pid"]] = r["ppid"]
    out = {pid: el for el, members in seen.items() for pid, ppid in members.items() if ppid not in members}
    for pid, v in pids.items():
        parent = pids.get(str(v.get("ppid")), {})
        if v.get("element") and parent.get("element") != v["element"]:
            out.setdefault(int(pid), v["element"])
    return out


def element_finder(recs, roots: dict):
    """The element of a pid, by walking the records' ppid up to a root; None where no chain reaches one."""
    parent = {r.pid: r.ppid for r in recs}

    def find(pid):
        seen = set()
        while pid is not None and pid not in seen:
            if pid in roots:
                return roots[pid]
            seen.add(pid)
            pid = parent.get(pid)
        return None

    return find


def tool_rows(groups: dict, label: Optional[str], find) -> tuple:
    """(rows, miniature, unattributed): summed rows per comm with their elements, the compile tools as counts only."""
    rows, mini, orphans = {}, {}, {}
    for comm, recs in sorted(groups.items()):
        if is_miniature(comm):
            mini[comm] = {"count": len(recs), "class": "miniature", "note": "miniature plus payload; never summed"}
            continue
        owned: dict = {}
        for r in recs:
            owned.setdefault(find(r.pid), []).append(r)
        rows[comm] = {**acct_row(recs), **({"label": label} if label else {})}
        rows[comm]["elements"] = {
            e: {"count": len(rs), "cpu_s": interval(rs)} for e, rs in sorted(owned.items(), key=str) if e
        }
        if owned.get(None):
            orphans[comm] = {"count": len(owned[None]), "cpu_s": interval(owned[None])}
    return rows, mini, orphans


def unattributed(orphans: dict) -> dict:
    """The one row for ticks no chain tied to an element: its count, its bound, and the tools it came from."""
    lo, hi = sum(o["cpu_s"][0] for o in orphans.values()), sum(o["cpu_s"][1] for o in orphans.values())
    return {"count": sum(o["count"] for o in orphans.values()), "cpu_s": [lo, hi], "by_comm": orphans}


def sampled_rows(pids: dict, recs, roots) -> dict:
    """bst, casd and the tracer from the sampler's last /proc stat (exact ticks); acct beside as a check."""
    groups: dict = {}
    for pid, v in pids.items():
        name = "tracer" if int(pid) in roots else SAMPLED.get(v.get("comm", ""))
        if name:
            groups.setdefault(name, []).append((int(pid), v))
    out = {}
    for name, members in sorted(groups.items()):
        ticks = sum((v.get("utime") or 0) + (v.get("stime") or 0) for _, v in members)
        ids = {p for p, _ in members}
        mine = [
            r for r in recs if (r.pid in ids if name == "tracer" else r.comm in SAMPLED and SAMPLED[r.comm] == name)
        ]
        row = {"count": len(members), "cpu_s": ticks * TICK_S, "source": "sampler /proc stat"}
        row["acct_s"] = interval(mine) if mine else None
        row["gap_ticks"] = sum(r.ut + r.st for r in mine) - ticks if mine else None
        out[name] = row
    return out


def hook_row(on: dict, off: dict) -> dict:
    """On less off per comm: [on_low - off_high, on_high - off_low], with each side's record count."""
    rows, lo, hi = {}, 0.0, 0.0
    for comm in sorted(set(on) | set(off)):
        a, b = interval(on.get(comm, [])), interval(off.get(comm, []))
        rows[comm] = {
            "cpu_s": [a[0] - b[1], a[1] - b[0]],
            "count_on": len(on.get(comm, [])),
            "count_off": len(off.get(comm, [])),
        }
        lo, hi = lo + rows[comm]["cpu_s"][0], hi + rows[comm]["cpu_s"][1]
    return {"basis": "acct, hook on less hook off, by comm", "by_comm": rows, "cpu_s": [lo, hi]}


def pair_key(run: dict) -> tuple:
    """Every field that defines a run but the hook flag; a hook-off run stands in for its `normal` twin."""
    key = tuple(run.get(f) for f in PAIR_FIELDS)
    return ("normal" if key[0] == "hookoff" else key[0],) + key[1:]


def control_tokens(ledger) -> tuple:
    adds = sum(int(r.get("tokens") or 1) for r in ledger if r.get("action") == "add")
    withdraws = sum(int(r.get("tokens") or 1) for r in ledger if r.get("action") == "withdraw")
    return adds, withdraws


def pair_refusal(run: dict, off_run: dict, on_ledger, off_ledger) -> Optional[str]:
    """Why a hook-off run is not this run's twin: a field that differs, a non-`off` arm, or control rows too far apart."""
    differ = [f for f, a, b in zip(PAIR_FIELDS, pair_key(run), pair_key(off_run)) if a != b]
    if differ or run.get("arm") != "off" or off_run.get("arm") != "off":
        return f"hook on/off pair refused: not one run but the hook (differs in {differ or 'arm: only `off` pairs'})"
    (a_on, w_on), (a_off, w_off) = control_tokens(on_ledger), control_tokens(off_ledger)
    if abs(a_on - a_off) > 1 or abs(w_on - w_off) > 1:
        return (
            f"hook on/off pair refused: control rows add {a_on}/{a_off} and withdraw {w_on}/{w_off} tokens, "
            "more than one apart; the hook-off build was not the hook-on build's pool"
        )
    return None


# --- the trace and the idle rate -----------------------------------------------------------------------------

_END = re.compile(r"^(START|END) pid=(\d+) ppid=(\d+) ts=([\d.]+) element=(\S*)")
_CPU = re.compile(r"\b(utime|stime)=([\d.]+)")


def trace_rows(path) -> list:
    rows = []
    with contextlib.suppress(OSError), open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            m = _END.match(line)
            if not m:
                continue
            cmd = line.partition(" cmd=")[2].split()
            cpu = {k: float(v) for k, v in _CPU.findall(line.partition(" cmd=")[0])}
            comm = os.path.basename(cmd[0])[:15] if cmd else ""
            script = os.path.basename(cmd[1])[:15] if comm.startswith(INTERPRETERS) and len(cmd) > 1 else ""
            rows.append(
                {
                    "event": m[1],
                    "pid": int(m[2]),
                    "ppid": int(m[3]),
                    "ts": float(m[4]),
                    "element": m[5],
                    **ident.trace_fields(line),
                    "comm": comm,
                    "script": "" if script.startswith("-") else script,  # a shebang script's kernel comm is its name
                    "cpu": cpu.get("utime", 0.0) + cpu.get("stime", 0.0) if cpu else None,
                }
            )
    return rows


def comm_miss(trace, recs) -> dict:
    """END lines whose argv name, and whose script name if argv[0] is an interpreter, is in no acct record."""
    have = {r.comm for r in recs}
    ends = [r for r in trace if r["event"] == "END" and r["comm"]]
    return {
        "trace_ends": len(ends),
        "no_acct_comm": sum(1 for r in ends if not {r["comm"], r.get("script", "")} & have),
        "interpreter_script_ends": sum(1 for r in ends if r.get("script")),
    }


def gross_rows(trace) -> tuple:
    """The hook's END lines summed per tool, gross: the hook's own cost is inside every figure."""
    groups: dict = {}
    for r in trace:
        if r["event"] == "END" and r["comm"]:
            groups.setdefault(r["comm"], []).append(r)
    rows, mini, orphans = {}, {}, {}
    for comm, ends in sorted(groups.items()):
        if is_miniature(comm):
            mini[comm] = {"count": len(ends), "class": "miniature", "note": "miniature plus payload; never summed"}
            continue
        cpu = [e["cpu"] for e in ends if e["cpu"] is not None]
        rows[comm] = {"count": len(ends), "cpu_s": [sum(cpu), sum(cpu)], "label": HOOK_INCLUDED, "elements": {}}
        if cpu and percentile(cpu, 0.5) >= MIN_P50_TICKS * TICK_S:
            rows[comm]["p50_s"], rows[comm]["p95_s"] = percentile(cpu, 0.5), percentile(cpu, 0.95)
        for el in sorted({e["element"] for e in ends}):  # each END line names its element: a sum, not a share
            held = [e["cpu"] or 0.0 for e in ends if e["element"] == el]
            row = {"count": len(held), "cpu_s": [sum(held), sum(held)]}
            if el:
                rows[comm]["elements"][el] = row
            else:
                orphans[comm] = row
    return rows, mini, orphans


def no_charge_spans(trace, charged) -> dict:
    """Per tool, the time of the invocations with no charged process at or under them (the only wall printed).

    A lifetime is an `ident.proc_key` (hook namespace pid, sandbox, start); `charged` holds charge rows' keys."""
    charged = charged if isinstance(charged, ident.ProcSet) else ident.ProcSet(charged)
    start = {ident.proc_key(r): r for r in trace if r["event"] == "START"}
    end = {ident.proc_key(r): r["ts"] for r in trace if r["event"] == "END"}
    kids: dict = {}
    for key, r in start.items():
        kids.setdefault((key[0], r["ppid"]), []).append(key)

    def holds(key) -> bool:
        lo, hi = start[key]["ts"], end.get(key, float("inf"))
        mine = [k for k in kids.get(key[:2], []) if lo <= start[k]["ts"] <= hi and k != key]
        return key in charged or any(holds(k) for k in mine)

    out: dict = {}
    for r in trace:
        key = ident.proc_key(r)
        if r["event"] == "END" and key in start and not is_miniature(r["comm"]) and not holds(key):
            row = out.setdefault(r["comm"], {"count": 0, "span_s": 0.0})
            row["count"] += 1
            row["span_s"] += r["ts"] - start[key]["ts"]
    return out


def idle_rate(series, events, window: float = 0.1):
    """Median CPU s per s over consecutive samples ~`window` apart with no event between them; None with none."""
    rates = []
    for (t0, c0), (t1, c1) in zip(series, series[1:]):
        if not window / 2 <= t1 - t0 <= 1.5 * window or any(t0 < e <= t1 for e in events):
            continue
        rates.append((c1 - c0) * TICK_S / (t1 - t0))
    return statistics.median(rates) if rates else None


def idle_figures(total_s: float, series, events, jobs: int) -> dict:
    """The idle rate and the per-job residual; both `undefined` without a quiet window (never a residual from it)."""
    rate = idle_rate(series, events) if series else None
    if rate is None or not jobs:
        return {"idle_rate": "undefined", "residual_s_per_job": "undefined"}
    span = series[-1][0] - series[0][0]
    return {"idle_rate": rate, "residual_s_per_job": (total_s - rate * span) / jobs}


# --- one run's table -----------------------------------------------------------------------------------------


def tool_costs(run: dict, *, recs, trace, off=None, **more) -> dict:
    """One hook-on run's table. `recs`: its acct records ([] = no acct); `off`: the hook-off pair's, or None.

    `off`: recs, pids, run. `more`: charged (pids the meter charged), ledgers (hook-on, hook-off control rows), meter.
    """
    charged, ledgers, meter = more.get("charged", ()), more.get("ledgers", ((), ())), more.get("meter")
    pids = run.get("sampler", {}).get("pids", {})
    roots = roots_of(pids)
    out = {"queued_share": run.get("harness", {}).get("queued_share", {}).get("value"), "arm": run["arm"]}
    out["sampled"] = sampled_rows(pids, recs, roots)
    out["sampled"]["sampler"] = {"cpu_s": run.get("sampler", {}).get("cpu_s"), "source": "thread time"}
    if meter:
        out["sampled"]["meter"] = {
            "cpu_s": meter.get("cpu_s"),
            "per_charge_ns": meter.get("selftest_cpu_ns"),
            "scope": "its whole life",
        }
    if not recs:
        out["basis"], (out["tools"], out["miniature"], orphans) = "hook END lines, gross", gross_rows(trace)
        out["label"] = HOOK_INCLUDED
    else:
        own = by_comm(recs, roots)
        refusal = pair_refusal(run, off["run"], *ledgers) if off is not None else None
        if off is not None and not refusal:
            net = by_comm(off["recs"], roots_of(off["pids"]))
            find = element_finder(off["recs"], element_roots([], off["pids"]))
            out["basis"], out["label"] = "acct of the hook-off run, mapped through the hook-on run", "net of the hook"
            out["tools"], out["miniature"], orphans = tool_rows(net, None, find)
            out["hook"] = hook_row(own, net)
        else:
            find = element_finder(recs, element_roots(trace, pids))
            out["basis"], out["label"] = "acct of this run", HOOK_INCLUDED
            out["tools"], out["miniature"], orphans = tool_rows(own, HOOK_INCLUDED, find)
            out["hook"] = (
                {"refused": refusal}
                if refusal
                else ("off arm only" if run["arm"] != "off" else "none: no hook-off run")
            )
        out["comm_miss"] = comm_miss(trace, recs)
    out["unattributed"] = unattributed(orphans)
    if trace:
        out["spans"] = no_charge_spans(trace, charged)
    return out


def render(table: dict) -> str:
    lines = [f"  basis: {table['basis']} ({table['label']}); queued share {table['queued_share']}"]
    if "acct_join" in table:
        lines.append(f"  acct: {table['acct_join']}")
    for comm, r in table["tools"].items():
        lo, hi = r["cpu_s"]
        p50 = f" p50 {r['p50_s']:.2f} s p95 {r['p95_s']:.2f} s" if "p50_s" in r else ""
        lines.append(f"  {comm}: {r['count']} x [{lo:.2f}, {hi:.2f}] s{p50}")
    lines += [f"  {c}: {r['count']} x miniature" for c, r in table["miniature"].items()]
    for name, r in table["sampled"].items():
        lines.append(f"  {name}: {r['cpu_s']} s ({r.get('source') or r.get('scope', '')})")
    hook = table.get("hook")
    if isinstance(hook, dict) and "cpu_s" in hook:
        lines.append(f"  hook: [{hook['cpu_s'][0]:.2f}, {hook['cpu_s'][1]:.2f}] s (on - off)")
    elif hook:
        lines.append(f"  hook: {hook}")
    lines.append(f"  unattributed: {table['unattributed']['count']} records, no element")
    return "\n".join(lines)


# --- lab.json ------------------------------------------------------------------------------------------------


def run_slice(run: dict, rows: list) -> list:
    """The meter's rows from the run's mark to the next mark; none when it was never marked."""
    marks = [i for i, r in enumerate(rows) if r.get("row") == "mark" and r.get("label") == run["id"]]
    if not marks:
        return []
    stop = next((i for i in range(marks[-1] + 1, len(rows)) if rows[i].get("row") == "mark"), len(rows))
    return rows[marks[-1] : stop]


def acct_shift(run: dict) -> float:
    """The sampler's measured move of CLOCK_BOOTTIME - CLOCK_MONOTONIC over the run (a suspend), 0 below MOVED_S."""
    seen_shift = run.get("sampler", {}).get("boot_shift") or []
    moved = abs(seen_shift[-1] - seen_shift[0]) if len(seen_shift) == 2 else 0.0
    return moved if moved > MOVED_S else 0.0


def suspension(run: dict, every, expected: bool) -> Optional[str]:
    """Why this run's acct rows cannot be trusted: a sentinel missing from the file, or statvfs under RESUME_PCT."""
    marks = run.get("acct_sentinels")
    if marks is None:
        return "no sentinel recorded" if expected else None
    gone = [m["pid"] for m in marks if not seen(every, m)]
    if gone:
        return f"sentinel {gone} missing from acct"
    low = run.get("acct_free_min")
    return f"statvfs {low}% free, under {RESUME_PCT:g}%" if low is not None and low < RESUME_PCT else None


def own_records(run: dict, every, acct_on: bool) -> tuple:
    """(the run's records, how they were joined): by sampled (pid, start), none when acct was suspended."""
    pids = run.get("sampler", {}).get("pids", {})
    why = suspension(run, every, acct_on)
    if why:
        return [], f"acct suspended: {why}"
    if not any(v.get("start") is not None for v in pids.values()):
        return [], "none: no sampled pid carries a start; acct unread"
    widen = acct_shift(run)
    how = f"suspended: acct join widened by {widen:.3f} s" if widen else f"sampled (pid, start) within {JOIN_S} s"
    return join(every, pids, widen), how


def annotate(root, acct=None) -> dict:
    """Write each passed run's `tool_costs` into OUT/<topology>/lab.json; the hook-off run reads `feeds` its pair."""
    path = pathlib.Path(root) / "lab.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    every, acct_on = read_acct(acct or pathlib.Path(root) / "acct.v3"), doc.get("acct") == "on"
    unasked = doc.get("acct") == NOT_REQUESTED and acct is None
    passed = [r for r in doc["runs"] if r.get("verdict") not in (None, "refused") and "sampler" in r]
    off_runs = {pair_key(r): r for r in passed if r["no_hook"]}
    for run in passed:
        if run["no_hook"]:
            on = next((r["id"] for r in passed if not r["no_hook"] and pair_key(r) == pair_key(run)), None)
            run["tool_costs"] = {"role": "hook-off cost run: read for acct only", "feeds": on}
            continue
        cap = pathlib.Path(run["capture"])
        meter_rows = ident.meter_rows(
            lab.read_jsonl(os.path.join(run["model_dir"], "records.jsonl")), run.get("meter_life")
        )
        recs, how = ([], NOT_REQUESTED) if unasked else own_records(run, every, acct_on)
        charges = [c for c in run_slice(run, meter_rows) if c.get("row") == "charge"]
        charged = ident.ProcSet(charges)  # the meter's peer under its innermost NSpid, as the hook logs it
        pair = off_runs.get(pair_key(run))
        off = None
        if pair is not None:
            off_recs = [] if unasked else own_records(pair, every, acct_on)[0]
            off = {"recs": off_recs, "pids": pair["sampler"]["pids"], "run": pair} if off_recs else None
        ledgers = (
            lab.read_jsonl(str(cap) + ".jobserver_ledger.jsonl"),
            lab.read_jsonl(str(pair["capture"]) + ".jobserver_ledger.jsonl") if pair else [],
        )
        run["tool_costs"] = tool_costs(
            run,
            recs=recs,
            trace=trace_rows(cap.with_suffix(".log")),
            charged=charged,
            off=off,
            ledgers=ledgers,
            meter=next((r for r in meter_rows if r.get("row") == "closing"), None),
        )
        run["tool_costs"]["acct_join"] = how
    bad = sorted({k for k in lab._keys(doc) if lab.TIME_KEYS.search(k)})
    if bad:
        raise lab.Refused(f"lab.json would carry a time claim: {bad}")
    write_json(path, doc)
    return doc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools.vcpu.costs", description=(__doc__ or "").splitlines()[0])
    ap.add_argument("out", nargs="?")
    ap.add_argument("--acct")
    ap.add_argument("--probe", action="store_true")
    a = ap.parse_args(argv)
    if a.probe:
        why = probe()
        print("acct(2) usable" if why is None else f"no acct: {why}")
        return 0 if why is None else 1
    if not a.out:
        ap.error("an out directory is required")
    try:
        doc = annotate(a.out, a.acct)
    except lab.Refused as why:
        print(f"costs: {why}", file=sys.stderr)
        return 2
    for run in doc["runs"]:
        if "tool_costs" in run and "tools" in run["tool_costs"]:
            print(run["id"])
            print(render(run["tool_costs"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
