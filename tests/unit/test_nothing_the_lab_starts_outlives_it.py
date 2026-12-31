"""UX-2275: nothing the lab starts outlives it - a seeded walk of faults over every boundary, as root and as uid 65534.

The lab runs in a subprocess (`RUNNER`, `lab.drive` as `main` runs it) whose `_step(name)` seam marks the cell's step
and holds it open while the test sends the fault: an unwind-set signal x1 to x3, 0.1 s apart, or SIGKILL. The capture
is `PLANTER`: double-forked, setsid, cleared-env orphans that ignore every catchable signal, one under `unshare -p -f`
as root. After a catchable signal: exit 128 + n and no cgroup, meter, orphan, control dir or lab.json temp of that
lab; after SIGKILL a second start (the same uid) removes them. The 65534 cells run the lab under setpriv inside a
subtree chowned to it. Not run here: acct (left off: track B's rows), a kernel before 5.14, a real D state (the v1
freezer stands in), the DTLTO route (no clang).
"""

import ast
import contextlib
import json
import os
import pathlib
import random
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import warnings

import descriptors
import pytest

from tools.vcpu import lab, runcg, topology

REPO = pathlib.Path(__file__).resolve().parents[2]
ROOT = os.geteuid() == 0
LAB_ROOT = [
    pytest.mark.lab_root,
    pytest.mark.skipif(not ROOT or not shutil.which("setpriv"), reason="not root: acct cells"),
]
FREEZER = "/sys/fs/cgroup/freezer"
NOBODY = 65534

PLANTER = r"""
import os, signal, subprocess, sys, time
out, count = os.environ["WALK_PIDS"], int(os.environ.get("WALK_ORPHANS", "3"))
with open("/proc/self/status") as handle:
    blk = [l.split()[1] for l in handle if l.startswith("SigBlk:")][0]
open(out + ".sigblk", "w").write(blk)
def note(pid):
    with open(out, "a") as handle:
        handle.write("%d\n" % pid)
for _ in range(count):
    if os.fork() == 0:
        os.setsid()
        if os.fork() == 0:
            for n in range(1, signal.NSIG):
                try:
                    signal.signal(n, signal.SIG_IGN)
                except (OSError, ValueError):
                    pass
            null = os.open("/dev/null", os.O_RDWR)
            for fd in (0, 1, 2):
                os.dup2(null, fd)
            note(os.getpid())
            os.execve("/bin/sleep", ["sleep", "600"], {})
        os._exit(0)
    os.wait()
if os.environ.get("WALK_NESTED"):
    nested = subprocess.Popen(["setsid", "unshare", "-p", "-f", "sleep", "600"], env={}, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    kids = ""
    for _ in range(200):
        with open("/proc/%d/task/%d/children" % (nested.pid, nested.pid)) as handle:
            kids = handle.read().split()
        if kids:
            break
        time.sleep(0.01)
    note(nested.pid)
    note(int(kids[0]))
open(out + ".done", "w").close()
time.sleep(float(os.environ.get("WALK_HOLD", "0")))
"""

RUNNER = r"""
import json, os, sys, time
a = json.load(open(sys.argv[1]))
sys.path.insert(0, a["repo"])
from tools.vcpu import lab, runcg
if a.get("own"):
    runcg.own = lambda: a["own"]
def note(**kw):
    cur = json.load(open(a["state"])) if os.path.exists(a["state"]) else {}
    cur.update(kw)
    json.dump(cur, open(a["state"] + ".t", "w"))
    os.replace(a["state"] + ".t", a["state"])
class Walk(lab.Lab):
    def _step(self, name):
        with open(a["state"] + ".steps", "a") as handle:
            handle.write(name + "\n")
        if name == "cg_made":
            note(cg=self.cg, ctl=self.ctl, lab=os.getpid())
        if name == "meter_registered":
            note(meters=[m.pid for m in self.meters.values()])
        if name == "capture_popen":
            note(control=self.driver.live.manifest["control"])
        if name == "populated_wait":
            time.sleep(0.005)
        if name == a.get("step"):
            open(a["state"] + ".reached", "a").close()
            time.sleep(a.get("hold", 0.6))
    def judge(self, s, meter, paths, run_id, ran):
        out = super().judge(s, meter, paths, run_id, ran)
        note(outlived=out["checks"]["C6"]["outlived"], unreaped=out["checks"]["C6"]["unreaped"])
        return out
if a.get("sample_hold"):
    real = lab.Sampler._sample
    def slow(self):
        real(self)
        open(a["state"] + ".sampling", "a").close()
        time.sleep(a["sample_hold"])
    lab.Sampler._sample = slow
def hush(self, *_):
    raise lab.Silent("planted")
if a.get("silent") == "mark":
    lab.Driver.mark = hush
elif a.get("silent"):
    lab.Driver.unheard = lambda self: lab.Silent("planted")
lb = Walk(a["topo"], a["out"], capture_cmd=[sys.executable, a["planter"]], quiet_wait=0, jitter=0.0, env=a["env"])
if a["mode"] == "start":
    lab.install_handlers()
    try:
        lb.start()
        note(swept=lb.swept)
    finally:
        lb.close()
    sys.exit(0)
lab.drive(lb, [a["spec"]])
"""

