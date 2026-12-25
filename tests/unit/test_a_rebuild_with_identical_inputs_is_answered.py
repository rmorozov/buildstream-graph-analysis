"""UX-3620: `bga reuse` gives a sandbox command the result an identical one left, and otherwise the stock runner's own.

The wrapper runs whole, as BuildStream calls it, on a stand-in for grpc and casd (`tests/fixtures/fake_bst`); the real
ones are in `TestOnBuildStream`, which skips without bst, bubblewrap and a static busybox.
"""

import contextlib
import hashlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import time

import pytest

from tools.reuse import cli

from ._bst_env import BST_XDG_CONFIG_HOME, isolated_bst_env

REPO = pathlib.Path(__file__).resolve().parents[2]
FAKE = REPO / "tests/fixtures/fake_bst"
TREE = [{"files": ["f"]}, {"files": ["g"]}]
OUT = {
    "path": "out",
    "root_directory_digest": {"hash": hashlib.sha256(json.dumps(TREE[0], sort_keys=True).encode()).hexdigest()},
}

#: What the stock runner does here: note its arguments, print, wait if told, leave a result.
STOCK = """#!/bin/sh
echo "$@" >> {ran}
echo "$GRPC_ENABLE_FORK_SUPPORT" > {fork}
echo built
if [ -e {slow} ]; then echo $$ > {pid}; exec sleep 30; fi
for word in "$@"; do case $word in --action-result=*) cat {result} > "${{word#*=}}" ;; esac; done
exit $(cat {code})
"""


class Bst:
    """A process that calls `buildbox-run` as BuildStream does, over one store and one stock runner."""

    def __init__(self, tmp_path):
        self.dir = tmp_path
        self.log = tmp_path / "logs/toy/app/0a1b2c3d-build.20261225-060000.log"
        self.log.parent.mkdir(parents=True)
        (tmp_path / "sub/buildbox").mkdir(parents=True)
        self.places = {name: tmp_path / name for name in ("ran", "slow", "pid", "result", "code", "fork")}
        self.stock = tmp_path / "sub/buildbox/buildbox-run"
        self.stock.write_text(STOCK.format(**self.places))
        self.stock.chmod(0o755)
        self.places["code"].write_text("0")
        self.leaves(exit_code=0)
        self.store(calls=[], faults={}, results={}, gone=False, output_paths=["out"], tree=TREE)
        self.count = 0

    def leaves(self, **fields):
        result = {"exit_code": 0, "output_files": [], "output_directories": [OUT], **fields}
        self.places["result"].write_text(json.dumps(result))

    def store(self, **fields):
        path = self.dir / "store.json"
        held = json.loads(path.read_text()) if path.exists() else {}
        held.update(fields)
        path.write_text(json.dumps(held))
        return held

    def runs(self):
        return self.places["ran"].read_text().splitlines() if self.places["ran"].exists() else []

    def wrapper(self, store=False, rerun=(), epoch="1", folder=None):
        self.count += 1
        folder = folder or self.dir / f"wrapper-{self.count}"
        folder.mkdir()
        cli.install(str(folder), store, list(rerun), epoch, 10)
        return folder

    def start(self, folder, *extra, action=None, stdout=None, stderr=None, env=None, umask=0o022):
        """The wrapper on PATH, started as BuildStream starts it, stdout and stderr in the element's log."""
        action = {
            "input_root_digest": "tree-1",
            "command_digest": "c",
            "platform": {"properties": []},
            **(action or {}),
        }
        (self.dir / "action").write_text(json.dumps(action))
        (self.dir / "answer").unlink(missing_ok=True)
        argv = [
            "buildbox-run",
            f"--remote={self.dir / 'store.json'}",
            f"--action={self.dir / 'action'}",
            f"--action-result={self.dir / 'answer'}",
            *extra,
        ]
        path = os.pathsep.join([str(folder), os.environ["PATH"]])
        env = {
            **os.environ,
            "PATH": path,
            "PYTHONPATH": str(FAKE),
            "FAKE_BST_SUBPROJECTS": str(self.dir / "sub"),
            **(env or {}),
        }
        env = {name: value for name, value in env.items() if value is not None}
        call = "import subprocess, sys; sys.exit(subprocess.Popen(sys.argv[1:]).wait() % 256)"
        with open(self.log, "a") as log:
            return subprocess.Popen(
                [sys.executable, "-c", call, *argv],
                env=env,
                stdout=stdout or log,
                stderr=stderr or log,
                start_new_session=True,
                umask=umask,
            )

    def call(self, folder, *extra, **how):
        return self.start(folder, *extra, **how).wait(timeout=30)

    def answer(self):
        return json.loads((self.dir / "answer").read_text())


