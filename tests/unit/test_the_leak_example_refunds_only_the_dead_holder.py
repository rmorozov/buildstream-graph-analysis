"""UX-1523: `examples/18-jobserver-leak` run for real in a pid namespace, and its checker held to what it claims.

The example's own `run.sh` and stub `mold` run behind the shipped wrapper in an `unshare -p -f` namespace
(the bst-examples step runs the same files under a real bwrap sandbox); the audit judges them as the
capture does, and `check_leak.py` must accept the ledger. The pool and the cap the sandbox starts with are
what the CI step's `--jobserver` resolves to on 2, 4 and 16 cores, as the capture resolves them. An audit
judging a namespaced pid by the host leaves no refund, which the real-namespace test reads red. The
capture itself - the example's graph through `run_traced_build`, with and without a broker - has one
auditor, never none, and leaves a ledger the checker accepts.
"""

import importlib.util
import json
import os
import pathlib
import re
import select
import shutil
import subprocess
import time

import pytest
import yaml

from bga.cli import resolve_jobserver_ceiling
from tests import jobserver_harness
from tools.jobserver import controller as controller_mod

REPO = pathlib.Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "examples/18-jobserver-leak"
WRAPPERS = REPO / "tools/jobserver/client/wrappers"
RUNNER = "pid:[4026531836]"
SANDBOX = "pid:[4026532999]"

_SPEC = importlib.util.spec_from_file_location("check_leak", EXAMPLE / "check_leak.py")
check_leak = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(check_leak)


def _unshare():
    if not shutil.which("unshare"):
        return None
    for argv in (["unshare", "-p", "-f"], ["unshare", "-r", "-p", "-f"]):
        if subprocess.run([*argv, "true"], capture_output=True, check=False).returncode == 0:
            return argv
    return None


UNSHARE = _unshare()
needs_pidns = pytest.mark.skipif(UNSHARE is None, reason="unshare cannot make a pid namespace on this host")


def _row(event, pid, t, tokens=1, **more):
    return {"event": event, "tool": "mold", "pid": pid, "tokens": tokens, "t": t, "inv": "77", "pidns": SANDBOX} | more


def _good():
    """The ledger the example is built to leave: pid 5 killed holding a token, pid 4 released after 6s."""
    return [
        _row("acquire", 4, 100.0),
        _row("acquire", 5, 101.0),
        _row("leaked", 5, 102.5),
        _row("release", 4, 106.0),
        {"event": "final", "balanced": True, "outstanding": 0, "t": 107.0},
    ]


def _check(rows, invocations=("77",), runner=RUNNER):
    return check_leak.check(rows, set(invocations), runner)


def test_the_ledger_the_example_is_built_to_leave_passes():
    assert _check(_good()) == []


def _without_the_refund(rows):
    return [row for row in rows if row["event"] != "leaked"]


def _refunding_the_live_holder_too(rows):
    return [*rows[:3], _row("leaked", 4, 105.0), *rows[3:]]


def _unbalanced(rows):
    return [*rows[:-1], {**rows[-1], "balanced": False}]


def _still_outstanding(rows):
    return [*rows[:-1], {**rows[-1], "outstanding": 1}]


def _holding_nothing_long(rows):
    return [rows[0], rows[1], rows[2], {**rows[3], "t": 102.9}, rows[4]]


def _refunded_after_the_live_released(rows):
    return [rows[0], rows[1], rows[3], {**rows[2], "t": 106.5}, rows[4]]


@pytest.mark.parametrize(
    "damage",
    [
        _without_the_refund,
        _refunding_the_live_holder_too,
        _unbalanced,
        _still_outstanding,
        _holding_nothing_long,
        _refunded_after_the_live_released,
    ],
)
def test_a_ledger_with_one_fact_wrong_fails(damage):
    assert _check(damage(_good())), damage.__name__


def test_a_killed_holder_that_took_no_token_is_named_as_no_leak_set_up():
    """CI's second reading: the books balance, no `leaked` row, because the killed wrapper held nothing."""
    rows = _without_the_refund(_good())
    rows[1] = {**rows[1], "tokens": 0}
    problems = _check(rows)
    assert len(problems) == 1 and "acquired no token" in problems[0], problems


def test_a_pid_namespace_that_is_the_runners_own_is_vacuous():
    rows = [{**row, "pidns": RUNNER} if "pidns" in row else row for row in _good()]
    assert any("vacuous" in problem for problem in _check(rows))


def test_a_sandbox_the_capture_never_recorded_does_not_join():
    assert any("no sandbox" in problem for problem in _check(_good(), invocations=("78",)))


def test_the_audit_interval_it_counts_in_is_the_pools():
    assert check_leak.AUDIT_INTERVAL_S == controller_mod.JOBSERVER_AUDIT_INTERVAL_S