SPEC = {"kind": "normal", "n": 4, "arm": "off", "seed": 1, "repeat": 0, "cpus": None, "no_hook": False}
SPEC |= {"all_jobs": False, "route": "bst"}
STEPS = (
    "lock",
    "sweep",
    "cg_made",
    "meter_popen",
    "meter_registered",
    "manifest_wait",
    "capture_popen",
    "capture_exit",
    "procs_listed",
    "cg_kill",
    "populated_wait",
    "meter_stop",
    "write_tmp",
    "write_replace",
)


FINALLY = ("cg_kill", "populated_wait", "meter_stop", "write_tmp", "write_replace")  # A9: x3 inside a section


def alive(pid) -> bool:
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as handle:
            return handle.read().rpartition(")")[2].split()[0] != "Z"
    except OSError:
        return False


def wait_for(path, seconds=30.0) -> bool:
    end = time.monotonic() + seconds
    while not os.path.exists(path):
        if time.monotonic() > end:
            return False
        time.sleep(0.01)
    return True


class Rig:
    """One cell's files: the topology, OUT, the planter, the runner and its state, chowned to `uid` when given."""

    def __init__(self, base: pathlib.Path, uid=None, orphans=3, nested=False, hold=0.0, repo=REPO):
        self.base, self.uid, self.repo = base, uid, repo
        topo = topology.build({"family": "chain", "depth": 1, "units": "1", "unit_s": "0.2,0.0"}, 1, "unstaged")
        self.topo_dir = topology.write(topo, base / "topo")
        self.name = topo["name"]
        self.out, self.state = base / "out", str(base / "state.json")
        self.pids = str(base / "pids")
        (base / "planter.py").write_text(PLANTER)
        (base / "runner.py").write_text(RUNNER)
        self.env = {"WALK_PIDS": self.pids, "WALK_ORPHANS": str(orphans), "WALK_HOLD": str(hold)}
        if nested:
            self.env["WALK_NESTED"] = "1"

    def args(self, mode="run", **more) -> str:
        doc = {
            "repo": str(self.repo),
            "topo": str(self.topo_dir),
            "out": str(self.out),
            "state": self.state,
            "mode": mode,
        }
        doc |= {"planter": str(self.base / "planter.py"), "env": self.env, "spec": SPEC} | more
        path = self.base / f"args-{mode}-{os.urandom(3).hex()}.json"
        path.write_text(json.dumps(doc))
        self.chown()
        return str(path)

    def chown(self) -> None:
        if self.uid is None:
            return
        for root, dirs, files in os.walk(self.base):
            for name in [root, *(os.path.join(root, n) for n in dirs + files if n != ".lab.lock")]:
                with contextlib.suppress(FileNotFoundError):
                    os.lchown(name, self.uid, self.uid)

    def launch(self, args, join=None, **popen) -> subprocess.Popen:
        argv = [sys.executable, str(self.base / "runner.py"), args]
        env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(self.repo)}
        if self.uid is not None:
            argv = ["setpriv", f"--reuid={self.uid}", f"--regid={self.uid}", "--clear-groups", *argv]
            env |= {"HOME": str(self.base), "TMPDIR": str(self.base)}
        log = self.base / f"err-{os.urandom(3).hex()}.log"
        with open(log, "w", encoding="utf-8") as handle:  # a file, not a pipe: a SIGKILLed lab's meter keeps its fds
            popen = {"cwd": self.base, "env": env, "stdout": subprocess.DEVNULL, "stderr": handle} | popen
            proc = runcg.spawn(join, argv, **popen) if join else subprocess.Popen(argv, **popen)
        proc.log = log
        return proc

    def read(self) -> dict:
        return json.loads(pathlib.Path(self.state).read_text()) if os.path.exists(self.state) else {}

    def planted(self) -> list:
        return [int(p) for p in pathlib.Path(self.pids).read_text().split()] if os.path.exists(self.pids) else []

    def left(self) -> list:
        """What of this lab is still here: its cgroup, control dir, meters, orphans, lab.json temps."""
        st, out = self.read(), []
        out += [f"cgroup {st['cg']}"] * bool(st.get("cg") and os.path.exists(st["cg"]))
        out += [f"control dir {st['ctl']}"] * bool(st.get("ctl") and os.path.exists(st["ctl"]))
        out += [f"meter {p}" for p in st.get("meters", []) if alive(p)]
        out += [f"orphan {p}" for p in self.planted() if alive(p)]
        out += [str(p) for p in (self.out / self.name).glob("lab.json.*.tmp")]
        return out

    def kill_all(self) -> None:
        for pid in self.planted() + self.read().get("meters", []):
            if alive(pid):
                with contextlib.suppress(OSError):
                    os.kill(pid, signal.SIGKILL)
        st = self.read()
        if st.get("cg") and os.path.exists(st["cg"]):
            runcg.remove_tree(st["cg"], 5.0)
        if st.get("ctl"):
            shutil.rmtree(st["ctl"], ignore_errors=True)