@pytest.fixture
def bst(tmp_path):
    return Bst(tmp_path)


@pytest.fixture
def stored(bst):
    """One run stored, so that the same action has an earlier result."""
    assert bst.call(bst.wrapper(store=True)) == 0
    assert len(bst.runs()) == 1 and len(bst.store()["results"]) == 1
    bst.store(calls=[])
    return bst


class TestAnAnswer:
    def test_the_same_action_is_answered_and_does_not_run(self, stored):
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 1
        assert stored.answer()["output_directories"] == [OUT]
        assert "bga-reuse: answered" in stored.log.read_text()

    @pytest.mark.parametrize(
        "action",
        [
            {"input_root_digest": "tree-2"},
            {"command_digest": "d"},
            {"platform": {"properties": [{"name": "ISA", "value": "arm"}]}},
        ],
    )
    def test_another_input_command_or_platform_runs(self, stored, action):
        assert stored.call(stored.wrapper(), action=action) == 0
        assert len(stored.runs()) == 2

    def test_reading_is_the_default_and_stores_nothing(self, bst):
        assert bst.call(bst.wrapper(store=cli.parser().parse_args(["--", "x"]).store)) == 0
        assert len(bst.runs()) == 1 and bst.store()["results"] == {}

    def test_a_traced_build_and_a_plain_one_do_not_answer_each_other(self, stored):
        traced = {"BST_TRACE_BIND_SRC": "/x"}
        assert stored.call(stored.wrapper(store=True), env=traced) == 0
        assert len(stored.runs()) == 2
        assert stored.call(stored.wrapper(), env=traced) == 0
        assert len(stored.runs()) == 2

    @pytest.mark.parametrize("name", ["NO_INJECT", "SPINE", "SPINE_POLICY", "OPENS"])
    def test_a_build_traced_in_another_way_runs(self, stored, name):
        """A command can see its tracer, and what is preloaded into it."""
        traced = {"BST_TRACE_BIND_SRC": "/x"}
        assert stored.call(stored.wrapper(store=True), env=traced) == 0
        assert stored.call(stored.wrapper(store=True), env={**traced, f"BST_TRACE_{name}": "1"}) == 0
        assert len(stored.runs()) == 3
        assert stored.call(stored.wrapper(), env={**traced, f"BST_TRACE_{name}": "1", "BST_TRACE_LOG": "/other"}) == 0
        assert len(stored.runs()) == 3

    def test_an_epoch_named_as_a_traced_build_is_not_one(self, stored):
        assert stored.call(stored.wrapper(epoch="1 traced", store=True)) == 0
        assert stored.call(stored.wrapper(), env={"BST_TRACE_BIND_SRC": "/x"}) == 0
        assert len(stored.runs()) == 3

    def test_another_umask_runs(self, stored):
        """The sandbox takes it over, and it is in every file that a command packs."""
        assert stored.call(stored.wrapper(store=True), umask=0o077) == 0
        assert len(stored.runs()) == 2
        assert stored.call(stored.wrapper(), umask=0o077) == 0
        assert len(stored.runs()) == 2

    def test_another_runner_runs(self, stored):
        """One first on PATH that adds a folder of the host, say: bst's arguments do not name it."""
        stored.stock.write_text(stored.stock.read_text() + "# another\n")
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 2

    def test_nothing_is_stored_under_the_name_another_client_asks_for(self, stored):
        action = {"do_not_cache": False, **json.loads((stored.dir / "action").read_text())}
        plain = hashlib.sha256(json.dumps(action, sort_keys=True).encode()).hexdigest()
        assert plain not in stored.store()["results"]
        runner = hashlib.sha256(stored.stock.read_bytes()).hexdigest()
        salt = json.dumps(["bga-reuse/2", "1", None, "022", runner])
        salted = json.dumps({**action, "salt": salt}, sort_keys=True).encode()
        assert list(stored.store()["results"]) == [hashlib.sha256(salted).hexdigest()]


