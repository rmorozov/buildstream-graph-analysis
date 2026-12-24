"""UX-2354 track B: a jobserver capture execs bst beside its `bst show` when bst's max-jobs is predictable, and
no sandbox joins before the show lands or after it read a max-jobs the pool did not open at."""

import _thread
import contextlib
import glob
import itertools
import json
import os
import pathlib
import random
import shutil
import signal
import subprocess
import sys
import threading
import time

import pytest

from tests.unit.test_a_wheel_carries_its_hook_prebuilt_or_compiles_it import stamped  # noqa: F401
from tools import bst_native_build_tracer as tracer
from tools import bst_show_beside as beside_mod
from tools.jobserver.shim_policy import await_show
from tools.native_trace import bwrap_shim

REPO = pathlib.Path(__file__).resolve().parents[2]
CORES = 7  # the affinity each config row sees: no row's value, and under bst's cap of 8
FAKE_BST = r'''#!@PY@
import json, os, signal, sys, time
mode = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "mode.json")))
if "show" not in sys.argv:
    sys.exit(0)
if mode.get("grandchild") and os.fork() == 0:
    os.setpgrp()  # buildbox-casd's own group, in the show's session
    if mode.get("close_stdio"):
        os.close(1); os.close(2)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    open(mode["grandchild"], "w").write(str(os.getpid()))
    if mode.get("main_thread_exits"):  # /proc reads it Z while its other thread runs
        import ctypes, threading
        threading.Thread(target=time.sleep, args=(60,)).start()
        ctypes.CDLL(None).pthread_exit(None)
    while mode.get("storm"):  # a member forking while the teardown sweeps
        if os.fork() == 0:
            time.sleep(60)
            os._exit(0)
        time.sleep(0.001)
    time.sleep(60)
    os._exit(0)
out = "".join("@US@".join([n, "cmake", f"max-jobs: {j}\nnotparallel: {p}\n", "{}", "[]", "[]"]) + "@RS@"
              for n, j, p in mode["records"])
if mode.get("half"):
    sys.stdout.write(out[: len(out) // 2]); sys.stdout.flush(); os.kill(os.getpid(), signal.SIGKILL)
time.sleep(mode.get("delay", 0))
sys.stdout.write(out)
sys.exit(mode.get("rc", 0))
'''


