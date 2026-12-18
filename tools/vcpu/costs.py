"""The scenario lab's per-tool cost table, read from BSD process accounting (UX-2277).

    python3 -m tools.vcpu.costs OUT/<topology> [--acct FILE]    writes runs[i]["tool_costs"] into lab.json
    python3 -m tools.vcpu.costs --probe                         says whether acct(2) is usable here
    python3 -m tools.vcpu.lab ...                               runs `AccountedLab`; BGA_NO_ACCT=1 leaves acct off

`Accounting(path)` turns acct(2) on around a lab execution (root, kernel support); a bare one installs a SIGTERM and
SIGHUP handler while on. A run's records are the file's struct acct_v3 rows inside its window (btime + etime against
the meter's marks) whose pid is a sampled pid of the run or descends from one by ppid. A tool's CPU is the kernel's at
exit: sums print [sum, sum + count x 20 ms] (a comp_t past 81.9 s rounds to 8 ticks, past 655 s to 64, and widens the
bound). bst, casd and the tracer read the sampler's last /proc stat, acct beside. A hook-off run (arm `off`) is read for
acct only; its rows, net of the hook, are the table of the hook-on run that matches it in every field but the hook;
the hook row is on - off per comm, and a pair whose control rows differ by more than one token is refused.
Elements: a record belongs to the element whose root pid it reaches by ppid (the hook's START/END rows, the sampler's
BST_TRACE_ELEMENT); the rest is one `unattributed` row. A kernel comm is argv[0]'s, or a script's: `comm_miss` counts
END lines whose neither name is in acct. With no acct the rows are the hook's END lines, gross, `hook included`.
Compile steps are `miniature`, counted, never summed; a span with no charge in it prints its time.
Not read: the per-job idle rate needs a sample series lab.json does not carry (`undefined`); ar and ranlib print no bytes.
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
import shutil
import signal
import statistics
import struct
import sys
import tempfile
import threading
import time
from typing import NamedTuple, Optional

from tools.vcpu import checks, lab

TICK_S = 1.0 / os.sysconf("SC_CLK_TCK")
AHZ = 100  # acct_v3's etime counts hundredths of a second
ACCT_V3 = struct.Struct("=BBHIIIIIIf8H16s")  # linux/acct.h struct acct_v3, 64 bytes
ACCT_VERSION = 3
BOUND_TICKS = 1  # one tick truncated off each of utime and stime: 20 ms a record
MIN_P50_TICKS = 2
SLACK_S = 2.0  # btime is a whole second, the meter's rows a tick apart
HOOK_INCLUDED = "hook included"
SAMPLED = {"bst": "bst", "buildbox-casd": "casd"}
MINIATURE = {"cc1", "cc1plus", "as", "collect2", "ld", "ld.bfd", "ld.gold", "ld.lld", "lld", "lto1", "ar", "ranlib"}
INTERPRETERS = ("sh", "bash", "dash", "zsh", "perl", "ruby", "python")
PAIR_FIELDS = ("kind", "n", "arm", "seed", "repeat", "affinity", "all_jobs", "route")
LOCK = os.path.join(os.sep, "tmp", "bga-acct.lock")  # /tmp/bga-acct.lock, whatever TMPDIR says: one machine, one lock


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


def read_acct(path) -> list:
    rows = []
    try:
        blob = pathlib.Path(path).read_bytes()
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


class Busy(lab.Refused):
    """Another bga accounting user holds the machine-global switch."""


class Unavailable(lab.Refused):
    """acct(2) does not work here (not root, or no kernel support)."""


def _lock(wait: float) -> int:
    """The flock fd that serialises accounting users; the kernel gives no way to ask whether acct is already on."""
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR, 0o666)
    deadline = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError:
            if time.monotonic() >= deadline:
                os.close(fd)
                raise Busy(f"accounting is already in use: {LOCK} is held") from None
            time.sleep(0.05)


def probe() -> Optional[str]:
    """None when acct(2) works here; else why not. Turns accounting off again: call it before a run, never during."""
    try:
        held = _lock(0)
    except Busy as why:
        return str(why)
    try:
        with tempfile.TemporaryDirectory(prefix="bgacct-") as tmp:
            probe_file = pathlib.Path(tmp, "probe")
            probe_file.touch()
            why = _acct(probe_file)
            if why is None:
                _acct(None)
            return why
    finally:
        os.close(held)


def _terminate(sig, _frame):
    raise SystemExit(128 + sig)


class Accounting:
    """`with Accounting(path):` every process exit in the kernel appends a record to `path`; off on every exit.

    Refuses (`Busy`) while another holder has the lock; a foreign `accton` is invisible to it. `wait`: seconds to queue.
    While on, a default SIGTERM or SIGHUP raises SystemExit so the exit runs; SIGKILL leaves accounting on.
    """

    def __init__(self, path, wait: float = 0.0):
        self.path, self.wait, self.held, self.on, self.caught = str(path), wait, -1, False, []

    def __enter__(self):
        self.held = _lock(self.wait)
        if threading.current_thread() is threading.main_thread():
            for sig in (signal.SIGTERM, signal.SIGHUP):
                if signal.getsignal(sig) == signal.SIG_DFL:
                    signal.signal(sig, _terminate)
                    self.caught.append(sig)
        try:
            pathlib.Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            pathlib.Path(self.path).touch()
            self.on = True  # before the syscall: a signal in its wake must still turn it off
            why = _acct(self.path)
            if why:
                self.on = False
                raise Unavailable(f"no acct: {why}")
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        if self.held < 0:
            return
        try:
            if self.on:
                _acct(None)
        finally:
            self.on, held, self.held = False, self.held, -1
            os.close(held)
            for sig in self.caught:
                if signal.getsignal(sig) is _terminate:
                    signal.signal(sig, signal.SIG_DFL)
            self.caught = []


class AccountedLab(checks.CheckedLab):
    """`checks.CheckedLab` under acct(2) into OUT/<topology>/acct.v3, off on every exit; lab.json carries `acct`."""

    def __init__(self, topo_dir, out, **opts):
        super().__init__(topo_dir, out, **opts)
        self.acct_on, self.acct_wait, self.acct_note = (
            not os.environ.get("BGA_NO_ACCT"),
            opts.get("acct_wait", 0.0),
            "off",
        )
        self.handle: Optional[Accounting] = None

    def execute(self, specs: list) -> list:
        if not self.acct_on:
            return super().execute(specs)
        self.handle = Accounting(self.root / "acct.v3", wait=self.acct_wait)  # held before it is entered
        try:
            try:
                self.handle.__enter__()
                self.acct_note = "on"
            except Unavailable as why:  # a host without acct runs on, its rows gross
                self.acct_note = str(why)
            return super().execute(specs)
        finally:
            self.handle.__exit__()

    def write(self) -> pathlib.Path:
        path = super().write()
        write_json(path, {**json.loads(path.read_text(encoding="utf-8")), "acct": self.acct_note})
        return path


def write_json(path, doc) -> None:
    """Replace `path` whole or not at all: a temp file beside it, then os.replace."""
    path = pathlib.Path(path)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(doc, indent=1, sort_keys=True))
        with contextlib.suppress(OSError):
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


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


def chain(recs, seeds) -> list:
    """The records of the pids in `seeds` and of every process that descends from one through the records' ppid."""
    known, out, grew = set(seeds), [], True
    while grew:
        grew = False
        for r in recs:
            if r.pid not in known and r.ppid in known:
                known.add(r.pid)
                grew = True
    for r in recs:
        if r.pid in known:
            out.append(r)
    return out