def finish(proc, timeout=60.0) -> tuple:
    """(rc, stderr) of a runner, killed past `timeout`."""
    try:
        proc.wait(timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    return proc.returncode, proc.log.read_text(errors="replace")


def fault(proc, rig, sig, count, step) -> tuple:
    """The step reached (or the planter's orphans down, mid-capture), then `count` signals 0.1 s apart: (rc, stderr)."""
    marker = rig.pids + ".done" if step == "mid_capture" else rig.state + ".reached"
    reached = wait_for(marker)
    if reached:
        for _ in range(count):
            with contextlib.suppress(ProcessLookupError):
                os.kill(proc.pid, sig)
            time.sleep(0.1)
    _, err = finish(proc)
    assert reached, f"step {step} never reached: {err[-1500:]}"
    return proc.returncode, err


def heard(make) -> dict:
    """UX-3827: the first of three `make(attempt)` runs whose meter answered; one it was silent on has no manifest or checks."""
    said = []
    for attempt in range(3):
        run = make(attempt)
        if not {"mark", "meter"} & set(run["refused"]):
            return run
        said.append(run["why"])
        warnings.warn(f"lab attempt {attempt} refused: {run['why']}", stacklevel=2)
    raise AssertionError(f"the meter was silent on every attempt: {said}")


def cells() -> list:
    rng, out = random.Random(2275), []
    for i, step in enumerate((*STEPS, "mid_capture")):
        sig = signal.SIGQUIT if i % 3 == 0 else rng.choice(lab.UNWIND)
        out.append(
            pytest.param(
                step,
                int(sig),
                3 if step in FINALLY else rng.randint(1, 3),
                id=f"{step}-{signal.strsignal(sig).split()[0]}{int(sig)}",
            )
        )
        out.append(pytest.param(step, int(signal.SIGKILL), 1, id=f"{step}-SIGKILL"))
    return out


SILENT = pytest.mark.parametrize("silent", [0, pytest.param(1, marks=pytest.mark.filterwarnings("ignore:lab attempt"))])


@pytest.fixture
def tmp_path(memory_path):
    """`UX-4642`: on no disk. The lab's meter writes ten times a second in the loop that answers."""
    return memory_path


@pytest.fixture
def rig(tmp_path, lab_cgroup):
    made = []

    def make(base=tmp_path, **kw):
        base.mkdir(exist_ok=True)
        made.append(Rig(base, **kw))
        return made[-1]

    yield make
    for each in made:
        each.kill_all()


@pytest.mark.parametrize("step,sig,count", cells())
def test_a_fault_at_each_boundary_leaves_nothing_the_lab_started(rig, step, sig, count):
    """v4.5 Invariant, A2, A9, v4.4 F3, v4.6 2 and 4, A7: the fault lands at `step`; nothing of the lab is left."""
    r = rig(nested=ROOT, hold=30.0 if step == "mid_capture" else 0.0)
    proc = r.launch(r.args(step=step))
    rc, err = fault(proc, r, sig, count, step)
    st = r.read()
    if sig == signal.SIGKILL:
        assert rc == -signal.SIGKILL, err[-1500:]
        second = r.launch(r.args("start"))
        rc2, err2 = finish(second)
        assert rc2 == 0, err2[-1500:]
    else:
        assert rc == 128 + sig, (rc, err[-1500:])
    assert r.left() == [], (r.left(), err[-800:])
    if os.path.exists(r.pids + ".sigblk"):
        assert pathlib.Path(r.pids + ".sigblk").read_text() == "0000000000000000", "the capture inherited a mask"
    if st.get("control"):
        assert st["control"].startswith(st["ctl"] + "/"), "the meter's socket is outside the lab's control dir"


@pytest.mark.filterwarnings("ignore:lab attempt")
@pytest.mark.parametrize("silent", ["", "drop", "mark"])
def test_a_capture_planting_300_orphans_and_a_nested_one_names_each_in_outlived_and_none_lives(rig, tmp_path, silent):
    """A4, v4.4 F1: every orphan is a member by birth; C6 names them, cgroup.kill takes them, populated 0, rmdir."""
    rigs = []

    def make(attempt):
        rigs.append(rig(base=tmp_path / str(attempt), orphans=300, nested=ROOT))
        r = rigs[-1]
        proc = r.launch(r.args(silent=silent if attempt == 0 else ""))
        _, err = finish(proc, 120)
        assert proc.returncode == 0, err[-1500:]
        run = json.loads((r.out / r.name / "lab.json").read_text())["runs"][0]
        started = 0 if run["refused"] == ["mark"] else 300 + 2 * ROOT  # a refused mark starts no build
        assert len(r.planted()) == started and r.left() == [], run
        return run

    heard(make)
    st, planted = rigs[-1].read(), rigs[-1].planted()
    assert sorted(o["pid"] for o in st["outlived"]) == sorted(planted), "an orphan was born outside the run's cgroup"
    assert st["unreaped"] == [] and len(rigs) > bool(silent)


def test_a_term_while_the_sampler_holds_its_section_exits_143(rig):
    """P9-4: the handler defers on the Sampler's depth; the re-raise lands on the main thread."""
    r = rig(hold=20.0)
    proc = r.launch(r.args(sample_hold=0.5))
    assert wait_for(r.state + ".sampling"), proc.log.read_text()[-800:]
    began = time.monotonic()
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    assert proc.returncode == 143 and time.monotonic() - began < 10, proc.returncode
    assert r.left() == []


def test_alrm_vtalrm_and_prof_are_not_unwound_and_a_handler_already_set_is_left_alone():
    """P9-5: pytest-timeout's SIGALRM stays its own."""
    assert not {signal.SIGALRM, signal.SIGVTALRM, signal.SIGPROF} & set(lab.UNWIND)
    assert {signal.SIGQUIT, signal.SIGTERM, signal.SIGXCPU, signal.SIGRTMIN, signal.SIGRTMAX} <= set(lab.UNWIND)
    mine = signal.signal(signal.SIGUSR1, lambda *_: None)
    try:
        saved = lab.install_handlers()
        assert signal.SIGUSR1 not in saved and signal.getsignal(signal.SIGALRM) is not lab._unwind
        lab.restore_handlers(saved)
    finally:
        signal.signal(signal.SIGUSR1, mine)


def test_a_nested_section_keeps_a_signal_deferred_until_the_outermost_ends():
    """v4.6 4: a depth counter, not a bool: the inner section's exit does not raise."""
    saved, done = lab.install_handlers(), []
    try:
        with pytest.raises(SystemExit) as raised, lab.critical():
            os.kill(os.getpid(), signal.SIGTERM)
            with lab.critical():
                done.append("inner")
            done.append("after inner")
        assert raised.value.code == 143 and done == ["inner", "after inner"]
    finally:
        lab.restore_handlers(saved)
        lab.unwound()


@pytest.fixture
def scope(lab_cgroup):
    """A private parent no other lab's sweep reads (it sweeps only its own cgroup's bga-lab-* children)."""
    path = os.path.join(lab_cgroup, "bga-walk-" + os.urandom(4).hex())
    os.mkdir(path)
    yield path
    for entry in os.listdir(path):
        if os.path.isdir(os.path.join(path, entry)):
            runcg.remove_tree(os.path.join(path, entry), 5.0)
    os.rmdir(path)


def dead_owner() -> tuple:
    gone = subprocess.Popen([sys.executable, "-c", "pass"])
    ident = (runcg.identity()[0], gone.pid, runcg._start(gone.pid))
    gone.wait()
    return ident


def stale(parent, ident=None, members=("meter", "run-0")) -> tuple:
    """A dead lab's cgroup with a sleeper in each child: (path, [pids])."""
    path = os.path.join(parent, runcg.name(ident or dead_owner()))
    os.mkdir(path)
    pids = []
    for child in members:
        os.mkdir(os.path.join(path, child))
        pids.append(runcg.spawn(os.path.join(path, child), ["sleep", "600"]).pid)
    return path, pids


def test_two_sweepers_on_one_dead_lab_neither_raises_and_it_is_gone(scope):
    """v4.6 3: 50 seeds, two sweeps released together; the parent's flock and ENOENT/ENODEV as `already swept`."""
    code = (
        "import sys; sys.path.insert(0, sys.argv[1])\nfrom tools.vcpu import runcg\n"
        "sys.stdin.read(1)\nprint(runcg.sweep(sys.argv[2], runcg.identity(), only=sys.argv[3]))\n"
    )
    for _ in range(50):
        path, pids = stale(scope)
        both = [
            subprocess.Popen(
                [sys.executable, "-c", code, str(REPO), scope, os.path.basename(path)],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )  # fmt: skip
            for _ in range(2)
        ]
        for proc in both:
            proc.stdin.write("g")
            proc.stdin.flush()
        results = [proc.communicate(timeout=30) for proc in both]
        assert [p.returncode for p in both] == [0, 0], [e[-600:] for _, e in results]
        verdicts = {v for out, _ in results for _, v in ast.literal_eval(out.strip())}
        assert verdicts <= {"removed", "already swept"}, verdicts  # a concurrent sweep is never `left`
        assert not os.path.exists(path) and not [p for p in pids if alive(p)]


def test_a_scope_named_for_another_pid_namespace_is_left_and_reported(scope):
    """L2: its owner cannot be judged from here."""
    ident = runcg.identity()
    path = os.path.join(scope, runcg.name((ident[0] + 1, 1, 1)))
    os.mkdir(path)
    try:
        got = dict(runcg.sweep(scope, ident, only=os.path.basename(path)))
        assert got == {os.path.basename(path): "left: other pid namespace"} and os.path.isdir(path)
    finally:
        os.rmdir(path)


def freeze(pids):
    """A v1 freezer cgroup holding `pids` frozen: the D-state stand-in (cgroup.kill's SIGKILL waits for the thaw)."""
    path = os.path.join(FREEZER, "bga-walk-" + os.urandom(4).hex())
    os.mkdir(path)
    for pid in pids:
        pathlib.Path(path, "tasks").write_text(str(pid))
    pathlib.Path(path, "freezer.state").write_text("FROZEN")
    return path


def thaw(path) -> None:
    pathlib.Path(path, "freezer.state").write_text("THAWED")
    end = time.monotonic() + 5
    while pathlib.Path(path, "tasks").read_text().split() and time.monotonic() < end:
        time.sleep(0.02)
    os.rmdir(path)


@pytest.mark.lab_root
@pytest.mark.skipif(not ROOT or not os.path.isdir(FREEZER), reason="not root: acct cells")
def test_a_frozen_stale_member_is_reported_stuck_within_a_second_and_the_sweep_goes_on(scope):
    """v4.6 L1: 1 s per stale dir, never REAP_S; the next sweep removes it once it can die."""
    path, pids = stale(scope, members=("run-0",))
    frozen = freeze(pids)
    try:
        began = time.monotonic()
        got = dict(runcg.sweep(scope, runcg.identity(), only=os.path.basename(path)))
        took = time.monotonic() - began
        assert got[os.path.basename(path)].startswith("stuck") and took < 2.0, (got, took)
    finally:
        thaw(frozen)
    assert dict(runcg.sweep(scope, runcg.identity(), only=os.path.basename(path))) == {
        os.path.basename(path): "removed"
    }


def hush(monkeypatch, times) -> None:
    """The meter silent at the end of the first `times` captures: the run is refused as `meter`."""
    said, real = [], lab.Driver.unheard

    def unheard(self):
        said.append(1)
        return lab.Silent("planted") if len(said) <= times else real(self)

    monkeypatch.setattr(lab.Driver, "unheard", unheard)


def stuck(base) -> tuple:
    """(the run whose orphan is frozen, the next run or None when the meter was silent on the first)."""
    base.mkdir()
    r = Rig(base, orphans=1)
    frozen = []

    class Stuck(lab.Lab):
        def _step(self, name):
            if name == "procs_listed":
                frozen.append(freeze(r.planted()))

    lb = Stuck(r.topo_dir, r.out, capture_cmd=[sys.executable, str(base / "planter.py")], quiet_wait=0, env=r.env)
    old, lab.REAP_S = lab.REAP_S, 1.0
    try:
        lb.start()
        meter = lab.Meter(base / "m", lb.topo_json, 4, cgroup=os.path.join(lb.cg, "meter"), control_dir=lb.ctl)
        lb.meters["m"] = meter
        (base / "a").mkdir()
        (base / "b").mkdir()
        first, again = lb.run_one(SPEC, meter=meter, run_dir=base / "a"), None
        if "checks" in first:
            assert first["checks"]["C6"]["unreaped"] == r.planted() and len(lb.kept) == 1 and os.path.isdir(lb.kept[0])
            again = lb.run_one(SPEC, meter=meter, run_dir=base / "b")
    finally:
        lab.REAP_S = old
        for path in frozen:
            thaw(path)
        lb.close()
    assert not [p for p in r.planted() if alive(p)]
    return first, again


@pytest.mark.lab_root
@pytest.mark.skipif(not ROOT or not os.path.isdir(FREEZER), reason="not root: acct cells")
@pytest.mark.filterwarnings("ignore:lab attempt")
def test_a_member_stuck_past_reap_s_is_unreaped_the_next_mark_refuses_and_its_cgroup_is_kept(
    tmp_path, lab_cgroup, monkeypatch
):
    """A5: the frozen orphan stays `populated 1` past REAP_S; nothing hangs. One cell, its first capture silent: the root
    step allows two freezer skips."""
    hush(monkeypatch, 1)
    made = []
    heard(lambda n: made.append(stuck(tmp_path / str(n))) or made[-1][0])
    again = made[-1][1]
    assert len(made) > 1 and again["refused"] == ["mark"] and "kept live members" in again["why"]


@SILENT
def test_a_stale_manifest_from_another_pid_is_never_read_and_a_second_lab_on_the_out_is_busy(
    tmp_path, lab_cgroup, monkeypatch, silent
):
    """v4.4 F2: a manifest is the Popen pid's with a new nonce; a held OUT refuses before any meter. UX-3827: read off the
    meter, whose manifest is there whether or not it answered the run."""
    hush(monkeypatch, silent)
    r = Rig(tmp_path, orphans=0)
    planted, meters = [], []

    class Planting(lab.Lab):
        def _step(self, name):
            if name == "meter_popen":
                directory = self.root / "meters" / f"n4-s1-c{self.c0}"
                directory.mkdir(parents=True, exist_ok=True)
                stale = {"pid": 1, "nonce": "0" * 32, "control": "/nonexistent/c.sock", "t_cap": 1}
                (directory / "manifest.json").write_text(json.dumps(stale | {"cores": 4, "real_cpus": 1}))
                planted.append(directory)
            if name == "meter_registered":
                meters.extend(self.meters.values())

    lb = Planting(
        r.topo_dir, r.out, capture_cmd=[sys.executable, str(tmp_path / "planter.py")], quiet_wait=0, env=r.env
    )
    other = lab.Lab(r.topo_dir, r.out, quiet_wait=0)
    try:
        lb.start()
        with pytest.raises(lab.Busy):
            other.execute([SPEC])
        lb.execute([SPEC])
    finally:
        other.close()
        lb.close()
    read = [(m.manifest["pid"] == m.pid, m.manifest["t_cap"]) for m in meters]
    assert planted and read == [(True, lb.c0)], f"the stale manifest was read: {read}"
    assert len(lb.runs) == 1 and ("meter" in lb.runs[0]["refused"]) >= bool(silent), lb.runs


def test_a_second_lab_on_the_out_is_busy_until_the_first_has_written_lab_json_and_its_run_dir_stands(
    tmp_path, lab_cgroup
):
    """Pass 6 #3 (race.py): teardown dropped the OUT lock before `write`, and a rerun deleted the live run dir."""
    r = Rig(tmp_path, orphans=0)
    first = lab.Lab(
        r.topo_dir, r.out, capture_cmd=[sys.executable, str(tmp_path / "planter.py")], quiet_wait=0, env=r.env
    )
    second = lab.Lab(r.topo_dir, r.out, quiet_wait=0)
    run_dir = first.root / "runs" / first.run_id(SPEC)
    try:
        first.execute([SPEC])
        (run_dir / "OWNED").write_text("first")
        with pytest.raises(lab.Busy):
            second.execute([SPEC])
        assert (run_dir / "OWNED").is_file(), "a second lab removed a live lab's run dir"
        first.write()
    finally:
        first.close()
    try:
        second.start()
    finally:
        second.close()
    assert (first.root / "lab.json").is_file()


def test_lab_json_is_the_old_whole_under_a_short_fsize_and_a_dead_labs_temp_goes_at_start(tmp_path, lab_cgroup):
    """v4.4 F7, v4.5 L3: write_json in one section; RLIMIT_FSIZE below the new size raises, the old bytes stand."""
    path = tmp_path / "lab.json"
    lab.write_json(path, {"runs": []})
    before = path.read_bytes()
    code = (
        "import resource, sys; sys.path.insert(0, sys.argv[1])\nfrom tools.vcpu import lab\n"
        f"resource.setrlimit(resource.RLIMIT_FSIZE, ({len(before)}, {len(before)}))\n"
        "lab.write_json(sys.argv[2], {'runs': ['x' * 4096]})\n"
    )
    done = subprocess.run([sys.executable, "-c", code, str(REPO), str(path)], capture_output=True, text=True)
    assert done.returncode != 0 and "File too large" in done.stderr, done.stderr[-600:]
    assert path.read_bytes() == before and sorted(p.name for p in tmp_path.iterdir()) == ["lab.json"]
    (tmp_path / "r").mkdir()
    r = Rig(tmp_path / "r", orphans=0)
    root = r.out / r.name
    root.mkdir(parents=True)
    (root / "lab.json.dead1234.tmp").write_text("{")
    lb = lab.Lab(r.topo_dir, r.out, quiet_wait=0)
    try:
        lb.start()
    finally:
        lb.close()
    assert not list(root.glob("lab.json.*.tmp")) and resource.getrlimit(resource.RLIMIT_FSIZE)[0] != len(before)


@pytest.mark.lab_root
@pytest.mark.skipif(not ROOT or not shutil.which("unshare"), reason="not root: acct cells")
def test_a_payload_in_a_nested_pid_namespace_is_charged_under_its_inner_pid(tmp_path):
    """A3/A8: the meter records the peer's NSpid, host first; free_runs matches the hook's (inner) pid to its last."""
    topo = topology.build({"family": "chain", "depth": 1, "units": "1", "unit_s": "0.1,0.0"}, 1, "unstaged")
    meter = lab.Meter(tmp_path / "m", topology.write(topo, tmp_path / "t") / "bga-topology.json", 4)
    listen = tempfile.mkdtemp(prefix="bw-", dir="/tmp")
    try:
        assert meter.control(f"listen {listen} {meter.manifest['nonce']}").startswith("ok ")
        client = (
            "import os, socket, sys\ns = socket.socket(socket.AF_UNIX)\ns.connect(sys.argv[1])\n"
            "s.sendall(b'charge cc1 chain-00.bst probe 1 0\\n')\nprint(os.getpid(), s.recv(256).decode().strip())\n"
        )
        done = subprocess.run(
            ["unshare", "-p", "-f", sys.executable, "-c", client, os.path.join(listen, "vcpu.sock")],
            capture_output=True, text=True, timeout=60,
        )  # fmt: skip
        assert done.stdout.startswith("1 done"), done.stderr[-600:]
        meter.control("stop")
    finally:
        meter.stop()
        shutil.rmtree(listen, ignore_errors=True)
    charges = [r for r in lab.read_jsonl(meter.records) if r.get("row") == "charge"]
    assert len(charges) == 1 and len(charges[0]["peer_nspid"]) == 2 and charges[0]["peer_nspid"][-1] == 1
    assert charges[0]["peer_nspid"][0] == charges[0]["peer_pid"]
    trace = [{"event": "START", "pid": 1, "tool": "cc1"}]
    assert lab.free_runs(trace, charges) == []


# --- as uid 65534 -----------------------------------------------------------------------------------------------


STAGED = (
    "tools",
    "bga",
    "pyproject.toml",
    "tests/conftest.py",
    "tests/descriptors.py",
    "tests/tiers.py",
    "tests/token_fault.py",
)
STAGED += ("tests/dom_shim.mjs", "tests/unit/__init__.py", f"tests/unit/{pathlib.Path(__file__).name}")


@pytest.fixture(scope="module")
def staged():
    """What a 65534 process imports, in a 0755 dir: a runner's checkout under /home/runner is 0700 to it."""
    top = pathlib.Path(tempfile.mkdtemp(prefix="bw-repo-", dir="/tmp"))
    for rel in STAGED:
        src, dst = REPO / rel, top / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.so", "*.o"))
        else:
            shutil.copy2(src, dst)
    for root, _, files in os.walk(top):
        os.chmod(root, 0o755)
        for name in files:
            os.chmod(os.path.join(root, name), 0o644)
    yield top
    shutil.rmtree(top, ignore_errors=True)


@pytest.fixture
def nobody(lab_cgroup, staged):
    """A subtree chowned to 65534 (the delegation CI's wrapper makes), a short base dir it owns, the staged tree."""
    sub = os.path.join(lab_cgroup, "bga-walk-" + os.urandom(4).hex())
    os.mkdir(sub)
    for name in [sub, *(os.path.join(sub, f) for f in os.listdir(sub))]:
        os.chown(name, NOBODY, NOBODY)
    base = pathlib.Path(tempfile.mkdtemp(prefix="bw-", dir=descriptors.in_memory() or "/tmp"))
    os.chmod(base, 0o755)
    rigs = []
    yield sub, base, rigs, staged
    for each in rigs:
        each.kill_all()
    for entry in os.listdir(sub):
        if os.path.isdir(os.path.join(sub, entry)):
            runcg.remove_tree(os.path.join(sub, entry), 5.0)
    runcg.remove(sub, 5.0)
    shutil.rmtree(base, ignore_errors=True)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGKILL], ids=["TERM", "KILL"])