def _records(*jobs, notparallel_last=False):
    rows = [[f"e{i}.bst", j, False] for i, j in enumerate(jobs)]
    if notparallel_last:
        rows.append(["narrow.bst", 1, True])
    return rows


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A project with no options, a fake `bst` beside it, and a config file reading max-jobs 4."""
    proj, xdg, bin_dir = tmp_path / "proj", tmp_path / "xdg", tmp_path / "bin"
    for d in (proj, xdg, bin_dir):
        d.mkdir()
    (proj / "project.conf").write_text("name: p\nmin-version: 2.0\nelement-path: elements\n")
    (xdg / "buildstream2.conf").write_text("build:\n  max-jobs: 4\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg))
    bst = bin_dir / "bst"
    bst.write_text(
        FAKE_BST.replace("@PY@", sys.executable).replace("@US@", tracer.FIELD_SEP).replace("@RS@", tracer.RECORD_SEP)
    )
    bst.chmod(0o755)
    return proj, bst


def _mode(bst, **mode):
    mode.setdefault("records", _records(4, 4, notparallel_last=True))
    (bst.parent / "mode.json").write_text(json.dumps(mode))


def _beside(proj, bst, plan=None):
    return tracer.show_beside_for(str(proj), [str(bst), "build", "all.bst"], 8, plan)


CONFIG_ROWS = [
    ({}, [], "xdg", CORES),
    ({"xdg/buildstream2.conf": "build:\n  max-jobs: 0\n"}, [], "xdg", CORES),
    ({"xdg/buildstream2.conf": "build:\n  max-jobs: 2\n"}, ["--max-jobs", "0"], "xdg", CORES),
    (
        {"xdg/buildstream2.conf": "scheduler: {}\n", "xdg/buildstream.conf": "build:\n  max-jobs: 2\n"},
        [],
        "xdg",
        CORES,
    ),
    ({"home/.config/buildstream2.conf": "build:\n  max-jobs: 3\n"}, [], "", 3),
    ({}, ["--max-jobs", "3"], "xdg", 3),
    ({}, ["--max-jobs=3"], "xdg", 3),
    ({}, ["--max-jobs", "2", "--max-jobs", "5"], "xdg", 5),
    ({"proj/cfg/buildstream2.conf": "build:\n  max-jobs: 3\n"}, [], "cfg", 3),
    ({"proj/my.conf": "build:\n  max-jobs: 5\n"}, ["-c", "my.conf"], "xdg", 5),
    ({"proj/my.conf": "build:\n  max-jobs: 5\n"}, ["--config=my.conf"], "xdg", 5),
]
CONFIG_IDS = [
    "nothing",
    "conf-zero",
    "argv-zero-over-conf",
    "first-file-only",
    "empty-xdg-is-home",
    "argv",
    "argv-equals",
    "argv-last-wins",
    "relative-xdg-against-project",
    "config-against-project",
    "config-equals",
]


def _config_row(tmp_path, files, argv, xdg):
    """The row's files under `tmp_path`; returns bst's argv and the environment both readers see."""
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    (tmp_path / "proj").mkdir(parents=True, exist_ok=True)
    return ["bst", *argv, "build", "x.bst"], {"XDG_CONFIG_HOME": str(tmp_path / xdg) if xdg == "xdg" else xdg}


class TestTheConfigRowsPredictBstsOwnValue:
    """Pass 2's five rows, `--max-jobs`, pass 3's argv and path rows; bst 2.8.2 read each by hand (UX-2354)."""

    @pytest.mark.parametrize(("files", "argv", "xdg", "expected"), CONFIG_ROWS, ids=CONFIG_IDS)
    def test_the_row(self, tmp_path, monkeypatch, files, argv, xdg, expected):
        cmd, environ = _config_row(tmp_path, files, argv, xdg)
        monkeypatch.setenv("HOME", str(tmp_path / "home"))
        monkeypatch.chdir(tmp_path)  # the predictor's own cwd is not bst's
        monkeypatch.setattr(beside_mod.os, "sched_getaffinity", lambda pid: set(range(CORES)))
        assert beside_mod.predict_max_jobs(str(tmp_path / "proj"), cmd, environ) == expected

    @pytest.mark.bst
    @pytest.mark.skipif(shutil.which("bst") is None, reason="bst not found on PATH")
    def test_every_row_matches_the_installed_bsts_own_max_jobs(self, tmp_path, monkeypatch):
        """Guard audit: the installed BuildStream, not a hand reading, says each row's max-jobs (a pin's drift reds)."""
        from tests.unit._bst_env import isolated_bst_env

        differ = []
        for i, (files, argv, xdg, _expected) in enumerate(CONFIG_ROWS):
            root = tmp_path / CONFIG_IDS[i]
            cmd, environ = _config_row(root, files, argv, xdg)
            (root / "proj" / "project.conf").write_text("name: p\nmin-version: 2.0\nelement-path: elements\n")
            (root / "proj" / "elements").mkdir()
            (root / "proj" / "elements" / "x.bst").write_text("kind: stack\n")
            env = isolated_bst_env(root / "home", XDG_CACHE_HOME=str(root / "cache"), **environ)
            show = [*cmd[:-2], "--no-colors", "show", "--deps", "none", "--format", "%{vars}", "x.bst"]
            done = subprocess.run(show, cwd=root / "proj", env=env, capture_output=True, text=True, timeout=120)
            assert done.returncode == 0, (CONFIG_IDS[i], done.stderr[-2000:])
            real = int(next(ln.split(":")[1] for ln in done.stdout.splitlines() if ln.startswith("max-jobs:")))
            monkeypatch.setenv("HOME", str(root / "home"))
            predicted = beside_mod.predict_max_jobs(str(root / "proj"), cmd, environ)
            if predicted != real:
                differ.append((CONFIG_IDS[i], predicted, real))
        assert differ == [], f"predict_max_jobs against bst's own (row, predicted, bst): {differ}"


LOGDIR_ROWS = [  # (config text, XDG_CACHE_HOME set): where bst's casd writes its log
    ("", True),
    ("", False),
    ("logdir: /ABS/mylogs\n", True),
    ("logdir: ~/hlogs\n", True),
    ("logdir: ${XDG_CACHE_HOME}/x/logs\n", False),
    ("cachedir: /ABS/othercache\n", True),
]


class TestTheCasdLogsAreReadyForTwoBsts:
    """bst's CASDProcessManager lists, then makedirs or removes: two bsts on one cache race there (UX-2354)."""

    def test_a_cold_cache_gets_the_dir_and_a_full_one_keeps_the_newest(self, tmp_path):
        cold, full = tmp_path / "cold" / "_casd", tmp_path / "full"
        full.mkdir()
        names = [f"{1766000000 + i}.{i}.log" for i in range(12)]
        for name in names:
            (full / name).write_text("")
        assert beside_mod.ready_casd_logs(str(cold)) and cold.is_dir()
        assert beside_mod.ready_casd_logs(str(full)) and sorted(os.listdir(full)) == names[-beside_mod.CASD_KEPT :]

    @pytest.mark.bst
    @pytest.mark.parametrize("warm", [0, 10], ids=["cold", "ten-logs"])
    def test_two_rotations_from_one_listing_neither_make_nor_remove(self, tmp_path, monkeypatch, warm):
        cpm = pytest.importorskip("buildstream._cas.casdprocessmanager")
        logs = tmp_path / "logs" / "_casd"
        for i in range(warm):
            logs.mkdir(parents=True, exist_ok=True)
            (logs / f"{1766000000 + i}.log").write_text("")
        assert beside_mod.ready_casd_logs(str(logs))
        listed, real = [], os.listdir

        def one_listing(path):  # both bsts list before either acts
            if not listed:
                try:
                    listed.append(real(path))
                except OSError as error:
                    listed.append(error)
            if isinstance(listed[0], OSError):
                raise listed[0]
            return list(listed[0])

        def refused(*args, **kwargs):
            raise AssertionError(f"a rotation raced: {args}")

        monkeypatch.setattr(cpm.os, "listdir", one_listing)
        monkeypatch.setattr(cpm.os, "makedirs", refused)
        monkeypatch.setattr(cpm.os, "remove", refused)
        for start in (1.0, 2.0):
            stub = type("M", (), {"_log_dir": str(logs), "_start_time": 1767000000 + start})()
            pathlib.Path(cpm.CASDProcessManager._rotate_and_get_next_logfile(stub)).write_text("")

    def test_an_unresolvable_log_dir_keeps_the_show_first(self, project, monkeypatch, tmp_path):
        proj, bst = project
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
        assert _beside(proj, bst) is not None and (tmp_path / "cache" / "buildstream" / "logs" / "_casd").is_dir()
        monkeypatch.setattr(tracer, "casd_log_dir", lambda *a: None)
        assert _beside(proj, bst) is None

    @pytest.mark.bst
    @pytest.mark.skipif(shutil.which("bst") is None, reason="bst not found on PATH")
    def test_every_row_names_the_dir_the_installed_bsts_casd_logs_in(self, tmp_path, monkeypatch):
        from tests.unit._bst_env import isolated_bst_env

        differ = []
        for i, (conf, cache) in enumerate(LOGDIR_ROWS):
            root = tmp_path / f"row{i}"
            (root / "xdg").mkdir(parents=True)
            (root / "xdg" / "buildstream2.conf").write_text(conf.replace("/ABS", str(root)))
            (root / "proj" / "elements").mkdir(parents=True)
            (root / "proj" / "project.conf").write_text("name: p\nmin-version: 2.0\nelement-path: elements\n")
            (root / "proj" / "elements" / "x.bst").write_text("kind: stack\n")
            environ = {"XDG_CONFIG_HOME": str(root / "xdg"), "HOME": str(root / "home")}
            if cache:
                environ["XDG_CACHE_HOME"] = str(root / "cache")
            env = isolated_bst_env(root / "home", **environ)
            if not cache:
                env.pop("XDG_CACHE_HOME", None)
            show = ["bst", "--no-colors", "show", "--deps", "none", "x.bst"]
            done = subprocess.run(show, cwd=root / "proj", env=env, capture_output=True, text=True, timeout=120)
            assert done.returncode == 0, (i, done.stderr[-2000:])
            monkeypatch.setenv("HOME", str(root / "home"))
            monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
            predicted = beside_mod.casd_log_dir(str(root / "proj"), ["bst", "build", "x.bst"], environ)
            written = sorted(str(p.parent) for p in root.rglob("_casd/*.log"))
            if written != [predicted]:
                differ.append((i, predicted, written))
        assert differ == [], f"casd_log_dir against bst's own (row, predicted, written): {differ}"


