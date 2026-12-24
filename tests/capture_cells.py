"""UX-1931: whole captures over a fake `bst`, each in a directory of its own, for the owner's tests.

`Cell` starts the real capture (the hook's builds stubbed out) and reads what it left: every process it started carries
its tag in the environment, and only those are ever signalled. `storm` runs seeded ones under random signals:
`python3 -m tests.capture_cells RUNS WORKERS [FIRST_SEED]`."""

import concurrent.futures
import contextlib
import ctypes
import fcntl
import json
import os
import pathlib
import pty
import random
import re
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import time
import uuid

from tools.bst_run_wrapped import POLL_S
from tools.capture_owner import PAIR_S

REPO = pathlib.Path(__file__).resolve().parents[1]
DEADLINE_S = 60

FAKE_BST = r"""#!{python}
import os, signal, subprocess, sys, time
env = os.environ.get
mark, mode = os.environ["CELL_MARK"], env("CELL_MODE", "graceful")

def deaf():
    os.setpgrp()
    for sig in (1, 2, 15):
        signal.signal(sig, signal.SIG_IGN)

def casd():
    argv = [os.environ["CELL_CASD"], "-c", "import time; time.sleep(120)"]
    return subprocess.Popen(argv, preexec_fn=deaf, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

verb = next((word for word in sys.argv[1:] if word in ("show", "build")), None)
if verb == "show":
    if mode == "slowshow":
        casd()
        open(mark, "w").close()
        time.sleep(60)
    sys.stdout.write("core.bst\037make\037\037\037\037\036")
    sys.exit(0)
if verb is None:
    print("2.8.0")
    sys.exit(0)
name = sys.argv[-1]
stop = []
server = casd()
# a job, in a session of its own as bst's are; one that asks its question stops it, and only an answer continues it
job = subprocess.Popen(["sleep", "120"], start_new_session=True) if env("CELL_JOB") else None

def asked(*_, before=[]):
    if before:  # as BuildStream's prompt reads a second one: terminate
        stop.append(1)
    elif mode == "asks":
        before.append(1)
        signal.pthread_sigmask(signal.SIG_BLOCK, [15])
        job and os.kill(job.pid, signal.SIGSTOP)

if mode == "stubborn":
    signal.signal(2, signal.SIG_IGN)
    signal.signal(15, signal.SIG_IGN)
else:
    signal.signal(2, lambda *_: stop.append(1))
if mode in ("slow", "asks"):  # to SIGINT, and stops at SIGTERM; one that asks hears only one more SIGINT
    signal.signal(2, asked)
    signal.signal(15, lambda *_: stop.append(1))
if env("CELL_LATE_S"):  # as bst 2.8.2: loads first, its SIGINT as inherited, and hangs on one just after its handler is up
    signal.signal(2, first := signal.getsignal(2) if signal.getsignal(2) == signal.SIG_IGN else signal.SIG_IGN)
    open(mark + ".loading." + name, "w").close()
    time.sleep(float(env("CELL_LATE_S")))
    up = time.time()
    signal.signal(2, lambda *_: stop.append(1) if time.time() - up > 0.3 else signal.signal(2, first))
if env("CELL_LEAVES"):  # it holds bst's output for as long
    subprocess.Popen(["sleep", env("CELL_LEAVES")], start_new_session=True)
print("fake build started", flush=True)
for _ in range(int(env("CELL_LINES", "0"))):
    print("z" * 399, flush=True)
with open(mark + "." + name, "w") as handle:
    handle.write(str(os.getpid()))
open(mark, "w").close()
while mode == "flood" and not stop:
    print("x" * 400, flush=True)
end = time.time() + float(env("CELL_SECONDS_" + name.split(".")[0], env("CELL_SECONDS", "60")))
while not stop and time.time() < end:
    time.sleep(0.02)
if stop:
    for _ in range(int(env("CELL_STOP_LINES", "0"))):
        print("stopping " + "y" * 300, flush=True)
    time.sleep(float(env("CELL_STOP_S_" + name.split(".")[0], env("CELL_STOP_S", "0.3"))))
server.kill()
server.wait()
job and job.kill()
try:
    print("Pipeline Summary", flush=True)
except OSError:  # its terminal is gone
    os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
with open(mark + ".ended." + name, "w") as handle:
    handle.write(f"{time.time()} {'stopped' if stop else 'completed'}")
sys.exit(1 if stop else 0)
"""