@LAB_ROOT[0]
@LAB_ROOT[1]
def test_as_65534_in_a_delegated_subtree_a_fault_leaves_nothing_and_a_root_0444_lock_is_taken(nobody, sig):
    """The non-root cell; v4.4 F5: the OUT lock opens O_RDONLY, so a 0444 file of another uid locks."""
    sub, base, rigs, repo = nobody
    r = Rig(base, uid=NOBODY, repo=repo)
    rigs.append(r)
    lock = r.out / r.name / ".lab.lock"
    lock.parent.mkdir(parents=True)
    lock.touch(0o444)
    lock.chmod(0o444)
    args = r.args(step="procs_listed")
    os.lchown(lock, 0, 0)
    proc = r.launch(args, join=sub)
    rc, err = fault(proc, r, sig, 1, "procs_listed")
    assert r.read().get("cg", "").startswith(sub + "/"), err[-1500:]
    if sig == signal.SIGKILL:
        assert rc == -signal.SIGKILL
        second = r.launch(r.args("start"), join=sub)
        rc2, err2 = finish(second)
        assert rc2 == 0, err2[-1500:]
    else:
        assert rc == 128 + sig, err[-1500:]
    assert r.left() == [] and lock.stat().st_uid == 0


@LAB_ROOT[0]
@LAB_ROOT[1]
def test_as_65534_with_no_delegation_the_lab_refuses_before_any_meter_naming_the_errno(nobody):
    """delegation: mkdir in its own (root's) cgroup is EACCES; the refusal names the step and the errno."""
    _, base, _, repo = nobody
    r = Rig(base, uid=NOBODY, repo=repo)
    proc = r.launch(r.args("start"))
    _, err = finish(proc)
    assert proc.returncode != 0 and "cgroup probe: mkdir" in err and "[Errno 13]" in err, err[-800:]
    assert not (r.out / r.name / "meters").exists()


