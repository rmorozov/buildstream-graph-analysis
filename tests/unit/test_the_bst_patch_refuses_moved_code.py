"""UX-2212: `--bst-patch jobserver` runs bst through `tools/jobserver/bst_patch.py`, and refuses a BuildStream whose
hooked code moved.

A stub `buildstream` in `tmp_path` carries the 29 hashed objects; the digest table is the stub's own, so the launcher
is exercised end to end in a child process: known sources install and print, one edited source exits 2 naming it
and patches nothing, an unreadable one exits 2. The bga side (`launch`, the tracer's refusals, `run_wrapped`'s
`Launched`, the snapshot's flag) is read in this process. The 3.10 claim is the CI job's.
"""

import builtins
import fcntl
import importlib.metadata
import json
import os
import pathlib
import py_compile
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import types

import pytest

from tools import bga_snapshot
from tools.jobserver import bst_patch, controller, keeper

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

NAMED = {
    "Resources.reserve", "Resources.release", "Queue.__init__", "Queue.harvest_jobs", "Queue._job_done",
    "BuildQueue", "Scheduler.__init__", "Scheduler.run", "Scheduler._sched", "Scheduler._sched_queue_jobs",
    "Scheduler.job_completed", "Scheduler._connect_signals", "Scheduler.terminate", "Scheduler._terminate_jobs_real",
    "Scheduler._handle_exception", "Scheduler._interrupt_event", "Job.start", "Job.terminate", "Job.child_action",
    "Job._parent_child_completed", "ElementJob.parent_complete", "_signals.terminator", "_signals.terminator_handler",
    "_signals.suspendable", "_signals.suspend_handler", "SandboxBuildBoxRun._run_buildbox", "utils._kill_process_tree",
    "App._interrupt_handler", "App._global_exception_handler",
}  # fmt: skip

DRIVER = '''
import hashlib, importlib, importlib.util, inspect, json, os, sys
mode, patch_file, stub, digests, first = sys.argv[1:6]
sys.path[:0] = [p for p in (first if first != "-" else "", stub) if p]
path_before = list(sys.path)
if mode == "import":
    def boom(*a, **k):
        raise AssertionError("os.open at import")
    os.open = boom
spec = importlib.util.spec_from_file_location("bst_patch", patch_file)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
if mode == "import":
    print("RESULT " + json.dumps({"path_same": sys.path == path_before}))
    sys.exit(0)
if mode == "digests":
    table = {}
    for label, where in mod.OBJECTS.items():
        module, _, qual = where.partition(":")
        obj = importlib.import_module("buildstream." + module)
        for part in qual.split("."):
            obj = getattr(obj, part)
        table[label] = [hashlib.sha256(inspect.getsource(obj).encode()).hexdigest()]
    print(json.dumps(table))
    sys.exit(0)
mod.DIGESTS = json.load(open(digests))
try:
    rc = mod.main(sys.argv[6:])
except SystemExit as stop:
    rc = stop.code
queue = sys.modules.get("buildstream._scheduler.queues.buildqueue")
print("RESULT " + json.dumps({
    "rc": rc,
    "wrapped": bool(queue and "__init__" in queue.BuildQueue.__dict__),
    "argv": sys.argv,
    "path0": sys.path[0] if sys.path else None,
}))
'''

SCHEDULER = '''
import os


def _mark(text):
    with open(os.environ["MARK"], "a") as handle:
        handle.write(text + "\\n")


def selftest():
    _mark("selftest")


def install(vault_fd, ledger, audited, tickets=None, builds=None):
    if os.environ.get("FAIL_INSTALL"):
        raise RuntimeError("boom")
    from buildstream._scheduler.queues.buildqueue import BuildQueue

    BuildQueue.__init__ = lambda self: None
    _mark(f"install {os.fstat(vault_fd).st_mode & stat_fifo()} {ledger} {audited}")


def stat_fifo():
    import stat

    return stat.S_IFIFO
'''


def _stub(root, edit=None, sourceless=None):
    """A `buildstream` with the 29 objects as stub source; `edit` changes one's body, `sourceless` one module's file."""
    pkg = root / "buildstream"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text('__version__ = "2.8.2"\n')
    modules = {}
    for label, where in bst_patch.OBJECTS.items():
        module, _, qual = where.partition(":")
        modules.setdefault(module, []).append((label, qual))
    for module, entries in modules.items():
        parts = module.split(".")
        for depth in range(1, len(parts)):
            folder = pkg.joinpath(*parts[:depth])
            folder.mkdir(exist_ok=True)
            (folder / "__init__.py").touch()
        classes, text = {}, ""
        for label, qual in entries:
            body = "moved" if label == edit else label
            if "." in qual:
                cls, _, method = qual.partition(".")
                classes.setdefault(cls, []).append(f"    def {method}(self):\n        return {body!r}\n")
            elif qual[0].isupper():
                classes.setdefault(qual, []).append(f"    kind = {body!r}\n")
            else:
                text += f"def {qual}():\n    return {body!r}\n\n"
        for cls, members in classes.items():
            text += f"class {cls}:\n" + "\n".join(members) + "\n"
        target = pkg.joinpath(*parts).with_suffix(".py")
        target.write_text(text)
    (pkg / "_frontend" / "__init__.py").write_text("def cli():\n    print('cli ran')\n    return 0\n")
    if sourceless:
        source = pkg.joinpath(*sourceless.split(".")).with_suffix(".py")
        py_compile.compile(str(source), cfile=str(source.with_suffix(".pyc")), doraise=True)
        source.unlink()
    return root


