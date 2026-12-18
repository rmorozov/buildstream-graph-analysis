"""UX-2275: the lab reaps every run, refuses a lagging or saturated harness, and sees what affinity moves.

The meter is the real `tools/vcpu/accountant.py`, the payload the real `payload.c` under the host gcc, the
capture the real `bga.cli` and tracer (its compile and bwrap steps stubbed, as UX-2273's guard stubs them).
No bst is in the container: a stub `bst` runs the steps a plan file names (the host gcc through the payload,
planted tools, an orphan) and writes the hook's START and END lines. What this cannot run: a real bst, the
hook, `acct(2)`, a writable cpuset, the DTLTO route.
"""

import contextlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import time
import types

import pytest

from bga.correlate import safe_builder_cap
from tools.vcpu import lab, stage, topology

REPO = pathlib.Path(__file__).resolve().parents[2]
HAVE_GCC = shutil.which("gcc") is not None and shutil.which("as") is not None
C0 = len(os.sched_getaffinity(0))
NEEDS = pytest.mark.skipif(not HAVE_GCC, reason="no host gcc to build the payload and the planted tools")

CAPTURE = f"""
import os, sys
sys.path.insert(0, {str(REPO)!r})
from bga import cli
from tools import bst_native_build_tracer as tracer
for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
    setattr(tracer, name, lambda *a, **k: None)
tracer.install_bwrap_shim = lambda directory: "/usr/bin/bwrap"
tracer.native_prebuilt.find = lambda name: None
open(sys.argv[0] + ".ran", "a").write(" ".join(sys.argv[1:]) + "\\n")
code = cli.main(sys.argv[1:])
sys.exit(int(os.environ.get("STUB_CAPTURE_EXIT", code)))
"""

BST = """#!{python}
import json, os, subprocess, sys, time
if sys.argv[1] == "show":
    sys.stdout.write("all.bst\\x1fmake\\x1f\\x1f\\x1f\\x1f\\x1e")
    sys.exit(0)
bind = os.environ["BST_TRACE_BIND_SRC"]
open(os.environ["STUB_ENV"], "w").write(json.dumps(dict(os.environ)))
steps = json.load(open(os.environ["STUB_STEPS"]))
trace = open(os.path.join(bind, "trace.log"), "a")
def say(event, pid, element, argv, extra=""):
    trace.write(f"{{event}} pid={{pid}} ppid=1 ts={{time.monotonic():.9f}} element={{element}}{{extra}} cmd={{argv[0]}}\\n")
    trace.flush()
short = "/tmp/bgalab-%d" % os.getpid()
os.symlink(bind, short)
procs = []
for step in steps:
    env = dict(os.environ, BST_TRACE_ELEMENT=step["element"], BGA_VCPU_SOCK=os.path.join(short, "model", "vcpu.sock"))
    proc = subprocess.Popen(step["argv"], cwd=step.get("cwd"), env=env)
    say("START", proc.pid, step["element"], step["argv"])
    procs.append((proc, step))
    if step.get("wait", True):
        proc.wait()
for proc, step in procs:
    proc.wait()
    say("END", proc.pid, step["element"], step["argv"], " utime=0.0 stime=0.0")
os.unlink(short)
sys.exit(int(os.environ.get("STUB_EXIT", "0")))
"""

ORPHAN = (
    "import os, signal, sys, time\n"
    "if os.fork() == 0:\n"
    "    os.setsid()\n"
    "    for sig in (signal.SIGTERM, signal.SIGHUP):\n        signal.signal(sig, signal.SIG_IGN)\n"
    "    [os.dup2(os.open('/dev/null', os.O_RDWR), fd) for fd in (0, 1, 2)]\n"
    "    open(os.environ['BGA_TEST_ORPHANS'], 'a').write('%d\\n' % os.getpid())\n"
    "    time.sleep(600)\n"
)
ORPHAN_PAIR = (
    "import os, signal, time\n"
    "def note():\n    open(os.environ['BGA_TEST_ORPHANS'], 'a').write('%d\\n' % os.getpid())\n"
    "if os.fork() == 0:\n"
    "    for sig in (signal.SIGTERM, signal.SIGHUP):\n        signal.signal(sig, signal.SIG_IGN)\n"
    "    note()\n"
    "    if os.fork() == 0:\n        note()\n        time.sleep(600)\n"
    "    time.sleep(600)\n"
)
SLEEPER = (
    "import json, os, sys, time\n"
    "pp = os.getppid()\n"
    "gp = int(open('/proc/%d/stat' % pp).read().rsplit(')', 1)[1].split()[1])\n"
    "json.dump({'sleeper': os.getpid(), 'bst': pp, 'capture': gp}, open(sys.argv[1], 'w'))\n"
    "time.sleep(300)\n"
)
PLANTED = r"""
#define _GNU_SOURCE
#include <sched.h>
#include <stdlib.h>
#include <unistd.h>
#include <sys/wait.h>
int main(void) {
#ifdef ONLINE
    int n = (int)sysconf(_SC_NPROCESSORS_ONLN);
#else
    cpu_set_t set;
    sched_getaffinity(0, sizeof set, &set);
    int n = CPU_COUNT(&set);
#endif
    for (int i = 0; i < n; i++)
        if (!fork()) { usleep(900000); _exit(0); }
    while (wait(NULL) > 0) {}
    return 0;
}
"""