class TestWhatIsNoAnswer:
    @pytest.mark.parametrize(
        "result",
        [
            {"exit_code": 1},
            {"output_directories": []},
            {"output_directories": [{"path": "out", "root_directory_digest": {"hash": ""}}]},
            {"output_directories": [OUT, {**OUT, "path": "more"}]},
            {"output_files": ["f"]},
        ],
    )
    def test_a_result_that_is_not_a_whole_success(self, stored, result):
        (key,) = stored.store()["results"]
        whole = {"exit_code": 0, "output_files": [], "output_directories": [OUT], **result}
        stored.store(results={key: json.dumps(whole)})
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 2

    def test_a_directory_the_command_names_and_the_result_lacks(self, stored):
        stored.store(output_paths=["out", "more"])
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 2

    def test_an_output_deleted_since_casd_fetched_it(self, stored):
        assert stored.call(stored.wrapper(), "--instance=far") == 0
        assert ["fetch", "far"] in stored.store()["calls"]
        assert len(stored.runs()) == 1
        stored.store(gone=True)
        assert stored.call(stored.wrapper(), "--instance=far") == 0
        assert len(stored.runs()) == 2

    def test_an_output_that_is_not_the_one_here(self, stored):
        stored.store(here={"exit_code": 0, "output_files": [], "output_directories": []})
        assert stored.call(stored.wrapper(), "--instance=far") == 0
        assert len(stored.runs()) == 2

    def test_a_failed_command_is_not_stored(self, bst):
        bst.leaves(exit_code=2)
        assert bst.call(bst.wrapper(store=True)) == 0
        assert bst.store()["results"] == {}

    def test_a_runner_that_failed_is_not_stored(self, bst):
        bst.places["code"].write_text("3")
        assert bst.call(bst.wrapper(store=True)) == 3
        assert bst.store()["results"] == {}