DRIVER = r"""
import errno, os, sys, time
sys.path.insert(0, {repo!r})
{before}
from tools import bga_snapshot, bst_native_build_tracer as t
from tools.jobserver import lifecycle
t.compile_hook = t.compile_token = t.compile_jsgate = t.probe_bwrap_shim = lambda _where: None
t.install_bwrap_shim = lambda _where: "/usr/bin/bwrap"
t.write_bwrap_shim = lambda where: os.path.join(where, "bwrap")
mark, pool_stop = os.environ["CELL_MARK"], lifecycle.Pool.stop

def running():
    try:
        with open(mark + ".core.bst") as handle, open(f"/proc/{{handle.read()}}/stat") as row:
            return row.read().rpartition(")")[2].split()[0] not in "ZX"
    except OSError:
        return False

def stop(self):
    with open(mark + ".poolstop", "a") as handle:
        handle.write(f"{{time.time()}} {{running()}}\n")
    return pool_stop(self)

def hit(where, name, sig, after=False):
    "`sig` to this process at the first call of `where.name`, before it or `after` it."
    real, sent = getattr(where, name), []
    def once(*args, **more):
        got = real(*args, **more) if after else None
        if not sent:
            sent.append(os.kill(os.getpid(), sig))
            time.sleep(0.01)
        return got if after else real(*args, **more)
    setattr(where, name, once)

lifecycle.Pool.stop = stop
{patch}
code = {main}()
with open(mark + ".left", "w") as handle:
    handle.write(str(time.time()))
sys.exit(code)
"""

#: The wrapped log refuses every line after its fourth, as a full disk does.
FULL_LOG = """
class Full:
    def __init__(self, to): self.to, self.lines = to, 0
    def write(self, text):
        self.lines += 1
        if self.lines > 4: raise OSError(errno.ENOSPC, "No space left on device")
        return self.to.write(text)
    def flush(self): self.to.flush()
run_wrapped = t.run_wrapped
t.run_wrapped = lambda project, cmd, out_f, **more: run_wrapped(project, cmd, Full(out_f), **more)
"""

#: One status write refused: the capture's own `_dump_status` on its first call.
REFUSED_STATUS = """
dump, refused = t._dump_status, []
def once(path, row):
    if not refused:
        refused.append(path)
        raise OSError(errno.ENOSPC, "No space left on device", path)
    return dump(path, row)
t._dump_status = once
"""

#: `bst` runs under its keeper, as with `--bst-patch jobserver`.
KEEPER = """
run = t.run_traced_build
t.run_traced_build = lambda project, cmd, *args, **more: run(project, t.Launched(cmd, cmd), *args, **more)
"""


def slow_shim(before: float = 0.0, after: float = 0.0) -> str:
    """Each shim sleeps `before` its first line, once `mark`.shim is there, and `after` it saw no stop, just before it
    starts `bst`, once `mark`.past is."""
    first = f"import os, sys, time\nopen(os.environ['CELL_MARK'] + '.shim', 'w').close()\ntime.sleep({before})\n"
    last = "import tools.bst_run_wrapped as w\nlook = w._stopping\ndef past(where):\n    if look(where): return True\n"
    last += f"    open(os.environ['CELL_MARK'] + '.past', 'w').close()\n    time.sleep({after})\nw._stopping = past\nsys.exit("
    return f"""
from tools import bst_run_wrapped
write_shim = bst_run_wrapped.write_bst_shim
def slow(where, *told):
    path = write_shim(where, *told)
    with open(path) as handle:
        text = handle.read().replace("sys.path.insert(", {first + "sys.path.insert("!r}, 1).replace("sys.exit(shim_main(", {(last if after else "sys.exit(") + "shim_main("!r}, 1)
    with open(path, "w") as handle:
        handle.write(text)
    return path
bst_run_wrapped.write_bst_shim = slow
"""


#: UX-2964: the capture's own helper threads take no signal, but a library's may.
OPEN_THREAD = """
import threading
threading.Thread(target=threading.Event().wait, daemon=True).start()
"""

SLOW_REPORT = """
report = t._dump_report
t._dump_report = lambda *args: time.sleep(0.5) or report(*args)
"""

