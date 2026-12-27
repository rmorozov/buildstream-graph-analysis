"""The jobserver guards' shared meter: fake tools that log a start and an
end in nanoseconds with their width, the peak of the summed widths over
time, and the pinned modern clients (`tools/compat_clients.py`), staged
on first use so a guard never skips for want of one.
"""

import fcntl
import os
import pathlib
import pty
import socket
import subprocess
import time

from tools import compat_clients

REPO = pathlib.Path(__file__).resolve().parents[1]
WRAPPERS = REPO / "tools/jobserver/client/wrappers"


def fake_tool(bin_dir, name, log, sleep=0.3, auth_log=None):
    """A tool named `name` whose width is its `--threads=N` (1 without), logged around a sleep;
    `auth_log` names the file that gets `fifo` or `fds` for the `--jobserver-auth` style in MAKEFLAGS."""
    auth = (
        f'case "$MAKEFLAGS" in *jobserver-auth=fifo:*) echo fifo > "{auth_log}" ;; '
        f'*jobserver-auth*) echo fds > "{auth_log}" ;; esac\n'
        if auth_log
        else ""
    )
    bin_dir = pathlib.Path(bin_dir)
    bin_dir.mkdir(parents=True, exist_ok=True)
    tool = bin_dir / name
    tool.write_text(
        "#!/bin/sh\n"
        'case "$1" in --help) exit 0 ;; esac\n'
        "w=1\n"
        'for a in "$@"; do case "$a" in --threads=*) w=${a#--threads=} ;; esac; done\n'
        f'echo "$(date +%s.%N) +$w" >> "{log}"\n'
        f"{auth}"
        f"sleep {sleep}\n"
        f'echo "$(date +%s.%N) -$w" >> "{log}"\n'
    )
    tool.chmod(0o755)
    return tool


def peak(log):
    """(peak summed width, each start's width, the balance at the end - 0 when every start ended)."""
    events = []
    for line in pathlib.Path(log).read_text().splitlines():
        stamp, delta = line.split()
        events.append((float(stamp), int(delta)))
    events.sort(key=lambda event: (event[0], event[1] < 0))  # a tie counts the start first: never reads low
    running, top, widths = 0, 0, []
    for _, delta in events:
        running += delta
        top = max(top, running)
        if delta > 0:
            widths.append(delta)
    return top, widths, running


def full(kind):
    """`(read end, write end)` of a `kind` that takes not one byte more; fd 2's own flags stay as they were."""
    if kind == "socket":
        r, w = (end.detach() for end in socket.socketpair())
    else:
        r, w = os.pipe() if kind == "pipe" else pty.openpty()
    os.set_blocking(r, False)
    if kind == "empty terminal":
        return r, w
    os.set_blocking(w, False)
    for size in (4096, 1):
        quiet = 0
        while quiet < 3:  # a terminal takes more once its flush has moved what it had
            try:
                os.write(w, b"x" * size)
                quiet = 0
            except BlockingIOError:
                quiet += 1
                time.sleep(0.01 if kind == "terminal" else 0)
    os.set_blocking(w, True)
    return r, w


def left(fd):
    """The bytes a non-blocking vault still holds, taken out."""
    try:
        return len(os.read(fd, 4096))
    except BlockingIOError:
        return 0


def client(tool):
    """The pinned client's shim, staged under a lock so xdist workers stage it once."""
    dest = compat_clients.default_dir()
    os.makedirs(dest, exist_ok=True)
    with open(os.path.join(dest, ".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = compat_clients.shim(tool, dest)
        if path is None:
            compat_clients.stage(dest, [tool])
            path = compat_clients.shim(tool, dest)
    assert path, f"{tool}: staged but no shim under {dest}"
    return path


#: make 4.3 (nixos-22.05, glibc 2.34): CI's runner image carries 4.4.1 as /usr/bin/make, so 4.3 is pinned too.
MAKE_43 = "/nix/store/iy0zq7i91malwn36caaxdiffw13yy7sr-gnumake-4.3"


def pinned_make(store_path):
    """The shim of the make at `store_path`, staged as `client("make")` stages the default pin."""
    saved = compat_clients.PINS["make"]
    compat_clients.PINS["make"] = (store_path, "bin/make")
    try:
        return client("make")
    finally:
        compat_clients.PINS["make"] = saved


def ninja_jobs(cwd, log, count=8, sleep=0.3):
    """A `build.ninja` of `count` independent jobs, each logged to `log` as `fake_tool` logs."""
    job = f"echo $$(date +%s.%N) +1 >> {log}; sleep {sleep}; echo $$(date +%s.%N) -1 >> {log}"
    builds = "".join(f"build o{n}: r\n" for n in range(count))
    (pathlib.Path(cwd) / "build.ninja").write_text(f"rule r\n  command = {job}\n{builds}")


def clean_env(path_dirs):
    """The environment a guard's top-level make starts in: no inherited jobserver, wrappers first."""
    env = {**os.environ, "PATH": os.pathsep.join([*map(str, path_dirs), os.environ["PATH"]])}
    for name in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "CARGO_MAKEFLAGS", "BST_TRACE_WRAPPER_CAP"):
        env.pop(name, None)
    env["BGA_WRAPPER_ACQUIRE_MS"] = "2000"
    return env


def under_make(cwd, recipe, jobs, env, log, style="fifo", timeout=110):
    """`+recipe` as the one job of the pinned make 4.4 at `-jN`: (peak, widths, balance) of `log`."""
    cwd = pathlib.Path(cwd)
    (cwd / "Makefile").write_text(f"all:\n\t+{recipe}\n.PHONY: all\n")
    cmd = [client("make"), f"-j{jobs}", f"--jobserver-style={style}", "-C", str(cwd)]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "jobserver tokens" not in proc.stderr, "make counted its tokens home and found a gap"
    return peak(log)