OPTION = "options:\n  j:\n    type: enum\n    values: ['2']\n    default: '2'\n    variable: max-jobs\n"


class TestTheGateKeepsTheShowFirst:
    @pytest.mark.parametrize(
        ("conf", "argv", "reason"),
        [
            ("", ["build", "x.bst"], None),
            (
                "options:\n  jobs:\n    type: enum\n    values: ['2', '6']\n    default: '2'\n    variable: max-jobs\n",
                ["build", "x.bst"],
                "option",
            ),
            (
                'options:\n  jobs:\n    type: enum\n    values: ["2"]\n    default: "2"\n    variable: "max-jobs"\n',
                ["build", "x.bst"],
                "option",
            ),
            (
                "options:\n  lines:\n    type: enum\n    values: ['1']\n    default: '1'\n    variable: giant_lines\n",
                ["build", "x.bst"],
                None,
            ),
            ("(@): other.yml\n", ["build", "x.bst"], "include"),
            ("", ["build", "j.bst:x.bst"], "junction-target"),
            ("", ["build"], "no-target"),
            ("", ["show", "x.bst"], "not-build"),
        ],
        ids=["plain", "option", "quoted-option", "other-option", "include", "junction", "no-target", "not-build"],
    )
    def test_the_row(self, tmp_path, conf, argv, reason):
        (tmp_path / "project.conf").write_text("name: p\n" + conf)
        cmd = ["bst", *argv]
        got = beside_mod.serial_reason(str(tmp_path), cmd, tracer._cmd_targets(cmd))
        assert got == reason

    def test_dash_c_reads_the_project_bst_reads(self, tmp_path):
        (tmp_path / "project.conf").write_text("name: wrap\n")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "project.conf").write_text(
            "name: p\noptions:\n  j:\n    type: enum\n    values: ['2']\n    default: '2'\n    variable: max-jobs\n"
        )
        cmd = ["bst", "-C", "sub", "build", "x.bst"]
        assert beside_mod.serial_reason(str(tmp_path), cmd, ["x.bst"]) == "option"

    @pytest.mark.parametrize("which", ["plan", "patch"])
    def test_a_plan_or_patch_keeps_the_show_first(self, project, which):
        proj, bst = project
        cmd = [str(bst), "build", "all.bst"]
        cmd = tracer.Launched(cmd, cmd) if which == "patch" else cmd
        assert tracer.show_beside_for(str(proj), cmd, 8, "plan.json" if which == "plan" else None) is None
        assert tracer.show_beside_for(str(proj), [str(bst), "build", "all.bst"], 8, None) is not None

    @pytest.mark.parametrize("conf", ["", OPTION], ids=["beside", "option"])
    def test_main_runs_the_show_first_only_when_the_gate_refuses(self, project, monkeypatch, conf):
        proj, bst = project
        (proj / "project.conf").write_text("name: p\n" + conf)
        calls, seen = [], {}
        monkeypatch.setattr(
            tracer, "read_jobserver_metadata_for_build", lambda *a: calls.append(a) or (4, None, None, {}, {})
        )
        monkeypatch.setattr(tracer, "run_traced_build", lambda *a, **kw: seen.update(kw) or 0)
        raw_log = proj / "raw.log"
        raw_log.write_bytes(b"")
        argv = ["run", "--raw-log", str(raw_log), "--jobserver", "8", str(proj), str(proj / "r.json")]
        tracer.main([*argv, "--", str(bst), "build", "all.bst"])
        assert seen["project_max_jobs"] == 4
        if conf:
            assert len(calls) == 1 and seen["show_beside"] is None
        else:
            assert calls == [], "the beside path ran a show before bst"
            assert isinstance(seen["show_beside"], beside_mod.ShowBeside)