@LAB_ROOT[0]
@LAB_ROOT[1]
def test_as_65534_outside_its_chowned_subtree_the_probe_refuses_the_join(nobody):
    """v4.6 1, pass 8's case B: mkdir works, the join is EACCES by the common-ancestor rule."""
    sub, base, _, repo = nobody
    r = Rig(base, uid=NOBODY, repo=repo)
    proc = r.launch(r.args("start", own=sub))
    _, err = finish(proc)
    assert proc.returncode != 0 and "cgroup probe: join" in err, err[-800:]
    assert [d for d in os.listdir(sub) if d.startswith("bga-lab-")] == []


@LAB_ROOT[0]
@LAB_ROOT[1]
def test_a_read_only_cgroup_mount_refuses_at_mkdir(tmp_path, lab_cgroup):
    """delegation: EROFS refuses like EACCES (any errno, named)."""
    r = Rig(tmp_path)
    remount = f"mount -o remount,bind,ro {runcg.mount()} && exec \"$@\""
    argv = ["unshare", "-m", "sh", "-c", remount, "sh", sys.executable, str(tmp_path / "runner.py"), r.args("start")]
    done = subprocess.run(argv, capture_output=True, text=True, timeout=60, env={**os.environ, "PYTHONPATH": str(REPO)})
    assert done.returncode != 0 and "cgroup probe: mkdir" in done.stderr and "[Errno 30]" in done.stderr, done.stderr[
        -800:
    ]


