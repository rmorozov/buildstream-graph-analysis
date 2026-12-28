"""How often `Starting` misses a dash step that runs its program 0 to 0.6 ms before the look, as the kernel's exec goes on.

look_during_an_exec.py TREE SECONDS
"""

import os
import pathlib
import signal
import subprocess
import sys
import tempfile
import time

TREE, SECONDS = sys.argv[1], float(sys.argv[2])
sys.path.insert(0, TREE)
from tools import stop_looks

STEP = "( trap 'exec sleep 60' INT; : > $1.up; while :; do :; done )"
BODY = f"trap : INT; while [ ! -e $1 ]; do :; done; {STEP}; :"
stop_looks.SEND_S, stop_looks.EXEC_S = 99, 1
killpg, runs, missed, end = os.killpg, 0, 0, time.monotonic() + SECONDS
while time.monotonic() < end:
    with tempfile.TemporaryDirectory() as home:
        go = pathlib.Path(home, "go")
        script = subprocess.Popen(["dash", "-c", BODY, "dash", str(go)], start_new_session=True)
        starting = stop_looks.Starting(script.pid)

        def send(*to, go=go, pause=runs % 60 * 1e-5):
            go.touch()
            while not os.path.exists(f"{go}.up"):
                pass
            killpg(*to)
            until = time.perf_counter() + pause
            while time.perf_counter() < until:
                pass

        os.killpg = send
        starting.sent(signal.SIGINT)
        os.killpg = killpg
        runs, missed = runs + 1, missed + (len(list(starting.lost())) != 1)
        killpg(script.pid, signal.SIGKILL)
        script.wait()
print(f"{runs} steps, {missed} missed")