def _await(environ, out):
    await_show(environ)
    out["at"] = time.monotonic()


class TestTheLatch:
    @pytest.mark.parametrize("order", ["shim-first", "close-first"])
    def test_is_read_in_both_orders(self, project, order):
        proj, bst = project
        _mode(bst, delay=0.4)
        beside = _beside(proj, bst)
        env = beside.start(str(proj))
        environ, out = dict(env, BST_TRACE_JOBSERVER="/fifo"), {}
        if order == "close-first":
            beside._thread.join(10)
        shim = threading.Thread(target=_await, args=(environ, out), daemon=True)
        shim.start()
        shim.join(5)
        beside.stop(False)
        assert not shim.is_alive(), "the shim never returned from the latch"
        assert beside.closes == 1 and beside.writes == 1
        assert os.stat(beside.ready_path).st_mtime <= time.time()
        assert environ.get("BST_TRACE_JOBSERVER") == "/fifo" and environ["BST_TRACE_PROJECT_MAX_JOBS"] == "4"
        assert environ["BST_TRACE_ELEMENT_KINDS"].startswith(beside.directory)


class TestWhatTheShowReads:
    def test_a_show_exiting_1_still_writes_ready_json(self, project):
        proj, bst = project
        _mode(bst, rc=1)
        beside = _beside(proj, bst)
        environ = dict(beside.start(str(proj)), BST_TRACE_JOBSERVER="/fifo")
        beside.stop(False)
        await_show(environ)
        assert beside.writes == 1 and beside.read[2]["reason"] == "exit"
        assert "BST_TRACE_ELEMENT_KINDS" not in environ and environ.get("BST_TRACE_JOBSERVER") == "/fifo"

    @pytest.mark.parametrize("records", [_records(6, 6), _records(4, 2, 4)], ids=["all-six", "a-junction-two"])
    def test_a_max_jobs_the_pool_did_not_open_at_joins_no_sandbox(self, project, tmp_path, capsys, records):
        proj, bst = project
        _mode(bst, records=records)
        beside = _beside(proj, bst)
        environ = dict(beside.start(str(proj)), BST_TRACE_JOBSERVER="/fifo")
        beside.stop(False)
        await_show(environ)
        assert beside.mismatch and environ["BST_TRACE_JOBSERVER_REFUSED"] == "max_jobs_mismatch"
        assert "BST_TRACE_JOBSERVER" not in environ, "a sandbox joined a pool opened at another max-jobs"
        tracer.beside_products(beside, 8)
        assert "(max_jobs_mismatch)" in capsys.readouterr().err

    def test_the_decision_row_names_the_refusal(self, tmp_path, monkeypatch):
        monkeypatch.setenv("BST_TRACE_JOBSERVER_REFUSED", "max_jobs_mismatch")
        log = tmp_path / "decisions.jsonl"
        bwrap_shim.record_jobserver_decision(str(log), ["--setenv", "MAKEFLAGS", "-j4"], "giant.bst", 4)
        assert json.loads(log.read_text().strip().splitlines()[-1].lstrip("\x1e"))["refused"] == "max_jobs_mismatch"

    def test_a_last_record_with_notparallel_reads_the_base_value(self, project):
        proj, bst = project
        _mode(bst, records=_records(4, notparallel_last=True))
        beside = _beside(proj, bst)
        beside.start(str(proj))
        beside.stop(False)
        assert beside.seen == {"e0.bst": 4} and beside.mismatch == {}

    def test_a_show_killed_mid_write_is_not_parsed(self, project):
        proj, bst = project
        _mode(bst, half=True)
        beside = _beside(proj, bst)
        beside.start(str(proj))
        beside.stop(False)
        assert beside.read[1] is None and beside.read[2]["reason"] == "exit" and beside.seen == {}