SLOW_GZIP = """
finish = bga_snapshot.RawLogCompressor.finish
def slow(self):
    open(mark + ".gzip", "w").close()
    time.sleep(1)
    return finish(self)
bga_snapshot.RawLogCompressor.finish = slow
"""


def dispositions() -> None:
    """In a new process: the three signals as a shell leaves them, whatever `nohup` or `&` gave the test run."""
    for sig in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, signal.SIG_DFL)


def until(what, seconds: float = DEADLINE_S):
    """`what()`'s first true value; the deadline is a hang's, never a speed's."""
    end = time.monotonic() + seconds
    while not (got := what()):
        assert time.monotonic() < end, f"nothing within {seconds} s of {what}"
        time.sleep(0.01)
    return got


def tagged(tag: str) -> dict:
    """`{pid: command line}` of every live process whose environment holds `tag`."""
    found = {}
    for name in filter(str.isdigit, os.listdir("/proc")):
        with contextlib.suppress(OSError):
            if tag.encode() in pathlib.Path(f"/proc/{name}/environ").read_bytes():
                state = pathlib.Path(f"/proc/{name}/stat").read_text().rpartition(")")[2].split()
                if state[0] not in "ZX" or int(state[17]) > 1:
                    words = pathlib.Path(f"/proc/{name}/cmdline").read_bytes().split(b"\0")
                    found[int(name)] = b" ".join(words).decode("utf-8", "replace")[:400]
    return found


def free_of(tag: str) -> dict:
    """What still carries `tag` once anything already killed had time to go."""
    end = time.monotonic() + 3
    while (left := tagged(tag)) and time.monotonic() < end:
        time.sleep(0.05)
    return left