class TestWhatIsNotAsked:
    @pytest.mark.parametrize("extra", [["--bind-mount=/dev:/dev"], ["--bind-mount=/a:/b"]])
    def test_a_bind_mount(self, stored, extra):
        assert stored.call(stored.wrapper(store=True), *extra) == 0
        assert len(stored.runs()) == 2 and stored.store()["calls"] == []

    @pytest.mark.parametrize(
        "action",
        [
            {"platform": {"properties": [{"name": "network", "value": "on"}]}},
            {"platform": {"properties": [{"name": "remoteApisSocketPath", "value": "s"}]}},
            {"do_not_cache": True},
        ],
    )
    def test_a_command_that_reaches_outside_its_inputs(self, stored, action):
        assert stored.call(stored.wrapper(store=True), action=action) == 0
        assert len(stored.runs()) == 2 and stored.store()["calls"] == []

    @pytest.mark.parametrize("name", ["JOBSERVER", "JOBSERVER_AUTH", "WRAPPER_DIR", "WRAPPER_DIR_OVERRIDE"])
    def test_a_capture_that_puts_other_tools_into_the_sandbox(self, stored, name):
        env = {"BST_TRACE_BIND_SRC": "/x", f"BST_TRACE_{name}": "/y"}
        assert stored.call(stored.wrapper(store=True), env=env) == 0
        assert len(stored.runs()) == 2 and stored.store()["calls"] == []
        assert "not asked under a job server or a wrapper folder" in stored.log.read_text()

    @pytest.mark.parametrize("stream", ["stdout", "stderr"])
    def test_a_command_whose_output_goes_to_a_terminal_or_another_file(self, stored, stream):
        with open(stored.dir / "terminal", "w") as other:
            assert stored.call(stored.wrapper(store=True), **{stream: other}) == 0
        assert len(stored.runs()) == 2 and stored.store()["calls"] == []

    @pytest.mark.parametrize("ours_on_path", [False, True])
    def test_a_caller_that_is_no_python_gets_the_runner_beside_it(self, stored, ours_on_path):
        """casd runs a nested action through the `buildbox-run` it found: ours."""
        casd = stored.stock.with_name("buildbox-casd")
        casd.write_text("")
        shutil.copy("/bin/sh", casd)
        folder = stored.wrapper()
        path = f"{folder}:/usr/bin:/bin" if ours_on_path else os.environ["PATH"]
        done = subprocess.run(
            [casd, "-c", f"{folder}/buildbox-run --capabilities; exit $?"],
            env={**os.environ, "PATH": path},
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert (done.returncode, done.stdout) == (0, "built\n")


class TestAFault:
    @pytest.mark.parametrize("fault", ["UNAVAILABLE", "DEADLINE_EXCEEDED"])
    @pytest.mark.parametrize("call", ["get", "fetch"])
    def test_a_fault_runs_the_command_and_pauses_the_lookups(self, stored, call, fault):
        stored.store(faults={call: fault})
        folder = stored.wrapper(store=True)
        for _ in range(2):
            assert stored.call(folder, "--instance=far") == 0
        assert [name for name, _ in stored.store()["calls"]].count("get") == 1
        assert len(stored.runs()) == 3
        assert all("--instance" not in line for line in stored.runs()[1:])
        assert "paused after a fault" in stored.log.read_text()

    def test_the_pause_ends(self, stored):
        folder = stored.wrapper()
        (folder / "paused").write_text(str(time.monotonic() - 61))
        assert stored.call(folder) == 0
        assert len(stored.runs()) == 1

    def test_an_output_that_is_gone_is_a_miss_and_no_fault(self, stored):
        stored.store(faults={"fetch": "UNKNOWN"})
        folder = stored.wrapper(store=True)
        assert stored.call(folder, "--instance=far") == 0
        assert len(stored.runs()) == 2 and not (folder / "paused").exists()

    def test_a_result_that_cannot_be_stored_leaves_the_build_alone(self, bst):
        bst.store(faults={"put": "UNAVAILABLE"})
        assert bst.call(bst.wrapper(store=True)) == 0
        assert "not-stored" in bst.log.read_text()

    @pytest.mark.parametrize("fault, pauses", [("UNAVAILABLE", True), ("DEADLINE_EXCEEDED", True), ("UNKNOWN", False)])
    def test_only_a_server_that_is_down_pauses_the_lookups_after_a_store(self, bst, fault, pauses):
        bst.store(faults={"put": fault})
        folder = bst.wrapper(store=True)
        assert bst.call(folder) == 0
        assert (folder / "paused").exists() is pauses
        assert f"{fault}: what the server said" in bst.log.read_text()

    def test_a_shared_server_gets_the_output_as_a_tree_too(self, bst):
        """bazel-remote refuses a result without one."""
        assert bst.call(bst.wrapper(store=True), "--instance=far") == 0
        (tree,) = (json.loads(blob) for blob in bst.store()["blobs"].values())
        assert tree == {"root": TREE[0], "children": [TREE[1]]}
        assert bst.call(bst.wrapper(), "--instance=far") == 0
        assert len(bst.runs()) == 1

    def test_an_output_whose_tree_cannot_be_read_is_not_stored(self, bst):
        bst.store(tree=TREE[1:])
        assert bst.call(bst.wrapper(store=True), "--instance=far") == 0
        assert bst.store()["results"] == {} and "not-stored" in bst.log.read_text()

    @pytest.mark.parametrize("value", ["1", None])
    def test_the_stock_runner_gets_the_callers_environment(self, bst, value):
        assert bst.call(bst.wrapper(store=True), env={"GRPC_ENABLE_FORK_SUPPORT": value}) == 0
        assert bst.places["fork"].read_text() == f"{value or ''}\n"
        assert len(bst.store()["results"]) == 1

    @pytest.mark.parametrize("store", [False, True])
    def test_the_stock_runner_ignores_no_signal_that_it_would_not_alone(self, bst, store):
        said = bst.dir / "ignored"
        bst.stock.write_text(f"#!/bin/sh\ngrep SigIgn /proc/self/status > {said}\n")
        bst.call(bst.wrapper(store=store))
        assert int(said.read_text().split()[1], 16) & (1 << (signal.SIGPIPE - 1) | 1 << (signal.SIGXFSZ - 1)) == 0

    def test_a_lookup_is_bounded(self, stored):
        stored.store(waits=[])
        assert stored.call(stored.wrapper()) == 0
        assert stored.store()["waits"] == [10]

    def test_a_bst_without_grpc_gets_the_stock_runner(self, stored):
        assert (
            stored.call(
                stored.wrapper(),
                env={"PYTHONPATH": None, "PATH": f"{stored.wrapper()}:{stored.stock.parent}:/usr/bin:/bin"},
            )
            == 0
        )
        assert len(stored.runs()) == 2

    def test_a_cache_that_cannot_be_asked_is_said(self, stored):
        assert stored.call(stored.wrapper(), action={"platform": None}) == 0
        assert len(stored.runs()) == 2
        assert "the cache cannot be asked" in stored.log.read_text()

    def test_a_record_that_cannot_be_written_costs_nothing(self, stored):
        folder = stored.wrapper()
        (folder / "record.jsonl").symlink_to("/dev/full")
        assert stored.call(folder) == 0
        assert len(stored.runs()) == 1


class TestRunningAgain:
    def test_the_named_element_runs_and_replaces_its_result(self, stored):
        stored.leaves(output_directories=[{"path": "out", "root_directory_digest": {"hash": "bb"}}])
        assert stored.call(stored.wrapper(store=True, rerun=["other"])) == 0
        assert len(stored.runs()) == 1
        assert stored.call(stored.wrapper(store=True, rerun=["app"])) == 0
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 2
        assert stored.answer()["output_directories"][0]["root_directory_digest"]["hash"] == "bb"

    def test_a_rerun_that_fails_takes_the_old_answer_away(self, stored):
        stored.leaves(exit_code=1)
        assert stored.call(stored.wrapper(store=True, rerun=["*"])) == 0
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 3

    @pytest.mark.parametrize("leaves_a_result", [True, False])
    def test_a_rerun_whose_runner_fails_takes_it_away_too(self, stored, leaves_a_result):
        """What a failed runner leaves is not read, whole as it may look, and its own exit code is kept."""
        stored.places["code"].write_text("3")
        if not leaves_a_result:
            stored.places["result"].unlink()
        assert stored.call(stored.wrapper(store=True, rerun=["*"])) == 3
        stored.places["code"].write_text("0")
        stored.leaves()
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 3

    def test_a_rerun_replaces_its_result_while_the_lookups_are_paused(self, stored):
        folder = stored.wrapper(store=True, rerun=["app"])
        (folder / "paused").write_text(str(time.monotonic()))
        stored.leaves(output_directories=[{"path": "out", "root_directory_digest": {"hash": "bb"}}])
        assert stored.call(folder) == 0
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 2
        assert stored.answer()["output_directories"][0]["root_directory_digest"]["hash"] == "bb"

    def test_a_rerun_that_cannot_store_its_result_takes_the_old_one_away(self, stored):
        stored.store(tree=TREE[1:])  # its tree cannot be read, so a shared server gets nothing whole
        assert stored.call(stored.wrapper(store=True, rerun=["app"]), "--instance=far") == 0
        assert "not-stored" in stored.log.read_text() and "stays" not in stored.log.read_text()
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 3

    def test_a_rerun_that_leaves_the_old_result_says_so(self, stored):
        stored.store(faults={"put": "UNAVAILABLE"})
        folder = stored.wrapper(store=True, rerun=["app"])
        assert stored.call(folder) == 0
        assert "(the earlier result stays; UNAVAILABLE: " in stored.log.read_text()
        said = "\n".join(cli.summary(cli.rows(folder), True, []))
        assert "--rerun could not replace 1 earlier result: later builds may still take it" in said

    def test_a_runner_that_fails_unasked_leaves_the_store_alone(self, stored):
        held = stored.store()["results"]
        stored.places["code"].write_text("3")
        assert stored.call(stored.wrapper(store=True), action={"command_digest": "other"}) == 3
        assert stored.store()["results"] == held
        assert "not-stored" not in stored.log.read_text()

    def test_another_epoch_starts_empty(self, stored):
        assert stored.call(stored.wrapper(epoch="2")) == 0
        assert len(stored.runs()) == 2

    def test_an_element_is_named_as_its_log_folder(self):
        assert cli.folder_name("components/_private/x.bst") == "components-_private-x"
        assert cli.folder_name("sub.bst:a/b.bst") == "a-b"


class TestSignals:
    def _running(self, bst):
        bst.places["slow"].touch()
        bst.places["pid"].unlink(missing_ok=True)
        caller = bst.start(bst.wrapper(store=True))
        deadline = time.monotonic() + 20
        while not (bst.places["pid"].exists() and bst.places["pid"].read_text().strip()):
            assert time.monotonic() < deadline
            time.sleep(0.02)
        return caller, int(bst.places["pid"].read_text())

    def _gone(self, pid):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                state = pathlib.Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
            except OSError:
                return True
            if state == "Z":
                return True
            time.sleep(0.02)
        return False

    @pytest.mark.parametrize("number", [signal.SIGTERM, signal.SIGINT, signal.SIGKILL])
    def test_a_signal_to_the_storing_wrapper_ends_its_runner_and_stores_nothing(self, bst, number):
        caller, runner = self._running(bst)
        (wrapper,) = pathlib.Path(f"/proc/{caller.pid}/task/{caller.pid}/children").read_text().split()
        os.kill(int(wrapper), number)
        try:
            assert caller.wait(timeout=20) != 0
            assert self._gone(runner)
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(caller.pid, signal.SIGKILL)
        assert bst.store()["results"] == {}

    def test_a_runner_that_ends_on_the_signal_decides_the_exit_code(self, bst):
        """Forwarded, not killed behind it: the runner cleans up its sandbox."""
        pid = bst.places["pid"]
        bst.stock.write_text(f"#!/bin/sh\ntrap 'exit 5' TERM\necho $$ > {pid}\nwhile :; do sleep 0.05; done\n")
        caller, _ = self._running(bst)
        (wrapper,) = pathlib.Path(f"/proc/{caller.pid}/task/{caller.pid}/children").read_text().split()
        os.kill(int(wrapper), signal.SIGTERM)
        assert caller.wait(timeout=20) == 5

    def test_a_killed_runner_is_told_as_killed(self, bst):
        caller, runner = self._running(bst)
        os.kill(runner, signal.SIGKILL)
        assert caller.wait(timeout=20) == 256 - signal.SIGKILL
        assert "Traceback" not in bst.log.read_text()


class TestTheCommand:
    def _reuse(self, *argv, **env):
        return subprocess.run(
            [sys.executable, "-m", "tools.reuse.cli", *argv],
            cwd=REPO,
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, **env},
        )

    def test_the_exit_code_is_the_builds(self):
        assert self._reuse("--", "sh", "-c", "exit 7").returncode == 7
        assert self._reuse("--", "sh", "-c", "kill -TERM $$").returncode == 143
        assert self._reuse("--", "no-such-build").returncode == 127
        assert self._reuse().returncode == 2
        said_nowhere = [sys.executable, "-m", "tools.reuse.cli", "--", "true"]
        with open("/dev/full", "w") as full:
            buffered = {name: value for name, value in os.environ.items() if name != "PYTHONUNBUFFERED"}
            assert subprocess.run(said_nowhere, cwd=REPO, stderr=full, timeout=60, env=buffered).returncode == 0

    def test_a_signal_reaches_the_build_even_before_it_has_started(self, monkeypatch):
        start = subprocess.Popen

        def late(*argv, **how):
            os.kill(os.getpid(), signal.SIGTERM)
            return start(*argv, **how)

        monkeypatch.setattr(cli.subprocess, "Popen", late)
        assert cli.run(["sleep", "30"], dict(os.environ)) == -signal.SIGTERM

    @pytest.mark.parametrize("name", ["HUP", "INT"])
    def test_a_signal_that_the_caller_ignores_does_not_end_the_build(self, name):
        """`nohup bga reuse`: the terminal closes and the build goes on."""
        argv = [sys.executable, "-m", "tools.reuse.cli", "--", "sh", "-c", f"kill -{name} $PPID $$; echo survived"]
        done = subprocess.run(
            ["sh", "-c", f"trap '' {name}; exec \"$@\"", "sh", *argv], cwd=REPO, capture_output=True, timeout=60
        )
        assert (done.returncode, done.stdout) == (0, b"survived\n")

    def test_the_summary_never_takes_the_builds_output(self):
        argv = [sys.executable, "-m", "tools.reuse.cli", "--", "echo", "out"]
        done = subprocess.run(["sh", "-c", 'exec "$@" 2>&-', "sh", *argv], cwd=REPO, capture_output=True, timeout=60)
        assert (done.returncode, done.stdout) == (0, b"out\n")

    @pytest.mark.parametrize("name", ["*", "*.bst", "a/[bc].bst"])
    def test_a_pattern_is_refused_and_not_read_as_all(self, name):
        done = self._reuse("--rerun", name, "--", "true")
        assert done.returncode == 2 and "a pattern is not an element" in done.stderr

    def test_a_signal_reaches_the_build(self):
        build = "trap 'exit 9' TERM; echo up; while :; do sleep 0.05; done"
        argv = [sys.executable, "-m", "tools.reuse.cli", "--", "sh", "-c", build]
        with subprocess.Popen(argv, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True) as started:
            assert started.stdout.readline() == "up\n"
            started.send_signal(signal.SIGTERM)
            assert started.wait(timeout=20) == 9

    def test_the_options_reach_the_wrapper(self):
        read = 'cat "$(dirname "$(command -v buildbox-run)")/bga-reuse.json"'
        named = ("--rerun", "a/b.bst", "--rerun", "all", "--rerun", "all.bst")
        done = self._reuse("--store", "--epoch", "n", "--wait", "3", *named, "--", "sh", "-c", read)
        config = json.loads(done.stdout)
        assert os.path.basename(config.pop("folder")).startswith("bga-reuse-")
        assert config == {"store": True, "rerun": ["a-b", "*", "all"], "epoch": "n", "wait": 3.0}

    def test_a_folder_that_lets_no_program_run_is_said(self, tmp_path, monkeypatch):
        monkeypatch.setattr(cli.os, "access", lambda *_: False)
        with pytest.raises(cli.Unusable, match="noexec"):
            cli.install(str(tmp_path), False, [], "1", 10)

    def test_the_wrapper_is_first_on_path_and_leaves_with_the_build(self):
        done = self._reuse("--", "sh", "-c", "command -v buildbox-run")
        found = pathlib.Path(done.stdout.strip())
        assert found.parent.name.startswith("bga-reuse-") and not found.parent.exists()
        assert "no sandbox command was looked up" in done.stderr

    def test_the_inner_of_two_runs_decides_and_neither_runs_the_other(self, stored):
        outer = stored.wrapper()
        inner = stored.wrapper(rerun=["*"])
        path = os.pathsep.join([str(inner), str(outer), os.environ["PATH"]])
        assert stored.call(inner, env={"PATH": path}) == 0
        assert len(stored.runs()) == 2

    def test_the_summary_counts_what_the_record_says(self):
        rows = [{"element": "a", "did": "answered"}] * 2 + [
            {"element": "b", "did": "ran", "why": "the cache failed: UNAVAILABLE"},
            {"element": "c", "did": "ran", "why": "no earlier result"},
        ]
        text = "\n".join(cli.summary(rows, False, ["x/y.bst"]))
        assert "2 of 4 sandbox commands answered from the cache, 2 ran" in text
        assert "1 command ran because the cache failed: UNAVAILABLE" in text
        assert "--store" in text and "--rerun x/y.bst" in text