@pytest.fixture
def launcher(tmp_path):
    """`jobserver/bst_patch.py` beside a stub `bst_scheduler.py`, in a directory of its own."""
    folder = tmp_path / "jobserver"
    folder.mkdir()
    (folder / "bst_patch.py").write_text(open(bst_patch.__file__).read())
    (folder / "bst_scheduler.py").write_text(SCHEDULER)
    (tmp_path / "driver.py").write_text(DRIVER)
    return folder / "bst_patch.py"


def _child(launcher, mode, stub, digests="-", first="-", argv=(), env=None):
    done = subprocess.run(
        [sys.executable, str(launcher.parent.parent / "driver.py"), mode, str(launcher), str(stub), str(digests), first, *argv],
        capture_output=True,
        text=True,
        env={**os.environ, "MARK": str(launcher.parent / "mark"), **(env or {})},
        timeout=60,
    )  # fmt: skip
    result = next((json.loads(x[7:]) for x in done.stdout.splitlines() if x.startswith("RESULT ")), None)
    return done, result


def _digests(launcher, stub):
    done, _ = _child(launcher, "digests", stub)
    assert done.returncode == 0, done.stderr
    path = launcher.parent.parent / "digests.json"
    path.write_text(done.stdout)
    return path


def _run(launcher, stub, digests, mode="jobserver", first="-", argv=("build", "x.bst"), vault=None, extra=None):
    fifo = launcher.parent.parent / "vault"
    if not fifo.exists():
        os.mkfifo(fifo)
    env = {"BGA_BST_PATCH": mode, "BST_TRACE_JOBSERVER": str(vault or fifo), "BGA_BST_PATCH_LEDGER": "L"}
    return _child(launcher, "run", stub, digests, first, argv, {**env, "PYTHONSAFEPATH": "", **(extra or {})})


def _marks(launcher):
    path = launcher.parent / "mark"
    return path.read_text().splitlines() if path.exists() else []


