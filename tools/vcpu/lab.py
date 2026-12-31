"""The scenario lab's driver: a generated topology at each N and arm, every run reaped, a lagging harness refused (UX-2270).

    python3 -m tools.vcpu.lab TOPO_DIR --out DIR [--cores 4,13] [--arms off,auto] [--seeds 1,2,3] [--repeats R]
        [--reference R] [--c5] [--hook-off N ...] [--kill S,S] [--capture-cmd CMD] [--plan] [--print]

Per (N, seed) one meter (tools/vcpu/accountant.py); per run the hardlink clone, the XDG config with max-jobs and
builders resolved at N, `mark`, `bga capture run --model-manifest M` born in the run's own cgroup v2 (runcg.py),
`drop`, its members listed (C6), cgroup.kill. A sampler (50 ms) reads that cgroup. After a run the harness refuses
on lateness, start_lag (post-exec; spawn queue unmeasured), tick spacing, done-to-EOF, no_sample, sensor drift,
the queued share, the free-run count, the exit and the records window; a refused run prints no costs.
`--reference R` runs R repeats first (off at the least N, a pool arm at the most); twice their readings judge the rest.
C5a re-runs the topology at three affinity points with N and t_cap held; C5b lists online-sized suspects.
`--hook-off` runs (arm `off` only: no PoolController) go through the tracer's --model-no-hook.
lab.json (`bga-lab/1`, "modelled": true) holds verdicts, token-flow observables and costs; no wall, delta or order.
C1-C4 are tools/vcpu/checks.py's (UX-2276), the cost table UX-2277's: each reads `runs[i]` and writes its key.
"""

import argparse
import contextlib
import fcntl
import json
import math
import os
import pathlib
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Optional

from bga.correlate import safe_builder_cap
from tools.vcpu import ident, runcg, wrap

REPO = pathlib.Path(__file__).resolve().parents[2]
SCHEMA = "bga-lab/1"
ARMS = ("off", "auto", "patched", "fixed")
ARM_FLAGS = {
    "off": [],
    "auto": ["--jobserver", "auto"],
    "patched": ["--jobserver", "auto", "--bst-patch", "jobserver"],
    "fixed": ["--jobserver", "auto", "--jobserver-pool", "fixed"],
}
C5_N, C5B_NS, DTLTO_BURN_S = 13, (13, 64), 6.0
SAMPLE_S = 0.05
REAP_S, MANIFEST_S = 5.0, 20.0
CLK_TCK = os.sysconf("SC_CLK_TCK")
C_HARNESS_S, MAX_REAL_SHARE = 0.04, 0.5  # per-step real CPU of the harness: provisional until the reference run
BOUNDS = {  # provisional: `--reference R` replaces them with the reference runs' (`reference_bounds`)
    "lateness_p99_ms": 10.0,
    "lateness_max_ms": 100.0,
    "start_lag_p99_ms": 20.0,
    "spacing_p99_s": 0.30,
    "done_to_eof_p99_ms": 20.0,
    "no_sample_share": 0.02,
    "drift_share": 0.95,
    "queued_floor": 0.05,
}
START_LAG_LABEL = "post-exec; spawn queue unmeasured"
TOOL_STARTS = ("cc1", "cc1plus", "lto1", "collect2", "as")
CONTENTION = {  # (e)'s table: which observables a real host's contention could move
    "moves_by_cause": True,
    "acquire_want_max": False,
    "acquire_got_max": True,
}
TIME_KEYS = re.compile(r"(^|_)(wall|delta|order|ordering|speedup)(_|$)")


Refused = runcg.Refused


def real_cpus() -> int:
    return len(os.sched_getaffinity(0))


def online_cpus() -> int:
    return os.cpu_count() or 1


def read_jsonl(path) -> list:
    rows = []
    with contextlib.suppress(OSError), open(path, encoding="utf-8") as handle:
        for line in handle:
            with contextlib.suppress(ValueError):
                rows.append(json.loads(line))
    return rows


def meter_rows(meter) -> list:
    """The meter's own lifetime's rows of its records.jsonl, by its manifest's `life`."""
    return ident.meter_rows(read_jsonl(meter.records), (getattr(meter, "manifest", None) or {}).get("life"))


def p99(values) -> float:
    ordered = sorted(values)
    return float(ordered[max(0, math.ceil(0.99 * len(ordered)) - 1)]) if ordered else 0.0


_TRACE = re.compile(r"^(START|END) pid=(\d+) ppid=(\d+) ts=([\d.]+) element=(\S*)")


def parse_trace(path) -> list:
    rows = []
    with contextlib.suppress(OSError), open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            found = _TRACE.match(line)
            if found:
                cmd = line.partition(" cmd=")[2].split()
                rows.append(
                    {
                        "event": found[1],
                        "pid": int(found[2]),
                        "ppid": int(found[3]),
                        "ts": float(found[4]),
                        "element": found[5],
                        **ident.trace_fields(line),  # `inv=none` is no sandbox, as pair_events reads it
                        "tool": os.path.basename(cmd[0]).removesuffix("-real") if cmd else "",
                    }
                )
    return rows


# --- the plan ------------------------------------------------------------------------------------------------