ELEMENT = """kind: manual
build-depends: [{deps}]
depends: [base.bst]
config:
  install-commands:
  - |
    mkdir -p "%{{install-root}}/out"
    {command}
"""


class Toy:
    """`gen` runs a tool, `app` puts gen's output and a header together, `top` copies app: three sandbox commands."""

    def __init__(self, root):
        self.root, self.project = root, root / "toy"
        files, elements = self.project / "files", self.project / "elements"
        for folder in (files / "base/bin", files / "tool/bin", files / "lib/include", elements, root / "home"):
            folder.mkdir(parents=True)
        shutil.copytree(BST_XDG_CONFIG_HOME, root / "conf")
        shutil.copy(shutil.which("busybox"), files / "base/bin/busybox")
        for name in ("sh", "cat", "mkdir", "sed"):
            (files / "base/bin" / name).symlink_to("busybox")
        (self.project / "project.conf").write_text("name: toy\nmin-version: 2.0\nelement-path: elements\n")
        for name in ("base", "tool", "lib"):
            tail = "" if name == "base" else "depends: [base.bst]\n"
            (elements / f"{name}.bst").write_text(
                f"kind: import\nsources: [{{kind: local, path: files/{name}}}]\n{tail}"
            )
        for name, deps, command in (
            ("gen", "tool.bst", 'echo aab > in; tool in > "%{install-root}/out/gen"'),
            ("app", "gen.bst, lib.bst", 'cat /out/gen /include/lib.h > "%{install-root}/out/app"'),
            ("top", "app.bst", 'cat /out/app > "%{install-root}/out/top"'),
        ):
            (elements / f"{name}.bst").write_text(ELEMENT.format(deps=deps, command=command))
        self.tool("1", "s/a/A/")
        self.header(1)

    def tool(self, version, rule):
        path = self.project / "files/tool/bin/tool"
        path.write_text(f'#!/bin/sh\n# {version}\ncat "$1" | sed {rule}\n')
        path.chmod(0o755)

    def header(self, abi):
        (self.project / "files/lib/include/lib.h").write_text(f"abi={abi}\n")

    def bst(self, *argv, reuse=None, cache="cache", program=("bst", "--no-interactive")):
        places = {"XDG_CACHE_HOME": str(self.root / cache), "XDG_CONFIG_HOME": str(self.root / "conf")}
        env = isolated_bst_env(self.root / "home", **places)
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (str(REPO), env.get("PYTHONPATH"))))
        front = [] if reuse is None else [sys.executable, "-m", "tools.reuse.cli", *reuse, "--"]
        done = subprocess.run(
            [*front, *program, *argv],
            cwd=self.project,
            env=env,
            capture_output=True,
            text=True,
            timeout=300,
        )
        assert done.returncode == 0, done.stderr[-3000:]
        return done.stderr

    def top(self, name, **how):
        self.bst("artifact", "checkout", "--directory", str(self.root / name), "top.bst", **how)
        return (self.root / name / "out/top").read_text()