class Cell:
    """One capture. `drive`: `capture` or `snapshot`; `wrapper`: a script's text in place of `bst build core.bst`; `log`:
    whether `bst` writes to a pipe of the capture's, for `--wrapped-log`, or to its stdout; `flags`: `bst`'s own;
    `plan`: a `--plan` beside the jobserver, so a Broker runs too."""

    def __init__(
        self,
        where,
        mode="graceful",
        drive="capture",
        wrapper=None,
        patch="",
        before="",
        extra=(),
        log=True,
        flags=(),
        plan=True,
        **env,
    ):
        self.where = where = pathlib.Path(tempfile.mkdtemp(prefix="cell-", dir=where))
        self.project, self.mark, self.out, self.log = where / "proj", where / "mark", where / "out.json", where / "log"
        (self.project / "elements").mkdir(parents=True)
        (self.project / "project.conf").write_text("name: proj\nmin-version: 2.0\n")
        (where / "bin").mkdir()
        bst = where / "bin" / "bst"
        bst.write_text(FAKE_BST.replace("{python}", sys.executable))
        bst.chmod(0o755)
        (where / "bin" / "buildbox-casd").symlink_to(shutil.which(sys.executable) or sys.executable)
        cmd = ["bst", *flags, "build", "core.bst"]
        if wrapper is not None:
            script = self.project / "wrapper.sh"
            script.write_text(wrapper)
            script.chmod(0o755)
            cmd = ["./wrapper.sh"]
        slack = where / "plan.json"
        slack.write_text('{"elements": {"slack": {"core.bst": 0}}}')
        plans = ["--plan", str(slack)] if plan and wrapper is None else []
        main = "t.main" if drive == "capture" else "bga_snapshot.main"
        driver = where / "driver.py"
        driver.write_text(DRIVER.format(repo=str(REPO), patch=patch, before=before, main=main))
        pool = [] if wrapper is not None else ["--jobserver", "4"]
        if drive == "capture":
            argv = [
                "run",
                *(["--wrapped-log", str(self.log)] if log else []),
                *pool,
                *plans,
                *extra,
                str(self.project),
                str(self.out),
            ]
        else:
            argv = ["--project", str(self.project), "--no-compare", *pool, *plans, *extra]
        self.argv = [sys.executable, str(driver), *argv, "--", *cmd]
        self.tag = "CELL_TAG=" + uuid.uuid4().hex
        self.env = {
            **os.environ,
            "PATH": f"{where / 'bin'}:{os.environ['PATH']}",
            "HOME": str(where),
            "XDG_CACHE_HOME": str(where / "cache"),
            "BGA_NO_PROGRESS": "1",
            "CELL_TAG": self.tag.partition("=")[2],
            "CELL_MARK": str(self.mark),
            "CELL_MODE": mode,
            "CELL_CASD": str(where / "bin" / "buildbox-casd"),
            **env,
        }
        if "PYTHONUNBUFFERED" not in env:  # it hides what an exit flush does
            self.env.pop("PYTHONUNBUFFERED", None)
        self.proc = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        for pid in tagged(self.tag):
            with contextlib.suppress(OSError):
                os.kill(pid, signal.SIGKILL)
        if self.proc is not None:
            self.proc.wait(DEADLINE_S)
            for pipe in (self.proc.stdout, self.proc.stderr):
                if pipe is not None:
                    pipe.close()

    def start(self, stdout=subprocess.DEVNULL, stderr=None, **popen):
        """The capture; its stderr goes to a file `said` reads unless `stderr` is given."""
        with open(self.where / "err", "w") as err:
            self.proc = subprocess.Popen(
                self.argv,
                cwd=self.project,
                env=self.env,
                stdin=popen.pop("stdin", subprocess.DEVNULL),
                stdout=stdout,
                stderr=stderr or err,
                preexec_fn=popen.pop("preexec_fn", dispositions),
                **popen,
            )
        return self.proc

    def on_terminal(self) -> int:
        """The capture as the session leader of a new terminal; the terminal's master."""
        master, slave = pty.openpty()

        def lead():
            dispositions()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)

        self.start(stdout=slave, stderr=slave, stdin=slave, start_new_session=True, preexec_fn=lead)
        os.close(slave)
        return master

    def built(self, suffix: str = "") -> None:
        """Wait until the fake `bst` says it runs, or `mark`'s `suffix` is there."""
        path = pathlib.Path(str(self.mark) + suffix)

        def there():
            assert path.exists() or self.proc.poll() is None, f"exited {self.proc.returncode}: {self.said()[-2000:]}"
            return path.exists()

        until(there)

    def kill(self, *signals, gap: float = 0.0) -> None:
        """`signals`, `gap` apart as the capture counts them: a loaded host hands one over late, and one that another thread
        took waits for the main thread's poll to end."""
        for at, sig in enumerate(signals):
            if at and gap >= 0.5:
                self._taken(signals[at - 1])
            time.sleep(gap + (POLL_S if gap > PAIR_S else 0) if at else 0)
            self.proc.send_signal(sig)

    def _taken(self, sig) -> None:
        end = time.monotonic() + 10
        with contextlib.suppress(OSError):  # it is gone
            while time.monotonic() < end:
                row = pathlib.Path(f"/proc/{self.proc.pid}/status").read_text().split("ShdPnd:")[1].split()[0]
                if not int(row, 16) >> (int(sig) - 1) & 1:
                    return
                time.sleep(0.01)

    def kill_another_thread(self, sig):
        """`sig` to a thread of the capture that is not the main one and does not block it (`OPEN_THREAD`)."""
        tasks = pathlib.Path(f"/proc/{self.proc.pid}/task")

        def takers():
            found = []
            for task in tasks.iterdir():
                with contextlib.suppress(OSError):  # it ended
                    mask = int(re.search(r"SigBlk:\t(\w+)", (task / "status").read_text())[1], 16)
                    found += [] if mask >> (int(sig) - 1) & 1 else [int(task.name)]
            return [tid for tid in found if tid != self.proc.pid]

        assert ctypes.CDLL(None).tgkill(self.proc.pid, until(takers)[0], int(sig)) == 0

    def wait(self) -> int:
        return self.proc.wait(DEADLINE_S)

    def said(self) -> str:
        return (self.where / "err").read_text(errors="replace")

    def ended(self, name: str = "core.bst") -> str:
        """`stopped`, `completed`, or `` when the fake build never reached its own end."""
        return self.end_row(name)[1]

    def end_row(self, name: str = "core.bst") -> list:
        """When the fake build ended, and how."""
        path = pathlib.Path(f"{self.mark}.ended.{name}")
        row = path.read_text().split() if path.exists() else []
        return row or ["", ""]  # made, and not written yet

    def bst_ended_before_the_pool(self) -> bool:
        ended = float(self.end_row()[0])
        return ended < float(pathlib.Path(f"{self.mark}.poolstop").read_text().split()[0])

    def left(self) -> dict:
        return free_of(self.tag)

    def books(self) -> dict:
        """Each status file the capture published, parsed: a torn one raises here."""
        names = ("jobserver_status.json", "jobserver_broker_status.json")
        paths = [pathlib.Path(f"{self.out}.{name}") for name in names]
        return {path.name[len(self.out.name) + 1 :]: json.loads(path.read_text()) for path in paths if path.exists()}

    def logs(self) -> list:
        """The wrapped Plane 1 logs: `run`'s own, and a snapshot's."""
        return [path for path in (self.log, *self.project.rglob("build.log")) if path.exists()]

    def scratch(self) -> list:
        """What the capture left of its private scratch."""
        return sorted(path.name for path in self.project.glob(".bga/tmp/*"))