@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    """The payload under -B with the host gcc's own helpers behind it, and the two planted tools."""
    if not HAVE_GCC:
        pytest.skip("no host gcc")
    root = tmp_path_factory.mktemp("lab-tools")
    real = root / "real"
    real.mkdir()
    for name in ("cc1", "cc1plus", "collect2", "lto1"):
        helper = subprocess.run(["gcc", f"-print-prog-name={name}"], capture_output=True, text=True).stdout.strip()
        (real / f"{name}-real").symlink_to(helper)
    (real / "as-real").symlink_to(shutil.which("as"))
    payload = stage.build_payload(str(root / "payload"), str(real))
    b = root / "b"
    b.mkdir()
    for name in ("cc1", "cc1plus", "as", "collect2", "lto1"):
        shutil.copy2(payload, b / name)
    (root / "planted.c").write_text(PLANTED)
    subprocess.run(["gcc", "-O1", "-o", str(root / "affine-tool"), str(root / "planted.c")], check=True)
    subprocess.run(["gcc", "-O1", "-DONLINE", "-o", str(root / "online-tool"), str(root / "planted.c")], check=True)
    return types.SimpleNamespace(b=b, affine=str(root / "affine-tool"), online=str(root / "online-tool"))


@pytest.fixture
def idle_host_not_needed(monkeypatch):
    """These cases read a verdict other than the timing bounds: a noisy neighbour must not refuse them."""
    monkeypatch.setattr(lab, "BOUNDS", {k: (v if k == "drift_share" else v * 1000) for k, v in lab.BOUNDS.items()})


@pytest.fixture
def topo_dir(tmp_path):
    """A one-unit chain topology: cc1 declared 2 s, builders 6 (not c), max-jobs N."""
    topo = topology.build(
        {"family": "chain", "depth": 1, "units": "1", "unit_s": "2.0,0.0", "builders": 6, "max_jobs": "N"},
        1,
        "unstaged",
    )
    return topology.write(topo, tmp_path / "topo")


@pytest.fixture(autouse=True)
def orphans(tmp_path, monkeypatch):
    """Where a planted orphan writes its pid: a failing test must not leave a 600 s sleeper behind."""
    path = tmp_path / "orphans.txt"
    monkeypatch.setenv("BGA_TEST_ORPHANS", str(path))
    yield path
    for pid in path.read_text().split() if path.exists() else []:
        with contextlib.suppress(OSError):
            os.kill(int(pid), signal.SIGKILL)


@pytest.fixture
def rig(tmp_path, topo_dir, tools, monkeypatch):
    """A Lab over the stub bst and the stub capture; `steps(...)` names what the next build runs."""
    bst, capture = tmp_path / "bst", tmp_path / "capture.py"
    bst.write_text(BST.format(python=sys.executable))
    bst.chmod(0o755)
    capture.write_text(CAPTURE)
    env_out, plan = tmp_path / "bst.env", tmp_path / "steps.json"
    env = {"STUB_ENV": str(env_out), "STUB_STEPS": str(plan)}
    made = []

    def make(**kw):
        made.append(
            lab.Lab(
                topo_dir,
                tmp_path / "out",
                capture_cmd=[sys.executable, str(capture)],
                bst=str(bst),
                quiet_wait=0,
                jitter=0.0,
                env=env | kw.get("env", {}),
            )
        )
        return made[-1]

    def steps(*rows):
        plan.write_text(json.dumps(list(rows)))

    yield types.SimpleNamespace(
        make=make, steps=steps, tmp=tmp_path, topo_dir=topo_dir, env=env_out, tools=tools, capture=capture
    )
    for each in made:
        each.close()


def spec(n=4, arm="off", kind="normal", cpus=None, no_hook=False, seed=1):
    return {
        "kind": kind,
        "n": n,
        "arm": arm,
        "seed": seed,
        "repeat": 0,
        "cpus": cpus,
        "no_hook": no_hook,
        "all_jobs": False,
        "route": "bst",
    }


def gcc_step(tools, topo_dir, element="chain-00.bst"):
    src = topo_dir / "src" / "chain-00" / "u_0000.c"
    return {
        "element": element,
        "argv": ["gcc", f"-B{tools.b}/", "-c", str(src), "-o", "u_0000.o"],
        "cwd": str(topo_dir.parent),
    }


# --- the plan -----------------------------------------------------------------------------------------------