@LAB_ROOT[0]
@LAB_ROOT[1]
def test_a_root_leftover_swept_as_65534_is_reported_by_name_and_sweep_path_removes_it_as_root(nobody):
    """v4.6 7: a leftover the sweep cannot remove is named, never dropped; `lab.py --sweep PATH` takes it."""
    sub, base, _, repo = nobody
    path, pids = stale(sub, members=("run-0",))
    r = Rig(base, uid=NOBODY, orphans=0, repo=repo)
    proc = r.launch(r.args("start"), join=sub)
    _, err = finish(proc)
    assert proc.returncode == 0, err[-800:]
    assert [os.path.basename(path), "left: owned by uid 0"] in r.read()["swept"]
    assert os.path.isdir(path) and all(alive(p) for p in pids)
    done = subprocess.run(
        [sys.executable, "-m", "tools.vcpu.lab", "--sweep", path], cwd=REPO, capture_output=True, text=True, timeout=60
    )
    assert f"{os.path.basename(path)}: removed" in done.stdout, done.stderr[-600:]
    assert not os.path.exists(path) and not [p for p in pids if alive(p)]


@LAB_ROOT[0]
@LAB_ROOT[1]
def test_under_bga_expect_dev_a_host_without_delegation_fails_the_lab_cell_instead_of_skipping(nobody):
    """v4.6 1, v4.7 P9-1: the delegation reason fails under BGA_EXPECT_DEV; without it, it skips by its name."""
    _, base, _, repo = nobody
    os.chown(base, NOBODY, NOBODY)
    cell = f"{repo / 'tests' / 'unit' / pathlib.Path(__file__).name}::test_the_lab_cgroup_fixture_answers_here"
    argv = ["setpriv", f"--reuid={NOBODY}", f"--regid={NOBODY}", "--clear-groups", sys.executable, "-m", "pytest"]
    argv += ["-p", "no:cacheprovider", "-p", "no:xdist", "-q", "-rs", cell]
    env = {
        **os.environ,
        "HOME": str(base),
        "TMPDIR": str(base),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(repo),
    }
    env.pop("BGA_EXPECT_DEV", None)
    skipped = subprocess.run(argv, cwd=repo, env=env, capture_output=True, text=True, timeout=300)
    assert "1 skipped" in skipped.stdout and "no delegated cgroup2 with cgroup.kill here" in skipped.stdout
    failed = subprocess.run(
        argv, cwd=repo, env=env | {"BGA_EXPECT_DEV": "1"}, capture_output=True, text=True, timeout=300
    )
    assert failed.returncode != 0 and "skipped" not in failed.stdout, failed.stdout[-800:]
    assert "BGA_EXPECT_DEV says the lab runs here" in failed.stdout, failed.stdout[-800:]


