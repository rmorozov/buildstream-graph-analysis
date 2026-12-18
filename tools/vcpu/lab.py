"""The scenario lab's driver: a generated topology at each N and arm, every run reaped, a lagging harness refused (UX-2270).

    python3 -m tools.vcpu.lab TOPO_DIR --out DIR [--cores 4,13] [--arms off,auto] [--seeds 1,2,3] [--repeats R]
        [--c5] [--hook-off N ...] [--capture-cmd CMD] [--plan] [--print]

Per (N, seed) one meter (tools/vcpu/accountant.py); per run the hardlink clone, the XDG config with max-jobs and
builders resolved at N, `mark`, `bga capture run --model-manifest M` under a subreaper, `drop`, kill and reap every
child but the meter. A /proc sampler (50 ms) records every pid under the driver. After a run the harness refuses
on lateness, start_lag (post-exec; spawn queue unmeasured), tick spacing, done-to-EOF, no_sample, sensor drift,
the queued share, the free-run count, the exit and the records window; a refused run prints no costs.
C5a re-runs the topology at three affinity points with N and t_cap held; C5b lists online-sized suspects.
`--hook-off` runs (arm `off` only: no PoolController) go through the tracer's --model-no-hook.
lab.json (`bga-lab/1`, "modelled": true) holds verdicts, token-flow observables and costs; no wall, delta or order.
C1-C4 are tools/vcpu/checks.py's (UX-2276), the cost table UX-2277's: each reads `runs[i]` and writes its key.
"""

import argparse
import contextlib
import ctypes
import json
import math
import os
import pathlib
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Optional

from bga.correlate import safe_builder_cap
from tools.vcpu import wrap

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
REAP_S = 5.0
TAG = "BGA_LAB_DRIVER"  # in every process the lab starts; an orphan re-parented here still carries it
C_HARNESS_S, MAX_REAL_SHARE = 0.04, 0.5  # per-step real CPU of the harness: provisional until the reference run
BOUNDS = {  # provisional until three reference repeats set 2 x the largest p99 (`reference_bounds`)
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


class Refused(Exception):
    """The lab will not run, or will not mark, and says why."""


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
        }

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
    return runs


def reference_bounds(runs) -> dict:
    """Bounds from repeats of the reference run: 2 x the largest p99 of each timing check."""
    out = {}
    for name in ("lateness_p99_ms", "start_lag_p99_ms", "spacing_p99_s", "done_to_eof_p99_ms"):
        seen = [run["harness"][name]["value"] for run in runs if name in run["harness"]]
        out[name] = 2 * max(seen) if seen else BOUNDS[name]
    return out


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
    share = within / seen if seen else 1.0
    out = _check(share, b["drift_share"], share >= b["drift_share"])
    out["compared"] = seen
    return out


def free_runs(trace, charges, as_folded=False) -> list:
    """Pids of compile tools that started but were never charged: a step that ran free."""
    charged = {c.get("peer_pid") for c in charges}
    tools = set(TOOL_STARTS) - ({"as"} if as_folded else set())
    return sorted({r["pid"] for r in trace if r["event"] == "START" and r["tool"] in tools} - charged)


# --- the /proc sampler ---------------------------------------------------------------------------------------


def _stat(pid: int):
    with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as handle:
        text = handle.read()
    comm, _, rest = text[text.index("(") + 1 :].rpartition(")")
    fields = rest.split()
    return comm, int(fields[1]), int(fields[11]), int(fields[12]), int(fields[19])