@pytest.mark.bst_job
@pytest.mark.skipif(
    not (shutil.which("bst") and shutil.which("bwrap") and shutil.which("busybox")),
    reason="needs bst, bubblewrap and busybox",
)
class TestOnBuildStream:
    def test_only_what_changed_runs_and_the_output_is_a_full_builds(self, tmp_path):
        toy = Toy(tmp_path)
        assert "0 of 3 sandbox commands answered" in toy.bst("build", "top.bst", reuse=["--store"])
        toy.tool("2", "s/a/A/")
        assert "2 of 3 sandbox commands answered from the cache, 1 ran" in toy.bst(
            "build", "top.bst", reuse=["--store"]
        )
        toy.header(2)
        assert "0 of 2 sandbox commands answered" in toy.bst("build", "top.bst", reuse=["--store"])
        assert toy.top("reused") == "Aab\nabi=2\n"
        toy.tool("3", "s/a/B/")
        assert "0 of 3 sandbox commands answered" in toy.bst("build", "top.bst", reuse=["--store"])
        toy.bst("build", "top.bst", cache="uncut")
        assert toy.top("last") == toy.top("full", cache="uncut") == "Bab\nabi=2\n"
        said = toy.bst("shell", "top.bst", "--", "cat", "/out/top", reuse=["--store"])
        assert "no sandbox command was looked up" in said

    @pytest.mark.skipif(
        not shutil.which("cc"), reason="bst/bwrap/cc not all found on PATH - see docs/spec/ingestion-pipeline.md"
    )
    def test_a_capture_names_what_was_answered(self, tmp_path):
        toy = Toy(tmp_path)
        for conf in (tmp_path / "conf").iterdir():
            conf.write_text(f"{conf.read_text()}cachedir: {tmp_path}/elsewhere\n")
        snapshot = {"program": (sys.executable, "-m", "tools.bga_snapshot", "--", "bst", "build"), "reuse": ["--store"]}
        toy.bst("top.bst", **snapshot)
        toy.tool("2", "s/a/A/")
        assert "2 of 3 sandbox commands answered" in toy.bst("top.bst", **snapshot)
        first, second = sorted((toy.project / ".bga/runs").iterdir())
        assert json.loads((first / "run/run-context.json").read_text())["reused_commands"]["elements"] == {}
        found = json.loads((second / "run/run-context.json").read_text())["reused_commands"]
        took = {"answered": 1, "ran": 0, "answered_at": [0]}
        assert found["elements"] == {"app.bst": took, "top.bst": took} and found["logs_unread"] == 0
        report = json.loads((second / "plane2.json").read_text())
        assert report["commands_not_observed"]["reused_elements"] == ["app.bst", "top.bst"]