class TestThePlan:
    def topo(self, topo_dir):
        return json.loads((topo_dir / "bga-topology.json").read_text())

    @pytest.mark.parametrize("arm", ["auto", "patched", "dynamic"])
    def test_a_hook_off_run_on_a_controlled_pool_is_refused_before_bga_starts(self, arm, topo_dir, tmp_path, capsys):
        marker = tmp_path / "cap.py"
        marker.write_text(CAPTURE)
        with pytest.raises(lab.Refused, match="P6-1"):
            lab.expand(self.topo(topo_dir), [13], [arm], [1], 1, hook_off=[(13, arm)])
        code = lab.main(
            [
                str(topo_dir),
                "--out",
                str(tmp_path / "o"),
                "--arms",
                arm,
                "--cores",
                "13",
                "--hook-off",
                "13",
                "--hook-off-arm",
                arm,
                "--capture-cmd",
                f"{sys.executable} {marker}",
            ]
        )
        assert code == 2 and "P6-1" in capsys.readouterr().err
        assert not (tmp_path / "cap.py.ran").exists(), "bga was started"

    def test_a_hook_off_run_on_off_is_planned_and_asks_no_hook(self, topo_dir):
        specs = lab.expand(self.topo(topo_dir), [13], ["off", "auto"], [1], 1, hook_off=[(13, "off")])
        off = [s for s in specs if s["kind"] == "hookoff"]
        assert [(s["arm"], s["no_hook"]) for s in off] == [("off", True)]
        assert not any(s["no_hook"] for s in specs if s["kind"] != "hookoff")

    def test_n_relative_knobs_resolve_per_n(self):
        assert lab.resolve_knob("safe", 13) == safe_builder_cap(13, 8)
        assert lab.resolve_knob("safe", 16) == safe_builder_cap(16, 8)
        assert [lab.resolve_knob(v, 13) for v in ("N", "N/2", 7)] == [13, 6, 7]

    def test_c5a_asks_three_points_with_the_full_run_reused_and_dtlto_all_three_extra(self, topo_dir):
        topo = self.topo(topo_dir)
        specs = lab.expand(topo, [13], ["off"], [1, 2, 3], 1, c5=True, c0=4)
        assert [s["cpus"] for s in specs if s["kind"] == "c5a"] == [2, 3]
        assert len([s for s in specs if s["kind"] == "normal"]) == 3
        topo["params"] = {**topo["params"], "dtlto": {"modules": 4, "backend_s": 1.0, "burners": 2}}
        extra = lab.expand(topo, [4], ["off"], [1], 1, c5=True, c0=4)
        assert [s["cpus"] for s in extra if s["kind"] == "c5a"] == [4, 2, 3] and {s["route"] for s in extra} == {
            "dtlto"
        }

    def test_a_topology_above_half_the_real_cpus_is_refused_naming_the_unit_seconds_that_fit(self, topo_dir):
        topo = self.topo(topo_dir)  # mean 2.0 s: need = N x 0.04 / 2
        assert lab.bound_refusal(topo, 100, 4) is None  # need 2.0 = 0.5 x 4
        why = lab.bound_refusal(topo, 101, 4)
        assert why and "2.02 s or more fit" in why and "N 101" in why

    def test_the_plan_flag_lists_runs_and_starts_nothing(self, topo_dir, tmp_path, capsys):
        marker = tmp_path / "cap.py"
        marker.write_text(CAPTURE)
        assert (
            lab.main(
                [
                    str(topo_dir),
                    "--out",
                    str(tmp_path / "o"),
                    "--cores",
                    "4",
                    "--arms",
                    "off",
                    "--plan",
                    "--capture-cmd",
                    f"{sys.executable} {marker}",
                ]
            )
            == 0
        )
        assert len(capsys.readouterr().out.splitlines()) == 3  # k = 3 seeds
        assert not (tmp_path / "cap.py.ran").exists()


# --- the harness refusals, each alone at its bound -----------------------------------------------------------


def records(ticks=100, lateness=0.0, lag=0.5, eof=0.0, gap=0.1, runnable=1, no_runnable=0, wall0=1000.0):
    rec = [{"row": "mark", "label": "r", "mono": 50.0, "T": 0}]
    for i in range(ticks):
        late = lateness(i) if callable(lateness) else lateness
        r = runnable(i) if callable(runnable) else runnable
        rec.append(
            {
                "row": "tick",
                "mono": 50.0 + i * gap,
                "wall": wall0 + i * gap,
                "R": 1,
                "B": 0,
                "T": 0,
                "runnable": r,
                "busy": 4.0,
                "real_cpus": 4,
                "lateness_ms": late,
            }
        )
    for i in range(20):
        rec.append({"row": "charge", "start_lag_ms": lag(i) if callable(lag) else lag, "peer_pid": 100 + i})
        rec.append({"row": "closed", "charge": i, "done_to_eof_ms": eof(i) if callable(eof) else eof})
    rec.append({"row": "drop", "listener": 1})
    rec.append({"row": "closing", "mono": 50.0 + ticks * gap, "no_runnable": no_runnable})
    return rec


def verdicts(rec, trace=(), ledger=(), exit_code=0, cpus=4, n=4, **kw):
    out = lab.harness_checks(rec, list(trace), list(ledger), n=n, exit_code=exit_code, cpus=cpus, **kw)
    return {name for name, v in out.items() if v["verdict"] == "refuse"}, out


def one_in_a_hundred(value, base=0.0):
    return lambda i: value if i == 0 else base


