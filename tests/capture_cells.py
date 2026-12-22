"""UX-1931: whole captures over a fake `bst`, each in a directory of its own, for the owner's tests.

`Cell` starts the real capture (the hook's builds stubbed out) and reads what it left: every process it started carries
its tag in the environment, and only those are ever signalled. `storm` runs seeded ones under random signals:
`python3 -m tests.capture_cells RUNS WORKERS [FIRST_SEED]`."""

import concurrent.futures
import contextlib
import fcntl
import json
import os
import pathlib
import pty
import random
import shutil
import signal
import subprocess
import sys
import tempfile
import termios
import time
import uuid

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
if mode == "stubborn":
    signal.signal(2, signal.SIG_IGN)
    signal.signal(15, signal.SIG_IGN)
else:
    signal.signal(2, lambda *_: stop.append(1))
print("fake build started", flush=True)
open(mark + "." + name, "w").close()
open(mark, "w").close()
while mode == "flood" and not stop:
    print("x" * 400, flush=True)
end = time.time() + float(env("CELL_SECONDS", "60"))
while not stop and time.time() < end:
    time.sleep(0.02)
if stop:
    for _ in range(int(env("CELL_STOP_LINES", "0"))):
        print("stopping " + "y" * 300, flush=True)
    time.sleep(float(env("CELL_STOP_S_" + name.split(".")[0], env("CELL_STOP_S", "0.3"))))
server.kill()
server.wait()
print("Pipeline Summary", flush=True)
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

def stop(self):
    with open(mark + ".poolstop", "a") as handle:
        handle.write(str(time.time()) + "\n")
    return pool_stop(self)

lifecycle.Pool.stop = stop
{patch}
sys.exit({main}())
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

SLOW_GZIP = """
finish = bga_snapshot.RawLogCompressor.finish
def slow(self):
    open(mark + ".gzip", "w").close()
    time.sleep(1)
    return finish(self)
bga_snapshot.RawLogCompressor.finish = slow
"""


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
                    found[int(name)] = b" ".join(words).decode("utf-8", "replace")[:120]
    return found


def free_of(tag: str) -> dict:
    """What still carries `tag` once anything already killed had time to go."""
    end = time.monotonic() + 3
    while (left := tagged(tag)) and time.monotonic() < end:
        time.sleep(0.05)
    return left


class Cell:
    """One capture. `drive`: `capture` or `snapshot`; `wrapper`: a script's text in place of `bst build core.bst`."""

    def __init__(self, where, mode="graceful", drive="capture", wrapper=None, patch="", before="", extra=(), **env):
        self.where = where = pathlib.Path(tempfile.mkdtemp(prefix="cell-", dir=where))
        self.project, self.mark, self.out, self.log = where / "proj", where / "mark", where / "out.json", where / "log"
        (self.project / "elements").mkdir(parents=True)
        (self.project / "project.conf").write_text("name: proj\nmin-version: 2.0\n")
        (where / "bin").mkdir()
        bst = where / "bin" / "bst"
        bst.write_text(FAKE_BST.replace("{python}", sys.executable))
        bst.chmod(0o755)
        (where / "bin" / "buildbox-casd").symlink_to(shutil.which(sys.executable) or sys.executable)
        cmd = ["bst", "build", "core.bst"]
        if wrapper is not None:
            script = self.project / "wrapper.sh"
            script.write_text(wrapper)
            script.chmod(0o755)
            cmd = ["./wrapper.sh"]
        main = "t.main" if drive == "capture" else "bga_snapshot.main"
        driver = where / "driver.py"
        driver.write_text(DRIVER.format(repo=str(REPO), patch=patch, before=before, main=main))
        if drive == "capture":
            pool = [] if wrapper is not None else ["--jobserver", "4"]
            argv = ["run", "--wrapped-log", str(self.log), *pool, *extra, str(self.project), str(self.out)]
        else:
            argv = ["--project", str(self.project), "--no-compare", *extra]
        self.argv = [sys.executable, str(driver), *argv, "--", *cmd]
        self.tag = "CELL_TAG=" + uuid.uuid4().hex
        self.env = {
            **os.environ,
            "PATH": f"{where / 'bin'}:{os.environ['PATH']}",
            "HOME": str(where),
            "XDG_CACHE_HOME": str(where / "cache"),
            "BGA_NO_PROGRESS": "1",
            "BGA_ADMISSION": "1",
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
                **popen,
            )
        return self.proc

    def on_terminal(self) -> int:
        """The capture as the session leader of a new terminal; the terminal's master."""
        master, slave = pty.openpty()

        def lead():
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
        for at, sig in enumerate(signals):
            time.sleep(gap if at else 0)
            self.proc.send_signal(sig)

    def wait(self) -> int:
        return self.proc.wait(DEADLINE_S)

    def said(self) -> str:
        return (self.where / "err").read_text(errors="replace")

    def ended(self, name: str = "core.bst") -> str:
        """`stopped`, `completed`, or `` when the fake build never reached its own end."""
        path = pathlib.Path(f"{self.mark}.ended.{name}")
        return path.read_text().split()[1] if path.exists() else ""

    def bst_ended_before_the_pool(self) -> bool:
        ended = float(pathlib.Path(f"{self.mark}.ended.core.bst").read_text().split()[0])
        return ended < float(pathlib.Path(f"{self.mark}.poolstop").read_text().split()[0])

    def left(self) -> dict:
        return free_of(self.tag)

    def books(self) -> dict:
        """Each status file the capture published, parsed: a torn one raises here."""
        names = ("jobserver_status.json", "admission_status.json")
        paths = [pathlib.Path(f"{self.out}.{name}") for name in names]
        return {path.name[len(self.out.name) + 1 :]: json.loads(path.read_text()) for path in paths if path.exists()}

    def logs(self) -> list:
        """The wrapped Plane 1 logs: `run`'s own, and a snapshot's."""
        return [path for path in (self.log, *self.project.rglob("build.log")) if path.exists()]

    def scratch(self) -> list:
        """What the capture left of its private scratch."""
        return sorted(path.name for path in self.project.glob(".bga/tmp/*"))


