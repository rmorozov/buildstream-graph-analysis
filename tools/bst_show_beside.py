"""UX-2354: the jobserver's `bst show` beside `bst build`, when the pool's seed is provably bst's own max-jobs.

`serial_reason` names why a capture keeps today's show-first order, `None` when the show may run beside;
a plan and the patch read the show before the pool opens, so the tracer keeps them first itself.
`predict_max_jobs` is bst 2.8's rule (_context.py 529): argv's last `--max-jobs`, else `build.max-jobs` from
the one config file bst reads, then `v or min(affinity, 8)`. `ShowBeside.start` makes a 0700 directory with
a latch FIFO whose one write end it holds, and a thread that runs the show in its own session, then writes
the products, then `ready.json` (with every record's max-jobs that differs), then closes that end. `stop`
joins it, SIGINTs the show's group, SIGKILLs its session after 2 s, and closes the end if the thread never did. The shim reads the latch
first, then `ready.json` (`shim_policy.await_show`).
"""

import contextlib
import json
import os
import re
import selectors
import signal
import subprocess
import tempfile
import threading
import time
from typing import Callable, Optional

import yaml

from . import process_tree
from .bst_run_wrapped import _bst_global_options, bst_subcommand
from .bst_show_to_graph import FIELD_SEP, RECORD_SEP

_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # the C loader: 999 records cost 1.16 s in pure Python
GRACE_S = 2.0  # SIGINT to the show's group, then SIGKILL to its session (buildbox-casd calls setpgrp)
CASD_KEPT = 8  # bst keeps 10 (_CASD_MAX_LOGFILES): two new logs make 10, so no rotation removes


def _option_values(cmd: list[str], *names: str) -> list[str]:
    """Each value `names` take among bst's global options, both spellings, in argv order (click: last wins)."""
    opts, values = _bst_global_options(cmd)[0], []
    for i, tok in enumerate(opts):
        if tok in names and i + 1 < len(opts):
            values.append(opts[i + 1])
        values.extend(tok.split("=", 1)[1] for name in names if tok.startswith(name + "="))
    return values


def _yaml_file(path: str):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


def serial_reason(project_dir: str, cmd: list[str], targets: list[str]) -> Optional[str]:
    """Why the show runs before bst; `None` when nothing bst reads can set max-jobs past `predict_max_jobs`."""
    for reason, refused in (
        ("not-build", bst_subcommand(cmd) != "build"),
        ("no-target", not targets),
        ("junction-target", any(":" in target for target in targets)),
    ):
        if refused:
            return reason
    project = os.path.join(project_dir, (_option_values(cmd, "-C", "--directory") or ["."])[-1])
    try:
        with open(os.path.join(project, "project.conf"), encoding="utf-8") as handle:
            text = handle.read()
        conf = yaml.safe_load(text) or {}
    except (OSError, yaml.YAMLError):
        return "project-conf"
    if "(@)" in text:
        return "include"
    options = conf.get("options") if isinstance(conf, dict) else "unreadable"
    if options is None or options == {}:
        return None
    if not isinstance(options, dict) or any(
        not isinstance(o, dict) or str(o.get("variable", "")).strip() == "max-jobs" for o in options.values()
    ):
        return "option"  # bst's export_variables writes max-jobs past the config (_project.py 1109)
    return None


def predict_max_jobs(project_dir: str, cmd: list[str], environ=None) -> Optional[int]:
    """The max-jobs bst reads for this argv from `project_dir`, its cwd; `None` when its config cannot be read."""
    given, config = _option_values(cmd, "--max-jobs"), _config_path(project_dir, cmd, environ)
    try:
        if given:
            value = int(given[-1])
        else:
            build = (_yaml_file(config) if config else {}).get("build") or {}
            value = int(build.get("max-jobs") or 0)
    except (OSError, yaml.YAMLError, AttributeError, TypeError, ValueError):
        return None
    return value or min(len(os.sched_getaffinity(0)), 8)