def by_comm(recs, roots=()) -> dict:
    """Tool classes of the records that are not bst, casd or the tracer: comm -> records."""
    out: dict = {}
    for r in recs:
        if r.pid not in roots and r.comm not in SAMPLED:
            out.setdefault(r.comm, []).append(r)
    return out


# --- elements: a measured join up the ppid chain -------------------------------------------------------------


def element_roots(trace, pids: dict) -> dict:
    """Map pid to element for the top process of each element's tree: the hook's START/END rows, then the sampler's."""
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
    """Per tool, the time of the invocations with no charged pid at or under them (the only wall printed)."""
    start = {r["pid"]: r for r in trace if r["event"] == "START"}
    kids: dict = {}
    for r in start.values():
        kids.setdefault(r["ppid"], []).append(r["pid"])

    def holds(pid) -> bool:
        return pid in charged or any(holds(k) for k in kids.get(pid, []))

    out: dict = {}
    for r in trace:
        if r["event"] == "END" and r["pid"] in start and not is_miniature(r["comm"]) and not holds(r["pid"]):
            row = out.setdefault(r["comm"], {"count": 0, "span_s": 0.0})
            row["count"] += 1
            row["span_s"] += r["ts"] - start[r["pid"]]["ts"]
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
        out["spans"] = no_charge_spans(trace, set(charged))
    return out