def _alive(pid: int) -> bool:
    """Any thread of it not Z or X: a process whose main thread exited reads Z in its own stat."""
    try:
        return any(
            (pathlib.Path(task) / "stat").read_text().rpartition(")")[2].split()[0] not in "ZX"
            for task in glob.glob(f"/proc/{pid}/task/*")
        )
    except OSError:
        return False


def test_the_teardown_kills_a_daemon_that_left_the_shows_group(project, tmp_path):
    proj, bst = project
    marker = tmp_path / "grandchild.pid"
    _mode(bst, delay=60, grandchild=str(marker))
    beside = _beside(proj, bst)
    beside.start(str(proj))
    for _ in range(200):
        if marker.exists() and marker.read_text():
            break
        time.sleep(0.02)
    pid = int(marker.read_text())
    began = time.monotonic()
    beside.stop(True)
    for _ in range(50):
        if not _alive(pid):
            break
        time.sleep(0.02)
    assert not _alive(pid), "a setpgrp'd child of the show outlived the teardown"
    assert time.monotonic() - began < beside_mod.GRACE_S + 2
    assert beside.proc.returncode is not None and beside.closes == 1


@pytest.mark.parametrize("stdio", ["held", "closed", "storm", "threaded"])
def test_a_daemon_outliving_a_show_that_exited_by_itself_is_swept(project, tmp_path, stdio):
    """Held: the daemon keeps the show's pipe open; closed: the show was read whole. Either way its zombie pins the sid."""
    proj, bst = project
    marker = tmp_path / "grandchild.pid"
    _mode(
        bst,
        grandchild=str(marker),
        close_stdio=stdio != "held",
        storm=stdio == "storm",
        main_thread_exits=stdio == "threaded",
    )
    beside = _beside(proj, bst)
    beside.start(str(proj))
    for _ in range(200):
        if marker.exists() and marker.read_text():
            break
        time.sleep(0.02)
    pid = int(marker.read_text())
    if stdio != "held":
        beside._thread.join(10)
        assert not beside._thread.is_alive() and beside.read[1], "the show's records were not read"
    assert beside._wait_exit(10) and beside._waited(), "the show is not an unreaped zombie before the teardown"
    beside.stop(True)
    for _ in range(50):
        if not _alive(pid):
            break
        time.sleep(0.02)
    assert not _alive(pid), f"a setpgrp'd daemon outlived a show that exited first ({stdio})"
    assert not beside_mod.session_pids(beside.proc.pid), f"a member of the show's session outlived it ({stdio})"


def test_two_kills_at_once_sweep_only_while_the_show_is_unreaped(project, monkeypatch):
    """The thread's timeout kill and the teardown's: the second must find the show reaped, never sweep after it."""
    proj, bst = project
    _mode(bst)
    beside = _beside(proj, bst)
    beside.start(str(proj))
    beside._thread.join(10)
    sweep, late = beside._sweep, []

    def slow_sweep():
        sweep()
        time.sleep(0.2)
        late.append(beside.proc.returncode is not None or beside._waited() is False)

    monkeypatch.setattr(beside, "_sweep", slow_sweep)
    second = threading.Timer(0.05, beside.kill)
    second.start()
    beside.kill()
    second.join(5)
    assert late == [False], f"a sweep ended after the show was reaped: {late}"


def test_a_show_reaped_under_the_drain_reads_its_own_rc(tmp_path, monkeypatch):
    beside = beside_mod.ShowBeside(str(tmp_path), 4, read=None, products=None)
    beside.proc = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.exit(3)"], stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )
    beside.proc.stdout.read()
    beside._wait_exit(10)
    monkeypatch.setattr(beside, "_waited", lambda: False)  # the teardown's reap landing inside the poll
    assert beside._drain(beside.proc, time.monotonic() + 10)[0] == 3


@pytest.mark.parametrize("interrupted", [False, True])
def test_stop_waits_for_the_products_when_thread_join_lies(project, interrupted):
    """3.11/3.12: a KeyboardInterrupt in Thread.join(timeout) marks the live thread stopped; join returns at once."""
    proj, bst = project
    _mode(bst, delay=0.3)
    beside = _beside(proj, bst)
    products = beside._products
    beside._products = lambda *a: (time.sleep(0.3), products(*a))[1]  # the thread still busy after the show
    beside.start(str(proj))
    beside._thread.join = lambda *a, **k: None
    beside.stop(interrupted)
    assert beside.writes == 1 and os.path.exists(beside.ready_path), "stop returned before the ready thread wrote"
    if not interrupted:
        assert beside.proc.returncode == 0 and beside.read[1], "a build that ended first did not wait for the show"