def _config_path(project_dir: str, cmd: list[str], environ=None) -> Optional[str]:
    """The one user config bst reads for this argv, joined against its cwd (_context.py 279, 829); `None`: none."""
    environ = os.environ if environ is None else environ
    config = (_option_values(cmd, "-c", "--config") or [None])[-1]
    if config is None:  # bst expands only its default
        home = os.path.join(project_dir, environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"))
        found = [os.path.join(home, name) for name in ("buildstream2.conf", "buildstream.conf")]
        config = next((path for path in found if os.path.exists(path)), None)
    return None if config is None else os.path.join(project_dir, config)


def casd_log_dir(project_dir: str, cmd: list[str], environ=None) -> Optional[str]:
    """Where bst's CASDProcessManager rotates its logs (_context.py 323, 731); `None` when not resolvable."""
    environ = dict(os.environ if environ is None else environ)
    environ["XDG_CACHE_HOME"] = environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")  # _context.py 826
    try:
        config = _config_path(project_dir, cmd, environ)
        logdir = (_yaml_file(config) if config else {}).get("logdir") or "${XDG_CACHE_HOME}/buildstream/logs"
        expand = re.compile(r"\$(\w+|\{([^}]*)\})")  # os.path.expandvars over `environ`, unknown names kept
        logdir = expand.sub(lambda m: environ.get(m.group(2) or m.group(1), m.group(0)), os.path.expanduser(logdir))
        logdir = os.path.normpath(logdir)
    except (OSError, yaml.YAMLError, AttributeError, TypeError):
        return None
    return os.path.join(logdir, "_casd") if os.path.isabs(logdir) and "$" not in logdir else None


def ready_casd_logs(log_dir: str) -> bool:
    """Two bsts rotate one dir at once: made, and at most `CASD_KEPT` logs, neither makedirs nor removes."""
    try:
        os.makedirs(log_dir, exist_ok=True)
        logs = sorted(os.listdir(log_dir))  # bst's own order (casdprocessmanager.py 313)
        for name in logs[: max(0, len(logs) - CASD_KEPT)]:
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(log_dir, name))
    except OSError:
        return False
    return True


def _safe_yaml(text: str):
    loader = _LOADER(text)  # a safe loader: the C one when PyYAML was built with libyaml
    try:
        return loader.get_single_data()
    finally:
        loader.dispose()


def records_max_jobs(stdout: str) -> dict[str, int]:
    """`{element: max-jobs}` for every show record whose `notparallel` is unset or false."""
    found = {}
    for record in stdout.split(RECORD_SEP):
        parts = record.split(FIELD_SEP)
        if len(parts) < 3 or not parts[0].strip():
            continue
        try:
            variables = _safe_yaml(parts[2]) or {}
            if str(variables.get("notparallel", "")).strip().lower() in ("true", "1", "yes"):
                continue
            found[parts[0].strip()] = int(variables["max-jobs"])
        except (yaml.YAMLError, AttributeError, KeyError, TypeError, ValueError):
            continue
    return found


def _a_task_lives(pid: str) -> bool:
    """A process whose main thread exited reads Z while another of its threads runs."""
    for task in os.listdir(f"/proc/{pid}/task"):
        with contextlib.suppress(OSError), open(f"/proc/{pid}/task/{task}/stat", encoding="utf-8") as handle:
            if handle.read().rpartition(")")[2].split()[0] not in "ZX":
                return True
    return False


def session_pids(sid: int) -> list[int]:
    """Every live pid whose session id is `sid`, read off /proc; a zombie with no live thread is dead."""
    pids = []
    for entry in os.listdir("/proc"):
        try:
            with open(f"/proc/{entry}/stat", encoding="utf-8", errors="replace") as handle:
                fields = handle.read().rpartition(")")[2].split()
                if int(fields[3]) == sid and (fields[0] != "Z" or _a_task_lives(entry)):
                    pids.append(int(entry))
        except (OSError, ValueError, IndexError):
            continue
    return pids