def resolve_knob(value, n: int):
    """A topology knob at N: an integer stays, `N`, `N/2`, `safe` (the critical path's element leaves the rest)."""
    if value == "N":
        return n
    if value == "N/2":
        return max(1, n // 2)
    if value == "safe":
        return safe_builder_cap(n, min(n, 8)) or 1
    return int(value)


def mean_unit_s(topo: dict) -> float:
    secs = [s for per in topo["steps"].values() for s in per.get("cc1", {}).values()]
    return max(sum(secs) / len(secs), 1e-9) if secs else float(topo["defaults"]["cc1"] or 1e-9)


def harness_need(topo: dict, n: int) -> float:
    """Real CPUs the harness itself needs at N: N x c_harness / mean declared unit seconds."""
    return n * C_HARNESS_S / mean_unit_s(topo)


def bound_refusal(topo: dict, n: int, cpus: int):
    """Why (topology, N) does not fit `cpus` real CPUs, naming the unit seconds that would; else None."""
    if harness_need(topo, n) <= MAX_REAL_SHARE * cpus:
        return None
    fit = n * C_HARNESS_S / (MAX_REAL_SHARE * cpus)
    return (
        f"harness bound: N {n} needs {harness_need(topo, n):.2f} of {cpus} real CPUs at "
        f"{mean_unit_s(topo):.3g} s per unit (> {MAX_REAL_SHARE}); units of {fit:.3g} s or more fit"
    )


def points_of(c0: int) -> tuple:
    return (c0, max(1, c0 // 2), max(1, 3 * c0 // 4))


def check_plan(arms, hook_off) -> None:
    """A hook-off run is allowed only where no PoolController runs: refused before anything starts (P6-1)."""
    for n, arm in hook_off:
        if arm != "off":
            raise Refused(
                f"hook-off run at N {n} on arm {arm!r}: refused (P6-1); without the hook's END lines the "
                "memory gate holds a controlled pool at its seed, so a hook-off cost run is `off` only"
            )
        if arm not in arms:
            raise Refused(f"hook-off run at N {n} names arm {arm!r}, which the plan does not run")


def expand(topo: dict, cores, arms, seeds, repeats, **opts) -> list:
    """Every run the plan asks, in order: dicts of kind, n, arm, seed, repeat, cpus, no_hook, all_jobs."""
    c5, hook_off, c0 = opts.get("c5", False), opts.get("hook_off", ()), opts.get("c0") or real_cpus()
    check_plan(arms, hook_off)
    dtlto = bool(topo["params"].get("dtlto"))
    runs = []

    def spec(kind, n, arm, seed, repeat, **over):
        return {
            "kind": kind,
            "n": n,
            "arm": arm,
            "seed": seed,
            "repeat": repeat,
            "cpus": over.get("cpus"),
            "no_hook": over.get("no_hook", False),
            "all_jobs": over.get("all_jobs", False),
            "route": "dtlto" if dtlto else "bst",
            "kill_s": over.get("kill_s"),
        }

    runs += [spec("reference", n, a, seeds[0], r) for a, n, r in reference_plan(cores, arms, opts.get("reference", 0))]
    for n in cores:
        for arm in arms:
            runs += [spec("normal", n, arm, s, r) for s in seeds for r in range(repeats)]
    if c5:
        for arm in arms:
            if not any(r["kind"] == "normal" and (r["n"], r["arm"]) == (C5_N, arm) for r in runs):
                runs.append(spec("c5a", C5_N, arm, seeds[0], 0, cpus=points_of(c0)[0]))
            runs += [spec("c5a", C5_N, arm, seeds[0], 0, cpus=c) for c in points_of(c0)[1:]]
            for n in C5B_NS:
                if topo["params"]["max_jobs"] != "N" and not dtlto:
                    runs.append(spec("c5b", n, arm, seeds[0], 0, all_jobs=True))
    runs += [spec("hookoff", n, arm, seeds[0], 0, no_hook=True) for n, arm in hook_off]
    for k in opts.get("kill", ()):  # SIGKILL of bst k s after a cc1 runs under it: one per N, pool arm and seed
        runs += [spec("kill", n, a, sd, 0, kill_s=k) for n in cores for a in arms if a != "off" for sd in seeds]
    return runs


def reference_plan(cores, arms, repeats) -> list:
    """(arm, N, repeat) of the reference: off at the smallest N (its lateness is the worst), the first pool arm at the
    largest (drift needs control rows, and misses grow with N)."""
    if not (repeats and cores):
        return []
    ref = [("off", min(cores))] + [(a, max(cores)) for a in arms if a != "off"][:1]
    return [(a, n, r) for a, n in ref for r in range(repeats)]


TIMING = ("lateness_p99_ms", "lateness_max_ms", "start_lag_p99_ms", "spacing_p99_s", "done_to_eof_p99_ms")


def reference_bounds(runs) -> dict:
    """BOUNDS with 2 x the largest reading of each timing check, and drift's miss share doubled, from the reference runs.

    An `off` run compares no control rows, so `drift_share` moves only on a pool-arm reference, its miss share
    floored at one row in the rows compared; a check no run read keeps its provisional bound."""
    out = dict(BOUNDS)
    for name in TIMING:
        seen = [run["harness"][name]["value"] for run in runs if name in run["harness"]]
        seen = [v for v in seen if isinstance(v, (int, float)) and v > 0]  # 0.0 is an empty p99, not a reading
        out[name] = 2 * max(seen) if seen else BOUNDS[name]
    drift = [run["harness"]["sensor_drift"] for run in runs if "sensor_drift" in run["harness"]]
    read = [d for d in drift if d.get("compared") and isinstance(d.get("value"), (int, float))]
    if read:  # a reading of k rows vouches for no finer than one miss in k
        miss = max(max(1 - d["value"], 1 / d["compared"]) for d in read)
        out["drift_share"] = round(1 - 2 * miss, 6)
    return out


def usable_reference(runs) -> list:
    """The reference runs that ran a whole build: exit 0 and a closed records window (other refusals are its readings)."""
    return [
        r
        for r in runs
        if r.get("kind") == "reference"
        and all(r.get("harness", {}).get(k, {}).get("verdict") == "pass" for k in ("exit", "records_window"))
    ]


def bounds_from_reference(runs) -> dict:
    """lab.json's `bounds`: the reference's values and the runs read, or a refusal when it gives nothing to judge on."""
    ref = [r for r in runs if r.get("kind") == "reference"]
    used = usable_reference(ref)
    if not used or not any(r["arm"] == "off" for r in used):
        raise Refused(f"reference: {len(used)} of {len(ref)} runs completed, none on arm off: no bound to judge on")
    values = reference_bounds(used)
    if values["drift_share"] < 0.5:
        raise Refused(f"reference: sensor drift share {values['drift_share']:.3f} < 0.5: the meter cannot be judged")
    return {"source": "reference", "values": values, "runs": [r["id"] for r in used], "read": len(ref)}


# --- the harness refusals ------------------------------------------------------------------------------------


def _check(value, bound, ok) -> dict:
    return {"value": value, "bound": bound, "verdict": "pass" if ok else "refuse"}


def _eof_ms(rec) -> list:
    return [r["done_to_eof_ms"] for r in rec if r.get("row") == "closed"]  # the meter's row, not the backlog's


def harness_checks(rec, trace, ledger, **facts) -> dict:
    """Each refusal's value, bound and verdict, from the meter's records, the hook's trace and the ledger.

    `facts`: n, exit_code, cpus (visible), as_folded, need (real CPUs the plan asks), bounds.
    """
    n, exit_code, cpus = facts["n"], facts["exit_code"], facts["cpus"]
    as_folded, need, b = facts.get("as_folded", False), facts.get("need", 0.0), facts.get("bounds") or BOUNDS
    ticks = [r for r in rec if r.get("row") == "tick"]
    charges = [r for r in rec if r.get("row") == "charge"]
    closing = next((r for r in rec if r.get("row") == "closing"), None)
    out = {}
    late = [r.get("lateness_ms", 0.0) for r in ticks]
    out["lateness_p99_ms"] = _check(p99(late), b["lateness_p99_ms"], p99(late) <= b["lateness_p99_ms"])
    out["lateness_max_ms"] = _check(
        max(late, default=0.0), b["lateness_max_ms"], max(late, default=0.0) <= b["lateness_max_ms"]
    )
    lags = [c["start_lag_ms"] for c in charges if c.get("start_lag_ms") is not None]
    out["start_lag_p99_ms"] = _check(p99(lags), b["start_lag_p99_ms"], p99(lags) <= b["start_lag_p99_ms"])
    out["start_lag_p99_ms"]["label"] = START_LAG_LABEL
    gaps = [y["mono"] - x["mono"] for x, y in zip(ticks, ticks[1:])]
    out["spacing_p99_s"] = _check(p99(gaps), b["spacing_p99_s"], p99(gaps) <= b["spacing_p99_s"])
    eof = _eof_ms(rec)
    out["done_to_eof_p99_ms"] = _check(p99(eof), b["done_to_eof_p99_ms"], p99(eof) <= b["done_to_eof_p99_ms"])
    out["no_sample"] = no_sample(closing, ticks, b)
    out["sensor_drift"] = _drift(ticks, ledger, n, b)
    bound = max(b["queued_floor"], 2 * need / max(cpus, 1))
    queued = [t for t in ticks if t["R"] > 0]
    share = sum(1 for t in queued if t["runnable"] - 1 > cpus) / len(queued) if queued else 0.0
    out["queued_share"] = _check(share, bound, share <= bound)
    free = free_runs(trace, charges, as_folded)
    out["free_runs"] = _check(len(free), 0, not free)
    out["free_runs"]["pids"] = free[:20]
    out["exit"] = _check(exit_code, 0, exit_code == 0)
    if facts.get("hook_off"):  # no hook writes START/END, so the tracer exits 1 with no report: the expected end
        out["free_runs"] = {"value": None, "bound": 0, "verdict": "n/a", "label": "no hook, no STARTs"}
        out["exit"] = _check(exit_code, "0 or 1", exit_code in (0, 1))
        out["exit"]["label"] = "expected: a hook-off run leaves no START/END lines, so no report (exit 1)"
    if facts.get("killed") is not None:  # the run's bst was SIGKILLed by the lab: its exit says nothing
        out["exit"] = _check(exit_code, "any", facts["killed"])
        out["exit"]["label"] = "kill run: bst SIGKILLed" if facts["killed"] else "kill run: the kill never landed"
    marks = [i for i, r in enumerate(rec) if r.get("row") == "mark"]
    closed = bool(marks) and any(r.get("row") in ("drop", "closing") for r in rec[marks[0] :])
    out["records_window"] = _check(int(closed), 1, closed)
    return out


def no_sample(closing, ticks, b=None) -> dict:
    """The meter's own `no_runnable` over its life, from the closing row; `undefined` until the meter has closed."""
    b = b or BOUNDS
    if not closing or not ticks:
        return {"value": None, "bound": b["no_sample_share"], "verdict": "undefined"}
    share = closing.get("no_runnable", 0) / max((closing["mono"] - ticks[0]["mono"]) / 0.010, 1.0)
    return _check(share, b["no_sample_share"], share <= b["no_sample_share"])


def _drift(ticks, ledger, n, b) -> dict:
    """Each control row's busy_cores against the records' busy over that row's 250 ms (wall time)."""
    tol = max(0.5, 0.05 * n)
    seen = within = 0
    for row in ledger:
        busy, t_us = row.get("busy_cores"), row.get("t_us")
        if busy is None or t_us is None:
            continue
        window = [t["busy"] for t in ticks if t_us / 1e6 - 0.25 < t["wall"] <= t_us / 1e6]
        if window:
            seen += 1
            within += abs(busy - sum(window) / len(window)) <= tol
    if not seen:  # an `off` run has no control rows: a verdict on nothing is no pass (UX-2333)
        return {"value": None, "bound": b["drift_share"], "verdict": "n/a", "compared": 0, "label": "no control rows"}
    share = within / seen
    out = _check(share, b["drift_share"], share >= b["drift_share"])
    out["compared"] = seen
    return out


def free_runs(trace, charges, as_folded=False) -> list:
    """The pid of each compile-tool process that started but was never charged: a step that ran free.

    A START (the hook's namespace pid) is charged by a charge row of the same `ident.proc_key`: the meter's peer
    under its innermost NSpid, in the same sandbox, with the same start ticks. One entry per process, not per exec."""
    charged = ident.ProcSet(charges)
    tools = set(TOOL_STARTS) - ({"as"} if as_folded else set())
    free = [r for r in trace if r["event"] == "START" and r["tool"] in tools and r not in charged]
    return sorted({ident.proc_key(r): r["pid"] for r in free}.values())


def _argv(pid: int) -> list:
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as handle:
            return [a.decode(errors="replace") for a in handle.read().split(b"\0") if a]
    except OSError:
        return []


def _ppid(pid: int) -> int:
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            return int(handle.read().rpartition(")")[2].split()[1])
    except (OSError, ValueError, IndexError):
        return 0


def _tree(pids) -> dict:
    """{pid: (ppid, argv)} of every live member."""
    return {p: (_ppid(p), _argv(p)) for p in pids}


def _comm_of(argv: list) -> str:
    return os.path.basename(argv[0]).removesuffix("-real") if argv else ""


def _is_bst(argv: list, target: str) -> bool:
    """The build's bst: `bst build TARGET`, or the patched wrapper `bst_patch.py ... build TARGET`."""
    names = [os.path.basename(a) for a in argv[:3]]
    return ("bst" in names or "bst_patch.py" in names) and "build" in argv and target in argv


def _under(procs: dict, pid: int, root: int) -> bool:
    seen = set()
    while pid in procs and pid not in seen and pid > 1:
        if pid == root:
            return True
        seen.add(pid)
        pid = procs[pid][0]
    return pid == root


def _count(pids, comm: str) -> int:
    return sum(1 for p in pids if _comm_of(_argv(p)) == comm)


# --- the cgroup sampler --------------------------------------------------------------------------------------


def _stat(pid: int):
    with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    comm, _, rest = text[text.index("(") + 1 :].rpartition(")")
    fields = rest.split()
    return comm, int(fields[1]), int(fields[11]), int(fields[12]), int(fields[19])


def _status(pid: int):
    threads = cpus = nspid = None
    with open(f"/proc/{pid}/status", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("Threads:"):
                threads = int(line.split()[1])
            elif line.startswith("Cpus_allowed_list:"):
                cpus = line.split(None, 1)[1].strip()
            elif line.startswith("NSpid:"):
                nspid = [int(p) for p in line.split()[1:]]
    return threads, cpus, nspid


_ASKS = 5  # samples a pid that names no element is asked again: it may have none, and each ask reads its environ


def _element(pid: int) -> str:
    with contextlib.suppress(OSError), open(f"/proc/{pid}/environ", "rb") as handle:
        for item in handle.read().split(b"\0"):
            if item.startswith(b"BST_TRACE_ELEMENT="):
                return item.split(b"=", 1)[1].decode(errors="replace")
    return ""


def wall_of_boot() -> float:
    """CLOCK_REALTIME - CLOCK_BOOTTIME now: a /proc start time (boot ticks) plus this is wall seconds."""
    return time.clock_gettime(time.CLOCK_REALTIME) - time.clock_gettime(time.CLOCK_BOOTTIME)


class Sampler(threading.Thread):
    """Every `period` s, every member of the run's cgroup: comm, exe, ppid, NSpid (host first), start (wall s),
    Threads, Cpus_allowed_list, ticks; and CLOCK_BOOTTIME - CLOCK_MONOTONIC per tick (a suspend moves it)."""

    def __init__(self, cgroup, period: float = SAMPLE_S):
        super().__init__(daemon=True)
        self.cgroup, self.period = str(cgroup), period
        self.halt = threading.Event()
        self.pids: dict = {}
        self.peaks: dict = {}
        self.unnamed: dict = {}  # pid: asks left; an exec shows its new image before its environ
        self.samples = 0
        self.cpu_s = 0.0
        self.boot_shift: list = []
        self.gap_max_s, self._last = 0.0, None  # the longest wait between two samples: a child shorter is unseen

    def live(self) -> dict:
        info = {}
        for pid in runcg.members(self.cgroup):
            with contextlib.suppress(OSError, ValueError, IndexError):
                info[pid] = _stat(pid)
        return info

    def sample(self) -> None:
        with critical():  # only reads; a signal meanwhile is re-raised on the main thread
            self._sample()

    def _sample(self) -> None:
        live = self.live()
        self.samples += 1
        now, offset = time.monotonic(), wall_of_boot()
        if self._last is not None:
            self.gap_max_s = max(self.gap_max_s, now - self._last)
        self._last = now
        shift = time.clock_gettime(time.CLOCK_BOOTTIME) - now
        self.boot_shift = [self.boot_shift[0] if self.boot_shift else shift, shift]
        for pid, (comm, ppid, utime, stime, start) in live.items():
            row = self.pids.get(pid)
            if row is not None and not os.path.basename(row["exe"]).startswith(comm[:15]):  # an exec since, or mid-exec
                before = row["exe"]
                with contextlib.suppress(OSError):
                    row["exe"] = os.readlink(f"/proc/{pid}/exe")
                if row["exe"] != before:  # the exec's environ, not the fork's; `sh` on dash's image never settles
                    self.unnamed[pid] = _ASKS
            if row is not None and self.unnamed.get(pid):
                named = _element(pid)
                row["element"] = named or row["element"]
                self.unnamed[pid] = 0 if named else self.unnamed[pid] - 1
            if row is None:
                exe = ""
                with contextlib.suppress(OSError):
                    exe = os.readlink(f"/proc/{pid}/exe")
                parent = self.pids.get(ppid, {})
                named = _element(pid)
                if not named:
                    self.unnamed[pid] = _ASKS
                element = named or parent.get("element", "")
                row = self.pids[pid] = {"comm": comm, "exe": exe, "ppid": ppid, "element": element, "first": now}
                row["start"] = round(start / CLK_TCK + offset, 3)
            with contextlib.suppress(OSError, ValueError):
                row["threads"], row["cpus"], nspid = _status(pid)
                row.setdefault("nspid", nspid)
            row.update(comm=comm, utime=utime, stime=stime, last=now)
        children = {}
        for pid, (_, ppid, *_rest) in live.items():
            children.setdefault(ppid, []).append(pid)
        for pid in live:
            row = self.pids[pid]
            key = (row["element"], os.path.basename(row["exe"]) or row["comm"])
            peak = self.peaks.setdefault(key, {"children": 0, "threads": 0, "pids": set()})
            peak["pids"].add(pid)
            peak["threads"] = max(peak["threads"], row.get("threads") or 0)
            peak["children"] = max(peak["children"], len(children.get(pid, [])))

    def run(self) -> None:
        while not self.halt.is_set():
            began = time.monotonic()
            self.sample()
            self.halt.wait(max(0.0, self.period - (time.monotonic() - began)))
        self.cpu_s = time.thread_time()

    def stop(self) -> None:
        self.halt.set()
        if self.is_alive():
            self.join(5)

    def table(self) -> dict:
        return {
            f"{e}|{b}": {"children": p["children"], "threads": p["threads"], "procs": len(p["pids"])}
            for (e, b), p in sorted(self.peaks.items())
        }


# --- C5: the differential on affinity, the suspects on the online count -------------------------------------


def c_forms(c: int) -> dict:
    return {"c": c, "c+1": c + 1, "c+2": c + 2, "2c": 2 * c}


OBSERVABLES = ("children", "threads", "procs")


def c5a(points) -> dict:
    """`points`: [(visible CPUs, {"element|binary": {observable: value}})]; the tools whose reading follows one c-form."""
    flagged = []
    for key in sorted({k for _, table in points for k in table}):
        for obs in OBSERVABLES:
            values = [(c, table.get(key, {}).get(obs)) for c, table in points]
            if len(points) < 3 or any(v is None for _, v in values) or len({c for c, _ in values}) < 3:
                continue
            for form in ("c", "c+1", "c+2", "2c"):
                if all(v == c_forms(c)[form] for c, v in values):
                    flagged.append({"tool": key, "observable": obs, "form": form, "reads": [v for _, v in values]})
    return {
        "verdict": "flagged" if flagged else "pass",
        "flagged": flagged,
        "points": [c for c, _ in points],
        "cannot_see": CANNOT_SEE,
    }


def c5b(runs, online=None) -> dict:
    """`runs`: [(N, {key: {...}}, explained bounds)]; a reading equal to a c-form of the online count c, never a pass."""
    c = online or online_cpus()
    forms = set(c_forms(c).values())
    suspects = []
    for key in sorted({k for _, table, _ in runs for k in table}):
        for obs in ("children", "threads"):
            seen = [(n, table[key][obs], explained) for n, table, explained in runs if key in table]
            if seen and all(n != c and v in forms and v not in explained for n, v, explained in seen):
                suspects.append({"tool": key, "observable": obs, "reads": [v for _, v, _ in seen], "online": c})
    return {"verdict": "suspect, online-sized" if suspects else "none", "suspects": suspects, "cannot_see": CANNOT_SEE}


CANNOT_SEE = (
    "a third-party tool sized by the online count is only suspected, a suspect can be a coincidence; a size equal to "
    "a bound the topology explains; children under 50 ms; one process's internal queue; casd's pools; remote workers "
    "(UX-2278); a cgroup CPU quota (ninja 1.12+, GOMAXPROCS, Rust); load-limited tools (make -l, ninja -l); queued "
    "work read as cores while t_cap holds on fewer real CPUs; every run but N 13 on the first seed"
)


def _read(runs) -> dict:
    """The seeds of the runs fed to a C5 verdict: its k, so the bound claims no more than C5 saw."""
    return {"seeds_read": sorted({r["seed"] for r in runs})}


def run_verdict(refused, checks) -> str:
    """The harness with every checker: refused, else failed on any fail, else unjudged on any unjudged, else passed."""
    if refused:
        return "refused"
    seen = {v.get("verdict") for v in (checks or {}).values() if isinstance(v, dict)}
    return "failed" if "fail" in seen else "unjudged" if "unjudged" in seen else "passed"


def explained_by(topo: dict, n: int, all_jobs: bool) -> set:
    p = topo["params"]
    jobs = n if all_jobs else resolve_knob(p["max_jobs"], n)
    out = {n, jobs, resolve_knob(p["builders"], n)}
    if p["lto"]:
        out |= {p["partitions"], p["partitions"] + 1}
    if p["family"].startswith("fanin"):
        out.add(p["link_inputs"])
    return out


# --- signals: the unwind set, deferred inside a critical section ------------------------------------------------

UNWIND = tuple(
    getattr(signal, name)
    for name in (
        "SIGHUP",
        "SIGINT",
        "SIGQUIT",
        "SIGTERM",
        "SIGUSR1",
        "SIGUSR2",
        "SIGIO",
        "SIGPWR",
        "SIGSTKFLT",
        "SIGXCPU",
    )
    if hasattr(signal, name)
) + tuple(range(signal.SIGRTMIN, signal.SIGRTMAX + 1))
_depth, _pending, _guard, _ignored = [0], [], threading.Lock(), set()


@contextlib.contextmanager
def critical():
    """A section no unwind signal cuts: one landing inside is re-raised on the main thread when depth returns to 0."""
    main = threading.current_thread() is threading.main_thread()
    end = time.monotonic() + 1.0
    while not main and _pending and time.monotonic() < end:
        time.sleep(0.001)  # a thread's next section waits for the main thread to take the pending signal
    with _guard:
        _depth[0] += 1
    try:
        yield
    finally:
        with _guard:
            _depth[0] -= 1
            number = _pending[0] if _depth[0] == 0 and _pending else None
            if number is not None and main:
                _pending.clear()
        if number is not None:
            if main:
                signal.raise_signal(number)
            else:
                signal.pthread_kill(threading.main_thread().ident or 0, number)


def _unwind(number, _frame):
    if _depth[0] > 0:
        _pending.append(number)
        return
    _pending.clear()
    for each in UNWIND:  # a repeat during teardown or interpreter exit (which resets SIG_DFL) must not kill (UX-2336)
        if signal.getsignal(each) is _unwind:
            signal.signal(each, signal.SIG_IGN)
            _ignored.add(each)
    raise SystemExit(128 + number)


def install_handlers() -> dict:
    """Each unwind signal whose disposition is still the default raises SystemExit(128 + n); SIG_IGN and others stay."""
    saved = {}
    if threading.current_thread() is not threading.main_thread():
        return saved
    unwound()
    for number in UNWIND:
        old = signal.getsignal(number)
        if old is signal.SIG_DFL or (number == signal.SIGINT and old is signal.default_int_handler):
            saved[number] = signal.signal(number, _unwind)
    return saved


def unwound() -> None:
    """An in-process caller that caught the unwind's SystemExit: the signals it set to SIG_IGN get their defaults back."""
    for number in list(_ignored):
        if signal.getsignal(number) is signal.SIG_IGN:
            signal.signal(number, signal.default_int_handler if number == signal.SIGINT else signal.SIG_DFL)
        _ignored.discard(number)


def restore_handlers(saved: dict) -> None:
    """Each saved disposition back, except one `_unwind` set to SIG_IGN: its exit is unwinding (UX-2336)."""
    for number, old in saved.items():
        if number not in _ignored:
            signal.signal(number, old)


# --- the driver: the meter, mark, the run's cgroup ---------------------------------------------------------------


class Busy(Refused):
    """Another lab holds this OUT."""


def out_lock(path) -> int:
    """The flock on OUT/<topo>/.lab.lock for the lab's life, opened O_RDONLY|O_CREAT (no write access needed)."""
    fd = os.open(path, os.O_RDONLY | os.O_CREAT | os.O_CLOEXEC, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise Busy(f"{path} is held: another lab runs on this OUT") from None
    return fd


def rmtree(path, tries: int = 50) -> str:
    """`removed`, or `left: <errno>` when a writer keeps refilling it past `tries` passes 0.02 s apart."""
    why = None
    if os.path.islink(path):  # rmtree refuses a symlink; the link is the run's, its target is not
        os.unlink(path)
        return "removed"
    for _ in range(tries):
        try:
            shutil.rmtree(path)
            return "removed"
        except FileNotFoundError:
            if not os.path.lexists(path):
                return "removed"
        except OSError as err:  # ENOTEMPTY: a racing writer made an entry after the walk listed the dir
            why = err
        time.sleep(0.02)
    return f"left: {(why.strerror or str(why)) if why else 'still there'}"


def clean_out(root: pathlib.Path) -> list:
    """Under the OUT lock, after the sweep: a dead lab's meters/* (each carries MODELLED) and lab.json temps."""
    out = []
    for tmp in root.glob("lab.json.*.tmp"):
        tmp.unlink(missing_ok=True)
        out.append((tmp.name, "removed"))
    meters = root / "meters"
    for path in sorted(meters.iterdir()) if meters.is_dir() else []:
        if not (path / "MODELLED").is_file():
            raise Refused(f"{path}: no MODELLED stamp, not a meter's; refused, left")
        out.append((f"meters/{path.name}", rmtree(path)))
    return out


CONTROL_S = 5.0


class Silent(Refused):
    """The meter did not answer a control line in time."""


def _wait(pid) -> str:
    """The kernel function `pid` waits in; the kernel shows `0`, or nothing, where it hides it."""
    try:
        name = pathlib.Path(f"/proc/{pid}/wchan").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        name = ""
    return name if name not in ("", "0") else "a wait the kernel hides"


def _state(pid) -> str:
    """`state S, 1.25 s of CPU`: a meter that waited for a core differs from one that worked or was stopped.
    `state D in folio_wait_bit`: what in the kernel holds it, where the kernel says (`UX-3727`)."""
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
            f = handle.read().rpartition(")")[2].split()
        held = f" in {_wait(pid)}" if f[0] == "D" else ""
        return f"state {f[0]}{held}, {(int(f[11]) + int(f[12])) / os.sysconf('SC_CLK_TCK'):.2f} s of CPU"
    except (OSError, ValueError, IndexError):
        return "gone"


class Meter:
    """One accountant process, born in `cgroup` when given; its manifest is read only from the Popen pid, nonce new."""

    def __init__(self, directory, topology_json, n, **opts):
        """`opts`: seed, jitter, tenant, t_cap, real_cpus (the accountant's flags); cgroup, control_dir, nonces, launch."""
        seed, jitter, tenant = opts.get("seed", 0), opts.get("jitter", 0.0), opts.get("tenant", ())
        t_cap, real_cpus = opts.get("t_cap"), opts.get("real_cpus")
        self.dir = str(directory)
        cmd = [sys.executable, "-m", "tools.vcpu.accountant", "--manifest-out", self.dir, "--cores", str(n)]
        cmd += ["--topology", str(topology_json), "--seed", str(seed), "--jitter", str(jitter)]
        cmd += ["--tenant", json.dumps([list(w) for w in tenant])]
        if t_cap is not None:
            cmd += ["--t-cap", str(t_cap)]
        if real_cpus is not None:
            cmd += ["--real-cpus", str(real_cpus)]
        if opts.get("control_dir"):
            cmd += ["--control-dir", str(opts["control_dir"])]
        self.cmd, self.cgroup, self.nonces = cmd, opts.get("cgroup"), opts.get("nonces", set())
        self.proc: Optional[subprocess.Popen] = None
        self.pid, self.pidfd, self.manifest = None, -1, {}
        os.makedirs(self.dir, exist_ok=True)
        pathlib.Path(self.dir, "MODELLED").write_text(
            "modelled: every file here is the meter's, not a host's (UX-2270)\n"
        )
        self.manifest_path = os.path.join(self.dir, "manifest.json")
        self.records = os.path.join(self.dir, "records.jsonl")  # every lifetime on this dir appends here
        if opts.get("launch", True):
            try:
                with critical():
                    self.launch()
                self.wait_manifest()
            except BaseException:
                self.stop()
                raise

    def launch(self) -> None:
        """Popen, the pid and its pidfd; the caller holds a section and registers the meter inside it."""
        env = {**os.environ, "PYTHONPATH": str(REPO)}
        if self.cgroup:
            self.proc = runcg.spawn(self.cgroup, self.cmd, cwd=REPO, env=env)
        else:
            self.proc = subprocess.Popen(self.cmd, cwd=REPO, env=env)
        self.pid = self.proc.pid
        self.pidfd = os.pidfd_open(self.pid)

    def _read_manifest(self) -> Optional[dict]:
        try:
            with open(self.manifest_path, encoding="utf-8") as handle:
                found = json.load(handle)
        except (OSError, ValueError):
            return None
        return found if found.get("pid") == self.pid and found.get("nonce") not in self.nonces else None

    def wait_manifest(self, timeout: float = MANIFEST_S) -> None:
        deadline = time.monotonic() + timeout
        while (found := self._read_manifest()) is None:
            if self.proc is None or self.proc.poll() is not None or time.monotonic() > deadline:
                raise Refused("the meter did not write its manifest")
            time.sleep(0.02)
        self.nonces.add(found["nonce"])
        self.manifest = found

    def control(self, line: str, timeout: float = CONTROL_S) -> str:
        if not self.manifest:
            raise Refused("the meter has no manifest")
        before = _state(self.pid)
        try:
            return self._ask(line, timeout)
        except TimeoutError:
            raise Silent(
                f"{line.split()[0]}: the meter gave no answer in {timeout:g} s; {before}, then {_state(self.pid)}"
            ) from None

    def _ask(self, line: str, timeout: float) -> str:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(self.manifest["control"])
            sock.sendall(line.encode() + b"\n")
            data = b""
            while not data.endswith(b"\n"):
                chunk = sock.recv(256)
                if not chunk:
                    break
                data += chunk
        return data.decode().strip()

    def stop(self) -> None:
        """`stop`, then SIGKILL after 5 s; gone when its pidfd reads ready and the pid is reaped."""
        if self.proc is None:
            return
        with critical():
            if self.proc.poll() is None and not self.manifest:
                self.proc.terminate()  # no control socket read yet: TERM stops it with its closing row
            elif self.proc.poll() is None:
                with contextlib.suppress(OSError, Refused):
                    self.control("stop")
                if not select.select([self.pidfd], [], [], 5.0)[0]:
                    self.proc.kill()
            self.proc.wait()
            if self.pidfd >= 0:
                os.close(self.pidfd)
                self.pidfd = -1


class Driver:
    """Marks one meter's runs; a run whose cgroup kept a member past REAP_S (`unreaped`) refuses the next mark."""

    def __init__(self, quiet_wait: float = 30.0, quiet_t: float = 0.5):
        self.quiet_wait, self.quiet_t = quiet_wait, quiet_t
        self.meter: Optional[Meter] = None
        self.unreaped: list = []
        self.uncleared = False  # a silent meter may still hold the last run's listener

    def adopt(self, meter: Meter) -> None:
        self.meter = meter

    @property
    def live(self) -> Meter:
        if self.meter is None:
            raise Refused("no meter adopted")
        return self.meter

    def host_quiet(self) -> bool:
        """T's last second (ten tick rows) averaged below `quiet_t`, within `quiet_wait`."""
        deadline = time.monotonic() + self.quiet_wait
        while True:
            rows = [r for r in meter_rows(self.live) if r.get("row") == "tick"][-10:]
            if len(rows) >= 10 and sum(r["T"] for r in rows) / 10 < self.quiet_t:
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.1)

    def mark(self, label: str) -> None:
        if self.unreaped:
            raise Refused(f"mark {label}: the last run's cgroup kept live members {self.unreaped}")
        if self.quiet_wait and not self.host_quiet():
            raise Refused(
                f"mark {label}: host not quiet (T's 1 s mean stayed >= {self.quiet_t} for {self.quiet_wait} s)"
            )
        if self.uncleared:
            self.drop_listeners()
            self.uncleared = False
        answer = self.live.control(f"mark {label}")
        if answer != "ok":
            raise Refused(f"mark {label}: the meter says {answer!r}")

    def drop_listeners(self) -> int:
        """`mark` names the lowest live listener (`err live <id> <n>`): drop each until the meter is free."""
        for dropped in range(64):
            answer = self.live.control("mark probe").split()
            if answer[:2] != ["err", "live"]:
                return dropped
            self.live.control(f"drop {answer[2]}")
        raise Refused("listeners survive `drop`")

    def unheard(self) -> Optional[Silent]:
        """`drop_listeners`, its silence returned: the run is refused once its cgroup is dead."""
        try:
            self.drop_listeners()
        except Silent as why:
            self.uncleared = True
            return why
        return None

    def close(self) -> None:
        if self.meter:
            self.meter.stop()


@contextlib.contextmanager
def affinity(cpus):
    """The lab's thread on `cpus` (inherited by every child it starts), and its child cgroup's cpuset when writable."""
    if cpus is None:
        yield {"cpus": None, "cgroup": None}
        return
    before = os.sched_getaffinity(0)
    chosen = sorted(before)[:cpus]
    os.sched_setaffinity(0, chosen)
    try:
        yield {"cpus": chosen, "cgroup": "not tried: cgroup v2 cpuset unwritable"}
    finally:
        os.sched_setaffinity(0, before)


# --- a run -----------------------------------------------------------------------------------------------------


def clone_project(src, dst) -> None:
    """Hardlink every file, copy every symlink as one (a dir symlink sits in `dirs`): bst writes by replace."""
    src, dst = os.path.abspath(src), os.path.abspath(dst)
    for root, dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for name in dirs + files:
            source, target = os.path.join(root, name), os.path.join(dst, rel, name)
            if os.path.islink(source):
                os.symlink(_clone_link(src, dst, source), target)
            elif name in files:
                os.link(source, target)


def _clone_link(src, dst, source) -> str:
    """An absolute link into `src` retargeted into `dst`; one elsewhere kept (it resolves in the sandbox)."""
    link = os.readlink(source)
    lands = os.path.normpath(os.path.join(os.path.dirname(source), link))
    inside = os.path.commonpath([src, lands]) == src
    if os.path.isabs(link):
        return os.path.normpath(os.path.join(dst, os.path.relpath(lands, src))) if inside else link
    if not inside:
        raise Refused(f"{source} -> {link} leaves the project {src}: refused, nothing cloned past it")
    return link


def write_config(home, max_jobs: int, builders: int, cachedir) -> None:
    text = f"cachedir: {json.dumps(str(cachedir))}\ncache:\n  quota: 20G\n  reserved-disk-space: 2G\nbuild:\n  max-jobs: {max_jobs}\nscheduler:\n  builders: {builders}\n"
    os.makedirs(home, exist_ok=True)
    for name in ("buildstream2.conf", "buildstream.conf"):
        pathlib.Path(home, name).write_text(text, encoding="utf-8")


def admission_width(topo: dict, n: int, arm: str, all_jobs: bool) -> int:
    p = topo["params"]
    jobs = n if all_jobs else resolve_knob(p["max_jobs"], n)
    if arm == "off":
        return max(1, min(n, resolve_knob(p["builders"], n) * jobs))
    return n


def deadline_s(topo: dict, n: int, arm: str, all_jobs: bool, per_element_s: float = 0.0) -> float:
    """C4: 3 x (W / P + CP) + 120 s, plus the reference per-element overhead along the critical path."""
    width = admission_width(topo, n, arm, all_jobs)
    return 3 * (topo["W"] / width + topo["CP"]) + 120 + per_element_s * len(topo["elements"])


def queued_burst_s(ticks, t_end: float, cpus: int, window: float = 10.0) -> float:
    """Seconds of `window` ending at `t_end` with runnable - 1 over the real CPUs while work ran (ticks counted: <3.12 sum)."""
    return sum(1 for t in ticks if t_end - window < t["wall"] <= t_end and t["R"] > 0 and t["runnable"] - 1 > cpus) / 10


def token_flow(ledger, ticks=(), cpus=0) -> dict:
    """The observables; a cpu_psi withdrawal whose avg10 window holds a queued burst of >= 10% refuses `moves_by_cause`."""
    moves, want, got, tainted = {}, 0, 0, False
    for row in ledger:
        if row.get("action") in ("add", "withdraw"):
            key = f"{row['action']}:{row.get('cause')}"
            moves[key] = moves.get(key, 0) + 1
            if key == "withdraw:cpu_psi" and row.get("t_us"):
                tainted |= queued_burst_s(ticks, row["t_us"] / 1e6, cpus) >= 1.0
        if row.get("op") == "acquire":
            want, got = max(want, row.get("want", 0) or 0), max(got, row.get("got", 0) or 0)
    refusal = {"refused": "a queued burst fills >= 10% of a cpu_psi withdrawal's avg10 window"}
    values = {"moves_by_cause": refusal if tainted else moves, "acquire_want_max": want, "acquire_got_max": got}
    return {"observables": values, "contention_sensitive": CONTENTION}


class Lab:
    bounds: Optional[dict] = None  # `settle_reference`'s; None judges on the provisional BOUNDS

    def __init__(self, topo_dir, out, **opts):
        """`opts`: capture_cmd, bst, quiet_wait, jitter, env."""
        capture_cmd, bst, quiet_wait = opts.get("capture_cmd"), opts.get("bst", "bst"), opts.get("quiet_wait", 30.0)
        jitter, env = opts.get("jitter", 0.1), opts.get("env")
        self.topo_dir = pathlib.Path(topo_dir)
        self.topo_json = self.topo_dir / "bga-topology.json"
        self.topo = json.loads(self.topo_json.read_text(encoding="utf-8"))
        self.root = pathlib.Path(out) / self.topo["name"]
        self.meter_json = self.topo_json
        if self.topo["params"].get("dtlto"):  # a burner holds its token for dtlto_arms' --burn-s (6 s)
            self.root.mkdir(parents=True, exist_ok=True)
            self.meter_json = self.root / "topology-meter.json"
            derived = {**self.topo, "defaults": {**self.topo["defaults"], "burn": DTLTO_BURN_S}}
            self.meter_json.write_text(json.dumps(derived), encoding="utf-8")
        self.capture_cmd = list(capture_cmd or [sys.executable, "-m", "bga.cli"])
        self.bst, self.jitter, self.env = bst, jitter, dict(env or {})
        self.driver = Driver(quiet_wait)
        self.killed: dict = {}  # run id -> the kill thread's record
        self.c0 = real_cpus()
        self.runs: list = []
        self.cg: Optional[str] = None
        self.ctl: Optional[str] = None
        self.lock_fd, self.k, self.nonces, self.swept, self.kept, self.made = -1, 0, set(), [], [], set()
        self.meters: dict = {}

    def _step(self, name: str) -> None:
        """The walk's seam: a fault lands at each named boundary."""

    def start(self) -> None:
        """Once: identity, the OUT lock (`Busy`), the sweep, the cgroup probe, the lab's cgroup and control dir."""
        if self.cg:
            return
        with critical():
            ident = runcg.identity()
            self._step("lock")
            self.root.mkdir(parents=True, exist_ok=True)
            if self.lock_fd < 0:  # held from the first start to `close`, past `write`
                self.lock_fd = out_lock(self.root / ".lab.lock")
            parent = runcg.own()
            self._step("sweep")
            self.swept = runcg.sweep(parent, ident) + runcg.sweep_controls(ident)  # a dead lab's meter killed first
            self.swept += clean_out(self.root)
            runcg.probe(parent, ident)
            self.cg = os.path.join(parent, runcg.name(ident))
            self.ctl = os.path.join(runcg.CONTROL_ROOT, os.path.basename(self.cg))
            os.mkdir(self.cg)
            os.mkdir(os.path.join(self.cg, "meter"))
            os.mkdir(self.ctl, 0o700)
            self._step("cg_made")

    def teardown(self) -> list:
        """Every meter stopped, every cgroup of the lab killed and removed, the control dir gone; the OUT lock kept."""
        left = []
        with critical():
            for meter in list(self.meters.values()):
                self._step("meter_stop")
                meter.stop()
                self.settle(meter)
            self.meters.clear()
            self.driver.close()
            if self.cg:
                left = runcg.remove_tree(self.cg, REAP_S)
                self.cg = None
            if self.ctl:
                shutil.rmtree(self.ctl, ignore_errors=True)
                self.ctl = None
        return left

    def close(self) -> None:
        """`teardown`, then the OUT lock: a second lab on this OUT is `Busy` until lab.json is written."""
        try:
            self.teardown()
        finally:
            with critical():
                if self.lock_fd >= 0:
                    os.close(self.lock_fd)
                    self.lock_fd = -1

    def new_run(self) -> str:
        self.start()
        with critical():
            cg = os.path.join(str(self.cg), f"run-{self.k}")
            self.k += 1
            os.mkdir(cg)
        return cg

    def end_run(self, cg, proc) -> list:
        """The Popen pid killed and reaped, then cgroup.kill, `populated 0` and rmdir: the members left (`unreaped`)."""
        with critical():
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait()
            self._step("cg_kill")
            left = runcg.remove(cg, REAP_S, pause=lambda: self._step("populated_wait"))
            self.driver.unreaped = left
            if left:
                self.kept.append(cg)
        return left

    def run_id(self, s: dict) -> str:
        tail = f"-c{s['cpus']}" if s["cpus"] else ""
        tail += f"-k{s['kill_s']:g}" if s.get("kill_s") is not None else ""
        return f"{s['kind']}-n{s['n']}-{s['arm']}-s{s['seed']}-r{s['repeat']}{tail}"

    def capture_argv(self, s, meter, project, paths) -> list:
        flags = ["--model-manifest", meter.manifest_path]
        flags += ["--model-no-hook"] * s["no_hook"] + ARM_FLAGS[s["arm"]]
        flags += ["--jobserver-capacity", str(s["n"])]  # bga appends it after the positionals when it is not typed
        for flag, key in (("--raw-log", "log"), ("--wrapped-log", "wlog"), ("--invocation-log", "jsonl")):
            flags += [flag, paths[key]]
        flags += ["--cpu-samples", paths["cpu"]]
        return [
            *self.capture_cmd,
            "capture",
            "run",
            *flags,
            str(project),
            paths["json"],
            "--",
            self.bst,
            "build",
            self.topo["target"],
        ]

    def dtlto_argv(self, s, sock) -> list:
        """tests/dtlto_arms.py --model for the DTLTO route: the wrapper cap is N, popped at C5a's points."""
        d = self.topo["params"]["dtlto"]
        argv = [sys.executable, str(REPO / "tests" / "dtlto_arms.py"), "--model", sock, "--arms", "pin,dtlto"]
        argv += ["--burners", str(d["burners"]), "--modules", str(d["modules"]), "--jobs", str(s["n"]), "--reps", "1"]
        return argv + ([] if s["kind"] == "c5a" else ["--wrapper-cap", str(s["n"])])

    def run_one(self, s: dict, *, meter: Meter, run_dir: pathlib.Path) -> dict:
        out = {"id": self.run_id(s), **{k: s[k] for k in ("kind", "n", "arm", "seed", "repeat", "no_hook", "route")}}
        out["affinity"], out["all_jobs"] = s["cpus"], s["all_jobs"]
        why = bound_refusal(self.topo, s["n"], s["cpus"] or self.c0)
        if why:
            return {**out, "verdict": "refused", "refused": ["harness_bound"], "why": why}
        project = run_dir / "project"
        clone_project(self.topo_dir, project)
        p = self.topo["params"]
        jobs = s["n"] if s["all_jobs"] else resolve_knob(p["max_jobs"], s["n"])
        builders = resolve_knob(p["builders"], s["n"])
        write_config(run_dir / "xdg", jobs, builders, run_dir / "cache" / "buildstream")
        out["inputs"] = {"max_jobs": jobs, "builders": builders, "cores": s["n"], "t_cap": meter.manifest["t_cap"]}
        paths = {
            k: str(run_dir / f"{out['id']}.modelled.{e}")
            for k, e in (("json", "json"), ("log", "log"), ("wlog", "wlog"), ("jsonl", "jsonl"), ("cpu", "cpu.jsonl"))
        }
        self.driver.adopt(meter)
        try:
            self.driver.mark(out["id"])
        except Refused as why:
            return {**out, "verdict": "refused", "refused": ["mark"], "why": str(why), "reap_count": 0}
        try:
            ran = self.capture(s, meter, project, paths, run_dir)
        except Silent as why:
            ran = None
            out.update(verdict="refused", refused=["meter"], why=str(why), reap_count=0)
        with critical():
            out["cache"] = rmtree(run_dir / "cache")  # the cgroup is dead: no casd writes into it now
        if ran is None:
            return out
        out.update(self.judge(s, meter, paths, out["id"], ran))
        return out

    def capture(self, s, meter, project, paths, run_dir):
        """The build born in the run's cgroup under the sampler, then `drop`, the members listed and the cgroup killed."""
        env = {k: v for k, v in os.environ.items() if k != "BST_TRACE_WRAPPER_CAP"}
        env.update(self.env, XDG_CONFIG_HOME=str(run_dir / "xdg"), BST_TRACE_LTO_CAP=str(s["n"]), PYTHONPATH=str(REPO))
        env["XDG_CACHE_HOME"] = str(run_dir / "cache")  # each run's own CAS, artifacts, sources and logs: no reuse
        cg = self.new_run()
        sampler, short, proc = Sampler(cg), None, None
        if s["route"] == "dtlto":
            short = self.listen(meter, cg)
            argv = self.dtlto_argv(s, os.path.join(short, "vcpu.sock"))
        else:
            argv = self.capture_argv(s, meter, project, paths)
        stalled = False
        with affinity(s["cpus"]) as seen:
            try:
                sampler.start()
                with critical():
                    self._step("capture_popen")
                    proc = runcg.spawn(cg, argv, cwd=REPO, env=env)
                if s.get("kill_s") is not None:
                    threading.Thread(target=self.kill_bst, args=(cg, proc, s), daemon=True).start()
                try:
                    code = proc.wait(deadline_s(self.topo, s["n"], s["arm"], s["all_jobs"]))
                except subprocess.TimeoutExpired:
                    stalled, code = True, -9
                    proc.kill()
                    proc.wait()
                self._step("capture_exit")
            except BaseException:  # nothing it started outlives it
                with critical():
                    sampler.stop()
                    self.end_run(cg, proc)
                raise
        sampler.stop()
        silent = self.driver.unheard()
        self._step("procs_listed")
        gone = [(p, _comm(p)) for p in runcg.members(cg)]
        self.end_run(cg, proc)
        if short:
            shutil.rmtree(short, ignore_errors=True)
        if silent:
            raise silent
        if stalled:
            code = f"stalled: outlived by {[p for p, _ in gone] + self.driver.unreaped}"
        return sampler, seen, code, gone

    def listen(self, meter, cg) -> str:
        """The meter's listener for a run with no `bga capture` of its own to ask for one: its short directory."""
        short = tempfile.mkdtemp(prefix="d-", dir=self.ctl)
        try:
            meter.control(f"listen {short} {meter.manifest['nonce']}")
        except Silent:
            self.driver.uncleared = True
            self.end_run(cg, None)
            shutil.rmtree(short, ignore_errors=True)
            raise
        return short

    def kill_bst(self, cg, proc, s) -> None:
        """SIGKILL the run's bst `kill_s` seconds after a cc1 first runs under it (CI's UX-2220 step); `landed` says it hit."""
        rec = self.killed[self.run_id(s)] = {"kill_s": s["kill_s"], "landed": False}
        while proc.poll() is None:
            procs = _tree(runcg.members(cg))
            bst = next((p for p, (_, argv) in procs.items() if _is_bst(argv, self.topo["target"])), None)
            if bst and any(_under(procs, p, bst) for p, (_, a) in procs.items() if _comm_of(a) in ("cc1", "cc1plus")):
                time.sleep(s["kill_s"])
                with contextlib.suppress(ProcessLookupError):
                    os.kill(bst, signal.SIGKILL)
                    rec.update(
                        landed=proc.poll() is None, pid=bst, buildbox_run=_count(runcg.members(cg), "buildbox-run")
                    )
                return
            time.sleep(0.1)

    def judge(self, s, meter, paths, run_id, ran) -> dict:
        """The harness refusals, C6, the token flow and (only when the harness passed) the costs facts."""
        sampler, seen, code, gone = ran
        label = code if isinstance(code, str) else None
        code = -9 if label else code
        rec = meter_rows(meter)[self._start_row(meter, run_id) :]
        ledger = read_jsonl(paths["json"] + ".jobserver_ledger.jsonl")
        kill = None if s.get("kill_s") is None else self.killed.get(run_id, {})
        harness = harness_checks(
            rec,
            parse_trace(paths["log"]),
            ledger,
            n=s["n"],
            exit_code=code,
            cpus=len(seen["cpus"] or range(self.c0)),
            as_folded=self.topo.get("as_folded", False),
            need=harness_need(self.topo, s["n"]),
            bounds=self.judged_on()["values"],
            hook_off=s["no_hook"],
            killed=None if kill is None else bool(kill.get("landed")),
        )
        if label:
            harness["exit"]["label"] = label
        refused = [k for k, v in harness.items() if v["verdict"] == "refuse"]
        out = {
            "capture": paths["json"],
            "model_dir": meter.dir,
            "meter_life": meter.manifest.get("life"),
            "manifest": {k: meter.manifest[k] for k in ("cores", "t_cap", "real_cpus")},
            "harness": harness,
            "affinity_seen": seen,
            "refused": refused,
            "checks": self.checks(s, gone, paths, harness, refused, (rec, code)),
            "token_flow": token_flow(
                ledger, [r for r in rec if r.get("row") == "tick"], len(seen["cpus"] or range(self.c0))
            ),
            "sampler": sampled(sampler),
            "reap_count": len(gone),
            "kill": kill,
            "_peaks": sampler.table(),
            "_meter": meter,
        }
        with contextlib.suppress(wrap.NotModelled):
            stamp, _ = wrap.unwrap(paths["json"])
            out["core_counts"] = {
                "cores": stamp.get("cores"),
                "replaced": stamp.get("replaced"),
                "readers": len(stamp.get("readers", [])),
            }
        out["verdict"] = run_verdict(refused, out["checks"])
        if not refused:
            out["costs"] = {
                "hook_off": s["no_hook"],
                "sampler_cpu_s": sampler.cpu_s,
                "sampler_samples": sampler.samples,
            }
        return out

    def checks(self, s, gone, *_judged) -> dict:
        """C6 per run (C1-C4 are `checks.CheckedLab`'s); a hook-off run is read for acct cost records only."""
        if s["no_hook"]:
            return {
                "judged": "none: a hook-off run's exit 1 and missing report are expected; acct records only (UX-2277)"
            }
        outlived = [{"pid": p, "comm": c} for p, c in gone]
        return {"C6": {"verdict": "fail" if gone else "pass", "outlived": outlived, "unreaped": self.driver.unreaped}}

    def settle(self, meter: Meter) -> None:
        """The meter has stopped: its `no_sample` share, or a refusal when it left no closing row, joins each of its runs."""
        rows = meter_rows(meter)
        check = no_sample(
            next((r for r in rows if r.get("row") == "closing"), None),
            [r for r in rows if r.get("row") == "tick"],
            self.judged_on()["values"],
        )
        if check["verdict"] == "undefined":  # stopped with no closing row: its life is unjudged, never a pass
            check = _check(None, check["bound"], False) | {"label": "meter stopped without its closing row"}
        for run in self.runs:
            if run.get("_meter") is meter and "harness" in run:
                run["harness"]["no_sample"] = check
                run["refused"] = [k for k, v in run["harness"].items() if v["verdict"] == "refuse"]
                run["verdict"] = run_verdict(run["refused"], run.get("checks"))
                if run["refused"]:
                    run.pop("costs", None)

    def _start_row(self, meter: Meter, label: str) -> int:
        rows = meter_rows(meter)
        for i in range(len(rows) - 1, -1, -1):
            if rows[i].get("row") == "mark" and rows[i].get("label") == label:
                return i
        return 0

    def execute(self, specs: list) -> list:
        """Each spec in order; one meter per (N, seed, affinity), its t_cap held at the full CPU count."""
        saved = install_handlers()
        try:
            for s in specs:
                key = (s["n"], s["seed"], s["cpus"])
                if key not in self.meters:
                    self.start()
                    for old in self.meters.values():
                        old.stop()
                        self.settle(old)
                    self.meters.clear()
                    self.launch_meter(key, s)
                if s["kind"] != "reference" and self.bounds is None and self.reference_ran():
                    self.settle_reference()
                run_dir = self.run_dir(s)
                self.runs.append(self.run_one(s, meter=self.meters[key], run_dir=run_dir))
            if self.bounds is None and self.reference_ran():
                self.settle_reference()
        finally:
            try:
                self.teardown()
            finally:
                restore_handlers(saved)
        return self.runs

    def judged_on(self) -> dict:
        """The reference's bounds once `settle_reference` set them, else the provisional ones as BOUNDS reads now."""
        return self.bounds or {"source": "provisional", "values": BOUNDS}

    def reference_ran(self) -> bool:
        return any(r.get("kind") == "reference" for r in self.runs)

    def settle_reference(self) -> None:
        """The reference runs' readings become the bounds every later run is judged on."""
        self.bounds = bounds_from_reference(self.runs)

    def run_dir(self, s: dict) -> pathlib.Path:
        """OUT/<topo>/runs/<id>, empty: one a dead lab or an earlier lab on this OUT left is removed (after `start`)."""
        path = self.root / "runs" / self.run_id(s)
        if path.name not in self.made and os.path.lexists(path):
            with critical():
                gone = rmtree(path)
            self.swept.append((f"runs/{path.name}", gone))
            if gone != "removed":
                raise Refused(f"{path}: a stale run dir, {gone}")
        self.made.add(path.name)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def launch_meter(self, key, s) -> None:
        """Popen and registration in one section; the manifest wait after it, so a timeout raises into teardown."""
        seen = s["cpus"] or self.c0
        meter = Meter(
            self.root / "meters" / f"n{s['n']}-s{s['seed']}-c{seen}",
            self.meter_json,
            s["n"],
            seed=s["seed"],
            jitter=self.jitter,
            tenant=self.topo["plan"]["tenant"],
            t_cap=self.c0,
            real_cpus=seen,
            cgroup=os.path.join(str(self.cg), "meter"),
            control_dir=self.ctl,
            nonces=self.nonces,
            launch=False,
        )
        with critical():
            self._step("meter_popen")
            meter.launch()
            self.meters[key] = meter
            self._step("meter_registered")
        self._step("manifest_wait")
        meter.wait_manifest()

    def c5_verdicts(self) -> dict:
        """C5a per (arm) over its three affinity points; C5b over the runs at N 13 and 64."""
        out = {}
        for arm in {r["arm"] for r in self.runs}:
            pts = [
                r
                for r in self.runs
                if r["arm"] == arm and r.get("n") == C5_N and r["kind"] in ("normal", "c5a") and "_peaks" in r
            ]
            by_c = {}
            for r in pts:
                by_c.setdefault(len(r["affinity_seen"]["cpus"] or range(self.c0)), r)
            if len(by_c) >= 3 and all(r["verdict"] != "refused" for r in by_c.values()):
                out[f"C5a:{arm}"] = c5a([(c, r["_peaks"]) for c, r in by_c.items()]) | _read(by_c.values())
            elif len(by_c) >= 3:
                out[f"C5a:{arm}"] = {
                    "verdict": "unjudged",
                    "why": "a point's harness was refused",
                    "cannot_see": CANNOT_SEE,
                }
            fed = [
                r
                for r in self.runs
                if r["arm"] == arm
                and r["kind"] in ("normal", "c5b", "c5a")
                and r["affinity"] in (None, self.c0)
                and r["n"] in C5B_NS
                and "_peaks" in r
                and r["verdict"] != "refused"
            ]
            suspects = [(r["n"], r["_peaks"], explained_by(self.topo, r["n"], r.get("all_jobs", False))) for r in fed]
            if suspects:
                out[f"C5b:{arm}"] = c5b(suspects) | _read(fed)
        return out

    def document(self) -> dict:
        """lab.json's content; a subclass adds its keys here, so `write` replaces the file once."""
        runs = [{k: v for k, v in r.items() if not k.startswith("_")} for r in self.runs]
        return {
            "schema": SCHEMA,
            "modelled": True,
            "topology": {"name": self.topo["name"], "sha256": self.topo["sha256"], "params": self.topo["params"]},
            "c5": self.c5_verdicts(),
            "bounds": self.judged_on(),
            "runs": runs,
        }

    def write(self) -> pathlib.Path:
        doc = self.document()
        bad = sorted(set(_keys(doc)) & {k for k in _keys(doc) if TIME_KEYS.search(k)})
        if bad:
            raise Refused(f"lab.json would carry a time claim: {bad}")
        path = self.root / "lab.json"
        write_json(path, doc, self._step)
        return path


def drive(lb, specs) -> pathlib.Path:
    """`main`'s run: the unwind handlers for the lab's life, execute, write, and close in the finally."""
    install_handlers()
    try:
        lb.execute(specs)
        return lb.write()
    finally:
        lb.close()


def write_json(path, doc, step=None) -> None:
    """Replace `path` whole or not at all, in one section: a temp beside it, fsync, os.replace; the temp gone on error."""
    path, step = pathlib.Path(path), step or (lambda name: None)
    with critical():
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                step("write_tmp")
                handle.write(json.dumps(doc, indent=1, sort_keys=True))
                handle.flush()
                os.fsync(handle.fileno())
            with contextlib.suppress(OSError):
                shutil.copymode(path, tmp)
            step("write_replace")
            os.replace(tmp, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise


def sampled(sampler) -> dict:
    """lab.json's sampler block: the peaks, each pid's row (host-first `nspid`, wall `start`), its CPU, the shift."""
    pids = {str(k): {a: b for a, b in v.items() if a not in ("first", "last")} for k, v in sampler.pids.items()}
    extra = {
        "boot_shift": getattr(sampler, "boot_shift", []),
        "gap_max_s": round(getattr(sampler, "gap_max_s", 0.0), 3),
    }
    return {"table": sampler.table(), "pids": pids, "cpu_s": sampler.cpu_s, "samples": sampler.samples} | extra


def _comm(pid: int) -> str:
    try:
        return _stat(pid)[0]
    except (OSError, ValueError, IndexError):
        return ""


def _keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            yield from _keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _keys(v)


def render(doc: dict) -> str:
    lines = [f"MODELLED (bga-lab/1) {doc['topology']['name']}: token flow at N virtual cores, no time claim"]
    for r in doc["runs"]:
        lines.append(
            f"{r['id']}: {r['verdict']}" + (f" refused: {', '.join(r['refused'])}" if r.get("refused") else "")
        )
        lag = r.get("harness", {}).get("start_lag_p99_ms")
        if lag:
            lines.append(f"  start_lag p99 {lag['value']:.1f} ms ({lag['label']})")
        flow = r.get("token_flow")
        if flow:
            lines.append(
                f"  moves {flow['observables']['moves_by_cause']} (contention-sensitive: yes; s = 1, none modelled)"
            )
    for name, v in doc["c5"].items():
        lines.append(f"{name}: {v['verdict']}")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tools.vcpu.lab", description=(__doc__ or "").splitlines()[0])
    ap.add_argument(
        "topology", nargs="?", help="a generated project directory (topo-<sha12>) or, with --print, a lab output"
    )
    ap.add_argument("--sweep", nargs="?", const="", metavar="CGROUP", help="remove dead labs' cgroups and control dirs")
    ap.add_argument("--out")
    ap.add_argument("--cores")
    ap.add_argument("--arms")
    ap.add_argument("--seeds", default=None, help="default: the plan's seeds, else 1,2,3")
    ap.add_argument("--repeats", type=int)
    ap.add_argument("--reference", type=int, default=0, metavar="R", help="R reference repeats set the bounds first")
    ap.add_argument("--c5", action="store_true")
    ap.add_argument("--hook-off", type=int, action="append", default=[], metavar="N")
    ap.add_argument("--hook-off-arm", default="off")
    ap.add_argument("--kill", default="", metavar="S,S", help="per pool arm: SIGKILL bst S s after its first cc1")
    ap.add_argument("--capture-cmd", type=str.split)
    ap.add_argument("--bst", default="bst")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--print", dest="show", action="store_true")
    ap.add_argument("--acct", action="store_true", help="take over the host's process accounting for the run (root)")
    a = ap.parse_args(argv)
    if a.sweep is not None:
        return runcg.main(["--sweep", a.sweep] if a.sweep else ["--sweep"])
    a.topology or ap.error("a topology is required")
    from tools.vcpu import checks, costs  # both import this module

    if a.show:
        print(checks.render(json.loads((pathlib.Path(a.topology) / "lab.json").read_text(encoding="utf-8"))))
        return 0
    a.out or ap.error("--out is required")
    topo = json.loads((pathlib.Path(a.topology) / "bga-topology.json").read_text(encoding="utf-8"))
    plan = topo["plan"]
    cores = [int(c) for c in a.cores.split(",")] if a.cores else plan["cores"]
    arms = a.arms.split(",") if a.arms else plan["arms"]
    seeds = [int(s) for s in a.seeds.split(",")] if a.seeds else plan.get("seeds") or [1, 2, 3]
    hook_off = [(n, a.hook_off_arm) for n in a.hook_off]
    try:
        kill = [float(k) for k in a.kill.split(",") if k]
        specs = expand(
            topo,
            cores,
            arms,
            seeds,
            a.repeats or plan["repeats"],
            c5=a.c5,
            hook_off=hook_off,
            kill=kill,
            reference=a.reference,
        )
    except Refused as why:
        print(f"lab: {why}", file=sys.stderr)
        return 2
    if a.plan:
        sys.stdout.writelines(json.dumps(s, sort_keys=True) + "\n" for s in specs)
        return 0
    try:
        print(drive(costs.AccountedLab(a.topology, a.out, capture_cmd=a.capture_cmd, bst=a.bst, acct=a.acct), specs))
    except Refused as why:
        print(f"lab: {why}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