class TestTheHashesDecide:
    def test_known_sources_install_then_run_bsts_cli_and_print_the_hooks(self, tmp_path, launcher):
        stub = _stub(tmp_path / "ok")
        done, result = _run(launcher, stub, _digests(launcher, stub))

        assert result["rc"] == 0 and result["argv"] == ["bst", "build", "x.bst"], done.stderr
        assert "cli ran" in done.stdout
        lines = [x for x in done.stderr.splitlines() if x.startswith("bga: bst-patch:")]
        assert len(lines) == 1
        assert "jobserver live on BuildStream 2.8.2" in lines[0] and "BuildQueue builders past the first" in lines[0]
        assert "29 hooked sources matched" in lines[0]
        assert _marks(launcher) == [f"install {stat.S_IFIFO} L False"] and result["wrapped"] is True

    def test_one_moved_source_exits_two_naming_it_and_patches_nothing(self, tmp_path, launcher):
        known = _digests(launcher, _stub(tmp_path / "ok"))
        done, result = _run(launcher, _stub(tmp_path / "moved", edit="Resources.reserve"), known)

        assert result["rc"] == 2 and "cli ran" not in done.stdout
        assert "refused: Resources.reserve moved on BuildStream 2.8.2; nothing patched" in done.stderr
        assert _marks(launcher) == [] and result["wrapped"] is False

    def test_the_version_alone_never_passes_a_moved_class(self, tmp_path, launcher):
        known = _digests(launcher, _stub(tmp_path / "ok"))
        done, result = _run(launcher, _stub(tmp_path / "moved", edit="BuildQueue"), known)

        assert result["rc"] == 2 and "refused: BuildQueue moved on BuildStream 2.8.2" in done.stderr

    def test_an_unreadable_source_exits_two_naming_it(self, tmp_path, launcher):
        known = _digests(launcher, _stub(tmp_path / "ok"))
        done, result = _run(launcher, _stub(tmp_path / "pyc", sourceless="utils"), known)

        assert result["rc"] == 2 and "refused: utils._kill_process_tree unreadable" in done.stderr
        assert _marks(launcher) == []

    def test_check_mode_runs_the_selftest_and_never_installs(self, tmp_path, launcher):
        stub = _stub(tmp_path / "ok")
        done, result = _run(launcher, stub, _digests(launcher, stub), mode="check")

        assert result["rc"] == 0 and "cli ran" not in done.stdout and result["wrapped"] is False
        assert "check passed on BuildStream 2.8.2; 29 hooked sources matched" in done.stderr
        assert _marks(launcher) == ["selftest"]

    def test_digests_mode_prints_the_rows_a_release_watch_run_adds(self, tmp_path, launcher):
        stub = _stub(tmp_path / "ok")
        known = json.loads(_digests(launcher, stub).read_text())
        env = {**os.environ, "BGA_BST_PATCH": "digests", "PYTHONPATH": str(stub)}
        done = subprocess.run([sys.executable, str(launcher)], capture_output=True, text=True, env=env, timeout=60)

        assert done.returncode == 0 and json.loads(done.stdout) == {k: v[0] for k, v in known.items()}

    def test_digests_mode_prints_an_unreadable_row_instead_of_a_traceback(self, tmp_path, launcher):
        stub = _stub(tmp_path / "pyc", sourceless="utils")
        env = {**os.environ, "BGA_BST_PATCH": "digests", "PYTHONPATH": str(stub)}
        done = subprocess.run([sys.executable, str(launcher)], capture_output=True, text=True, env=env, timeout=60)

        rows = json.loads(done.stdout)
        assert done.returncode == 0 and "Traceback" not in done.stderr
        assert rows["utils._kill_process_tree"].startswith("unreadable (") and len(rows) == 29
        assert re.fullmatch(r"[0-9a-f]{64}", rows["Resources.reserve"])

    @pytest.mark.parametrize("vault", ["a regular file", "no such path"])
    def test_a_vault_that_is_not_a_fifo_refuses_before_the_install(self, tmp_path, launcher, vault):
        stub = _stub(tmp_path / "ok")
        path = tmp_path / "vault-file"
        if vault == "a regular file":
            path.write_text("")
        done, result = _run(launcher, stub, _digests(launcher, stub), vault=path)

        assert result["rc"] == 2 and "refused: the scheduler patch did not load" in done.stderr
        assert (("is not a FIFO" in done.stderr) is (vault == "a regular file")) and "cli ran" not in done.stdout
        assert _marks(launcher) == []

    def test_an_install_that_raises_refuses_and_never_runs_bst(self, tmp_path, launcher):
        stub = _stub(tmp_path / "ok")
        done, result = _run(launcher, stub, _digests(launcher, stub), extra={"FAIL_INSTALL": "1"})

        assert result["rc"] == 2 and "cli ran" not in done.stdout
        assert "refused: the scheduler patch did not load: RuntimeError: boom" in done.stderr

    @pytest.mark.skipif(
        not any(importlib.metadata.distributions(name="buildstream")),
        reason="no pip BuildStream is installed here; the bst-patch CI job reads the table on 2.8.0 and the pin",
    )
    def test_the_table_is_what_an_installed_buildstream_hashes(self):
        version = importlib.metadata.version("buildstream")
        if version not in ("2.8.0", "2.8.1", "2.8.2"):
            pytest.fail(f"BuildStream {version} is installed and the table was read from 2.8.0 to 2.8.2")
        for label, where in bst_patch.OBJECTS.items():
            assert bst_patch._digest(where) in bst_patch.DIGESTS[label], label

    def test_the_table_holds_exactly_the_objects_the_decision_names(self):
        assert set(bst_patch.OBJECTS) == NAMED == set(bst_patch.DIGESTS)
        assert all(re.fullmatch(r"[0-9a-f]{64}", d) for ds in bst_patch.DIGESTS.values() for d in ds)


class TestTheModuleAsAScript:
    def test_importing_it_runs_nothing(self, tmp_path, launcher):
        done, result = _child(launcher, "import", _stub(tmp_path / "ok"))

        assert done.returncode == 0, done.stderr
        assert result == {"path_same": True} and done.stderr == ""

    @pytest.mark.parametrize(("first", "kept"), [("stub", True), ("here", False)])
    def test_sys_path_zero_goes_only_when_it_is_the_scripts_directory(self, tmp_path, launcher, first, kept):
        stub = _stub(tmp_path / "ok")
        lead = str(stub) if first == "stub" else str(launcher.parent)
        done, result = _run(launcher, stub, _digests(launcher, stub), first=lead)

        assert result["rc"] == 0, done.stderr
        assert (result["path0"] == lead) is kept

    def test_run_as_a_script_it_refuses_a_buildstream_it_was_not_read_from(self, tmp_path, launcher):
        stub = _stub(tmp_path / "ok")
        env = {**os.environ, "BGA_BST_PATCH": "check", "PYTHONPATH": str(stub), "MARK": str(launcher.parent / "mark")}
        done = subprocess.run([sys.executable, str(launcher), "x"], capture_output=True, text=True, env=env, timeout=60)

        assert done.returncode == 2
        assert "refused: Resources.reserve moved on BuildStream 2.8.2; nothing patched" in done.stderr

    def test_without_the_switch_in_the_environment_it_refuses(self, tmp_path, launcher):
        env = {k: v for k, v in os.environ.items() if k != "BGA_BST_PATCH"}
        done = subprocess.run([sys.executable, str(launcher)], capture_output=True, text=True, env=env, timeout=60)

        assert done.returncode == 2 and "BGA_BST_PATCH is unset" in done.stderr