def _status(pid: int):
    threads = cpus = None
    with open(f"/proc/{pid}/status", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if line.startswith("Threads:"):
                threads = int(line.split()[1])
            elif line.startswith("Cpus_allowed_list:"):
                cpus = line.split(None, 1)[1].strip()
    return threads, cpus


def _element(pid: int) -> str:
    with contextlib.suppress(OSError), open(f"/proc/{pid}/environ", "rb") as handle:
        for item in handle.read().split(b"\0"):
            if item.startswith(b"BST_TRACE_ELEMENT="):
                return item.split(b"=", 1)[1].decode(errors="replace")
    return ""


class Sampler(threading.Thread):
    """Every `period` s, every pid under `root` but the exempt ones: comm, exe, ppid, Threads, Cpus_allowed_list, ticks."""

    def __init__(self, root: int, exempt=(), period: float = SAMPLE_S, owns=None):
        super().__init__(daemon=True)
        self.root, self.exempt, self.period, self.owns = root, set(exempt), period, owns or (lambda pid: True)
        self.halt = threading.Event()
        self.pids: dict = {}
        self.peaks: dict = {}
        self.samples = 0
        self.cpu_s = 0.0

    def descendants(self) -> dict:
        kids, info = {}, {}
        for name in os.listdir("/proc"):
            if name.isdigit():
                with contextlib.suppress(OSError, ValueError, IndexError):
                    comm, ppid, utime, stime, _ = _stat(int(name))
                    kids.setdefault(ppid, []).append(int(name))
                    info[int(name)] = (comm, ppid, utime, stime)
        out, stack = {}, [p for p in kids.get(self.root, []) if self.owns(p)]
        while stack:
            pid = stack.pop()
            if pid in out or pid in self.exempt:
                continue
            out[pid] = info[pid]
            stack += kids.get(pid, [])
        return out

    def sample(self) -> None:
        live = self.descendants()
        self.samples += 1
        now = time.monotonic()
        for pid, (comm, ppid, utime, stime) in live.items():
            row = self.pids.get(pid)
            if row is None:
                exe = ""
                with contextlib.suppress(OSError):
                    exe = os.readlink(f"/proc/{pid}/exe")
                parent = self.pids.get(ppid, {})
                element = _element(pid) or parent.get("element", "")
                row = self.pids[pid] = {"comm": comm, "exe": exe, "ppid": ppid, "element": element, "first": now}
            with contextlib.suppress(OSError, ValueError):
                row["threads"], row["cpus"] = _status(pid)
            row.update(comm=comm, utime=utime, stime=stime, last=now)
        children = {}
        for pid, (_, ppid, _, _) in live.items():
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


def explained_by(topo: dict, n: int, all_jobs: bool) -> set:
    p = topo["params"]
    jobs = n if all_jobs else resolve_knob(p["max_jobs"], n)
    out = {n, jobs, resolve_knob(p["builders"], n)}
    if p["lto"]:
        out |= {p["partitions"], p["partitions"] + 1}
    if p["family"].startswith("fanin"):
        out.add(p["link_inputs"])
    return out


# --- the driver: a subreaper, the meter, mark and reap --------------------------------------------------------


def set_subreaper(on: bool) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(36, 1 if on else 0, 0, 0, 0):  # PR_SET_CHILD_SUBREAPER
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_CHILD_SUBREAPER)")


def child_pids(parent: int) -> list:
    found = []
    for name in os.listdir("/proc"):
        if name.isdigit():
            with contextlib.suppress(OSError, ValueError, IndexError):
                if _stat(int(name))[1] == parent:
                    found.append(int(name))
    return sorted(found)


class Meter:
    """One accountant process and its manifest."""

    def __init__(self, directory, topology_json, n, **opts):
        """`opts`: seed, jitter, tenant, t_cap, real_cpus: the accountant's own flags."""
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
        os.makedirs(self.dir, exist_ok=True)
        pathlib.Path(self.dir, "MODELLED").write_text(
            "modelled: every file here is the meter's, not a host's (UX-2270)\n"
        )
        self.proc = subprocess.Popen(cmd, cwd=REPO, env={**os.environ, "PYTHONPATH": str(REPO)})
        self.manifest_path = os.path.join(self.dir, "manifest.json")
        deadline = time.monotonic() + 20
        while not os.path.exists(self.manifest_path):
            if self.proc.poll() is not None or time.monotonic() > deadline:
                raise Refused("the meter did not write its manifest")
            time.sleep(0.02)
        with open(self.manifest_path, encoding="utf-8") as handle:
            self.manifest = json.load(handle)
        self.pid = self.proc.pid
        self.records = os.path.join(self.dir, "records.jsonl")

    def control(self, line: str, timeout: float = 5.0) -> str:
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
        with contextlib.suppress(OSError, Refused):
            self.control("stop")
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()


