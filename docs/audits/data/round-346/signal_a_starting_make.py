"""UX-4180: how make ends when a SIGTERM comes as it starts its last job (`old`) or once it waits for all four (`new`).

PYTHONPATH=. python3 docs/audits/data/round-346/signal_a_starting_make.py old 3000

The pinned makes with no wrapper and no gate, 16 at once, over a pipe of three tokens."""

import array
import collections
import concurrent.futures
import fcntl
import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import termios
import time

from tests import jobserver_peak
from tools import compat_clients, nix_store_fetch

MAKES = {
    "4.2.1": nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"],
    "4.3": jobserver_peak.MAKE_43,
    "4.4.1": compat_clients.PINS["make"][0],
}
MAKEFILE = "long: l1 l2 l3 l4\nl%:\n\t@echo >> up; exec sleep 1\n"


def asleep(pid):
    return pathlib.Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] == "S"


def one(make, env, waits):
    with tempfile.TemporaryDirectory() as root:
        work = pathlib.Path(root)
        up, left = work / "up", array.array("i", [1])
        (work / "Makefile").write_text(MAKEFILE)
        ours, into = os.pipe()
        os.write(into, b"abc")
        flags = f" -j --jobserver-auth={ours},{into}"
        proc = subprocess.Popen(
            [make, "long"], cwd=work, env={**env, "MAKEFLAGS": flags}, pass_fds=(ours, into), stderr=subprocess.DEVNULL
        )
        while left[0]:
            fcntl.ioctl(ours, termios.FIONREAD, left)
        while waits and not (up.exists() and up.stat().st_size == 4 and asleep(proc.pid)):
            time.sleep(0.0005)
        slept = asleep(proc.pid)
        proc.send_signal(signal.SIGTERM)
        ended = signal.Signals(-proc.wait()).name
        os.close(ours)
        os.close(into)
        return ended, "asleep" if slept else "not"


if __name__ == "__main__":
    for version, path in MAKES.items():
        make = pathlib.Path(jobserver_peak.pinned_make(path))
        env = jobserver_peak.clean_env([make.parent])
        with concurrent.futures.ThreadPoolExecutor(16) as pool:
            work = pool.map(lambda _turn: one(str(make), env, sys.argv[1] == "new"), range(int(sys.argv[2])))  # noqa: B023
            ends, states = map(collections.Counter, zip(*work))
        print(version, dict(ends), dict(states), flush=True)