def _script(path, shebang, second="", body="import sys\nfrom buildstream._frontend import cli\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{shebang}\n{second}{body}")
    path.chmod(0o755)
    return path


@pytest.fixture
def python(tmp_path):
    """A fake interpreter named the way pip's shebang names it, and one in a directory with a space."""
    made = {}
    for key, rel in (("plain", "bin/python3.12"), ("spaced", "py env/python")):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)
        made[key] = str(path)
    return made


class TestLaunchResolvesBstsOwnInterpreter:
    def _launch(self, tmp_path, name="bst"):
        return bst_patch.launch(
            [name, "build", "x.bst"], {"PATH": f"{tmp_path / 'venv'}{os.pathsep}{tmp_path / 'bin'}"}
        )

    def test_an_absolute_shebang(self, tmp_path, python):
        _script(tmp_path / "venv" / "bst", f"#!{python['plain']}")
        assert self._launch(tmp_path) == [python["plain"], bst_patch.__file__, "build", "x.bst"]

    def test_env_python_is_found_on_bsts_own_path(self, tmp_path, python):
        _script(tmp_path / "venv" / "bst", "#!/usr/bin/env python3.12")
        assert self._launch(tmp_path)[0] == python["plain"]

    @pytest.mark.parametrize("quote", ["", '"', "'"])
    def test_the_trampoline_in_each_quoting(self, tmp_path, python, quote):
        key = "plain" if quote == "" else "spaced"
        second = f"'''exec' {quote}{python[key]}{quote} \"$0\" \"$@\"\n' '''\n"
        _script(tmp_path / "venv" / "bst", "#!/bin/sh", second)
        assert self._launch(tmp_path)[0] == python[key]

    def test_uvs_short_form_puts_a_coding_line_before_the_import(self, tmp_path, python):
        second = f"'''exec' '{python['spaced']}' \"$0\" \"$@\"\n' '''\n"
        body = "# -*- coding: utf-8 -*-\nimport re\nimport sys\nfrom buildstream._frontend import cli\n"
        _script(tmp_path / "venv" / "bst", "#!/bin/sh", second, body)
        assert self._launch(tmp_path)[0] == python["spaced"]

    def test_a_symlink_to_the_script_is_read_where_it_points(self, tmp_path, python):
        real = _script(tmp_path / "elsewhere" / "bst", f"#!{python['plain']}")
        (tmp_path / "venv").mkdir()
        (tmp_path / "venv" / "bst").symlink_to(real)
        assert self._launch(tmp_path)[0] == python["plain"]

    @pytest.mark.parametrize(
        "shebang",
        ["#!/bin/bash", "#!/bin/sh", "#!/nix/store/x/bin/bash -e", "#!{plain} -E", "no shebang at all"],
    )
    def test_a_wrapper_is_refused_naming_its_path(self, tmp_path, python, shebang):
        script = _script(tmp_path / "venv" / "bst", shebang.format(**python), "exec real-bst \"$@\"\n")
        with pytest.raises(bst_patch.Refused) as refused:
            self._launch(tmp_path)
        text = str(refused.value)
        assert str(script) in text and "not BuildStream's pip console script" in text and "after --" in text

    def test_an_elf_and_a_script_without_the_cli_import_are_refused(self, tmp_path, python):
        elf = tmp_path / "venv" / "bst"
        elf.parent.mkdir(parents=True)
        elf.write_bytes(b"\x7fELF\x02\x01\x01" + bytes(64))
        elf.chmod(0o755)
        with pytest.raises(bst_patch.Refused, match="not BuildStream's pip console script"):
            self._launch(tmp_path)
        _script(elf, f"#!{python['plain']}", body="import sys\nprint('a python script')\n")
        with pytest.raises(bst_patch.Refused, match="no `from buildstream._frontend import cli`"):
            self._launch(tmp_path)

    @pytest.mark.timeout(10)
    def test_a_fifo_named_bst_is_refused_not_opened(self, tmp_path):
        (tmp_path / "venv").mkdir()
        os.mkfifo(tmp_path / "venv" / "bst", 0o755)
        with pytest.raises(bst_patch.Refused, match="not a regular file"):
            self._launch(tmp_path)

    def test_an_unreadable_bst_is_a_refusal_not_a_traceback(self, tmp_path, python, monkeypatch):
        script = _script(tmp_path / "venv" / "bst", f"#!{python['plain']}")
        real_open = builtins.open

        def deny(file, *args, **kwargs):
            if str(file) == str(script):
                raise PermissionError(13, "Permission denied")
            return real_open(file, *args, **kwargs)

        monkeypatch.setattr(builtins, "open", deny)
        with pytest.raises(bst_patch.Refused, match="cannot be read: Permission denied"):
            self._launch(tmp_path)

    @pytest.mark.parametrize("how", ["relative command", "relative PATH entry"])
    def test_a_relative_bst_resolves_against_the_projects_directory_as_stock_does(
        self, tmp_path, python, monkeypatch, how
    ):
        project = tmp_path / "proj"
        _script(project / "venv" / "bst", f"#!{python['plain']}")
        (tmp_path / "elsewhere").mkdir()
        monkeypatch.chdir(tmp_path / "elsewhere")
        cmd, path = (["venv/bst", "x"], "/usr/bin") if how == "relative command" else (["bst", "x"], "venv")

        assert bst_patch.launch(cmd, {"PATH": path}, cwd=str(project))[0] == python["plain"]

    def test_a_missing_bst_is_refused(self, tmp_path):
        with pytest.raises(bst_patch.Refused, match="not found on PATH"):
            self._launch(tmp_path, name="nobst")