class Driver:
    """The subreaper: runs one meter's captures one at a time and leaves nothing of one for the next mark.

    Its own are the children carrying its tag (`env`), kept by start time once seen: a foreign child is never
    counted, sampled or killed.
    """

    def __init__(self, quiet_wait: float = 30.0, quiet_t: float = 0.5):
        self.quiet_wait, self.quiet_t = quiet_wait, quiet_t
        set_subreaper(True)
        self.meter: Optional[Meter] = None
        self.unreaped: list = []
        self.tag, self.ours = f"{os.getpid()}.{os.urandom(6).hex()}", {}

    def env(self, base=None) -> dict:
        return {**(os.environ if base is None else base), TAG: self.tag}

    def owns(self, pid: int) -> bool:
        with contextlib.suppress(OSError, ValueError, IndexError):
            start = _stat(pid)[4]
            if self.ours.get(pid) != start:
                with open(f"/proc/{pid}/environ", "rb") as handle:
                    if f"{TAG}={self.tag}".encode() not in handle.read().split(b"\0"):
                        return False
            self.ours[pid] = start
            return True
        return False

    def adopt(self, meter: Meter) -> None:
        self.meter = meter

    @property
    def live(self) -> Meter:
        if self.meter is None:
            raise Refused("no meter adopted")
        return self.meter

    def strays(self) -> list:
        return [p for p in child_pids(os.getpid()) if (self.meter is None or p != self.meter.pid) and self.owns(p)]

    def reap(self, deadline: float = REAP_S) -> list:
        """SIGKILL every child of the lab but the meter, then poll for its exit up to `deadline` s: [(pid, comm)].

        Scope: every child the lab started, and orphans of them re-parented here. A pid still there at the
        deadline is `unreaped` and the next `mark` refuses.
        """
        gone, seen, end = [], set(), time.monotonic() + deadline
        self.unreaped = []
        while True:
            pids = self.strays()
            if not pids:
                return gone
            for pid in pids:
                if pid not in seen:
                    seen.add(pid)
                    with contextlib.suppress(OSError):
                        gone.append((pid, _stat(pid)[0]))
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGKILL)
                with contextlib.suppress(OSError):
                    os.waitpid(pid, os.WNOHANG)
            if time.monotonic() > end:
                self.unreaped = self.strays()
                return gone
            time.sleep(0.01)

    def host_quiet(self) -> bool:
        """T's last second (ten tick rows) averaged below `quiet_t`, within `quiet_wait`."""
        deadline = time.monotonic() + self.quiet_wait
        while True:
            rows = [r for r in read_jsonl(self.live.records) if r.get("row") == "tick"][-10:]
            if len(rows) >= 10 and sum(r["T"] for r in rows) / 10 < self.quiet_t:
                return True
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.1)

    def mark(self, label: str) -> None:
        stray = self.strays()
        if stray:
            raise Refused(f"mark {label}: run left live children {stray}")
        if self.quiet_wait and not self.host_quiet():
            raise Refused(
                f"mark {label}: host not quiet (T's 1 s mean stayed >= {self.quiet_t} for {self.quiet_wait} s)"
            )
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

    def close(self) -> None:
        if self.meter:
            self.meter.stop()
        set_subreaper(False)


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
    """Hardlink every file (copy symlinks): the lab and bst write by replace, never in place."""
    for root, _dirs, files in os.walk(src):
        rel = os.path.relpath(root, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for name in files:
            source, target = os.path.join(root, name), os.path.join(dst, rel, name)
            if os.path.islink(source):
                os.symlink(os.readlink(source), target)
            else:
                os.link(source, target)


def write_config(home, max_jobs: int, builders: int) -> None:
    text = f"cache:\n  quota: 20G\n  reserved-disk-space: 2G\nbuild:\n  max-jobs: {max_jobs}\nscheduler:\n  builders: {builders}\n"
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
    """Seconds of the `window` ending at wall `t_end` in which runnable - 1 exceeded the real CPUs while work ran."""
    return sum(0.1 for t in ticks if t_end - window < t["wall"] <= t_end and t["R"] > 0 and t["runnable"] - 1 > cpus)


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
        self.c0 = real_cpus()
        self.runs: list = []

    def close(self) -> None:
        self.driver.close()

    def run_id(self, s: dict) -> str:
        tail = f"-c{s['cpus']}" if s["cpus"] else ""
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
        write_config(run_dir / "xdg", jobs, builders)
        out["inputs"] = {"max_jobs": jobs, "builders": builders, "cores": s["n"], "t_cap": meter.manifest["t_cap"]}
        paths = {
            k: str(run_dir / f"{out['id']}.modelled.{e}")
            for k, e in (("json", "json"), ("log", "log"), ("wlog", "wlog"), ("jsonl", "jsonl"), ("cpu", "cpu.jsonl"))
        }
        self.driver.adopt(meter)
        try:
            self.driver.mark(out["id"])
        except Refused as why:
            gone = len(self.driver.reap())
            return {**out, "verdict": "refused", "refused": ["mark"], "why": str(why), "reap_count": gone}
        sampler, seen, code, gone = self.capture(s, meter, project, paths, run_dir)
        out.update(self.judge(s, meter, paths, out["id"], (sampler, seen, code, gone)))
        return out

    def capture(self, s, meter, project, paths, run_dir):
        """The build under the sampler and the lab's affinity, then `drop` and the reap: (sampler, seen, code, gone)."""
        env = self.driver.env({k: v for k, v in os.environ.items() if k != "BST_TRACE_WRAPPER_CAP"})
        env.update(self.env, XDG_CONFIG_HOME=str(run_dir / "xdg"), BST_TRACE_LTO_CAP=str(s["n"]), PYTHONPATH=str(REPO))
        sampler, short = Sampler(os.getpid(), exempt={meter.pid}, owns=self.driver.owns), None
        if s["route"] == "dtlto":
            short = tempfile.mkdtemp(prefix="bgalab-", dir="/tmp")
            meter.control(f"listen {short} {meter.manifest['nonce']}")
            argv = self.dtlto_argv(s, os.path.join(short, "vcpu.sock"))
        else:
            argv = self.capture_argv(s, meter, project, paths)
        stalled = False
        with affinity(s["cpus"]) as seen:
            sampler.start()
            proc = subprocess.Popen(argv, cwd=REPO, env=env, start_new_session=False)
            try:
                code = proc.wait(deadline_s(self.topo, s["n"], s["arm"], s["all_jobs"]))
            except subprocess.TimeoutExpired:
                stalled, code = True, -9
                proc.kill()
                proc.wait()
            except BaseException:  # a signal or ^C to the lab: nothing it started outlives it
                proc.kill()
                proc.wait()
                sampler.stop()
                self.driver.reap()
                raise
        sampler.stop()
        self.driver.drop_listeners()
        gone = self.driver.reap()
        if short:
            with contextlib.suppress(OSError):
                os.unlink(os.path.join(short, "vcpu.sock"))
                os.rmdir(short)
        if stalled:
            code = f"stalled: outlived by {[p for p, _ in gone] + self.driver.unreaped}"
        return sampler, seen, code, gone

    def judge(self, s, meter, paths, run_id, ran) -> dict:
        """The harness refusals, C6, the token flow and (only when the harness passed) the costs facts."""
        sampler, seen, code, gone = ran
        label = code if isinstance(code, str) else None
        code = -9 if label else code
        rec = read_jsonl(meter.records)[self._start_row(meter, run_id) :]
        ledger = read_jsonl(paths["json"] + ".jobserver_ledger.jsonl")
        harness = harness_checks(
            rec,
            parse_trace(paths["log"]),
            ledger,
            n=s["n"],
            exit_code=code,
            cpus=len(seen["cpus"] or range(self.c0)),
            as_folded=self.topo.get("as_folded", False),
            need=harness_need(self.topo, s["n"]),
            hook_off=s["no_hook"],
        )
        if label:
            harness["exit"]["label"] = label
        refused = [k for k, v in harness.items() if v["verdict"] == "refuse"]
        out = {
            "capture": paths["json"],
            "model_dir": meter.dir,
            "manifest": {k: meter.manifest[k] for k in ("cores", "t_cap", "real_cpus")},
            "harness": harness,
            "affinity_seen": seen,
            "verdict": "refused" if refused else "passed",
            "refused": refused,
            "checks": self.checks(s, gone, paths, harness, refused, (rec, code)),
            "token_flow": token_flow(
                ledger, [r for r in rec if r.get("row") == "tick"], len(seen["cpus"] or range(self.c0))
            ),
            "sampler": {
                "table": sampler.table(),
                "pids": {
                    str(k): {a: b for a, b in v.items() if a not in ("first", "last")} for k, v in sampler.pids.items()
                },
                "cpu_s": sampler.cpu_s,
                "samples": sampler.samples,
            },
            "reap_count": len(gone),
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
        """The meter has closed: its `no_sample` share joins each of its runs; a refusal there takes the costs back."""
        rows = read_jsonl(meter.records)
        check = no_sample(
            next((r for r in rows if r.get("row") == "closing"), None), [r for r in rows if r.get("row") == "tick"]
        )
        for run in self.runs:
            if run.get("_meter") is meter and "harness" in run:
                run["harness"]["no_sample"] = check
                run["refused"] = [k for k, v in run["harness"].items() if v["verdict"] == "refuse"]
                run["verdict"] = "refused" if run["refused"] else "passed"
                if run["refused"]:
                    run.pop("costs", None)

    def _start_row(self, meter: Meter, label: str) -> int:
        rows = read_jsonl(meter.records)
        for i in range(len(rows) - 1, -1, -1):
            if rows[i].get("row") == "mark" and rows[i].get("label") == label:
                return i
        return 0

    def execute(self, specs: list) -> list:
        """Each spec in order; one meter per (N, seed, affinity), its t_cap held at the full CPU count."""
        meters: dict = {}
        saved = self.install_handlers()
        try:
            for s in specs:
                key = (s["n"], s["seed"], s["cpus"])
                if key not in meters:
                    for old in meters.values():
                        old.stop()
                        self.settle(old)
                    meters.clear()
                    seen = s["cpus"] or self.c0
                    meters[key] = Meter(
                        self.root / "meters" / f"n{s['n']}-s{s['seed']}-c{seen}",
                        self.meter_json,
                        s["n"],
                        seed=s["seed"],
                        jitter=self.jitter,
                        tenant=self.topo["plan"]["tenant"],
                        t_cap=self.c0,
                        real_cpus=seen,
                    )
                run_dir = self.root / "runs" / self.run_id(s)
                run_dir.mkdir(parents=True, exist_ok=True)
                self.runs.append(self.run_one(s, meter=meters[key], run_dir=run_dir))
        finally:
            self.driver.reap()
            for meter in meters.values():
                meter.stop()
                self.settle(meter)
            for sig, old in saved.items():
                signal.signal(sig, old)
        return self.runs

    def install_handlers(self) -> dict:
        """SIGTERM, SIGHUP and SIGINT unwind through `capture` and `execute`: reap the run, stop the meters, exit."""
        saved = {}
        if threading.current_thread() is not threading.main_thread():
            return saved

        def unwind(number, _frame):
            raise SystemExit(128 + number)

        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            saved[sig] = signal.signal(sig, unwind)
        return saved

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
            if len(by_c) >= 3 and all(r["verdict"] == "passed" for r in by_c.values()):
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
                and r["verdict"] == "passed"
            ]
            suspects = [(r["n"], r["_peaks"], explained_by(self.topo, r["n"], r.get("all_jobs", False))) for r in fed]
            if suspects:
                out[f"C5b:{arm}"] = c5b(suspects) | _read(fed)
        return out

    def write(self) -> pathlib.Path:
        runs = [{k: v for k, v in r.items() if not k.startswith("_")} for r in self.runs]
        doc = {
            "schema": SCHEMA,
            "modelled": True,
            "topology": {"name": self.topo["name"], "sha256": self.topo["sha256"], "params": self.topo["params"]},
            "c5": self.c5_verdicts(),
            "runs": runs,
        }
        bad = sorted(set(_keys(doc)) & {k for k in _keys(doc) if TIME_KEYS.search(k)})
        if bad:
            raise Refused(f"lab.json would carry a time claim: {bad}")
        path = self.root / "lab.json"
        path.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8")
        return path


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
    ap.add_argument("topology", help="a generated project directory (topo-<sha12>) or, with --print, a lab output")
    ap.add_argument("--out")
    ap.add_argument("--cores")
    ap.add_argument("--arms")
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--repeats", type=int)
    ap.add_argument("--c5", action="store_true")
    ap.add_argument("--hook-off", type=int, action="append", default=[], metavar="N")
    ap.add_argument("--hook-off-arm", default="off")
    ap.add_argument("--capture-cmd")
    ap.add_argument("--bst", default="bst")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--print", dest="show", action="store_true")
    a = ap.parse_args(argv)
    from tools.vcpu import checks  # checks imports this module

    if a.show:
        print(checks.render(json.loads((pathlib.Path(a.topology) / "lab.json").read_text(encoding="utf-8"))))
        return 0
    a.out or ap.error("--out is required")
    topo = json.loads((pathlib.Path(a.topology) / "bga-topology.json").read_text(encoding="utf-8"))
    plan = topo["plan"]
    cores = [int(c) for c in a.cores.split(",")] if a.cores else plan["cores"]
    arms = a.arms.split(",") if a.arms else plan["arms"]
    seeds = [int(s) for s in a.seeds.split(",")]
    hook_off = [(n, a.hook_off_arm) for n in a.hook_off]
    try:
        specs = expand(topo, cores, arms, seeds, a.repeats or plan["repeats"], c5=a.c5, hook_off=hook_off)
    except Refused as why:
        print(f"lab: {why}", file=sys.stderr)
        return 2
    if a.plan:
        for s in specs:
            print(json.dumps(s, sort_keys=True))
        return 0
    lab = checks.CheckedLab(a.topology, a.out, capture_cmd=a.capture_cmd.split() if a.capture_cmd else None, bst=a.bst)
    try:
        lab.execute(specs)
        print(lab.write())
    except Refused as why:
        print(f"lab: {why}", file=sys.stderr)
        return 2
    finally:
        lab.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
