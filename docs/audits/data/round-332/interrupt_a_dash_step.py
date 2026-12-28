"""A SIGINT to a dash script's group at a random moment: who lost it, and whom `Starting` tells again.

    interrupt_a_dash_step.py TREE CASE SECONDS

TREE is a checkout with `tools/stop_looks.py`. CASE is `alone` (dash starts a long
step, nobody looks), `step` (the same, looked at), or a cleanup that must not be
told: `trap` (a trap's, after a step), `busy` (a trap's, after a loop of builtins),
`sub` and `bash` (what follows a step in a subshell, under dash and bash).
"""

import collections
import contextlib
import os
import pathlib
import random
import signal
import subprocess
import sys
import tempfile
import time

TREE, CASE, SECONDS = sys.argv[1], sys.argv[2], float(sys.argv[3])
sys.path.insert(0, TREE)
from tools import stop_looks

STEP = ": > $M; i=0; while [ $i -lt 9000 ]; do i=$((i+1)); done; sleep 5; :"
TRAP = "trap 'sleep 0.4; : > $M.c; exit' INT; : > $M; "
HEARS = (
    "import os, signal, sys, time; signal.signal(2, lambda *a: sys.exit(1)); open(os.environ['M'], 'w'); time.sleep(5)"
)
SUB = f"( {sys.executable} -c \"{HEARS}\"; sh -c 'sleep .4; : > $M.c' ) 2>&1 | cat"
BODY = {
    "alone": STEP,
    "step": STEP,
    "trap": TRAP + "sleep 5; :",
    "busy": TRAP + "while :; do :; done",
    "sub": SUB,
    "bash": SUB,
}
SHELL = "bash" if CASE == "bash" else "dash"
LATEST = 0.05 if CASE in ("sub", "bash") else 0.012


def main():
    stops = alive = 0
    told = collections.Counter()
    end = time.monotonic() + SECONDS
    with tempfile.TemporaryDirectory() as home:
        while time.monotonic() < end:
            mark = pathlib.Path(home, str(stops))
            run = subprocess.Popen(
                [SHELL, "-c", BODY[CASE]],
                env={**os.environ, "M": str(mark)},
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            while not mark.exists():
                pass
            at = time.perf_counter() + random.uniform(0, LATEST)
            while time.perf_counter() < at:
                pass
            if CASE == "alone":
                os.killpg(run.pid, signal.SIGINT)
            else:
                look = stop_looks.Starting(run.pid)
                look.sent(signal.SIGINT)
                for one in look.lost():
                    with contextlib.suppress(OSError):
                        name = pathlib.Path(f"/proc/{one[0]}/cmdline").read_bytes().replace(b"\0", b" ").decode()
                        os.kill(one[0], signal.SIGINT)
                        told[name[:30].strip()] += 1
            stops += 1
            if CASE in ("alone", "step"):
                time.sleep(0.03)
                alive += run.poll() is None
            else:
                with contextlib.suppress(subprocess.TimeoutExpired):
                    run.wait(2)
            with contextlib.suppress(OSError):
                os.killpg(run.pid, signal.SIGKILL)
            run.wait()
    print(f"{CASE}: {stops} stops, told again {dict(told)}, {alive} still running")


main()