def _pip_bst(tmp_path, body, shebang="#!/bin/sh"):
    """A pip-shaped `bst` whose interpreter is a shell script running `body`; `(env, bst's PATH entry, seen file)`."""
    seen = tmp_path / "seen"
    python = tmp_path / "pybin" / "python3.12"
    python.parent.mkdir()
    python.write_text(f"{shebang}\nprintf '%s' \"$BGA_BST_PATCH\" > '{seen}'\n{body}")
    python.chmod(0o755)
    _script(tmp_path / "venv" / "bst", f"#!{python}")
    return {"PATH": f"{tmp_path / 'venv'}{os.pathsep}/usr/bin{os.pathsep}/bin"}, seen


class TestThePreflightRunsCheckModeFirst:
    LINE = "bga: bst-patch: refused: Resources.reserve moved on BuildStream 9.9.9; nothing patched"

    def _preflight(self, tmp_path, body, **kw):
        env, seen = _pip_bst(tmp_path, body, **kw)
        return lambda: bst_patch.preflight(["bst", "build", "x.bst"], env, str(tmp_path)), seen

    def test_a_passing_check_returns_the_launch_argv_after_running_it_in_check_mode(self, tmp_path):
        run, seen = self._preflight(tmp_path, "exit 0\n")
        argv, _ = run()

        assert argv[1:] == [bst_patch.__file__, "build", "x.bst"]
        assert seen.read_text() == "check"

    def test_exit_two_names_the_last_stderr_line_and_other_failures_say_they_failed(self, tmp_path):
        run, _ = self._preflight(tmp_path, f"echo noise >&2\necho '{self.LINE}' >&2\nexit 2\n")
        with pytest.raises(bst_patch.Refused) as two:
            run()
        assert str(two.value) == self.LINE
        other = tmp_path / "other"
        other.mkdir()
        run, _ = self._preflight(other, "echo 'it broke' >&2\nexit 1\n")
        with pytest.raises(bst_patch.Refused) as one:
            run()
        assert str(one.value) == "bga: --bst-patch: the check run failed: it broke"

    def test_a_check_that_does_not_finish_is_refused_naming_the_seconds(self, tmp_path, monkeypatch):
        monkeypatch.setattr(bst_patch, "CHECK_SECONDS", 0.3)
        run, _ = self._preflight(tmp_path, "sleep 5\n")
        with pytest.raises(bst_patch.Refused, match=r"did not finish in 0\.3 s"):
            run()

    def test_an_interrupt_in_the_child_before_its_exec_is_refused_in_one_line(self, tmp_path, monkeypatch):
        """The child still has CPython's INT handler there, so `subprocess` raises for it."""
        run, seen = self._preflight(tmp_path, "exit 0\n")
        child = tmp_path / "child"

        def paused(*_):
            (tmp_path / "part").write_text(str(os.getpid()))
            os.rename(tmp_path / "part", child)
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                time.sleep(0.01)

        def interrupt():
            deadline = time.monotonic() + 30
            while not child.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            os.kill(int(child.read_text()), signal.SIGINT)

        monkeypatch.setattr(bst_patch.ctypes, "CDLL", lambda _: types.SimpleNamespace(prctl=paused))
        sender = threading.Thread(target=interrupt)
        before = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            sender.start()
            with pytest.raises(bst_patch.Refused) as refused:
                run()
        finally:
            signal.signal(signal.SIGINT, before)
            sender.join()
        assert str(refused.value) == "bga: --bst-patch: the check run did not start: Exception occurred in preexec_fn."
        assert not seen.exists()

    def test_an_interpreter_that_cannot_start_is_refused(self, tmp_path):
        run, _ = self._preflight(tmp_path, "exit 0\n", shebang="#!/nonexistent/interpreter")
        with pytest.raises(bst_patch.Refused, match="the check run did not start"):
            run()


NO_SETID = "no setid exec changes an id here: no second group, a nosuid tmp, or no_new_privs"


def _setid_works(where):
    """Whether an exec of a setid file under `where` changes this process's ids at all."""
    with open("/proc/self/status", encoding="utf-8") as handle:
        return "NoNewPrivs:\t0\n" in handle.read() and not os.statvfs(where).f_flag & os.ST_NOSUID


