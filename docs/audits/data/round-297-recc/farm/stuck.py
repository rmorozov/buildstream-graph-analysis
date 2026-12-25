"""UX-3182, the breaker's second and third passes: what a killed make leaves the others, and tools that keep their tokens.

    [TREE=DIR] [LIMIT=600] python3 docs/audits/data/round-297-recc/farm/stuck.py ARM...

A pool of 3, bga's controller and lender (TREE's, or this tree's), real make and ninja, a stand-in recc that works 0.1 s here
and then waits for the farm. One line an arm.

arms: makes, makes-off   two makes of 150 compiles, one KILLed at 1.2 s (`-off`: nothing is lent); then a third of 60
      clients            two makes, and 12 lending clients of one of them KILLed: what they lent lives on in the other
      hold, hold-off     2 of 3 tokens are held elsewhere while a make with the third is KILLed, and come back
      make-psi           two makes, one KILLed, memory pressure at 30 from then on
      ninjaK...          K ninjas under `bga-token run`, 20, 17, 14, 14 ... compiles; -psi: the same pressure all along;
                         -burn: three burners all along, and the controller's own reading of the host; -one: a pool of
                         2 on 2 cores, one burner; -off
"""

import contextlib
import glob
import json
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.environ.get("TREE") or os.path.abspath(__file__).rsplit("/docs/", 1)[0])
from tests import token_fault
from tests.unit import test_a_compile_on_the_farm_lends_its_token as rig
from tests.unit.test_a_compile_on_the_farm_lends_its_token import Rig, until

RECC = """#!{python} -SE
import os, time
here = {tmp!r} + "/here-%d" % os.getpid()
open(here, "w").close()
time.sleep(0.1)
os.unlink(here)
lends = os.environ.get("RECC_USE_JOBSERVER")
if lends:
    path = os.environ["MAKEFLAGS"].rpartition("fifo:")[2]
    r, w = os.open(path, os.O_RDONLY), os.open(path, os.O_WRONLY)
    os.write(w, b"+")
time.sleep(float(os.environ["FARM_S"]))
if lends:
    os.read(r, 1)
with open({tmp!r} + "/done", "a") as done:
    done.write("x")
"""


class Yard:
    def __init__(self, lends, width=4):
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="ux3182-"))
        self.width, spec = width, rig.PoolSpec
        rig.PoolSpec = lambda _width, scratch, **more: spec(width, scratch, **(more | {"capacity": width}))
        self.r = Rig(self.tmp, token_fault.build_helper(), busy=0.0)
        rig.PoolSpec = spec
        (self.tmp / "bin" / "recc").write_text(RECC.format(python=sys.executable, tmp=str(self.tmp)))
        self.fd, self.lends, self.peak = os.open(self.r.pool.fifo, os.O_RDWR), lends, 0
        self.env = {"FARM_S": "0.5"} | ({} if lends else {"BGA_LEND": None})
        self.line = f"{self.r.token} lend -- {self.tmp}/bin/recc {self.tmp}/bin/cc -c"

    def make(self, name, compiles):
        names = " ".join(f"o{k}" for k in range(compiles))
        (self.tmp / name).write_text(f"all: {names}\n{names}:\n\t@{self.line} $@\n")
        env = self.r.env(**self.env, MAKEFLAGS=f" -j --jobserver-auth={self.fd},{self.fd}")
        argv = ["make", "-f", name]
        return subprocess.Popen(argv, env=env, cwd=self.tmp, pass_fds=[self.fd], start_new_session=True)

    def ninja(self, name, compiles):
        (self.tmp / name).mkdir()
        rules = "".join(f"build o{k}: c\n" for k in range(compiles))
        (self.tmp / name / "build.ninja").write_text(f"rule c\n command = {self.line} $out\n{rules}")
        argv = [self.r.token, "run", "--tool", "ninja", "--cap", str(self.width), "--budget-ms", "2000"]
        argv += ["--", "ninja", f"-j{self.width}"]
        argv += ["-C", str(self.tmp / name)]
        return subprocess.Popen(argv, env=self.r.env(**self.env), stdout=subprocess.DEVNULL, start_new_session=True)

    def pressure(self):
        (self.tmp / "psi").write_text("some avg10=30.00 avg60=0.00 avg300=0.00 total=1\n")
        self.r.controller.psi_memory_path, self.r.controller.psi_memory_present = str(self.tmp / "psi"), True

    def wait(self, *tools, limit=float(os.environ.get("LIMIT", 600))):
        """Seconds until all have ended, None past `limit`; `peak` is the most compiles here meanwhile."""
        began, self.peak = time.monotonic(), 0
        while any(tool.poll() is None for tool in tools):
            if time.monotonic() - began > limit:
                return None
            self.peak = max(self.peak, len(glob.glob(f"{self.tmp}/here-*")))
            time.sleep(0.004)
        return round(time.monotonic() - began, 1)

    def books(self):
        return {"vault": self.r.unread(), "pool": self.r.controller.pool, **self.r.lender.counts()}