class TestTheHarnessRefusesEachAloneAtItsBound:
    def test_a_clean_run_passes_every_check(self):
        refused, out = verdicts(records())
        assert (
            refused == set()
            and out["start_lag_p99_ms"]["label"] == lab.START_LAG_LABEL == "post-exec; spawn queue unmeasured"
        )

    @pytest.mark.parametrize(
        ("name", "bad", "good"),
        [
            (
                "lateness_p99_ms",
                dict(lateness=lambda i: 10.5 if i % 20 == 0 else 0.0),
                dict(lateness=lambda i: 9.5 if i % 20 == 0 else 0.0),
            ),
            ("lateness_max_ms", dict(lateness=one_in_a_hundred(100.5)), dict(lateness=one_in_a_hundred(99.0))),
            ("start_lag_p99_ms", dict(lag=25.0), dict(lag=15.0)),
            ("spacing_p99_s", dict(gap=0.31), dict(gap=0.29)),
            ("done_to_eof_p99_ms", dict(eof=25.0), dict(eof=15.0)),
            ("no_sample", dict(no_runnable=30), dict(no_runnable=10)),
        ],
    )
    def test_each_timing_check_refuses_alone_over_its_bound(self, name, bad, good):
        refused, _ = verdicts(records(**bad))
        assert refused == {name}
        assert verdicts(records(**good))[0] == set()

    def test_start_lag_over_the_bound_refuses_and_a_queued_burst_in_three_percent_alone_does_not(self):
        assert verdicts(records(lag=25.0))[0] == {"start_lag_p99_ms"}
        three = records(runnable=lambda i: 6 if i < 3 else 1)  # runnable - 1 over 4 CPUs in 3% of samples
        refused, out = verdicts(three)
        assert refused == set() and out["queued_share"]["value"] == pytest.approx(0.03)
        assert verdicts(records(runnable=lambda i: 6 if i < 6 else 1))[0] == {"queued_share"}

    def test_a_control_row_reading_ten_where_the_records_integrate_sixteen_refuses_at_six_percent(self):
        rec = records(ticks=300)
        for t in rec:
            if t.get("row") == "tick":
                t["busy"] = 16.0
        wall = [t["wall"] for t in rec if t.get("row") == "tick"]

        def ledger(bad):
            return [
                {"t_us": int((w + 0.01) * 1e6), "busy_cores": 10.0 if i < bad else 16.0}
                for i, w in enumerate(wall[10:110])
            ]

        refused, out = verdicts(rec, ledger=ledger(6), n=16)
        assert refused == {"sensor_drift"} and out["sensor_drift"]["compared"] == 100
        assert verdicts(rec, ledger=ledger(5), n=16)[0] == set()

    def test_a_compile_tool_that_started_and_was_never_charged_ran_free(self):
        trace = [{"event": "START", "pid": 9999, "ppid": 1, "ts": 1.0, "element": "e", "tool": "cc1"}]
        assert verdicts(records(), trace)[0] == {"free_runs"}
        charged = [{"event": "START", "pid": 100, "ppid": 1, "ts": 1.0, "element": "e", "tool": "cc1"}]
        assert verdicts(records(), charged)[0] == set()

    def test_a_real_as_start_with_no_charge_passes_only_when_as_is_folded_into_cc1(self):
        trace = [{"event": "START", "pid": 9999, "ppid": 1, "ts": 1.0, "element": "e", "tool": "as"}]
        assert verdicts(records(), trace)[0] == {"free_runs"}
        assert verdicts(records(), trace, as_folded=True)[0] == set()

    def test_a_nonzero_exit_and_a_window_with_no_closing_row_refuse(self):
        assert verdicts(records(), exit_code=3)[0] == {"exit"}
        rec = [r for r in records() if r.get("row") not in ("drop", "closing")]
        assert verdicts(rec)[0] == {"records_window"}

    def test_the_reference_bounds_are_twice_the_largest_p99(self):
        runs = [
            {"harness": {"start_lag_p99_ms": {"value": v}, "lateness_p99_ms": {"value": 1.0}}} for v in (3.0, 7.5, 4.0)
        ]
        bounds = lab.reference_bounds(runs)
        assert bounds["start_lag_p99_ms"] == 15.0 and bounds["lateness_p99_ms"] == 2.0
        assert (
            bounds["spacing_p99_s"] == lab.BOUNDS["spacing_p99_s"]
        )  # no reference reading: the provisional bound stands


class TestAControllerMoveInsideAQueuedBurst:
    def flow(self, queued_ticks, cause="cpu_psi"):
        rec = records(ticks=150, runnable=lambda i: 6 if 100 <= i < 100 + queued_ticks else 1)
        end = [t for t in rec if t.get("row") == "tick"][-1]["wall"]
        ledger = [
            {"t_us": int(end * 1e6), "action": "withdraw", "cause": cause},
            {"op": "acquire", "want": 4, "got": 2},
        ]
        return lab.token_flow(ledger, [t for t in rec if t.get("row") == "tick"], 4)["observables"]

    def test_a_cpu_psi_withdrawal_with_a_burst_in_ten_percent_of_its_window_refuses_only_that_observable(self):
        seen = self.flow(10)
        assert "refused" in seen["moves_by_cause"] and seen["acquire_want_max"] == 4 and seen["acquire_got_max"] == 2

    def test_a_burst_in_nine_percent_or_another_cause_leaves_the_moves_counted(self):
        assert self.flow(9)["moves_by_cause"] == {"withdraw:cpu_psi": 1}
        assert self.flow(30, cause="busy_over")["moves_by_cause"] == {"withdraw:busy_over": 1}