class TestThePreflightRefusesAnInterpreterTheDeathSignalNeverReaches:
    """UX-2233: read from the kernel, for no mode bit or id says it: a killed keeper would leave such a bst running."""

    REASON = (
        "bga: bst-patch: refused: the keeper's death signal did not reach {} (setuid, setgid, file capabilities, or a "
        "wrapper that forks), so bst would outlive a killed keeper"
    )

    @pytest.fixture
    def check(self, tmp_path, launcher, monkeypatch):
        """`check(mode, uid, gid, script_mode)`: a pip `bst` over a copy of this Python, and its preflight. All of it
        sits where another uid may read it, so a setuid interpreter gets as far as the check."""
        table = f"DIGESTS = json.loads({_digests(launcher, _stub(tmp_path / 'ok')).read_text()!r})\n"
        source = launcher.read_text()
        assert source.count('\nif __name__ == "__main__":') == 1
        launcher.write_text(source.replace('\nif __name__ == "__main__":', f'\n{table}\nif __name__ == "__main__":'))
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            root.chmod(0o755)
            shutil.copytree(launcher.parent, root / "jobserver")
            shutil.copytree(tmp_path / "ok", root / "ok")
            monkeypatch.setattr(bst_patch, "__file__", str(root / "jobserver" / "bst_patch.py"))
            env = {**os.environ, "PYTHONHOME": sys.base_prefix, "PYTHONPATH": str(root / "ok"), "MARK": os.devnull}

            def run(mode=0o755, uid=-1, gid=-1, script_mode=0o755, wrapper=None):
                python = shutil.copy(os.path.realpath(sys.executable), str(root / "python3.12"))
                shebang = python
                if wrapper is not None:
                    shebang = str(root / "wrap" / "python3")
                    _script(root / "wrap" / "python3", "#!/bin/sh", body=wrapper.format(python))
                script = _script(root / "venv" / "bst", f"#!{shebang}")
                for path, bits in ((python, mode), (script, script_mode)):
                    os.chown(path, uid, gid)
                    os.chmod(path, bits)
                return python, lambda: bst_patch.preflight([str(script), "build", "x.bst"], env, str(root))

            yield run

    def test_an_interpreter_setgid_to_another_group_is_refused_in_one_line(self, tmp_path, check):
        group = 65534 if os.geteuid() == 0 else next((gid for gid in os.getgroups() if gid != os.getegid()), None)
        if group is None or not _setid_works(tempfile.gettempdir()):
            pytest.skip(NO_SETID)
        python, preflight = check(0o2755, gid=group)

        with pytest.raises(bst_patch.Refused) as refused:
            preflight()
        assert str(refused.value) == self.REASON.format(python)

    def test_an_interpreter_setuid_to_another_user_is_refused_in_one_line(self, check):
        """In a tmp that user cannot enter, or a Python it cannot read, the one line is the interpreter's own."""
        if os.geteuid() != 0:
            pytest.skip("needs root")
        if not _setid_works(tempfile.gettempdir()):
            pytest.skip(NO_SETID)
        _, preflight = check(0o4755, uid=65534)

        with pytest.raises(bst_patch.Refused) as refused:
            preflight()
        assert len(str(refused.value).splitlines()) == 1

    def test_an_interpreter_behind_a_wrapper_that_forks_is_refused_with_the_same_line(self, check):
        python, preflight = check(wrapper='"{}" "$@"\nexit $?\n')

        with pytest.raises(bst_patch.Refused) as refused:
            preflight()
        assert str(refused.value) == self.REASON.format(python)

    @pytest.mark.parametrize(
        "kept",
        [{"mode": 0o2755}, {"script_mode": 0o2755}, {"wrapper": 'exec "{}" "$@"\n'}],
        ids=["setgid to our own group", "a setgid script", "a wrapper that execs"],
    )
    def test_one_that_keeps_the_signal_passes(self, check, kept):
        _, preflight = check(gid=os.getegid(), **kept)

        _, version = preflight()
        assert version == "2.8.2"


class TestTheSwitchAbsentRunsStock:
    def test_run_wrapped_starts_cmd_unless_it_is_launched_as_something_else(self, tmp_path):
        from tools.bst_run_wrapped import Launched, run_wrapped

        stub = tmp_path / "bin" / "bst"
        stub.parent.mkdir()
        stub.write_text('#!/bin/sh\necho stock-bst "$@"\n')
        stub.chmod(0o755)
        env = {"PATH": f"{stub.parent}{os.pathsep}/usr/bin{os.pathsep}/bin"}
        logs = []
        for cmd in (
            ["bst", "build", "x.bst"],
            Launched(["bst", "build", "x.bst"], ["/bin/sh", "-c", "echo patched-bst"]),
        ):
            with open(tmp_path / "log", "w") as out:
                assert run_wrapped(str(tmp_path), cmd, out, env=env) == 0
            logs.append((tmp_path / "log").read_text())
        assert "stock-bst build x.bst" in logs[0] and "patched-bst" not in logs[0]
        assert "patched-bst" in logs[1] and "stock-bst" not in logs[1]
        assert all("Executing command: bst build x.bst" in log for log in logs)