def end(tool):
    with contextlib.suppress(ProcessLookupError):
        os.killpg(tool.pid, signal.SIGKILL)
    tool.wait()


def run(arm, yard):
    r, said = yard.r, {}
    if arm.startswith("makes") or arm == "clients":
        kept = yard.make("kept", 150)
        time.sleep(0.3)
        other = yard.make("other", 150)
        time.sleep(1.2)
        if arm == "clients":
            asked = subprocess.run(["pgrep", "-P", str(other.pid)], capture_output=True, text=True).stdout.split()
            for pid in asked[:12]:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(int(pid), signal.SIGKILL)
            said["ended"] = len(asked[:12])
        else:
            end(other)
        said["kept s"], said["compiles here"] = yard.wait(kept, other), yard.peak
        time.sleep(2)
        said["then"] = yard.books()
        said["a make of 60 after it, s"] = yard.wait(yard.make("late", 60))
    elif arm.startswith("hold"):
        r.take(2)
        other = yard.make("other", 40)
        time.sleep(0.6)
        end(other)
        time.sleep(3)
        r.give(2)
        time.sleep(4)
        said["then"] = yard.books()
    elif arm.startswith("ninja"):
        tools, how = [], arm.split("-")
        if "psi" in how:
            yard.pressure()
        if "burn" in how or "one" in how:
            del r.controller._sample_busy_cores  # its own again
        for k in range(int(how[0][5:])):
            tools.append(yard.ninja(f"n{k}", max(14, 20 - 3 * k)))
            time.sleep(0.4)
        said["s"], said["compiles here"], said["then"] = yard.wait(*tools), yard.peak, yard.books()
        for tool in tools:
            end(tool)
    else:
        other = yard.make("other", 60)
        until(lambda: len(r.rows("lent")) >= 4)
        kept = yard.make("kept", 60)
        time.sleep(0.5)
        end(other)
        yard.pressure()
        said["s"], said["compiles here"], said["then"] = yard.wait(kept), yard.peak, yard.books()
    said["let go"] = len(r.rows("forgiven"))
    return said


def main():
    for arm in sys.argv[1:]:
        cores = os.sched_getaffinity(0)
        if "-one" in arm:
            os.sched_setaffinity(0, sorted(cores)[:2])
        burners = 1 if "-one" in arm else 3 if "-burn" in arm else 0
        burn = [subprocess.Popen([sys.executable, "-c", "while 1: pass"]) for _ in range(burners)]
        yard = Yard(not arm.endswith("-off"), 2 if "-one" in arm else 4)
        print(arm, json.dumps(run(arm, yard)), flush=True)
        yard.r.stop()
        for one in burn:
            one.kill()
            one.wait()
        os.sched_setaffinity(0, cores)
        shutil.rmtree(yard.tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