class ShowBeside:
    """One show beside one build: `start` just before bst's exec, `stop` before any reader of its products."""

    def __init__(self, project_dir: str, predicted: int, read: Callable, products: Callable, timeout: float = 120):
        self.project_dir, self.predicted, self.timeout = project_dir, predicted, timeout
        self._read, self._products = read, products  # read(run) -> the 6-tuple; products(read, dir) -> env
        self.read, self.stdout, self.seen, self.mismatch, self.proc, self.error = None, "", {}, {}, None, None
        self.closes, self.writes, self._fd, self._thread = 0, 0, None, None
        self._done = threading.Event()  # polled: an interrupt in Thread.join or Event.wait can strand their locks
        self._lock, self._stopping, self._killing = threading.Lock(), threading.Event(), threading.Lock()

    def composed(self) -> list[int]:
        """Every max-jobs bst composed into a record without `notparallel`, sorted; `[]` when unread."""
        return sorted(set(self.seen.values()))

    def start(self, scratch: str) -> dict:
        """The latch and its one write end in a 0700 directory beside the bind, then the thread; bst's env."""
        self.directory = tempfile.mkdtemp(prefix="show-", dir=scratch)
        latch, self.ready_path = os.path.join(self.directory, "latch"), os.path.join(self.directory, "ready.json")
        os.mkfifo(latch, 0o600)
        self._fd = os.open(latch, os.O_RDWR | os.O_CLOEXEC)
        self._thread = threading.Thread(target=self._ready, name="bga-show-beside", daemon=True)
        try:
            process_tree.quiet_start(self._thread)
        except (RuntimeError, MemoryError):  # UX-3779: the host refused it, so `stop` has none to wait for
            self._thread = None
            self._close()
            raise
        return {"BST_TRACE_SHOW_LATCH": latch, "BST_TRACE_SHOW_READY": self.ready_path}

    def _run(self, argv, cwd=None, timeout=None, **_):
        argv = [a for i, a in enumerate(argv) if not a.startswith("--log-file") and argv[i - 1] != "--log-file"]
        with self._lock:
            if self._stopping.is_set():
                raise OSError("the capture stopped before the show began")
            self.proc = process_tree.started(  # UX-1931: `_wait_exit` reaps it, never the capture's owner
                subprocess.Popen,
                process_tree.unblocked(argv),
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
            )
        try:
            rc, out, err = self._drain(self.proc, time.monotonic() + (timeout or 1e9))
        except subprocess.TimeoutExpired:
            self.kill()
            raise
        self.stdout = out if rc == 0 else ""  # parsed only on rc 0 after EOF
        return subprocess.CompletedProcess(argv, rc, self.stdout, err)

    def _drain(self, proc: subprocess.Popen, deadline: float):
        """Both pipes to EOF, then the exit status left unreaped: only the teardown reaps, after its sweep."""
        chunks, pipes = {}, [pipe for pipe in (proc.stdout, proc.stderr) if pipe is not None]
        with selectors.DefaultSelector() as selector:
            for pipe in pipes:
                selector.register(pipe, selectors.EVENT_READ)
                chunks[pipe] = []
            while selector.get_map():
                if time.monotonic() > deadline:
                    raise subprocess.TimeoutExpired(proc.args, 0)
                for key, _ in selector.select(min(1.0, max(0.0, deadline - time.monotonic()))):
                    data = os.read(key.fd, 65536)
                    chunks[key.fileobj].append(data) if data else selector.unregister(key.fileobj)
        while (row := self._waited()) is None:
            if time.monotonic() > deadline:
                raise subprocess.TimeoutExpired(proc.args, 0)
            time.sleep(0.02)
        rc = proc.wait(GRACE_S) if row is False else row.si_status * (1 if row.si_code == os.CLD_EXITED else -1)
        out, err = (b"".join(chunks[pipe]).decode("utf-8", "replace") for pipe in pipes)
        return rc, out, err

    def _ready(self) -> None:
        try:
            self.read = self._read(self._run)
            self.seen = records_max_jobs(self.stdout)
            self.mismatch = {name: value for name, value in self.seen.items() if value != self.predicted}
            env = dict(self._products(self.read, self.directory), BST_TRACE_PROJECT_MAX_JOBS=str(self.predicted))
            row = {"env": env, "max_jobs_mismatch": self.mismatch}
            temp = self.ready_path + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump(row, handle)
            os.replace(temp, self.ready_path)
            self.writes += 1
        except Exception as error:  # the one path that leaves no ready.json: every shim then joins nothing
            self.error = error
        finally:
            self._close()
            self._done.set()

    def _close(self) -> None:
        with self._lock:
            fd, self._fd = self._fd, None
            if fd is not None:
                os.close(fd)
                self.closes += 1

    def _waited(self):
        """The show's waitid row, never reaping: None while it runs, False once the teardown reaped it."""
        try:
            return os.waitid(os.P_PID, getattr(self.proc, "pid", 0), os.WEXITED | os.WNOHANG | os.WNOWAIT)
        except ChildProcessError:
            return False

    def _exited(self) -> bool:
        return self._waited() is not None

    def _wait_exit(self, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while not self._exited() and time.monotonic() < deadline:
            time.sleep(0.02)
        return self._exited()

    def _sweep(self) -> None:
        """SIGKILL the show's session but its leader, in rounds while a member forks; its zombie pins the sid."""
        pid, deadline = getattr(self.proc, "pid", 0), time.monotonic() + GRACE_S  # one in D or held by a tracer stays
        while time.monotonic() < deadline:
            members = [p for p in session_pids(pid) if p != pid]
            for member in members:
                with contextlib.suppress(OSError):
                    os.kill(member, signal.SIGKILL)
            if not members:
                return
            time.sleep(0.01)

    def kill(self) -> None:
        """A show still running: SIGINT its group, wait at most `GRACE_S`, then SIGKILL its session; one that exited
        by itself is never signalled, only its session's other members swept. Reaped only after the sweep."""
        with self._killing:  # the thread's timeout and the teardown: the second finds it reaped
            self._kill(self.proc)

    def _kill(self, proc) -> None:
        if proc is None or proc.returncode is not None or self._waited() is False:
            return  # reaped: its pid and sid may already be another process's
        if not self._exited():
            with contextlib.suppress(OSError):
                os.killpg(proc.pid, signal.SIGINT)
            if not self._wait_exit(GRACE_S):
                with contextlib.suppress(OSError):
                    os.killpg(proc.pid, signal.SIGKILL)
                self._wait_exit(GRACE_S)
        self._sweep()  # buildbox-casd left the group by setpgrp, not the session
        with contextlib.suppress(subprocess.TimeoutExpired, ChildProcessError):
            proc.wait(GRACE_S)

    def _wait_done(self, seconds: float, signalled: Callable = lambda: False) -> None:
        """`is_set` takes no lock and `sleep` takes an interrupt cleanly; Event.wait's condition lock does neither."""
        deadline = time.monotonic() + seconds
        while not self._done.is_set() and time.monotonic() < deadline and not signalled():
            time.sleep(0.01)

    def stop(self, interrupted: bool, signalled: Callable = lambda: False) -> bool:
        """Joined, killed and reaped before any reader; True when an interrupt landed during it, which restarts it."""
        landed = False
        while True:
            try:
                if not (interrupted or landed) and self._thread is not None:
                    self._wait_done(self.timeout + GRACE_S, signalled)  # a build that ended first waits for these
                    landed = signalled()
                self._end()
                return landed
            except KeyboardInterrupt:
                landed = True

    def _end(self) -> None:
        self._stopping.set()
        with self._lock:
            pass  # a spawn under way has finished; none begins after this
        self.kill()
        if self._thread is not None:
            self._wait_done(GRACE_S * 2)
        with contextlib.suppress(subprocess.TimeoutExpired):
            if self.proc is not None:
                self.proc.wait(GRACE_S)
        self._close()