def _main(tmp_path, capsys, rows):
    ledger, invocations = tmp_path / "ledger.jsonl", tmp_path / "invocations.jsonl"
    ledger.write_text("".join(json.dumps(row) + "\n" for row in rows))
    invocations.write_text(json.dumps({"invocation_id": 77}) + "\n")
    code = check_leak.main([str(ledger), str(invocations)])
    return code, capsys.readouterr().out.splitlines()


def test_a_failing_check_prints_each_non_tick_row_and_the_ticks_after_its_verdict(tmp_path, capsys):
    tick = {"t_us": 99_000_000, "pool": 2, "action": "withdraw", "reason": "psi 12.0>10.0"}
    rows = [tick, *_without_the_refund(_good())]
    rows[-1] |= {"refills": {"wrapper_audit": 0}}
    code, out = _main(tmp_path, capsys, rows)
    verdict = next(n for n, line in enumerate(out) if line.startswith("UX-1523: expected one leaked row"))
    shown = out[verdict + 1 :]
    assert code == 1 and [line.split()[1] for line in shown[:-1]] == ["acquire", "acquire", "release", "final"], out
    assert shown[0] == "  t+1.00s acquire pid=4 tokens=1 inv=77", shown
    assert '"refills": {"wrapper_audit": 0}' in shown[3], shown
    assert shown[-1] == '  pool ticks: {"withdraw (psi 12.0>10.0)": 1}', shown


def test_a_passing_check_prints_its_summary_alone(tmp_path, capsys):
    assert _main(tmp_path, capsys, _good()) == (0, [check_leak.summary(_good(), os.readlink("/proc/self/ns/pid"))])


def _step(name):
    jobs = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())["jobs"]
    return next(step for step in jobs["bst-examples"]["steps"] if step.get("name", "").startswith(name))


def _ci_pool(cores):
    """`(ceiling, seed)` the CI step's `--jobserver` gives a runner of `cores`; the tracer's cap is the ceiling."""
    value = re.search(r"--jobserver (\S+)", _step("Build + capture 18-jobserver-leak")["run"]).group(1)
    _, ceiling, seed = resolve_jobserver_ceiling(value, [], cores)
    return ceiling, seed


def test_the_ci_step_stages_captures_and_checks_what_it_claims():
    run = _step("Build + capture 18-jobserver-leak")["run"]
    assert "set -euo pipefail" in run
    assert "stage_applets.sh" in run
    assert "bga capture run" in run and "BST_TRACE_WRAPPER_CAP" not in run
    assert "--invocation-log" in run
    assert re.search(r'^\s*python3 "\$PROJ/check_leak\.py" .*2>&1 \| tee', run, re.MULTILINE), run


def test_the_ci_notice_prints_what_was_observed_and_warns_when_nothing_was():
    step = _step("18's leak check")
    assert step["if"] == "always()"
    assert "::notice" in step["run"] and "::warning" in step["run"]


@pytest.mark.parametrize("cores", [1, 2, 4, 16, 64])
def test_the_ci_pool_seeds_both_holders_on_any_core_count(cores):
    ceiling, seed = _ci_pool(cores)
    assert seed >= 2 and ceiling > seed, (cores, ceiling, seed)


def _run_example(tmp_path, cores):
    """The example's files, one sandbox, the audit polling as the controller does; the ledger and its sandbox."""
    ceiling, seed = _ci_pool(cores)
    fifo = tmp_path / "jobserver"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"+" * seed)
    work = tmp_path / "work"
    shutil.copytree(EXAMPLE / "files/leak", work)
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    controller = controller_mod.PoolController(fd, ceiling, capacity=10**6, ledger_path=str(ledger), psi_paths=paths)
    env = {
        **os.environ,
        "PATH": f"{WRAPPERS}{os.pathsep}{os.environ['PATH']}",
        "MAKEFLAGS": f"--jobserver-auth=fifo:{fifo}",
        "BST_TRACE_WRAPPER_CAP": str(ceiling),
        "BST_TRACE_JOBSERVER_LEDGER": str(ledger),
        "BGA_WRAPPER_ACQUIRE_MS": "2000",
        "BST_TRACE_ELEMENT": "leak.bst",
        "LEAK_LIVE_S": "4",
    }
    outer = 'BST_TRACE_INVOCATION=$$; export BST_TRACE_INVOCATION; exec "$@"'
    proc = subprocess.Popen(["sh", "-c", outer, "shim", *UNSHARE, "sh", "run.sh"], cwd=work, env=env)
    deadline = time.monotonic() + 40
    while proc.poll() is None and time.monotonic() < deadline:
        controller.audit_leaks()
        time.sleep(0.25)
    if proc.poll() is None:
        proc.kill()
        pytest.fail("the example's sandbox never finished")
    controller.stop()
    os.close(fd)
    return [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()], {str(proc.pid)}


@needs_pidns
@pytest.mark.timeout(90)
@pytest.mark.parametrize("cores", [2, 4, 16])
def test_the_example_in_a_real_pid_namespace_leaves_the_ledger_it_claims(tmp_path, cores):
    rows, invocations = _run_example(tmp_path, cores)
    assert _check(rows, invocations, os.readlink("/proc/self/ns/pid")) == [], rows