#: What `_storm_run` takes for an unsignalled exit of each kind: the fake `bst`'s log names no target, so a snapshot of it
#: has no run directory, and a refused status write is an error like any other.
PLAIN = {"direct": 0, "terminal": 0, "wrapper": 0, "background": 0, "snapshot": 1, "refused": 1}
WRAPPERS = {
    "wrapper": "#!/bin/sh\nbst build core.bst\n",
    "background": '#!/bin/sh\nbst build core.bst &\n: > "$CELL_MARK.w"\nwait\n',
}


def _storm_run(where, seed: int) -> list:
    """One seeded capture under 1-3 signals; what is wrong with what it left, `[]` for nothing."""
    rng = random.Random(seed)
    kind = rng.choice(["direct", "refused", "terminal", "wrapper", "background", "snapshot"])
    signals = [rng.choice([signal.SIGHUP, signal.SIGINT, signal.SIGTERM]) for _ in range(rng.choice([1, 2, 3]))]
    gaps = [rng.uniform(0.05, 1.6)] + [rng.choice([0.0005, 0.2, 1.1]) for _ in signals[1:]]
    if kind == "terminal":
        signals[0] = signal.SIGHUP  # the kernel's, as the terminal goes
    if kind == "background":
        gaps[0] = rng.uniform(0, 0.3)  # as its shim starts
    mode = rng.choice(["graceful", "stubborn"])
    shim = slow_shim(before=rng.uniform(0, 0.4)) if kind == "background" else ""
    cell = Cell(
        where,
        mode=mode,
        drive="snapshot" if kind == "snapshot" else "capture",
        wrapper=WRAPPERS.get(kind),
        extra=("--jobserver", "4") if kind == "snapshot" else (),
        patch=SLOW_REPORT + (REFUSED_STATUS if kind == "refused" else "") + shim,
        CELL_SECONDS="8" if shim else "0.6",  # longer than its grace: an end by itself is one no signal brought
        BGA_INTERRUPT_GRACE_SECONDS="5" if shim else "2",
    )
    with cell:
        master, shown, sent, began, running = None, b"", [], 0.0, False
        if kind == "terminal":
            master = cell.on_terminal()
        else:
            cell.start()
        if kind == "background":
            cell.built(".w")
        for sig, gap in zip(signals, gaps):
            time.sleep(gap)
            if cell.proc.poll() is None:
                if not sent:
                    running, began = cell.mark.exists(), time.time()
                if master is not None:
                    while select.select([master], [], [], 0)[0]:
                        shown += os.read(master, 65536)
                    master = os.close(master)
                else:
                    cell.proc.send_signal(sig)
                sent.append(sig)
        status = cell.wait()
        if master is not None:
            os.close(master)
        said = cell.said() + shown.decode("utf-8", "replace")
        wrong = _wrong_status(cell, kind, sent, gaps, status, said, began) + _wrong_left(cell, kind, said)
        if running and mode == "graceful" and len(sent) == 1 and not cell.ended():
            wrong.append("bst was not let stop by itself")
        if shim and mode == "graceful" and len(sent) == 1 and cell.mark.exists() and cell.ended() != "stopped":
            wrong.append("a bst its shim started late was not told to stop")
        if wrong:
            return [
                f"seed {seed} {kind} {mode} {[s.name for s in sent]} {[round(g, 4) for g in gaps]} -> {status}",
                *wrong,
                said[:1500],
            ]
        shutil.rmtree(cell.where, ignore_errors=True)
        return []