class TestTheTracerRefusesWhatThePatchCannotServe:
    BST = ["bst", "build", "x.bst"]

    @pytest.fixture
    def refusal(self):
        from tools.bst_native_build_tracer import bst_patch_refusal

        return bst_patch_refusal

    def test_each_of_the_five_names_its_flag(self, refusal, monkeypatch):
        monkeypatch.delenv("BGA_ADMISSION", raising=False)
        assert refusal(None, "dynamic", None, self.BST).count("\n") == 0
        assert "--jobserver auto|N" in refusal(None, "dynamic", None, self.BST)
        assert "--jobserver-pool fixed" in refusal(4, "fixed", None, self.BST)
        assert "needs `bst` itself" in refusal(4, "dynamic", None, ["make"])
        assert "--plan" in refusal(4, "dynamic", "p.json", self.BST)
        monkeypatch.setenv("BGA_ADMISSION", "1")
        assert "BGA_ADMISSION=1" in refusal(4, "dynamic", None, self.BST)

    def test_a_proc_not_this_namespaces_refuses(self, refusal, monkeypatch):
        """UX-2220: the keeper finds bst's orphans in `/proc`; one of another pid namespace names none."""
        from tools import bst_native_build_tracer as tracer

        monkeypatch.delenv("BGA_ADMISSION", raising=False)
        assert tracer._own_proc() is True
        monkeypatch.setattr(tracer, "_own_proc", lambda: False)
        assert "needs this pid namespace's /proc" in refusal(4, "dynamic", None, self.BST)

    def test_a_servable_capture_and_an_absent_switch_pass(self, refusal, monkeypatch):
        monkeypatch.delenv("BGA_ADMISSION", raising=False)
        assert refusal(4, "dynamic", None, self.BST) is None

    def test_capture_run_refuses_a_bst_that_is_not_pip_s_before_anything_is_captured(
        self, tmp_path, monkeypatch, capsys
    ):
        from tools import bst_native_build_tracer as tracer

        _script(tmp_path / "bin" / "bst", "#!/bin/bash", "echo stock\n")
        monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.delenv("BGA_ADMISSION", raising=False)
        code = tracer.main(
            [
                "run",
                "--jobserver",
                "4",
                "--bst-patch",
                "jobserver",
                str(tmp_path),
                str(tmp_path / "r.json"),
                "--",
                *self.BST,
            ]
        )

        assert code == 2
        assert "not BuildStream's pip console script" in capsys.readouterr().err and not (tmp_path / "r.json").exists()


def _pipe_end(fd):
    """`((dev, ino), access mode)`: which pipe `fd` is, and which end."""
    info = os.fstat(fd)
    return (info.st_dev, info.st_ino), fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE


class TestTheBuildStartsThePatchedLaunchWithItsEnvironment:
    LAUNCH = ["/venv/bin/python", "/repo/tools/jobserver/bst_patch.py", "build", "x.bst"]

    def _build(self, tmp_path, monkeypatch, cmd, wrapped):
        from tools import bst_native_build_tracer as tracer

        for name in ("compile_hook", "compile_token", "compile_jsgate"):
            monkeypatch.setattr(tracer, name, lambda d: None)
        monkeypatch.setattr(tracer, "install_bwrap_shim", lambda d: "/usr/bin/bwrap")
        monkeypatch.setattr(tracer, "write_bwrap_shim", lambda d: os.path.join(d, "bwrap"))
        monkeypatch.setattr(tracer, "probe_bwrap_shim", lambda p: None)
        seen = {}

        class Proc:
            stdout = iter(())
            returncode = 0

            def wait(self, *a, **k):
                return 0

            def poll(self):
                return 0

        def fake_popen(argv, cwd=None, env=None, **kw):
            seen.update(argv=list(argv), env=dict(env))
            seen["passed"] = [_pipe_end(fd) for fd in kw.get("pass_fds", ())]
            return Proc()

        real_hold = controller.PoolController.hold_scheduler

        def hold(self, fd):  # UX-2220: the latch the production wiring gives the live controller
            seen.setdefault("latches", []).append(_pipe_end(fd))
            return real_hold(self, fd)

        monkeypatch.setattr(controller.PoolController, "hold_scheduler", hold)

        monkeypatch.setattr(tracer.subprocess, "Popen", fake_popen)
        monkeypatch.setattr("tools.bst_run_wrapped._Kept", fake_popen)  # UX-2220: a launched cmd runs under its keeper
        project = tmp_path / "proj"
        project.mkdir()
        extra = {"wrapped_log_path": str(tmp_path / "wrapped.log")} if wrapped else {}
        tracer.run_traced_build(str(project), cmd, str(tmp_path / "trace.log"), jobserver=4, **extra)
        return seen

    @pytest.mark.parametrize("wrapped", [False, True])
    def test_a_launched_cmd_starts_as_its_launch_with_the_switch_and_the_ledger(self, tmp_path, monkeypatch, wrapped):
        from tools.bst_run_wrapped import Launched

        monkeypatch.delenv("BGA_BST_PATCH", raising=False)
        seen = self._build(tmp_path, monkeypatch, Launched(["bst", "build", "x.bst"], self.LAUNCH), wrapped)

        chunks = range(int(seen["env"]["BGA_KEEPER_ARGV"]))
        assert seen["argv"][1:3] == ["-I", keeper.__file__]  # UX-2220: the keeper starts bst
        assert json.loads("".join(seen["env"][f"BGA_KEEPER_ARGV_{n}"] for n in chunks)) == self.LAUNCH
        assert seen["env"]["BGA_BST_PATCH"] == "jobserver"
        (latch,), (d_end,) = seen["latches"], seen["passed"]  # UX-2220: the controller reads the keeper's D pipe
        assert latch[0] == d_end[0] and (latch[1], d_end[1]) == (os.O_RDONLY, os.O_WRONLY)
        ledger = seen["env"]["BGA_BST_PATCH_LEDGER"]
        assert os.path.isabs(ledger) and ledger.endswith("jobserver_ledger.jsonl")

    @pytest.mark.parametrize("wrapped", [False, True])
    def test_a_plain_cmd_starts_stock_and_inherits_no_switch(self, tmp_path, monkeypatch, wrapped):
        monkeypatch.setenv("BGA_BST_PATCH", "jobserver")
        monkeypatch.setenv("BGA_BST_PATCH_LEDGER", "/stale")
        seen = self._build(tmp_path, monkeypatch, ["bst", "build", "x.bst"], wrapped)

        assert seen["argv"] == ["bst", "build", "x.bst"]
        assert "BGA_BST_PATCH" not in seen["env"] and "BGA_BST_PATCH_LEDGER" not in seen["env"]
        assert "latches" not in seen  # UX-2220: a stock bst's refunds wait for no keeper


class TestTheSnapshotTakesTheSwitchToo:
    @pytest.fixture
    def recorded(self, monkeypatch, tmp_path):
        calls = []
        monkeypatch.setattr(bga_snapshot, "why_the_build_cannot_start", lambda command: None)
        import tools.bst_native_build_tracer as tracer

        def fake(argv):
            calls.append(argv)
            os.makedirs(argv[argv.index("--run-dir") + 1], exist_ok=True)
            return 0

        monkeypatch.setattr(tracer, "main", fake)
        monkeypatch.delenv("BGA_ADMISSION", raising=False)
        return calls

    def test_take_snapshot_passes_the_flag_only_when_given(self, tmp_path, recorded):
        project = tmp_path / "proj"
        project.mkdir()
        for patch in (None, "jobserver"):
            bga_snapshot.take_snapshot(
                str(project), ["bst", "build", "x.bst"], {}, jobserver="4", bst_patch=patch, cpu_count=8
            )
        assert "--bst-patch" not in recorded[0]
        assert recorded[1][recorded[1].index("--bst-patch") + 1] == "jobserver"

    @pytest.mark.parametrize("why", ["a wrapper script", "a check that refuses"])
    def test_a_refused_preflight_leaves_no_run_directory(self, tmp_path, recorded, capsys, monkeypatch, why):
        project = tmp_path / "proj"
        project.mkdir()
        (project / "project.conf").write_text("name: p\nmin-version: 2.0\n")
        if why == "a wrapper script":
            _script(tmp_path / "venv" / "bst", "#!/bin/bash", "echo stock\n")
            env = {"PATH": f"{tmp_path / 'venv'}{os.pathsep}{os.environ['PATH']}"}
        else:
            env, _ = _pip_bst(
                tmp_path, "echo 'bga: bst-patch: refused: Job.start moved on BuildStream 9.9.9' >&2\nexit 2\n"
            )
        monkeypatch.setenv("PATH", env["PATH"])
        code = bga_snapshot.main(
            ["--project", str(project), "--jobserver", "4", "--bst-patch", "jobserver", "--", "bst", "build", "x.bst"]
        )

        said = capsys.readouterr().err
        assert code == 2 and ("not BuildStream's pip" if why == "a wrapper script" else "Job.start moved") in said
        assert not (project / ".bga").exists() and recorded == []

    def test_main_refuses_the_switch_with_the_jobserver_off(self, tmp_path, recorded, capsys):
        project = tmp_path / "proj"
        project.mkdir()
        (project / "project.conf").write_text("name: p\nmin-version: 2.0\n")
        code = bga_snapshot.main(["--project", str(project), "--bst-patch", "jobserver", "--", "bst", "build", "x.bst"])

        assert code == 2 and "--bst-patch: needs --jobserver auto|N" in capsys.readouterr().err
        assert recorded == []