def test_the_lab_cgroup_fixture_answers_here(lab_cgroup):
    assert os.path.isdir(lab_cgroup) and runcg.present(lab_cgroup, ("cgroup.procs",)) == []


def test_the_lab_root_step_passes_bga_expect_dev_through_sudos_env_reset():
    """Pass 10: `sudo -n env ...` resets the environment, so BGA_EXPECT_DEV reaches pytest only by name."""
    import yaml

    jobs = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())["jobs"]
    step = next(s for j in jobs.values() for s in j.get("steps", []) if s.get("name") == "Lab root cells")
    after_env = step["run"].split("sudo -n env ", 1)[1].split(" python ", 1)[0].split()
    assert 'BGA_EXPECT_DEV="$BGA_EXPECT_DEV"' in after_env, step["run"]


def test_no_mark_sits_on_a_helper():
    """UX-3827: pytest reads a mark off a test only; `lab_root` left on a helper sent a root cell to every `make test`."""
    helpers = [f for f in ast.parse(pathlib.Path(__file__).read_text()).body if isinstance(f, ast.FunctionDef)]
    helpers = {f.name: [ast.unparse(d) for d in f.decorator_list] for f in helpers if not f.name.startswith("test_")}
    assert {n: d for n, d in helpers.items() if any(not each.startswith("pytest.fixture") for each in d)} == {}