STORM = r"""
import os, signal, sys, tempfile, threading, time
sys.path.insert(0, sys.argv[1])
from tools.bst_show_beside import ShowBeside
waits = {threading.Event.wait.__code__, threading.Thread.join.__code__, ShowBeside._wait_done.__code__}
armed = False
def interrupt(sig, frame):  # every KeyboardInterrupt lands inside a wait of stop() or _end
    while armed and frame is not None:
        if frame.f_code in waits:
            raise KeyboardInterrupt
        frame = frame.f_back
signal.signal(signal.SIGALRM, interrupt)
beside = ShowBeside("/nonexistent", 1, lambda run: (time.sleep(0.5), ("r",))[1], lambda r, d: {}, timeout=5)
beside.start(tempfile.mkdtemp(dir=sys.argv[2]))
threading.Timer(1.0, lambda: globals().update(armed=False)).start()
armed = True
signal.setitimer(signal.ITIMER_REAL, 0.0001, 0.0001)
beside.stop(False)
signal.setitimer(signal.ITIMER_REAL, 0)
print(beside.writes, beside.closes, beside._fd)
"""


@pytest.mark.parametrize("run", range(3))
def test_an_interrupt_storm_in_stops_waits_neither_hangs_nor_strands_the_latch(tmp_path, run):
    """Breaker: Event.wait's condition lock strands under an interrupt (hang, or RuntimeError with the latch open)."""
    done = subprocess.run(
        [sys.executable, "-c", STORM, str(REPO), str(tmp_path)], capture_output=True, text=True, timeout=30
    )
    assert done.returncode == 0 and done.stdout.split() == ["1", "1", "None"], (done.returncode, done.stderr[-800:])


def test_the_exec_precedes_the_shows_exit(stamped, project, monkeypatch, tmp_path):  # noqa: F811
    proj, bst = project
    _mode(bst, delay=0.6)
    beside = _beside(proj, bst)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda d: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "probe_bwrap_shim", lambda p: None)
    seen = {}

    def fake_start(cmd, keeper, cwd=None, env=None):
        seen.update(closes=beside.closes, ready=os.path.exists(beside.ready_path))
        seen["latch"] = env.get("BST_TRACE_SHOW_LATCH")
        return type("P", (), {"wait": lambda self: 0})()

    monkeypatch.setattr(tracer, "start_build", fake_start)
    tracer._HEAD.clear()
    cmd = [str(bst), "build", "all.bst"]
    tracer.run_traced_build(str(proj), cmd, str(tmp_path / "raw.log"), jobserver=8, show_beside=beside)
    assert seen["latch"], "bst's env carries no latch"
    assert seen["closes"] == 0 and not seen["ready"], "bst exec'd after the show had landed"
    assert beside.closes == 1 and beside.writes == 1 and beside.proc.returncode == 0
    assert beside.read[1] and _thread_ends(beside)


def test_an_interrupt_while_the_products_are_read_still_copies_the_books(stamped, project, monkeypatch, tmp_path):  # noqa: F811
    proj, bst = project
    _mode(bst)
    beside = _beside(proj, bst)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda d: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "probe_bwrap_shim", lambda p: None)
    monkeypatch.setattr(tracer, "start_build", lambda *a, **kw: type("P", (), {"wait": lambda self: 0})())
    real = tracer.beside_products

    def interrupted(*args):
        os.kill(os.getpid(), signal.SIGINT)  # a Ctrl-C landing between the show's stop and the books
        time.sleep(0.1)
        return real(*args)

    monkeypatch.setattr(tracer, "beside_products", interrupted)
    status = tmp_path / "status.json"
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        with pytest.raises(tracer.CaptureInterrupted):
            tracer.run_traced_build(
                str(proj),
                [str(bst), "build", "all.bst"],
                str(tmp_path / "raw.log"),
                jobserver=8,
                jobserver_status_path=str(status),
                show_beside=beside,
            )
    finally:
        signal.signal(signal.SIGINT, previous)
    assert status.exists(), "the interrupt dropped the pool's status: the books were never copied"


def test_a_show_that_exited_by_itself_is_never_signalled(project, monkeypatch):
    proj, bst = project
    _mode(bst)
    beside = _beside(proj, bst)
    beside.start(str(proj))
    beside._thread.join(10)
    sent = []
    monkeypatch.setattr(beside_mod.os, "killpg", lambda *a: sent.append(("killpg", a)))
    monkeypatch.setattr(beside_mod.os, "kill", lambda *a: sent.append(("kill", a)))
    beside.stop(False)
    beside.stop(True)
    assert sent == [], f"a reaped show's pid was signalled: {sent}"


def _ns_last_pid_writable(path: str = "/proc/sys/kernel/ns_last_pid") -> bool:
    """The write itself: root without CAP_CHECKPOINT_RESTORE passes os.access and gets EPERM (main's cgroup step)."""
    try:
        with open(path) as handle:
            last = handle.read().strip()
        with open(path, "w") as handle:  # its own value back: only a hint for the next pid
            handle.write(last)
    except OSError:
        return False
    return True