def _storm_run(where, seed: int) -> list:
    """One seeded capture under 1-3 signals; what is wrong with what it left, `[]` for nothing."""
    rng = random.Random(seed)
    kind = rng.choice(["direct", "direct", "wrapper", "snapshot"])
    signals = [rng.choice([signal.SIGHUP, signal.SIGINT, signal.SIGTERM]) for _ in range(rng.choice([1, 2, 3]))]
    gaps = [rng.uniform(0.05, 1.6)] + [rng.choice([0.0005, 0.2, 1.1]) for _ in signals[1:]]
    refused = seed % 2 == 1 and kind == "direct"
    cell = Cell(
        where,
        mode=rng.choice(["graceful", "stubborn"]),
        drive="snapshot" if kind == "snapshot" else "capture",
        wrapper="#!/bin/sh\nbst build core.bst\n" if kind == "wrapper" else None,
        patch=REFUSED_STATUS if refused else "",
        CELL_SECONDS="0.6",
        BGA_INTERRUPT_GRACE_SECONDS="2",
    )
    with cell:
        proc, sent = cell.start(), []
        for sig, gap in zip(signals, gaps):
            time.sleep(gap)
            if proc.poll() is None:
                proc.send_signal(sig)
                sent.append(sig)
        status, left, said = cell.wait(), cell.left(), cell.said()
        ran = cell.mark.exists()
        owned = ran or "Compiling the trace hook" in said  # before `entry`, each signal has its default action
        wrong = [f"left {left}"] if left else []
        # two signals before the handler runs, or as it is entered, have no order; one sent as the run ends may miss it
        wanted = {128 + int(sig) for sig in sent[:2]} | {0, 1}
        failed = refused and "Traceback (most" in said  # the refused write's own, printed once the owner has left
        if status not in wanted and ((owned and not failed) or -status not in sent):
            wrong.append(f"status {status}, owned {owned}")
        # An unsignalled capture's refused status write is an error like any other. A signal as `bst`, or its shim, still
        # starts its Python prints that Python's own traceback: `bst`'s is in the log too.
        echoed = sum(path.read_text(errors="replace").count("Traceback (most") for path in cell.logs())
        ours = (
            said.count("Traceback (most") > echoed
            and "bst-shim/bst" not in said
            and "Fatal Python error: init_" not in said
        )
        if ours and owned and not (refused and (status == 1 or -status in sent)):
            wrong.append("a traceback: " + said.strip().splitlines()[-1][:100])
        if ran and "Nothing was captured" in said:
            wrong.append("said nothing was captured")
        try:
            books = cell.books()
        except ValueError as torn:
            wrong.append(f"a torn status file: {torn}")
        else:
            if kind == "direct" and ran and not refused and "jobserver_status.json" not in books:
                wrong.append("no status file")
        if wrong:
            wrong = [f"seed {seed} {kind} {[s.name for s in sent]} {[round(g, 4) for g in gaps]} -> {status}", *wrong]
        else:
            shutil.rmtree(cell.where, ignore_errors=True)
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
