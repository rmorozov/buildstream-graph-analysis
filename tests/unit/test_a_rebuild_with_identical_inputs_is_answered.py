"""UX-3620: `bga reuse` gives a sandbox command the result an identical one left, and otherwise the stock runner's own.

The wrapper runs whole, as BuildStream calls it, on a stand-in for grpc and casd (`tests/fixtures/fake_bst`); the real
ones are in `TestOnBuildStream`, which skips without bst, bubblewrap and a static busybox.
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

import pytest

from tools.reuse import cli

REPO = pathlib.Path(__file__).resolve().parents[2]
FAKE = REPO / "tests/fixtures/fake_bst"
OUT = {"path": "out", "root_directory_digest": {"hash": "aa"}}

#: What the stock runner does here: note its arguments, print, wait if told, leave a result.
STOCK = """#!/bin/sh
echo "$@" >> {ran}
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
        self.places = {name: tmp_path / name for name in ("ran", "slow", "pid", "result", "code")}
        self.stock = tmp_path / "sub/buildbox/buildbox-run"
        self.stock.write_text(STOCK.format(**self.places))
        self.stock.chmod(0o755)
        self.places["code"].write_text("0")
        self.leaves(exit_code=0)
        self.store(calls=[], faults={}, results={}, gone=False, output_paths=["out"])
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

    def start(self, folder, *extra, action=None, stderr=None, env=None):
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
                [sys.executable, "-c", call, *argv], env=env, stdout=log, stderr=stderr or log, start_new_session=True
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

    def test_nothing_is_stored_under_the_name_another_client_asks_for(self, stored):
        import hashlib

        plain = hashlib.sha256((stored.dir / "action").read_bytes()).hexdigest()
        assert plain not in stored.store()["results"]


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

    def test_a_command_whose_output_goes_to_a_terminal_or_another_file(self, stored):
        with open(stored.dir / "terminal", "w") as other:
            assert stored.call(stored.wrapper(store=True), stderr=other) == 0
        assert len(stored.runs()) == 2 and stored.store()["calls"] == []

    def test_a_caller_that_is_no_python_gets_the_runner_beside_it(self, stored):
        """casd runs a nested action through the `buildbox-run` it found: ours."""
        casd = stored.stock.with_name("buildbox-casd")
        casd.write_text("")
        shutil.copy("/bin/sh", casd)
        done = subprocess.run(
            [casd, "-c", f"{stored.wrapper()}/buildbox-run --capabilities; exit $?"],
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
        assert stored.call(stored.wrapper(store=True, rerun=["all"])) == 0
        assert stored.call(stored.wrapper()) == 0
        assert len(stored.runs()) == 3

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

    def test_the_wrapper_is_first_on_path_and_leaves_with_the_build(self):
        done = self._reuse("--", "sh", "-c", "command -v buildbox-run")
        found = pathlib.Path(done.stdout.strip())
        assert found.parent.name.startswith("bga-reuse-") and not found.parent.exists()
        assert "no sandbox command reached the lookup" in done.stderr

    def test_the_inner_of_two_runs_decides_and_neither_runs_the_other(self, stored):
        outer = stored.wrapper()
        inner = stored.wrapper(rerun=["all"])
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
        for folder in (files / "base/bin", files / "tool/bin", files / "lib/include", elements, root / "conf"):
            folder.mkdir(parents=True)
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

    def bst(self, *argv, reuse=None, cache="cache"):
        env = {
            **os.environ,
            "XDG_CACHE_HOME": str(self.root / cache),
            "XDG_CONFIG_HOME": str(self.root / "conf"),
            "PYTHONPATH": str(REPO),
        }
        front = [] if reuse is None else [sys.executable, "-m", "tools.reuse.cli", *reuse, "--"]
        done = subprocess.run(
            [*front, "bst", "--no-interactive", *argv],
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
        assert "no sandbox command reached the lookup" in said