# --- C5: the differential on affinity, the suspects on the online count --------------------------------------


def peaks(children):
    return {"x.bst|tool": {"children": children, "threads": 1, "procs": 1}}


class TestC5OnTables:
    def test_a_reading_that_follows_one_c_form_at_all_three_points_is_flagged(self):
        flagged = lab.c5a([(4, peaks(4)), (2, peaks(2)), (3, peaks(3))])
        assert [(f["observable"], f["form"], f["reads"]) for f in flagged["flagged"]] == [("children", "c", [4, 2, 3])]
        twice = lab.c5a([(4, peaks(8)), (2, peaks(4)), (3, peaks(6))])
        assert [f["form"] for f in twice["flagged"]] == ["2c"]

    def test_a_make_j8_that_reads_8_4_8_is_pool_starvation_not_a_flag(self):
        assert lab.c5a([(4, peaks(8)), (2, peaks(4)), (3, peaks(8))])["verdict"] == "pass"

    def test_a_reading_that_never_moves_is_not_an_affinity_reading(self):
        assert lab.c5a([(4, peaks(4)), (2, peaks(4)), (3, peaks(4))])["verdict"] == "pass"

    def test_an_online_sized_reading_is_a_suspect_never_a_pass(self):
        out = lab.c5b([(13, peaks(4), {13, 6})], online=4)
        assert out["verdict"] == "suspect, online-sized" and out["suspects"][0]["reads"] == [4]
        assert lab.c5b([(13, peaks(4), {13, 4})], online=4)["suspects"] == []  # a bound the topology explains
        assert lab.c5b([(13, peaks(13), {13})], online=4)["suspects"] == []
        assert "cgroup CPU quota" in out["cannot_see"]


# --- the driver: the orphan --------------------------------------------------------------------------------


@pytest.fixture
def driver(tmp_path, topo_dir):
    d = lab.Driver(quiet_wait=0)
    d.adopt(lab.Meter(tmp_path / "meter", topo_dir / "bga-topology.json", 4))
    yield d
    d.close()


def orphan(driver, script=ORPHAN) -> None:
    subprocess.run([sys.executable, "-c", script], check=True, env=driver.env())


def wait_for(driver, count=1):
    deadline = time.monotonic() + 5
    while len(driver.strays()) < count and time.monotonic() < deadline:
        time.sleep(0.01)
    return driver.strays()


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"


class TestNoProcessOfRunIIsAliveAtRunIPlusOnesMark:
    def test_a_grandchild_in_its_own_session_is_reaped_the_meter_is_spared_and_the_next_mark_answers(self, driver):
        orphan(driver)
        (pid,) = wait_for(driver)
        with pytest.raises(lab.Refused, match="live children"):
            driver.mark("with-the-orphan-alive")
        gone = driver.reap()
        assert [p for p, _ in gone] == [pid] and not alive(pid)
        assert driver.meter.proc.poll() is None, "the meter was swept with the orphan"
        driver.mark("next")
        assert driver.meter.control("mark again") == "ok"

    def test_a_child_that_survives_the_kill_is_named_unreaped_and_refuses_the_next_mark(self, driver, monkeypatch):
        orphan(driver)
        (pid,) = wait_for(driver)
        monkeypatch.setattr(lab.os, "kill", lambda *a: None)  # a reap that cannot kill
        started = time.monotonic()
        driver.reap(deadline=0.3)
        assert driver.unreaped == [pid] and time.monotonic() - started < 3, "the reap waited out the orphan"
        with pytest.raises(lab.Refused, match="live children"):
            driver.mark("next")
        monkeypatch.undo()
        driver.reap()
        assert driver.unreaped == [] and not alive(pid)

    def test_an_orphan_under_an_orphan_goes_too(self, driver):
        orphan(driver, ORPHAN_PAIR)
        wait_for(driver)
        time.sleep(0.2)
        assert len(driver.reap()) >= 1 and driver.strays() == []

    def test_a_child_the_lab_did_not_start_is_never_counted_sampled_or_killed(self, driver):
        foreign = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            orphan(driver)
            (pid,) = wait_for(driver)
            sampler = lab.Sampler(os.getpid(), exempt={driver.meter.pid}, owns=driver.owns)
            assert foreign.pid not in sampler.descendants() and pid in sampler.descendants()
            assert [p for p, _ in driver.reap()] == [pid] and foreign.poll() is None, "the reap killed a stranger"
            driver.mark("beside-a-foreign-child")
        finally:
            foreign.kill()
            foreign.wait()

    def test_a_host_that_is_not_quiet_refuses_the_mark(self, driver, tmp_path):
        driver.quiet_wait = 0.4
        real = driver.meter
        driver.meter = types.SimpleNamespace(records=str(tmp_path / "busy.jsonl"), pid=real.pid, control=real.control)
        rows = [{"row": "tick", "T": 1.0} for _ in range(30)]
        (tmp_path / "busy.jsonl").write_text("\n".join(map(json.dumps, rows)))
        with pytest.raises(lab.Refused, match="host not quiet"):
            driver.mark("x")
        (tmp_path / "busy.jsonl").write_text("\n".join(json.dumps({"row": "tick", "T": 0.2}) for _ in range(30)))
        driver.mark("y")
        driver.meter = real