def test_the_pid_reuse_probe_tries_the_write(monkeypatch):
    real = open

    def refused(path, mode="r", *args, **kwargs):
        if "w" in mode and str(path).endswith("ns_last_pid"):
            raise PermissionError(1, "Operation not permitted")
        return real(path, mode, *args, **kwargs)

    monkeypatch.setattr(os, "access", lambda *a, **k: True)
    monkeypatch.setattr("builtins.open", refused)
    assert not _ns_last_pid_writable(), "a refused write read as writable: the cell runs and reds unprivileged"


@pytest.mark.lab_root  # make test deselects it; CI's root step runs it and fails on its skip
@pytest.mark.skipif(not _ns_last_pid_writable(), reason="placing a pid needs a writable ns_last_pid (root)")
def test_a_read_shows_pid_stays_pinned_until_the_teardown_reaps_it(project):
    """The breaker's reuse: a reaped show's pid taken by a setsid session that forks a member and leaves."""
    proj, bst = project
    _mode(bst)
    beside = _beside(proj, bst)
    beside.start(str(proj))
    beside._thread.join(10)
    pid, placed = beside.proc.pid, []
    for _ in range(20):
        with open("/proc/sys/kernel/ns_last_pid", "w") as handle:
            handle.write(str(pid - 1))
        victim = subprocess.Popen(["sh", "-c", "sleep 30 & exit 0"], start_new_session=True)
        victim.wait()
        placed.append(victim.pid)
        if victim.pid == pid:
            break
    members = [p for v in placed for p in beside_mod.session_pids(v) if p != v]
    try:
        assert pid not in placed, "a read show's pid was free for another session before the teardown"
        beside.stop(False)
        assert beside.proc.returncode == 0 and all(_alive(p) for p in members), "another session's member was swept"
    finally:
        for member in members:
            with contextlib.suppress(OSError):
                os.kill(member, signal.SIGKILL)


def test_ci_s_root_step_selects_the_pid_reuse_cell():
    """Guard audit: no unprivileged CI step can write ns_last_pid, so only the `lab_root` step runs the cell."""
    import yaml

    marks = {m.name for m in test_a_read_shows_pid_stays_pinned_until_the_teardown_reaps_it.pytestmark}
    assert "lab_root" in marks, marks
    jobs = yaml.safe_load((REPO / ".github" / "workflows" / "ci.yml").read_text())["jobs"]
    step = next(s for j in jobs.values() for s in j.get("steps", []) if s.get("name") == "Lab root cells")
    assert "-m lab_root" in step["run"] and pathlib.Path(__file__).relative_to(REPO).as_posix() in step["run"].split()


OUTCOMES = ("ok", "exit1", "timeout", "raise", "mismatch")


@pytest.mark.parametrize("seed", range(3))
def test_a_seeded_walk_holds_the_invariant(project, monkeypatch, seed):
    """(shim before or after the close) x (show outcome) x (an interrupt at spawn, wait, join), seeded."""
    proj, bst = project
    cases = list(itertools.product(("before", "after"), OUTCOMES, ("spawn", "wait", "join")))
    random.Random(2354 + seed).shuffle(cases)
    previous = signal.signal(signal.SIGINT, signal.default_int_handler)
    try:
        for shim_at, outcome, fault in cases[seed * 10 : seed * 10 + 10]:
            _walk_one(proj, bst, shim_at, outcome, fault)
    finally:
        signal.signal(signal.SIGINT, previous)


@pytest.mark.parametrize("shim_at", ("before", "after"))
@pytest.mark.parametrize("outcome", OUTCOMES)
def test_an_interrupt_before_the_spawn_begins_no_show(project, shim_at, outcome):
    """UX-2761: the walk's checks on the order a loaded runner took: the stop first, then the thread's spawn."""
    assert _walk_one(*project, shim_at, outcome, "spawn", late=True).proc is None


@pytest.mark.parametrize("fault", ("spawn", "wait", "join"))
def test_a_stop_waits_for_the_threads_work_not_its_last_bytecode(project, fault):
    """UX-2762: `_done` is the thread's last statement, so a loaded host sees it alive after `stop`; 0.2 s here."""
    _walk_one(*project, "before", "ok", fault, lingers=0.2)


def _thread_ends(beside):
    """After `stop`: the thread's work was over when it returned, and the thread itself ends."""
    assert beside._done.is_set(), "stop returned before the thread had finished its work"
    beside._thread.join(5)
    return not beside._thread.is_alive()


