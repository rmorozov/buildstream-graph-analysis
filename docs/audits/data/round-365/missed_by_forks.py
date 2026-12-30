"""UX-4463, UX-4540: what the hook misses of loops and of a real `./configure`, against the kernel's count from outside.

    missed_by_forks.py HOOK.so [AUTOTOOLS_SOURCE]      a folder with `configure`, copied to a temporary one
"""

import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from tools import bst_native_build_tracer as tracer

LOOPS = {
    "a pipe to sed, 2,000 times": "i=0; while [ $i -lt 2000 ]; do x=$(echo a | sed s/a/b/); i=$((i+1)); done",
    "a subshell alone, 5,000 times": "i=0; while [ $i -lt 5000 ]; do x=$(echo a); i=$((i+1)); done",
}
ENDS = re.compile(r"^END .* utime=(\S+) stime=(\S+) (.*) cmd=", re.M)


def run(hook, log, command, cwd=None):
    env = {**os.environ, "FORCE_UNSAFE_CONFIGURE": "1", "LD_PRELOAD": str(Path(hook).resolve()), "BST_TRACE_LOG": str(log)}
    env.update(BST_TRACE_ELEMENT="components/e.bst", BST_TRACE_INVOCATION="7")
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    subprocess.run(command, env=env, cwd=cwd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    return after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime


def said(name, kernel, log):
    own = forks = 0.0
    for user, system, rest in ENDS.findall(log.read_text()):
        if "src=fork" in rest:
            forks += float(user) + float(system)
        else:
            own += float(user) + float(system)
    print(f"{name:42s} kernel {kernel:6.2f} s   own {own:6.2f}   forks {forks:5.2f}   missed {1 - (own + forks) / kernel:4.0%}")


def main():
    hook, *source = sys.argv[1:]
    with tempfile.TemporaryDirectory() as scratch:
        for shell in ("bash", "dash"):
            for name, loop in LOOPS.items():
                log = Path(scratch, "t.log")
                log.write_text("")
                said(f"{shell}, {name}", run(hook, log, [shell, "-c", loop]), log)
        if source:
            tree, log = Path(scratch, "tree"), Path(scratch, "c.log")
            shutil.copytree(source[0], tree, symlinks=True)
            took = [run(hook, log, ["sh", "-c", f"{step}; true"], tree) for step in ("./configure -q", "make -s")]
            said("./configure, then make", sum(took), log)
            phase = tracer.load_and_summarize(str(log))["configure_phase"]["per_element"]["components/e.bst"]
            print(f"configure's share: {took[0] / sum(took):.1%} by the kernel, {phase['configure_share']:.1%} in the report")


main()
