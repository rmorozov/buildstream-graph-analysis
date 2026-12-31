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
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import types
import warnings

import descriptors
import pytest

from bga.correlate import safe_builder_cap
from tools.vcpu import checks, costs, ident, lab, runcg, stage, topology

REPO = pathlib.Path(__file__).resolve().parents[2]
WALK = REPO / "tests" / "unit" / "test_nothing_the_lab_starts_outlives_it.py"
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
CACHE_WRITER = (
    "import os\n"
    "d = os.path.join(os.environ['XDG_CACHE_HOME'], 'buildstream', 'cas')\n"
    "os.makedirs(d)\n"
    "open(os.path.join(d, 'blob'), 'w').write('x')\n"
)
SLEEPER = (
    "import json, os, sys, time\n"
    "pp = os.getppid()\n"
    "gp = int(open('/proc/%d/stat' % pp).read().rsplit(')', 1)[1].split()[1])\n"
    "with open(sys.argv[1] + '.tmp', 'w') as out:\n    json.dump({'sleeper': os.getpid(), 'bst': pp, 'capture': gp}, out)\n"
    "os.rename(sys.argv[1] + '.tmp', sys.argv[1])\n"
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
def tmp_path(memory_path):
    """`UX-4642`: on no disk. The lab's meter writes ten times a second in the loop that answers."""
    return memory_path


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
def rig(tmp_path, topo_dir, tools, monkeypatch, lab_cgroup):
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

    @pytest.mark.parametrize("flag, want", [([], [7, 9]), (["--seeds", "5"], [5])])
    def test_the_plans_seeds_are_run_unless_the_flag_names_others(self, tmp_path, capsys, flag, want):
        """Codex pass 4 on #427: `--seeds` defaulted to 1,2,3 and the topology's plan seeds were never read."""
        topo = topology.build(
            {"family": "chain", "depth": 1, "units": "1", "unit_s": "2.0,0.0", "seeds": "7,9"}, 1, "x"
        )
        root = topology.write(topo, tmp_path / "topo")
        argv = [str(root), "--out", str(tmp_path / "o"), "--cores", "4", "--arms", "off", "--plan", *flag]
        assert lab.main(argv) == 0
        assert sorted({json.loads(line)["seed"] for line in capsys.readouterr().out.splitlines()}) == want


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


# --- the run's cgroup ---------------------------------------------------------------------------------------


@pytest.fixture
def driver(tmp_path, topo_dir):
    d = lab.Driver(quiet_wait=0)
    d.adopt(lab.Meter(tmp_path / "meter", topo_dir / "bga-topology.json", 4))
    yield d
    d.close()


@pytest.fixture
def cg(lab_cgroup):
    """A throwaway bga-lab-* cgroup of this process, removed after."""
    path = os.path.join(lab_cgroup, runcg.name(runcg.identity(), "t" + os.urandom(4).hex()))
    os.mkdir(path)
    yield path
    assert runcg.remove(path, 5.0) == []


def alive(pid):
    try:
        os.kill(pid, 0)
        return pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except (ProcessLookupError, FileNotFoundError):  # reaped before or after the signal, or as its stat was read
        return False


def test_a_process_reaped_between_the_two_looks_is_not_alive(monkeypatch):
    done = subprocess.Popen(["true"])
    done.wait()
    monkeypatch.setattr(os, "kill", lambda pid, sig: None)
    assert alive(done.pid) is False


# Two sandboxes' pid 5; box A's process execs cc1 (same start) and is charged; box B's runs free; box A's pid 5 is
# reused later (start 1200) and runs free with no END. Real hook lines (`hook.c`'s head), read by the real parsers.
IDENT_LINES = [
    "START pid=5 ppid=1 ts=1.000000000 element=a.bst inv=boxA start=1000 argv=whole cmd=/bin/sh -c cc1\n",
    "START pid=5 ppid=1 ts=1.100000000 element=a.bst inv=boxA start=1000 argv=whole cmd=/x/cc1 a.c\n",
    "START pid=5 ppid=1 ts=1.200000000 element=b.bst inv=boxB start=1005 argv=whole cmd=/x/cc1 b.c\n",
    "END pid=5 ppid=1 ts=2.000000000 element=a.bst inv=boxA utime=0.1 stime=0.0 start=1000 argv=whole cmd=/x/cc1 a.c\n",
    "END pid=5 ppid=1 ts=3.000000000 element=b.bst inv=boxB utime=0.1 stime=0.0 start=1005 argv=whole cmd=/x/cc1 b.c\n",
    "START pid=5 ppid=1 ts=4.000000000 element=a.bst inv=boxA start=1200 argv=whole cmd=/x/cc1 c.c\n",
]
IDENT_CHARGE = {"row": "charge", "element": "a.bst", "peer_pid": 7005, "peer_nspid": [7005, 5], "peer_start": 1000}
IDENT_CHARGE["peer_inv"] = "boxA"


def ident_trace(tmp_path, parse=lab.parse_trace, tool="cc1"):
    path = tmp_path / "ident.log"
    path.write_text("".join(line.replace("/x/cc1", f"/x/{tool}") for line in IDENT_LINES))
    return parse(path)


class TestOneProcessIdentityThroughEveryConsumer:
    """Codex pass 3 on #427: (sandbox, pid, start) from `ident.proc_key`, the same in lab, checks and costs."""

    def test_colliding_pids_are_two_processes_an_exec_is_one_and_a_reuse_is_another(self, tmp_path):
        keys = [ident.proc_key(r) for r in ident_trace(tmp_path)]
        assert keys[0] == keys[1] == keys[3] == ("boxA", 5, 1000), "an exec keeps the process"
        assert keys[2] == keys[4] == ("boxB", 5, 1005) and keys[5] == ("boxA", 5, 1200)
        assert ident.proc_key(IDENT_CHARGE) == keys[0]

    def test_free_runs_names_box_b_and_the_reuse_not_the_charged_exec(self, tmp_path):
        assert lab.free_runs(ident_trace(tmp_path), [IDENT_CHARGE]) == [5, 5]

    def test_c2_counts_both_sandboxes_work_and_the_exec_once(self, tmp_path):
        live, kinds, work, peak = {}, {}, 0, 0
        for r in sorted(ident_trace(tmp_path), key=lambda r: (r["ts"], r["event"] != "END")):
            work += checks._hook_row(r, live, kinds, ((), {"cc1"}))
            peak = max(peak, work)
        assert (peak, work) == (2, 1), "box A's and box B's cc1 at 1.2 s; the reuse still live"

    def test_c3_sees_box_b_exit_and_not_the_reused_pids(self, tmp_path):
        ends = [r for r in ident_trace(tmp_path) if r["event"] == "END"]
        held = {"event": "acquire", "tokens": 1, "pid": 5, "tool": "cc1", "pidns": "pid:[1]"}
        ledger = [held | {"inv": "boxB", "element": "b.bst", "start": 1005}]
        ledger.append(held | {"inv": "boxA", "element": "a.bst", "start": 1200})
        out = checks.c3(ledger, "fixed", exited=ends)
        assert {h["element"]: h["exited"] for h in out["unpaired"]} == {"b.bst": True, "a.bst": None}

    def test_the_cost_table_prints_box_b_span_alone(self, tmp_path):
        rows = ident_trace(tmp_path, costs.trace_rows, "make")  # cc1 is a miniature: the table prints no wall for it
        spans = costs.no_charge_spans(rows, ident.ProcSet([IDENT_CHARGE]))
        assert spans == {"make": {"count": 1, "span_s": pytest.approx(1.8)}}


class TestOneMeterLifetimeIsSettledFromItsOwnRows:
    """Codex pass 3 on #427: records.jsonl is appended by every meter on its dir; settle() reads its own lifetime."""

    def test_a_second_meter_on_the_dir_settles_from_its_own_closing_row(self, tmp_path):
        topo = topology.build({"family": "chain", "depth": 1, "units": "1", "unit_s": "0.1,0.0"}, 1, "unstaged")
        tj = topology.write(topo, tmp_path / "t") / "bga-topology.json"
        lives = []
        for _ in range(2):
            meter = lab.Meter(tmp_path / "m", tj, 4)
            until = time.monotonic() + 120
            while time.monotonic() < until and not any(r["row"] == "tick" for r in lab.meter_rows(meter)):
                time.sleep(0.02)
            meter.stop()
            lives.append(meter)
        rows = lab.read_jsonl(lives[1].records)
        first, second = (r for r in rows if r["row"] == "closing")
        assert (first["life"], second["life"]) == (lives[0].manifest["life"], lives[1].manifest["life"])
        second["no_runnable"] = 0  # a loaded host may starve a life this short
        first["no_runnable"] = 10**6  # the first lifetime starved: its closing row alone refuses
        pathlib.Path(lives[1].records).write_text("".join(json.dumps(r) + "\n" for r in rows))
        box = lab.Lab.__new__(lab.Lab)
        box.runs = [{"_meter": lives[1], "harness": {"exit": {"verdict": "pass"}}, "checks": {}, "costs": {}}]
        lab.Lab.settle(box, lives[1])
        assert box.runs[0]["harness"]["no_sample"]["verdict"] == "pass" and box.runs[0]["refused"] == []
        assert "costs" in box.runs[0]

    @pytest.mark.parametrize("closing", [False, True])
    def test_a_meter_that_left_no_closing_row_refuses_its_runs_and_takes_their_costs(self, tmp_path, closing):
        """UX-2313: a killed accountant's ticks and drop, no closing row: its runs are refused, never passed."""
        rows = [{"row": "tick", "mono": 1.0 + i / 100, "life": "L"} for i in range(50)] + [{"row": "drop", "life": "L"}]
        rows += [{"row": "closing", "mono": 1.5, "no_runnable": 0, "life": "L"}] if closing else []
        (tmp_path / "records.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        meter = types.SimpleNamespace(records=str(tmp_path / "records.jsonl"), manifest={"life": "L"})
        box = lab.Lab.__new__(lab.Lab)
        box.runs = [{"_meter": meter, "harness": {"exit": {"verdict": "pass"}}, "checks": {}, "costs": {}}]
        lab.Lab.settle(box, meter)
        run = box.runs[0]
        if closing:
            assert (run["verdict"], run["refused"], "costs" in run) == ("passed", [], True)
        else:
            assert (run["verdict"], run["refused"], "costs" in run) == ("refused", ["no_sample"], False)
            assert run["harness"]["no_sample"]["label"] == "meter stopped without its closing row"


class TestAFoldedAssemblerReachesTheTopology:
    """UX-2312: the stager writes `folded: ["as"]`; the topology carries it, so a real `as` START is not free."""

    @pytest.mark.parametrize("folded", [["as"], []])
    def test_an_uncharged_as_start_passes_free_runs_only_when_the_staged_toolchain_folded_it(self, tmp_path, folded):
        staged = tmp_path / "tc" / stage.MANIFEST
        staged.parent.mkdir(parents=True)
        staged.write_text(json.dumps({"schema": "bga-vcpu-toolchain/1", "folded": folded}))
        topo = topology.build({"family": "chain", "depth": 1, "units": "1", "unit_s": "0.1,0.0"}, 1, "staged")
        root = topology.write(topo, tmp_path / "t", tmp_path / "tc")
        read = json.loads((root / "bga-topology.json").read_text())
        trace = [{"event": "START", "pid": 77, "inv": "box", "start": 9, "tool": "as", "element": "e.bst"}]
        assert lab.free_runs(trace, [], read.get("as_folded", False)) == ([] if folded else [77])


class TestTheRunsCgroup:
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

    def test_a_member_left_unreaped_refuses_the_next_mark(self, driver):
        driver.unreaped = [4242]
        with pytest.raises(lab.Refused, match=r"kept live members \[4242\]"):
            driver.mark("next")
        driver.unreaped = []
        driver.mark("next")

    def _listener(self, meter):
        short = tempfile.mkdtemp(prefix="d-")
        assert meter.control(f"listen {short} {meter.manifest['nonce']}").startswith("ok ")
        return short

    def test_the_mark_after_a_silent_meter_drops_the_listener_it_still_holds(self, driver, monkeypatch):
        """Codex on PR 549: one late answer refused every later run on that meter, `err live`."""
        short = self._listener(driver.meter)
        monkeypatch.setattr(lab.Meter.control, "__defaults__", (0.3,))
        os.kill(driver.meter.pid, signal.SIGSTOP)
        try:
            assert isinstance(driver.unheard(), lab.Silent)
            with pytest.raises(lab.Silent):
                driver.mark("still silent")
        finally:
            os.kill(driver.meter.pid, signal.SIGCONT)
            monkeypatch.setattr(lab.Meter.control, "__defaults__", (lab.CONTROL_S,))
        driver.mark("next")
        driver.mark("and the one after")
        shutil.rmtree(short, ignore_errors=True)

    def test_a_listener_made_by_a_meter_that_answered_late_is_dropped_before_the_next_mark(self, driver, tmp_path):
        ended, real = [], driver.meter

        def late(line):
            real.control(line)
            raise lab.Silent("listen: late")

        box = lab.Lab.__new__(lab.Lab)
        box.driver, box.ctl, box.end_run = driver, tempfile.gettempdir(), lambda cg, proc: ended.append((cg, proc))
        with pytest.raises(lab.Silent):
            box.listen(types.SimpleNamespace(control=late, manifest=real.manifest), "cg")
        assert ended == [("cg", None)]
        driver.mark("next")

    def test_a_shim_whose_join_fails_is_refused_shim_join_though_the_capture_was_expected_to_exit_1(self, cg):
        """v4.6 5: a hook-off capture exits 1 by design; only the ack says the shim joined."""
        removed = cg + "-removed"
        with pytest.raises(lab.Refused, match="shim_join"):
            runcg.spawn(removed, [sys.executable, "-c", "raise SystemExit(1)"])
        assert runcg.members(cg) == []

    @pytest.mark.parametrize("fd", [13, 25])
    def test_the_ack_lands_on_a_high_fd_and_the_capture_inherits_no_fd_of_it(self, cg, fd):
        """P9-2: an xdist worker's pipe is fd 13 or more; dash's `>&13` is `Bad fd number`."""
        code = "import os; print(sorted(int(f) for f in os.listdir('/proc/self/fd')))"
        proc = runcg.spawn(cg, [sys.executable, "-c", code], ack_fd=fd, stdout=subprocess.PIPE, text=True)
        assert runcg.members(cg) == [proc.pid]
        assert json.loads(proc.communicate()[0]) == [0, 1, 2, 3]  # 3 is listdir's own

    def test_an_ack_asked_onto_a_number_in_use_leaves_that_file_alone(self, cg):
        """UX-4643: `dup2` closed the other's file, or was refused EBUSY while a thread was opening one there."""
        theirs = os.open(os.devnull, os.O_RDONLY)
        try:
            assert runcg.spawn(cg, [sys.executable, "-c", ""], ack_fd=theirs).wait() == 0
            assert os.readlink(f"/proc/self/fd/{theirs}") == os.devnull
        finally:
            os.close(theirs)

    def test_a_probe_dir_without_cgroup_kill_refuses_naming_the_kernel(self, lab_cgroup):
        """v4.6 8: before 5.14 mkdir works and cgroup.kill is absent; the refusal comes before any run."""
        mine = "bga-lab-{}-{}-{}-p".format(*runcg.identity())
        with pytest.raises(lab.Refused, match=f"no cgroup.kill: kernel {os.uname().release}"):
            runcg.probe(lab_cgroup, runcg.identity(), hide=("cgroup.kill",))
        assert not [d for d in os.listdir(lab_cgroup) if d.startswith(mine)], "the probe dir was left"

    def test_no_pid_namespace_is_made_and_the_sampler_reads_the_capture_by_its_host_pid(self, cg):
        """A1: the lab stays in the host pid namespace; what the capture's getpid says the sampler records."""
        for path in ("tools/vcpu/lab.py", "tools/vcpu/runcg.py"):
            assert "CLONE_NEWPID" not in (REPO / path).read_text() and "unshare(" not in (REPO / path).read_text()
        before = time.time()
        proc = runcg.spawn(
            cg, [sys.executable, "-c", "import os, time; print(os.getpid(), flush=True); time.sleep(300)"],
            stdout=subprocess.PIPE, text=True,
        )  # fmt: skip
        try:
            told = int(proc.stdout.readline())
            sampler = lab.Sampler(cg)
            sampler.sample()
            assert told == proc.pid and sampler.pids[told]["nspid"][0] == told
            start = sampler.pids[told]["start"]
            assert before - 5 < start < time.time() + 5, start
        finally:
            proc.kill()
            proc.wait()

    def test_a_child_the_lab_did_not_start_is_never_sampled_or_killed(self, cg):
        foreign = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            mine = runcg.spawn(cg, [sys.executable, "-c", "import time; time.sleep(60)"])
            assert set(lab.Sampler(cg).live()) == {mine.pid}
            assert runcg.remove(cg, 60.0) == [] and mine.wait(60) == -signal.SIGKILL
            assert foreign.poll() is None, "the cgroup's kill reached a stranger"
            os.mkdir(cg)
        finally:
            foreign.kill()
            foreign.wait()

    @pytest.mark.lab_root
    @pytest.mark.skipif(os.geteuid() != 0 or not shutil.which("unshare"), reason="not root: acct cells")
    def test_a_lab_in_a_pid_namespace_without_its_own_proc_refuses_before_the_lock(self, tmp_path, topo_dir):
        """v4.6 6: under `unshare -p -f` getpid is 1 and /proc/1 is the host's init; the identity is /proc/self."""
        code = (
            f"import sys; sys.path.insert(0, {str(REPO)!r})\nfrom tools.vcpu import lab\n"
            f"lab.Lab({str(topo_dir)!r}, {str(tmp_path / 'o')!r}, quiet_wait=0).start()\n"
        )
        done = subprocess.run(["unshare", "-p", "-f", sys.executable, "-c", code], capture_output=True, text=True)
        assert done.returncode != 0 and "/proc is another pid namespace's" in done.stderr, done.stderr[-600:]
        assert not (tmp_path / "o").exists(), "the lab reached its lock"


class TestTheOutIsSweptThenCleaned:
    def test_start_kills_a_dead_labs_cgroups_before_it_removes_their_meter_dirs(self, tmp_path, topo_dir, lab_cgroup):
        """Pass 10: a dead lab's meter still writes into meters/ until its cgroup is killed."""
        seen, real_sweep, real_clean = [], runcg.sweep, lab.clean_out
        lb = lab.Lab(topo_dir, tmp_path / "out", quiet_wait=0)
        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(runcg, "sweep", lambda *a, **k: seen.append("sweep") or real_sweep(*a, **k))
            mp.setattr(lab, "clean_out", lambda root: seen.append("clean_out") or real_clean(root))
            try:
                lb.start()
            finally:
                lb.close()
        assert seen == ["sweep", "clean_out"]

    def test_a_meter_dir_a_writer_refills_while_it_is_removed_is_removed_and_nothing_raises(self, tmp_path):
        """Pass 10: rmtree lists the dir, the writer adds an entry, rmdir is ENOTEMPTY; 4 of 150 on a live Meter."""
        root = tmp_path / "out"
        for k in range(12):
            meter = root / "meters" / f"n{k}"
            meter.mkdir(parents=True)
            (meter / "MODELLED").write_text("")
            stop = time.monotonic() + 0.15

            def write(meter=meter, stop=stop):
                i = 0
                while time.monotonic() < stop:
                    with contextlib.suppress(OSError):
                        (meter / f"r{i}").write_text("x")
                    i += 1

            writer = threading.Thread(target=write)
            writer.start()
            try:
                assert lab.clean_out(root) == [(f"meters/n{k}", "removed")]
            finally:
                writer.join()
            assert not meter.exists()

    def test_a_rerun_on_the_same_out_and_run_id_removes_the_stale_run_dir_once(self, tmp_path, topo_dir, lab_cgroup):
        """Pass 10: clone_project raised FileExistsError on a second lab's run of the same id."""
        stale = tmp_path / "out" / json.loads((topo_dir / "bga-topology.json").read_text())["name"] / "runs"
        stale = stale / "normal-n4-off-s1-r0"
        (stale / "project").mkdir(parents=True)
        (stale / "project" / "old").write_text("")
        lb = lab.Lab(topo_dir, tmp_path / "out", quiet_wait=0)
        try:
            lb.start()
            run_dir = lb.run_dir(spec())
            assert run_dir == stale and list(run_dir.iterdir()) == []
            lab.clone_project(topo_dir, run_dir / "project")
            assert lb.run_dir(spec()) == stale and (stale / "project").is_dir()  # this lab's own dir is kept
        finally:
            lb.close()
        assert ["runs/normal-n4-off-s1-r0", "removed"] in [list(x) for x in lb.swept]

    def test_the_clone_copies_a_dir_symlink_and_a_file_symlink_as_symlinks(self, tmp_path):
        """Codex on #427: os.walk lists `bin -> usr/bin` in dirs, and the clone dropped it with /bin/sh."""
        src = tmp_path / "src"
        (src / "usr" / "bin").mkdir(parents=True)
        (src / "usr" / "bin" / "sh").write_text("#!")
        (src / "bin").symlink_to("usr/bin")
        (src / "sh-link").symlink_to("usr/bin/sh")
        lab.clone_project(src, tmp_path / "dst")
        dst = tmp_path / "dst"
        assert os.readlink(dst / "bin") == "usr/bin" and os.readlink(dst / "sh-link") == "usr/bin/sh"
        assert (dst / "bin" / "sh").read_text() == "#!" and not (dst / "usr" / "bin" / "sh").is_symlink()

    def test_an_absolute_link_into_the_project_is_retargeted_and_one_elsewhere_is_kept(self, tmp_path):
        """The breaker on #427's answer: `abs_in -> <src>/sub` kept pointing at the fixture."""
        src, dst = tmp_path / "src", tmp_path / "dst"
        (src / "sub").mkdir(parents=True)
        (src / "abs_in").symlink_to(src / "sub")
        (src / "usr").symlink_to("/usr")
        lab.clone_project(src, dst)
        assert os.readlink(dst / "abs_in") == str(dst / "sub") and os.readlink(dst / "usr") == "/usr"

    @pytest.mark.parametrize("link", ["../outside", "..", "sub/../../x"])
    def test_a_relative_link_that_leaves_the_project_is_refused(self, tmp_path, link):
        """The breaker on #427's answer: `up -> ..` resolved to the run dir and its cache."""
        src = tmp_path / "src"
        (src / "sub").mkdir(parents=True)
        (src / "up").symlink_to(link)
        with pytest.raises(lab.Refused, match="leaves the project"):
            lab.clone_project(src, tmp_path / "dst")

    def test_the_config_points_bst_at_the_cachedir_it_is_given_quoted(self, tmp_path):
        lab.write_config(tmp_path, 4, 2, tmp_path / "a b: c")
        assert f'cachedir: "{tmp_path / "a b: c"}"\n' in (tmp_path / "buildstream2.conf").read_text()

    def test_a_symlinked_cache_is_unlinked_and_its_target_kept(self, tmp_path):
        (tmp_path / "elsewhere").mkdir()
        (tmp_path / "elsewhere" / "blob").write_text("x")
        (tmp_path / "cache").symlink_to(tmp_path / "elsewhere")
        assert lab.rmtree(tmp_path / "cache", tries=2) == "removed"
        assert not os.path.lexists(tmp_path / "cache") and (tmp_path / "elsewhere" / "blob").exists()

    def test_rmtree_never_reports_none_for_an_error_with_no_strerror(self, tmp_path, monkeypatch):
        (tmp_path / "d").mkdir()
        monkeypatch.setattr(lab.shutil, "rmtree", lambda path: (_ for _ in ()).throw(OSError("no errno here")))
        assert lab.rmtree(tmp_path / "d", tries=1) == "left: no errno here"

    def test_lab_json_is_replaced_once_with_every_subclass_key(self, tmp_path, topo_dir, monkeypatch):
        """Pass 10: Lab, CheckedLab and AccountedLab each replaced lab.json; a short FSIZE left a partial doc."""
        from tools.vcpu import checks

        calls, real = [], os.replace
        monkeypatch.setattr(os, "replace", lambda a, b: calls.append(str(b)) or real(a, b))
        lb = checks.CheckedLab(topo_dir, tmp_path / "out", quiet_wait=0)
        lb.root.mkdir(parents=True)
        doc = json.loads(lb.write().read_text())
        assert calls == [str(lb.root / "lab.json")] and "verdicts" in doc and doc["schema"] == "bga-lab/1"


@pytest.mark.lab_root
@pytest.mark.skipif(os.geteuid() != 0 or not shutil.which("unshare"), reason="not root: acct cells")
def test_under_a_read_only_cgroup2_the_lab_root_step_exits_nonzero_with_or_without_bga_expect_dev(tmp_path):
    """Pass 10's measured case, in a private mount namespace: the cgroup2 mount bound and remounted read-only there."""
    mount = runcg.mount()
    script = (
        f"mount --bind {mount} {mount} && mount -o remount,bind,ro {mount} || exit 90\n"
        'exec env -i HOME=/root PATH="$PATH" PYTHONDONTWRITEBYTECODE=1 TMPDIR="$1" $2 '
        f"{sys.executable} -m pytest -p no:cacheprovider -p no:xdist -q -rs -m lab_root {WALK}\n"
    )
    for extra in ("", "BGA_EXPECT_DEV=1"):
        done = subprocess.run(
            ["unshare", "-m", "--propagation", "private", "sh", "-c", script, "sh", str(tmp_path), extra],
            cwd=REPO, capture_output=True, text=True, timeout=300,
        )  # fmt: skip
        assert done.returncode not in (0, 90), (extra, done.stdout[-800:], done.stderr[-400:])
        assert ("errors" if extra else "the root step ran nothing") in done.stdout, done.stdout[-800:]


# --- a real run through the lab ----------------------------------------------------------------------------


def judged(make, want=()):
    """UX-2289: the first of three `make(attempt)` whose runs the harness refused for nothing but `want`. A busy host
    may have a run refused, which judges nothing, so it is made again, and said; a harness that refuses each one reds."""
    said = []
    for attempt in range(3):
        made = make(attempt)
        runs = made if isinstance(made, list) else [made]
        refused = {
            r["id"]: {k: r.get("harness", {}).get(k, r.get("why")) for k in r["refused"]}
            for r in runs
            if set(r["refused"]) - set(want)
        }
        if not refused:
            return made
        said.append(refused)
        warnings.warn(f"lab attempt {attempt} refused: {refused}", stacklevel=2)
    raise AssertionError(f"the harness refused every attempt: {said}")


def executed(rig, specs):
    """The first of three labs, a new one for each attempt, whose runs of `specs(lab)` the harness did not refuse."""
    labs = []

    def execute(_):
        for lb in labs[-1:]:
            lb.close()
        labs.append(rig.make())
        return labs[-1].execute(specs(labs[-1]))

    judged(execute)
    return labs[-1]


@pytest.mark.parametrize("refusals, tried", [(0, 1), (2, 3)])
def test_a_refused_run_is_made_again(refusals, tried):
    runs = [{"id": "r", "refused": ["exit"], "harness": {"exit": {"value": 1}}}] * refusals
    runs += [{"id": "r", "refused": [], "harness": {}}]
    made = []
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert judged(lambda n: made.append(n) or runs[n])["refused"] == []
    assert len(made) == tried and len(caught) == refusals


@pytest.mark.filterwarnings("ignore:lab attempt")
def test_a_refused_execute_is_made_again_in_a_new_lab():
    """UX-3726: `execute` keeps a refused run in its list, so the next attempt needs a lab of its own."""
    labs, closed = [], []

    def make():
        name, run = len(labs), {"id": "r", "refused": [] if labs else ["mark"], "why": "silent"}
        labs.append(types.SimpleNamespace(execute=lambda specs: [run], close=lambda: closed.append(name)))
        return labs[-1]

    assert executed(types.SimpleNamespace(make=make), lambda lb: [spec()]) is labs[1]
    assert len(labs) == 2 and closed == [0]


@pytest.mark.filterwarnings("ignore:lab attempt")
def test_a_harness_that_refuses_every_run_reds():
    with pytest.raises(AssertionError, match="refused every attempt.*records_window"):
        judged(lambda _: [{"id": "r", "refused": ["records_window"], "harness": {}}])


@pytest.mark.parametrize(
    "wchan, says", [("folio_wait_bit", "state D in folio_wait_bit, "), ("0", "the kernel hides, ")]
)
def test_a_meter_the_kernel_holds_says_on_what(monkeypatch, tmp_path, wchan, says):
    """UX-3727: `state D` alone named no cause for five days; it was the disk."""
    real, pid = pathlib.Path, os.getpid()
    (tmp_path / "wchan").write_text(wchan)
    row = f"{pid} (python3) D " + " ".join(["7"] * 49)
    (tmp_path / "stat").write_text(row)
    there = {f"/proc/{pid}/wchan": tmp_path / "wchan"}
    monkeypatch.setattr(lab.pathlib, "Path", lambda p: there.get(str(p)) or real(p))
    monkeypatch.setattr(lab, "open", lambda *_a, **kw: open(tmp_path / "stat", **kw), raising=False)
    assert says in lab._state(pid)
    (tmp_path / "stat").write_text(row.replace(") D ", ") S "))
    assert lab._state(pid).startswith("state S, ")


def test_the_labs_files_are_on_no_disk(tmp_path):
    """UX-4642: a disk that stalled for 5 s held the meter, and its run never started."""
    if held := descriptors.in_memory():
        assert str(tmp_path).startswith(f"{held}/")


@NEEDS
@pytest.mark.usefixtures("idle_host_not_needed")
class TestARealRunThroughTheLab:
    def test_a_cc1_of_two_seconds_then_as_has_a_start_lag_no_longer_than_its_process_labelled_post_exec(self, rig):
        rig.steps(gcc_step(rig.tools, rig.topo_dir))
        lb = rig.make()
        meter = self._meter(lb, rig)
        run = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"a{n}")))
        records_ = lab.read_jsonl(os.path.join(run["model_dir"], "records.jsonl"))
        began = max(
            n for n, r in enumerate(records_) if r.get("label") == run["id"]
        )  # UX-4523: a refused try's rows stay
        charges = [r for r in records_[began:] if r.get("row") == "charge"]
        assert [c["kind"] for c in charges] == ["cc1", "as"] and charges[0]["virtual_s"] > 1.9
        lag = run["harness"]["start_lag_p99_ms"]
        assert lag["label"] == "post-exec; spawn queue unmeasured"
        assert lag["value"] == max(c["start_lag_ms"] for c in charges), lag
        since_boot = time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic()
        for c in charges:  # UX-3382: a load moves both sides; an origin before the process is over the right one
            born = c["peer_start"] / os.sysconf("SC_CLK_TCK") - since_boot
            assert 0 < c["start_lag_ms"] / 1000 <= c["arrive"] - born, (c, born)
        driver_start = min(
            r["ts"] for r in lab.parse_trace(run["capture"].replace(".json", ".log")) if r["event"] == "START"
        )
        assert charges[1]["arrive"] - driver_start > 1.9, "the 2 s case does not separate the origins"

    def test_the_orphan_a_build_leaves_is_reaped_and_named_and_the_next_run_marks(self, rig):
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", ORPHAN]})
        lb = rig.make()
        meter = self._meter(lb, rig)
        first = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"a{n}")))
        assert first["reap_count"] >= 1 and first["checks"]["C6"]["verdict"] == "fail"
        pid = first["checks"]["C6"]["outlived"][0]["pid"]
        assert not alive(pid)
        rig.steps()
        second = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"b{n}")))
        assert (
            second["reap_count"] == 0 and second["checks"]["C6"]["verdict"] == "pass" and second["verdict"] == "passed"
        )

    def test_a_refused_run_prints_no_costs_and_a_passing_one_does(self, rig):
        rig.steps()
        lb = rig.make(env={"STUB_EXIT": "3"})
        meter = self._meter(lb, rig)
        failed = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"a{n}")), ["exit"])
        assert failed["refused"] == ["exit"] and "costs" not in failed
        lb.env["STUB_EXIT"] = "0"
        passed = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"b{n}")))
        assert passed["verdict"] == "passed" and "costs" in passed

    def test_lab_json_is_stamped_modelled_and_carries_no_wall_delta_or_order(self, rig):
        rig.steps(gcc_step(rig.tools, rig.topo_dir))
        lb = executed(rig, lambda lb: [spec()])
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

    @pytest.mark.filterwarnings("ignore:lab attempt")
    @pytest.mark.parametrize("silent_mark", [False, True])
    def test_each_run_builds_in_its_own_cache_and_the_run_removes_it(self, rig, monkeypatch, silent_mark):
        """Codex on #427: every run shared ~/.cache/buildstream, so a repeat reused the first run's artifacts.

        UX-3726: a second run refused at its mark builds nothing, and is made again."""
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", CACHE_WRITER]})
        lb = rig.make()
        meter = self._meter(lb, rig)
        depth, real = [], lab.rmtree
        monkeypatch.setattr(lab, "rmtree", lambda path, **k: depth.append(lab._depth[0]) or real(path, **k))
        real_mark, dirs = lb.driver.mark, []

        def mark(run_id):
            if silent_mark and len(dirs) == 2:
                raise lab.Silent("mark: the meter gave no answer in 5 s")
            return real_mark(run_id)

        def made(name, n):
            dirs.append(self._dir(rig, f"{name}{n}"))
            return lb.run_one(spec(), meter=meter, run_dir=dirs[-1])

        monkeypatch.setattr(lb.driver, "mark", mark)
        for name in ("a", "b"):
            run = judged(lambda n, name=name: made(name, n))
            run_dir = dirs[-1]
            env = json.loads(rig.env.read_text())
            conf = (run_dir / "xdg" / "buildstream2.conf").read_text()
            assert env["XDG_CACHE_HOME"] == str(run_dir / "cache"), env.get("XDG_CACHE_HOME")
            assert f'cachedir: "{run_dir / "cache" / "buildstream"}"\n' in conf
            assert run["cache"] == "removed" and not (run_dir / "cache").exists()
        assert len(depth) >= 2 and set(depth) == {1}, depth  # removed inside critical()

    def test_the_hook_off_run_drops_the_hook_from_the_preload_and_the_normal_run_keeps_it(self, rig):
        rig.steps()
        lb = rig.make()
        meter = self._meter(lb, rig)
        normal = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"a{n}")))
        assert "hook.so" in json.loads(rig.env.read_text())["BST_TRACE_PRELOAD_SO"]
        hookoff = spec(kind="hookoff", no_hook=True)
        off = judged(lambda n: lb.run_one(hookoff, meter=meter, run_dir=self._dir(rig, f"b{n}")))
        assert "hook.so" not in json.loads(rig.env.read_text())["BST_TRACE_PRELOAD_SO"]
        ran = (rig.capture.parent / "capture.py.ran").read_text().splitlines()
        flagged = ["--model-no-hook" in line.split() for line in ran]
        assert flagged[0] is False and flagged[-1] is True and flagged == sorted(flagged)
        assert normal["verdict"] == off["verdict"] == "passed" and off["no_hook"] is True

    def test_a_hook_off_runs_expected_exit_1_is_not_a_failure_and_judges_no_check(self, rig):
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", ORPHAN]})
        lb = rig.make(env={"STUB_CAPTURE_EXIT": "1"})
        meter = self._meter(lb, rig)
        hookoff = spec(kind="hookoff", no_hook=True)
        off = judged(lambda n: lb.run_one(hookoff, meter=meter, run_dir=self._dir(rig, f"a{n}")))
        assert off["verdict"] == "passed" and off["refused"] == [] and "costs" in off
        assert off["harness"]["exit"]["verdict"] == "pass" and "expected" in off["harness"]["exit"]["label"]
        assert list(off["checks"]) == ["judged"] and off["harness"]["free_runs"]["verdict"] == "n/a"
        assert off["reap_count"] >= 1  # the orphan is still reaped, only not judged
        rig.steps()
        normal = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"b{n}")), ["exit"])
        assert normal["refused"] == ["exit"] and "C6" in normal["checks"], "exit 1 is a failure off a hook-off run"

    def test_a_stalled_run_names_what_outlived_it(self, rig, monkeypatch):
        """UX-3726: the deadline runs from the sleeper's start; beside load the build had not begun after a fixed 1.5 s."""
        marker = rig.tmp / "sleeps"

        def once_it_sleeps(*_args, **_opts):
            until = time.monotonic() + 120
            while not marker.exists() and time.monotonic() < until:
                time.sleep(0.02)
            assert marker.exists(), "the build never started"
            marker.unlink()
            return 0.2

        monkeypatch.setattr(lab, "deadline_s", once_it_sleeps)
        sleeper = f"import pathlib, time; pathlib.Path({str(marker)!r}).touch(); time.sleep(60)"
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", sleeper]})
        lb = rig.make()
        meter = self._meter(lb, rig)
        run = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"a{n}")), ["exit"])
        label = run["harness"]["exit"]["label"]
        assert (
            run["refused"] == ["exit"]
            and label.startswith("stalled: outlived by [")
            and label != "stalled: outlived by []"
        )

    def test_a_meter_that_answers_too_late_refuses_the_run_and_the_next_one_passes(self, rig, monkeypatch):
        """UX-3669: a silent meter ended the lab in a TimeoutError; its run is refused with the meter's state."""
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", ORPHAN]})
        lb = rig.make()
        meter, held, step = self._meter(lb, rig), [], lb._step
        left = []

        def stop_it(name):
            if name == "capture_exit" and not held:
                monkeypatch.setattr(
                    lab.Meter.control, "__defaults__", (0.5,)
                )  # not before: a loaded meter's mark takes longer
                os.kill(meter.pid, signal.SIGSTOP)
                held.append(meter.pid)
            if name == "cg_kill":
                left.append(os.path.join(str(lb.cg), f"run-{lb.k - 1}"))
            return step(name)

        monkeypatch.setattr(lb, "_step", stop_it)
        try:
            run = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"a{n}")), ["meter"])
        finally:
            os.kill(meter.pid, signal.SIGCONT)
        assert (run["verdict"], run["refused"]) == ("refused", ["meter"]) and "costs" not in run
        assert re.search(r"^mark: the meter gave no answer in 0\.5 s; .*, then state T, ", run["why"]), run["why"]
        assert run["cache"] == "removed" and left and not os.path.exists(left[0])
        monkeypatch.setattr(lab.Meter.control, "__defaults__", (lab.CONTROL_S,))
        again = judged(lambda n: lb.run_one(spec(), meter=meter, run_dir=self._dir(rig, f"b{n}")), ["C6"])
        assert again["refused"] == []

    def test_the_meter_dir_says_modelled_and_the_sampler_stamps_are_not_in_lab_json(self, rig):
        rig.steps({"element": "e.bst", "argv": [sys.executable, "-c", "pass"]})
        lb = executed(rig, lambda lb: [spec()])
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
            deadline = time.monotonic() + 120  # UX-2289: 30 s ran out beside a whole suite
            while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(0.05)
            assert marker.exists(), f"the build never started; the lab's exit: {proc.poll()}"
            pids = json.loads(marker.read_text())
            meters = list((rig.tmp / "out").rglob("manifest.json"))
            pids["meter"] = json.loads(meters[0].read_text())["pid"]
            started = list(pids.values())
            assert all(alive(p) for p in started)
            proc.send_signal(signal.SIGTERM)
            assert proc.wait(120) != 0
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

        def specs(lb):
            return lab.expand(lb.topo, [], ["off"], [1], 1, c5=True, c0=C0)

        lb = executed(rig, specs)
        return lb, specs(lb)

    def test_the_affinity_tool_reads_4_2_3_and_is_flagged_the_online_tool_is_only_a_suspect(self, rig, monkeypatch):
        lb, specs = self.run_points(rig, monkeypatch)
        assert [s["cpus"] for s in specs] == [C0, C0 // 2, 3 * C0 // 4]
        assert [r["verdict"] for r in lb.runs] == ["passed"] * 3
        c5 = lb.c5_verdicts()
        flagged = {
            (f["tool"], f["form"], tuple(f["reads"])) for f in c5["C5a:off"]["flagged"] if f["observable"] == "children"
        }
        peaks = [(r["_peaks"].get("planted.bst|affine-tool"), r["sampler"]["gap_max_s"]) for r in lb.runs]
        assert ("planted.bst|affine-tool", "c", (4, 2, 3)) in flagged, (c5["C5a:off"], peaks)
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
        meter = lab.Meter(tmp_path / "meter", topo_dir / "bga-topology.json", 8)
        try:
            listen = tmp_path / "l"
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
            meter.stop()