def _walk_one(proj, bst, shim_at, outcome, fault, late=False, lingers=0.0):
    case = (shim_at, outcome, fault)
    _mode(
        bst,
        delay=5 if outcome == "timeout" else 0.3,
        rc=1 if outcome == "exit1" else 0,
        records=_records(6, 6) if outcome == "mismatch" else _records(4),
    )
    beside = _beside(proj, bst)
    if outcome == "timeout":
        beside.timeout = 0.3
    if late:
        spawn = beside._run
        beside._run = lambda *args, **kw: (beside._stopping.wait(10), spawn(*args, **kw))[1]
    if lingers:
        done = beside._done.set
        beside._done.set = lambda: (done(), time.sleep(lingers))
    if outcome == "raise":
        read = beside._read
        beside._read = lambda run: (read(run), (_ for _ in ()).throw(RuntimeError("thread raised")))
    environ, out, interrupted = {}, {}, False
    close = beside._close

    def timed_close():  # the first close's start: no shim may return before it
        out.setdefault("closing", time.monotonic())
        close()

    beside._close = timed_close
    shim = threading.Thread(target=_await, args=(environ, out), daemon=True)
    try:
        environ.update(beside.start(str(proj)), BST_TRACE_JOBSERVER="/fifo")
        if shim_at == "before":
            shim.start()
        if fault == "spawn":
            raise KeyboardInterrupt
        time.sleep(0.05)
        if fault == "wait":
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        interrupted = True
    if fault == "join":
        wait = beside._wait_done

        def pressed(*args):  # inside the join however slow the host: a timer's could land in pytest itself
            beside._wait_done = wait
            wait(0.1)
            _thread.interrupt_main()
            wait(*args)

        beside._wait_done = pressed
    landed = beside.stop(interrupted)
    assert _thread_ends(beside), case
    if shim_at == "after":
        shim.start()
    shim.join(5)
    assert not shim.is_alive(), case
    assert beside.closes == 1 and beside._fd is None, case
    assert beside.writes == (0 if outcome == "raise" else 1), (case, repr(beside.error))
    if beside.proc is not None:  # None: the stop came before the spawn, and none begins after it
        assert beside.proc.returncode is not None and not beside_mod.session_pids(beside.proc.pid), case
    assert landed == (fault == "join"), case
    if shim_at == "before":
        assert out["at"] >= out["closing"], case
    refused = environ.get("BST_TRACE_JOBSERVER_REFUSED")
    if beside.writes == 0:
        assert refused == "show_lost" and "BST_TRACE_JOBSERVER" not in environ, case
    elif beside.mismatch:
        assert refused == "max_jobs_mismatch" and "BST_TRACE_JOBSERVER" not in environ, case
    else:
        assert refused is None and environ["BST_TRACE_JOBSERVER"] == "/fifo", case
    return beside


def test_the_arms_script_counts_joins_and_fails_an_auto_arm_with_none(tmp_path):
    script = (REPO / "examples" / "11-serial-giant" / "graviton_arms.sh").read_text()
    start = script.index("shares() {")
    shares = script[start : script.index("\n}\n", start) + 3]
    report = tmp_path / "r.json"
    rows = [{"decision": "joined"}, {"decision": "joined", "refused": "max_jobs_mismatch"}, {"decision": "pinned"}]
    report.write_text(json.dumps({"jobserver": 8, "jobserver_pool": {"mode": "dynamic"}, "jobserver_decisions": rows}))
    done = subprocess.run(
        ["sh", "-c", shares + f'shares "{report}"'],
        capture_output=True,
        text=True,
        env={"PATH": os.environ["PATH"], "PYTHONPATH": str(REPO)},
        check=True,
    )
    assert " joined 1/3" in done.stdout, done.stdout + done.stderr
    (gate,) = [ln for ln in script.splitlines() if "joined 0/" in ln]
    for arm, js, rc in (
        ("auto32", "pool dynamic joined 0/25", 1),
        ("auto32", "pool dynamic joined 1/25", 0),
        ("off32", "jobserver -", 0),
    ):
        run = subprocess.run(
            ["sh", "-c", f'arm={arm}; js="{js}"; f() {{ {gate.strip()}\n}}; f; exit 0'], capture_output=True, text=True
        )
        assert run.returncode == rc, (arm, js, run.stdout)
        assert rc == 0 or "::error" in run.stdout


def test_the_written_shim_waits_for_the_close_then_joins_nothing_on_a_mismatch(tmp_path):
    from tests.unit.test_a_junctioned_decision_keeps_its_project import _Shim
    from tests.unit.test_bwrap_shim import REAL_BWRAP_ARGV

    shim, latch, ready = _Shim(tmp_path), tmp_path / "latch", tmp_path / "ready.json"
    os.mkfifo(latch)
    writer = os.open(latch, os.O_RDWR)
    env = dict(shim.env, BST_TRACE_JOBSERVER_DECISIONS=str(shim.log), BST_TRACE_SHOW_LATCH=str(latch))
    env["BST_TRACE_SHOW_READY"] = str(ready)
    proc = subprocess.Popen([sys.executable, shim.shim, *REAL_BWRAP_ARGV], env=env, stderr=subprocess.PIPE)
    time.sleep(0.5)
    assert proc.poll() is None and shim.rows() == [], "a sandbox ran before the show landed"
    ready.write_text(json.dumps({"env": {"BST_TRACE_PROJECT_MAX_JOBS": "4"}, "max_jobs_mismatch": {"e.bst": 6}}))
    os.close(writer)
    assert proc.wait(10) == 0, proc.stderr.read()
    (row,) = shim.rows()
    assert row["refused"] == "max_jobs_mismatch"