# --- a real run through the lab ----------------------------------------------------------------------------


@NEEDS
@pytest.mark.usefixtures("idle_host_not_needed")
class TestARealRunThroughTheLab:
    def test_a_cc1_of_two_seconds_then_as_has_a_start_lag_of_milliseconds_labelled_post_exec(self, rig):
        rig.steps(gcc_step(rig.tools, rig.topo_dir))
        lb = rig.make()
        run = lb.run_one(spec(), meter=self._meter(lb, rig), run_dir=self._dir(rig, "a"))
        records_ = lab.read_jsonl(os.path.join(run["model_dir"], "records.jsonl"))
        charges = [r for r in records_ if r.get("row") == "charge"]
        assert [c["kind"] for c in charges] == ["cc1", "as"] and charges[0]["virtual_s"] > 1.9
        lag = run["harness"]["start_lag_p99_ms"]
        assert lag["label"] == "post-exec; spawn queue unmeasured" and lag["value"] < 500, lag
        driver_start = min(
            r["ts"] for r in lab.parse_trace(run["capture"].replace(".json", ".log")) if r["event"] == "START"
        )
        assert charges[1]["arrive"] - driver_start > 1.9, "the 2 s case does not separate the origins"

    def test_the_orphan_a_build_leaves_is_reaped_and_named_and_the_next_run_marks(self, rig):
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", ORPHAN]})
        lb = rig.make()
        meter = self._meter(lb, rig)
        first = lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, "a"))
        assert first["reap_count"] >= 1 and first["checks"]["C6"]["verdict"] == "fail"
        pid = first["checks"]["C6"]["outlived"][0]["pid"]
        assert not alive(pid)
        rig.steps()
        second = lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, "b"))
        assert (
            second["reap_count"] == 0 and second["checks"]["C6"]["verdict"] == "pass" and second["verdict"] == "passed"
        )

    def test_a_refused_run_prints_no_costs_and_a_passing_one_does(self, rig):
        rig.steps()
        lb = rig.make(env={"STUB_EXIT": "3"})
        meter = self._meter(lb, rig)
        failed = lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, "a"))
        assert failed["refused"] == ["exit"] and "costs" not in failed
        lb.env["STUB_EXIT"] = "0"
        passed = lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, "b"))
        assert passed["verdict"] == "passed" and "costs" in passed, (
            passed["refused"],
            {k: v for k, v in passed["harness"].items() if k in passed["refused"]},
        )

    def test_lab_json_is_stamped_modelled_and_carries_no_wall_delta_or_order(self, rig):
        rig.steps(gcc_step(rig.tools, rig.topo_dir))
        lb = rig.make()
        lb.execute([spec()])
        doc = json.loads(lb.write().read_text())
        assert doc["schema"] == "bga-lab/1" and doc["modelled"] is True
        assert not [k for k in lab._keys(doc) if lab.TIME_KEYS.search(k)], sorted(set(lab._keys(doc)))
        assert doc["runs"][0]["core_counts"]["cores"] == 4
        assert "MODELLED" in lab.render(doc)

    def test_the_clone_leaves_the_fixtures_inodes_and_bytes_unchanged(self, rig):
        files = [p for p in rig.topo_dir.rglob("*") if p.is_file()]
        before = {p: (p.stat().st_ino, p.read_bytes()) for p in files}
        rig.steps()
        lb = rig.make()
        lb.execute([spec()])
        assert {p: (p.stat().st_ino, p.read_bytes()) for p in files} == before
        assert sorted(p for p in rig.topo_dir.rglob("*") if p.is_file()) == sorted(files), (
            "the run wrote into the fixture"
        )
        clone = lb.root / "runs" / lb.run_id(spec()) / "project" / "bga-topology.json"
        assert clone.stat().st_ino == (rig.topo_dir / "bga-topology.json").stat().st_ino

    def test_the_hook_off_run_drops_the_hook_from_the_preload_and_the_normal_run_keeps_it(self, rig):
        rig.steps()
        lb = rig.make()
        meter = self._meter(lb, rig)
        normal = lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, "a"))
        assert "hook.so" in json.loads(rig.env.read_text())["BST_TRACE_PRELOAD_SO"]
        off = lb.run_one(spec(kind="hookoff", no_hook=True), meter=meter, run_dir=self._dir(rig, "b"))
        assert "hook.so" not in json.loads(rig.env.read_text())["BST_TRACE_PRELOAD_SO"]
        ran = (rig.capture.parent / "capture.py.ran").read_text().splitlines()
        assert ["--model-no-hook" in line.split() for line in ran] == [False, True]
        assert normal["verdict"] == off["verdict"] == "passed" and off["no_hook"] is True

    def test_a_hook_off_runs_expected_exit_1_is_not_a_failure_and_judges_no_check(self, rig):
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", ORPHAN]})
        lb = rig.make(env={"STUB_CAPTURE_EXIT": "1"})
        meter = self._meter(lb, rig)
        off = lb.run_one(spec(kind="hookoff", no_hook=True), meter=meter, run_dir=self._dir(rig, "a"))
        assert off["verdict"] == "passed" and off["refused"] == [] and "costs" in off
        assert off["harness"]["exit"]["verdict"] == "pass" and "expected" in off["harness"]["exit"]["label"]
        assert list(off["checks"]) == ["judged"] and off["harness"]["free_runs"]["verdict"] == "n/a"
        assert off["reap_count"] >= 1  # the orphan is still reaped, only not judged
        rig.steps()
        normal = lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, "b"))
        assert normal["refused"] == ["exit"] and "C6" in normal["checks"], "exit 1 is a failure off a hook-off run"

    def test_a_stalled_run_names_what_outlived_it(self, rig, monkeypatch):
        monkeypatch.setattr(lab, "deadline_s", lambda *a, **k: 1.5)
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", "import time; time.sleep(60)"]})
        lb = rig.make()
        run = lb.run_one(spec(), meter=self._meter(lb, rig), run_dir=self._dir(rig, "a"))
        label = run["harness"]["exit"]["label"]
        assert (
            run["refused"] == ["exit"]
            and label.startswith("stalled: outlived by [")
            and label != "stalled: outlived by []"
        )

    def test_the_meter_dir_says_modelled_and_the_sampler_stamps_are_not_in_lab_json(self, rig):
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", "pass"]})
        lb = rig.make()
        lb.execute([spec()])
        doc = json.loads(lb.write().read_text())
        run = doc["runs"][0]
        assert (pathlib.Path(run["model_dir"]) / "MODELLED").read_text().startswith("modelled")
        assert run["sampler"]["pids"] and not [
            k for r in run["sampler"]["pids"].values() for k in r if k in ("first", "last")
        ]
        assert lab.TIME_KEYS.search("order") and lab.TIME_KEYS.search("wall_s") and not lab.TIME_KEYS.search("border")

    def test_a_signal_to_the_lab_mid_run_leaves_nothing_it_started(self, rig):
        marker = rig.tmp / "pids.json"
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", SLEEPER, str(marker)]})
        script = rig.tmp / "lab_run.py"
        script.write_text(
            f"import json, sys\nsys.path.insert(0, {str(REPO)!r})\nfrom tools.vcpu import lab\na = json.load(open(sys.argv[1]))\n"
            "lb = lab.Lab(a['topo'], a['out'], capture_cmd=[sys.executable, a['capture']], bst=a['bst'], quiet_wait=0, jitter=0.0, env=a['env'])\n"
            "try:\n    lb.execute([a['spec']])\nfinally:\n    lb.close()\n"
        )
        args = {
            "topo": str(rig.topo_dir),
            "out": str(rig.tmp / "out"),
            "capture": str(rig.capture),
            "bst": str(rig.tmp / "bst"),
        }
        args |= {"env": {"STUB_ENV": str(rig.env), "STUB_STEPS": str(rig.tmp / "steps.json")}, "spec": spec()}
        (rig.tmp / "args.json").write_text(json.dumps(args))
        proc = subprocess.Popen([sys.executable, str(script), str(rig.tmp / "args.json")], start_new_session=True)
        started = []
        try:
            deadline = time.monotonic() + 30
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert marker.exists(), "the build never started"
            time.sleep(0.2)
            pids = json.loads(marker.read_text())
            meters = list((rig.tmp / "out").rglob("manifest.json"))
            pids["meter"] = json.loads(meters[0].read_text())["pid"]
            started = list(pids.values())
            assert all(alive(p) for p in started)
            proc.send_signal(signal.SIGTERM)
            assert proc.wait(30) != 0
            assert [name for name, p in pids.items() if alive(p)] == []
        finally:
            for p in started:
                with contextlib.suppress(OSError):
                    os.kill(p, signal.SIGKILL)
            proc.kill()
            proc.wait()

    def _meter(self, lb, rig):
        return lab.Meter(rig.tmp / "meter", lb.topo_json, 4, t_cap=lb.c0, real_cpus=lb.c0)

    def _dir(self, rig, name):
        path = rig.tmp / "runs" / name
        path.mkdir(parents=True)
        return path