def _wrong_status(cell, kind, sent, gaps, status, said, began) -> list:
    """128 + the first signal, or of those a millisecond apart, which have no order as the handler is entered. The plain
    exit only for no signal, or for a build that had completed and a first signal sent as `main` returned or later: the
    owner may have left. Then, and before `entry`, a signal has its default action, and one while Python starts can end
    it with a 1. A SIGINT `SWALLOWED` before the capture's own first line is not among them: the first is the next one.
    After that line it is a shim's or a `bst`'s, on the same stderr, and the capture had its own."""
    if SWALLOWED.search(said.partition(FIRST_LINE)[0]) and signal.SIGINT in sent:
        at = sent.index(signal.SIGINT)
        sent, gaps = sent[:at] + sent[at + 1 :], gaps[:at] + gaps[at + 1 :]
    first = sent[: next((at for at, gap in enumerate(gaps[1:], 1) if gap > 0.1), len(gaps))]
    wanted = {128 + int(sig) for sig in first} if sent else {PLAIN[kind]}
    owned = cell.mark.exists() or FIRST_LINE in said
    left = pathlib.Path(f"{cell.mark}.left")  # `main` returned; a refused write raises instead, and leaves no such file
    returned = left.read_text() if left.exists() else None  # empty: a signal's default action came as it was written
    late = kind == "refused" if returned is None else not returned or began > float(returned) - 0.1
    done = cell.ended() == "completed" and float(cell.end_row()[0]) < began and late
    if done:
        wanted |= {PLAIN[kind]} | {-int(sig) for sig in sent}
    if not owned:
        wanted |= {-int(sig) for sig in sent} | ({1} if signal.SIGINT in sent else set())
    return [] if status in wanted else [f"status {status}, owned {owned}, the owner may have left {done}"]


FIRST_LINE = "Compiling the trace hook"

#: A SIGINT inside an import's weakref callback, before `entry`: Python prints it and runs on, as if none had come.
SWALLOWED = re.compile(
    r"Exception ignored in: .*(?:KeyedRef|_get_module_lock).*\nTraceback \(most recent call last\):\n"
    r'  File "<frozen importlib\._bootstrap>", .*\nKeyboardInterrupt: ?\n'
)


def _wrong_left(cell, kind, said) -> list:
    """Processes, status files, `bst` at the pool's stop, and what stderr said."""
    ran = cell.mark.exists()
    wrong = [f"left {left}"] if (left := cell.left()) else []
    owned = ran or "Compiling the trace hook" in said
    # a signal as `bst`, or its shim, still starts its Python prints that Python's own traceback: `bst`'s is in the log too
    echoed = sum(path.read_text(errors="replace").count("Traceback (most") for path in cell.logs())
    ours = SWALLOWED.sub("", said).count("Traceback (most") > echoed
    child = "bst-shim/bst" in said or "Fatal Python error: init_" in said
    if ours and owned and not child and kind != "refused":
        wrong.append("a traceback: " + said.strip().splitlines()[-1][:100])
    if "started for itself" in said:
        wrong.append("a build was taken for the wrapper's own service")
    if ran and "Nothing was captured" in said:
        wrong.append("said nothing was captured")
    stopped = pathlib.Path(f"{cell.mark}.poolstop")
    if ran and stopped.exists() and "True" in stopped.read_text().split():
        wrong.append("bst was alive at the pool's stop")
    names = set()
    for path in cell.where.rglob("*.json"):
        try:
            json.loads(path.read_text())
            names.add(".".join(path.name.split(".")[-2:]))
        except ValueError as torn:
            wrong.append(f"torn {path.name}: {torn}")
    if ran and kind in ("direct", "terminal", "snapshot"):  # a wrapper has no jobserver, so no status file
        wrong += [
            f"no {name}" for name in ("jobserver_status.json", "jobserver_broker_status.json") if name not in names
        ]
    return wrong


def storm(where, runs: int, workers: int = 4, first: int = 0) -> list:
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        return [bad for bad in pool.map(lambda seed: _storm_run(where, seed), range(first, first + runs)) if bad]


if __name__ == "__main__":
    counts = [int(word) for word in sys.argv[1:]]
    with tempfile.TemporaryDirectory(prefix="storm-") as scratch:
        found = storm(scratch, *counts)
        print(f"{counts[0]} runs from seed {counts[2] if len(counts) > 2 else 0} on {sys.version.split()[0]}:", end=" ")
        print(f"{len(found)} wrong", *found, sep="\n  ")