def _example_graph():
    """`(kinds, deps)` of the example's own elements, as `bst show` gives the capture."""
    kinds, deps = {}, {}
    for path in sorted((EXAMPLE / "elements").glob("*.bst")):
        element = yaml.safe_load(path.read_text())
        kinds[path.name] = element["kind"]
        deps[path.name] = [dep if isinstance(dep, str) else dep["filename"] for dep in element.get("depends", [])]
    return kinds, deps


def _take(fd, within=10.0):
    """One byte off the nonblocking pool, waiting for one (UX-1996: a broker or the seed can leave it empty a moment)."""
    end = time.monotonic() + within
    while True:
        try:
            return os.read(fd, 1)
        except BlockingIOError:
            if time.monotonic() >= end:
                raise
            select.select([fd], [], [], end - time.monotonic())


class _Sandbox:
    """The build: two wrapper holders as `run.sh` leaves them - the live one's sandbox alive, the dead one's gone."""

    gone = ""

    def __init__(self, cmd, cwd=None, env=None, **_kw):
        fifo = env["BST_TRACE_JOBSERVER"]
        ledger = pathlib.Path(fifo).parent / "jobserver_ledger.jsonl"
        fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
        live = {"inv": str(os.getpid()), "element": "leak.bst"}
        start = time.time()
        rows = [_row("acquire", 4, start, len(_take(fd)), **live)]
        rows.append(_row("acquire", 30, time.time(), len(_take(fd)), inv=_Sandbox.gone, element="leak.bst"))
        with ledger.open("a", encoding="utf-8") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in rows)
        while time.time() < start + 12 and (time.time() < start + 3.2 or "leaked" not in ledger.read_text()):
            time.sleep(0.1)
        os.write(fd, b"+")
        os.close(fd)
        with ledger.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(_row("release", 4, time.time(), **live)) + "\n")

    def wait(self):
        return 0


def test_a_take_waits_for_a_byte_the_pool_has_not_got_yet(tmp_path):
    """UX-1996: the sandbox's read waits on the pool, not on its timing - a byte written 0.3 s late is taken."""
    fifo = tmp_path / "pool"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    late = subprocess.Popen(["sh", "-c", f"sleep 0.3; printf + > {fifo}"])
    try:
        assert _take(fd) == b"+"
    finally:
        late.kill()  # a writer opening after the pool closed would block for good
        late.wait()
        os.close(fd)


@pytest.mark.timeout(60)
@pytest.mark.parametrize(
    ("admission", "kinds", "plan"),
    [("", True, False), ("1", True, False), ("", False, True), ("", True, True)],
    ids=["", "1", "plan-no-kinds", "plan-missing-with-kinds"],
)
def test_the_capture_audits_the_dead_holder_with_or_without_a_broker(tmp_path, monkeypatch, admission, kinds, plan):
    """The CI step's capture (the example's graph, `--jobserver 4`) leaves a ledger `check_leak` accepts; `plan` is a missing `--plan`."""
    from tools import bst_native_build_tracer as tracer

    gone = subprocess.Popen(["true"])
    gone.wait()
    monkeypatch.setattr(_Sandbox, "gone", str(gone.pid))
    monkeypatch.setenv("BGA_ADMISSION", admission)
    for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
        monkeypatch.setattr(tracer, name, lambda _path: None)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda _dir: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "read_cached_build_log", lambda argv, project_dir: None)
    monkeypatch.setattr(tracer.subprocess, "Popen", _Sandbox)
    jobserver_harness.patch_actors(monkeypatch, "_PSI_CPU_PATH", str(tmp_path / "no-psi"))
    jobserver_harness.patch_actors(monkeypatch, "_PSI_MEMORY_PATH", str(tmp_path / "no-mem"))
    (tmp_path / "proj").mkdir()
    graph_kinds, deps = _example_graph()
    ledger = tmp_path / "ledger.jsonl"
    build = (str(tmp_path / "proj"), ["bst", "build", "all.bst"], str(tmp_path / "trace.log"))
    graph = {"jobserver": 4, "element_kinds": graph_kinds if kinds else {}, "element_deps": deps}
    if plan:
        graph["plan_path"] = str(tmp_path / "missing-analyze.json")
    brokered = bool(admission) or (plan and kinds)
    assert tracer.run_traced_build(*build, **graph, jobserver_ledger_path=str(ledger)) == 0
    rows = [json.loads(line) for line in ledger.read_text().splitlines() if line.strip()]
    finals = {row["source"]: row for row in rows if row.get("event") == "final"}
    assert list(finals) == (["controller", "broker"] if brokered else ["controller"]), finals
    assert (finals["controller"]["unknown"] == controller_mod._BROKERS_VERDICT) is brokered, "one auditor, never none"
    assert _check(rows, {str(os.getpid()), _Sandbox.gone}, os.readlink("/proc/self/ns/pid")) == [], rows