@NEEDS
@pytest.mark.skipif(C0 < 4, reason="the three affinity points c0, c0/2, 3c0/4 need four real CPUs to differ")
@pytest.mark.usefixtures("idle_host_not_needed")
class TestC5aOnRealRuns:
    def run_points(self, rig, monkeypatch):
        rig.steps(
            {"element": "planted.bst", "argv": [rig.tools.affine], "wait": False},
            {"element": "planted.bst", "argv": [rig.tools.online], "wait": False},
        )
        lb = rig.make()
        specs = lab.expand(lb.topo, [], ["off"], [1], 1, c5=True, c0=C0)
        lb.execute(specs)
        return lb, specs

    def test_the_affinity_tool_reads_4_2_3_and_is_flagged_the_online_tool_is_only_a_suspect(self, rig, monkeypatch):
        lb, specs = self.run_points(rig, monkeypatch)
        assert [s["cpus"] for s in specs] == [C0, C0 // 2, 3 * C0 // 4]
        assert [r["verdict"] for r in lb.runs] == ["passed"] * 3
        c5 = lb.c5_verdicts()
        flagged = {
            (f["tool"], f["form"], tuple(f["reads"])) for f in c5["C5a:off"]["flagged"] if f["observable"] == "children"
        }
        assert ("planted.bst|affine-tool", "c", (4, 2, 3)) in flagged
        assert not [f for f in c5["C5a:off"]["flagged"] if f["tool"].endswith("online-tool")], c5["C5a:off"]
        suspects = {s["tool"] for s in c5["C5b:off"]["suspects"]}
        assert "planted.bst|online-tool" in suspects
        online = [r["_peaks"]["planted.bst|online-tool"]["children"] for r in lb.runs]
        assert online == [4, 4, 4]

    def test_the_manifests_n_and_t_cap_are_equal_across_the_three_runs_and_every_pid_inherits_the_affinity(
        self, rig, monkeypatch
    ):
        lb, _ = self.run_points(rig, monkeypatch)
        manifests = [r["manifest"] for r in lb.runs]
        assert {m["t_cap"] for m in manifests} == {C0} and {m["cores"] for m in manifests} == {13}
        assert [m["real_cpus"] for m in manifests] == [C0, C0 // 2, 3 * C0 // 4]
        for run, want in zip(lb.runs, (C0, C0 // 2, 3 * C0 // 4)):
            lists = [row["cpus"] for row in run["sampler"]["pids"].values() if row.get("cpus")]
            assert lists, "the sampler read no Cpus_allowed_list"
            assert {count_cpus(x) for x in lists} == {want}, (want, lists)


def count_cpus(text):
    total = 0
    for part in text.split(","):
        lo, _, hi = part.partition("-")
        total += int(hi or lo) - int(lo) + 1
    return total


# --- the DTLTO route -----------------------------------------------------------------------------------------


class TestTheDtltoRoute:
    def test_the_wrapper_cap_is_n_on_a_normal_run_and_popped_at_each_affinity_point(self, tmp_path):
        topo = topology.build({"family": "chain", "depth": 1, "units": "1", "dtlto": "4,1.0,2"}, 1, "unstaged")
        lb = lab.Lab(topology.write(topo, tmp_path / "t"), tmp_path / "o", quiet_wait=0)
        try:
            normal = lb.dtlto_argv(spec(n=13, kind="normal") | {"route": "dtlto"}, "/tmp/s/vcpu.sock")
            point = lb.dtlto_argv(spec(n=13, kind="c5a", cpus=2) | {"route": "dtlto"}, "/tmp/s/vcpu.sock")
        finally:
            lb.close()
        assert normal[normal.index("--wrapper-cap") + 1] == "13" and "--wrapper-cap" not in point
        assert {"--model", "--modules", "--burners"} <= set(normal) and normal[normal.index("--burners") + 1] == "2"

    @pytest.mark.skipif(not (shutil.which("clang") and shutil.which("ld.lld")), reason="no host clang and ld.lld")
    def test_dtlto_arms_model_links_through_the_payload_and_the_meter_records_the_charge(self, tmp_path, topo_dir):
        driver = lab.Driver(quiet_wait=0)
        meter = lab.Meter(tmp_path / "meter", topo_dir / "bga-topology.json", 8)
        driver.adopt(meter)
        try:
            listen = tmp_path.parent / f"bgalab-{os.getpid()}"
            listen.mkdir(exist_ok=True)
            assert meter.control(f"listen {listen} {meter.manifest['nonce']}").startswith("ok ")
            cmd = [sys.executable, "tests/dtlto_arms.py", "--model", f"{listen}/vcpu.sock", "--arms", "pin"]
            cmd += ["--lld", shutil.which("ld.lld"), "--clang", shutil.which("clang"), "--burners", "0"]
            cmd += ["--modules", "2", "--funcs", "10", "--reps", "1", "--jobs", "4"]
            try:
                done = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=240)
            except subprocess.TimeoutExpired:
                pytest.skip("the pinned make did not stage in time")
            if done.returncode and "client" in done.stderr:
                pytest.skip("the pinned make could not be staged here")
            assert done.returncode == 0, done.stderr[-800:]
            assert done.stdout.startswith("MODELLED")
            rows = [r for r in lab.read_jsonl(meter.records) if r.get("row") == "charge"]
            assert [(r["kind"], r["element"]) for r in rows] == [("lld", "dtlto-link.bst")]
        finally:
            driver.reap()
            driver.close()