def render(table: dict) -> str:
    lines = [f"  basis: {table['basis']} ({table['label']}); queued share {table['queued_share']}"]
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


def run_window(run: dict, rows: list):
    """(start, end) wall seconds of the run's slice of its meter's rows; None without a mark and a tick."""
    part = run_slice(run, rows)
    ticks = [r for r in part if r.get("row") == "tick" and "wall" in r] or [
        r for r in rows if r.get("row") == "tick" and "wall" in r
    ]
    if not part or not ticks:
        return None
    offset = statistics.median(r["wall"] - r["mono"] for r in ticks)  # mono to wall, from the meter's own ticks
    monos = [r["mono"] for r in part if "mono" in r]
    return min(monos) + offset, max(monos) + offset


def within(recs, window) -> list:
    """The records that began and ended inside the window (slack SLACK_S): a stranger's earlier pid is not this run's."""
    lo, hi = window[0] - SLACK_S, window[1] + SLACK_S
    return [r for r in recs if r.btime >= lo and r.btime + r.etime / AHZ <= hi]


def annotate(root, acct=None) -> dict:
    """Write each passed run's `tool_costs` into OUT/<topology>/lab.json; the hook-off run reads `feeds` its pair."""
    path = pathlib.Path(root) / "lab.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    every = read_acct(acct or pathlib.Path(root) / "acct.v3")

    def own(run):
        """(records inside the run's window and chained from its sampled pids, its meter rows, window or None)."""
        rows = lab.read_jsonl(os.path.join(run["model_dir"], "records.jsonl"))
        window = run_window(run, rows)
        seeds = {int(p) for p in run.get("sampler", {}).get("pids", {})}
        return (chain(within(every, window), seeds) if window else []), rows, window

    passed = [r for r in doc["runs"] if r.get("verdict") == "passed" and "sampler" in r]
    off_runs = {pair_key(r): r for r in passed if r["no_hook"]}
    for run in passed:
        if run["no_hook"]:
            on = next((r["id"] for r in passed if not r["no_hook"] and pair_key(r) == pair_key(run)), None)
            run["tool_costs"] = {"role": "hook-off cost run: read for acct only", "feeds": on}
            continue
        cap = pathlib.Path(run["capture"])
        recs, meter_rows, window = own(run)
        charged = {c.get("peer_pid") for c in run_slice(run, meter_rows) if c.get("row") == "charge"}
        pair = off_runs.get(pair_key(run))
        off = None
        if pair is not None:
            off_recs = own(pair)[0]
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
        run["tool_costs"]["acct_window"] = (
            "meter marks, mono to wall" if window else "none: no mark or tick; acct unread"
        )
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
