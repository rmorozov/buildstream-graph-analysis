"""UX-3182, the breaker's rig: a farm stops under 28 compiles that then fall back to a local one that sleeps 3 s and burns 2 s.

    python3 docs/audits/data/round-297-recc/farm/forgive.py N FARM_S COMPILES STOPS_AT [psi]

A pool of 3 and make's own slot, bga's controller and lender, a stand-in recc; the host's busy cores are the compiles that
burn. `psi`: memory pressure reads 90 all along. One line; it gives up after 90 s, since pressure lets nobody go.
"""

import contextlib
import glob
import json
import os
import pathlib
import sys
import tempfile
import time

sys.path.insert(0, os.path.abspath(__file__).rsplit("/docs/", 1)[0])
from tests import token_fault
from tests.unit.test_a_compile_on_the_farm_lends_its_token import Rig

MAKE = """
import os, subprocess, sys, time
fd, left, cmd = os.open(sys.argv[1], os.O_RDWR | os.O_NONBLOCK), int(sys.argv[2]), sys.argv[3:]
run = {}
while left or run:
    started = False
    if left:
        token, free = None, None not in run.values()
        if not free:
            try:
                token = os.read(fd, 1)
            except BlockingIOError:
                pass
        if free or token:
            run[subprocess.Popen(cmd)] = token
            left, started = left - 1, True
    for job in [job for job in run if job.poll() is not None]:
        if token := run.pop(job):
            os.write(fd, token)
    if not started:
        time.sleep(0.005)
"""
RECC = """#!{python} -SE
import os, sys, time
path = os.environ["MAKEFLAGS"].rpartition("fifo:")[2]
r, w = os.open(path, os.O_RDONLY), os.open(path, os.O_WRONLY)
os.write(w, b"+")
end = time.monotonic() + {farm_s}
while time.monotonic() < end and not os.path.exists({stopped!r}):
    time.sleep(0.02)
os.read(r, 1)
sys.exit(101 if os.path.exists({stopped!r}) else 0)
"""
CC = """#!{python} -SE
import os, time
here = {tmp!r} + "/sleep-%d" % os.getpid()
open(here, "w").close()
time.sleep(3)
os.rename(here, here.replace("sleep-", "burn-"))
time.sleep(2)
os.unlink(here.replace("sleep-", "burn-"))
"""


def main():
    farm, farm_s, compiles, stops_at = int(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4])
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="ux3182-"))
    r = Rig(tmp, token_fault.build_helper(), farm=farm, busy=0.0)
    stopped = tmp / "stopped"

    def count(what):
        return len(glob.glob(f"{tmp}/{what}-*"))

    names = {"python": sys.executable, "farm_s": farm_s, "stopped": str(stopped), "tmp": str(tmp)}
    for name, text in (("recc", RECC), ("cc", CC)):
        (tmp / "bin" / name).write_text(text.format(**names))
    (tmp / "make.py").write_text(MAKE)
    r.controller._sample_busy_cores = lambda: float(count("burn"))
    if sys.argv[5:] == ["psi"]:
        (tmp / "psi").write_text("some avg10=90.00 avg60=0.00 avg300=0.00 total=1\n")
        r.controller.psi_memory_path, r.controller.psi_memory_present = str(tmp / "psi"), True
    argv = [sys.executable, "-SE", str(tmp / "make.py"), r.pool.fifo, compiles, r.token, "lend", "--"]
    make = r.start(*argv, str(tmp / "bin" / "recc"), str(tmp / "bin" / "cc"), "-c", "x.c", RECC_FALLBACK_TO_LOCAL="1")
    began, local, burning, extra = time.monotonic(), 0, 0, 0
    while make.poll() is None and (now := time.monotonic() - began) < 90:
        if now > stops_at:
            stopped.touch()
        burn = count("burn")
        local, burning, extra = max(local, count("sleep") + burn), max(burning, burn), max(extra, r.lender.extra)
        time.sleep(0.01)
    said = {"compilers here": local, "burning": burning, "extra": extra, "let go": len(r.rows("forgiven"))}
    print(
        *sys.argv[1:], json.dumps(said | {"s": round(time.monotonic() - began, 1), "rc": make.returncode}), flush=True
    )
    with contextlib.redirect_stdout(sys.stderr):
        r.stop()


if __name__ == "__main__":
    main()