def test_a_lab_root_run_fails_on_a_skip_past_the_two_freezer_cells():
    """Pass 10: a read-only cgroup2 gave the root step `2 passed, 9 skipped` and rc 0."""
    import conftest

    assert conftest.lab_root_complaints({"not root: acct cells": 2}) == []
    assert conftest.lab_root_complaints({conftest.LAB_NO_CGROUP: 9})
    assert conftest.lab_root_complaints({"not root: acct cells": 3})


def test_under_bga_expect_dev_a_lab_root_census_counts_a_skip_from_inside_a_test_body():
    """Pass 6 #2: the census read setup skips only, so `usable()` and `tmpfs()` skipping in the body passed rc 0."""
    import collections

    import conftest

    class Report:
        skipped, longrepr = True, ("f", 1, "Skipped: acct(2) unavailable here")

        def __init__(self, when):
            self.when = when

    setup, body = collections.Counter(), collections.Counter()
    conftest.tally(Report("call"), setup, body)
    assert body == {"acct(2) unavailable here": 1} and not setup


def test_a_lab_root_census_counts_a_body_skip_whatever_the_environment_says(monkeypatch):
    """Pass 7: body skips counted only under BGA_EXPECT_DEV, so the same run was green without it."""
    import collections

    import conftest

    monkeypatch.delenv("BGA_EXPECT_DEV", raising=False)
    monkeypatch.setattr(conftest, "_SKIPS", collections.Counter({"setup reason": 1}))
    monkeypatch.setattr(conftest, "_BODY_SKIPS", collections.Counter({"acct(2) unavailable here": 2}))
    census = conftest.lab_root_census()
    assert census == {"setup reason": 1, "acct(2) unavailable here": 2}
    assert conftest.lab_root_complaints(census)


COST_CELLS = "tests/unit/test_the_tool_cost_table_reads_only_real_tools.py::"
ENOSYS = "from tools.vcpu import costs\ncosts._acct = lambda path: 'Function not implemented'\n"


@LAB_ROOT[0]
@LAB_ROOT[1]
@pytest.mark.parametrize(
    "break_it, cell",
    [
        ("enosys", "TestARealKernelStaysOff::test_a_foreign_accton_is_taken_over_and_accounting_is_off_after_the_run"),
        ("mount", "TestARealSuspensionIsSeenByTheSentinel"),
    ],
)
def test_a_lab_root_step_whose_cells_skip_in_their_body_fails(tmp_path, break_it, cell):
    """Pass 6 #2, measured: acct forced to ENOSYS gave `13 passed, 9 skipped` rc 0; a failing `mount`, 3 skipped rc 0."""
    (tmp_path / "enosys_plugin.py").write_text(ENOSYS if break_it == "enosys" else "")
    (tmp_path / "mount").write_text("#!/bin/sh\necho refused >&2\nexit 32\n")
    (tmp_path / "mount").chmod(0o755)
    env = {**os.environ, "BGA_EXPECT_DEV": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    env |= {"PYTHONPATH": os.pathsep.join([str(tmp_path), str(REPO)]), "PATH": f"{tmp_path}:{os.environ['PATH']}"}
    argv = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-p", "no:xdist", "-p", "enosys_plugin"]
    argv += ["-q", "-rs", "-m", "lab_root", COST_CELLS + cell]
    done = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, text=True, timeout=280)
    assert " skipped" in done.stdout, done.stdout[-800:]
    assert done.returncode != 0 and "skip census" in done.stdout, done.stdout[-800:]
