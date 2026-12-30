"""stop_a_build.py TREE OUT HOW: a real `bst` build under one shared build root, captured by TREE's bga, in which four elements finish and
two are still running when it is stopped (UX-4467, UX-4469). HOW: int, term, kill; fail-int adds an element that fails first; with
fail-terminate `--on-error terminate` does the stopping. Needs bwrap, dash and, in BST_BIN_DIR, BuildStream 2. About 10 s.

`kill` ends `bst` itself, found below the capture's own process."""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import time

TREE, OUT, HOW = sys.argv[1], pathlib.Path(sys.argv[2]).resolve(), sys.argv[3]
BST = os.environ.get("BST_BIN_DIR", "/usr/local/bin")
OUT.mkdir(parents=True)  # a new folder: nothing is overwritten
root = OUT / "proj"
elements, tools = root / "elements", root / "files" / "bin"
elements.mkdir(parents=True)
tools.mkdir(parents=True)
for name, source in [("sh", "dash"), *((n, n) for n in ("sleep", "false", "cat", "mkdir", "rm", "chmod"))]:
    source = shutil.which(source)
    shutil.copy(source, tools / name)
    listed = subprocess.run(["ldd", source], capture_output=True, text=True).stdout
    for library in re.findall(r"(/\S+) \(0x", listed):  # dynamic programs: the hook is loaded into no other
        (root / "files" / library[1:]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(library, root / "files" / library[1:])
conf = "name: stops\nmin-version: 2.0\nelement-path: elements\nvariables:\n  build-root: /buildstream-build\n"
(root / "project.conf").write_text(conf)
(elements / "base.bst").write_text("kind: import\nsources:\n- kind: local\n  path: files\n")


def element(name, command):
    text = f"kind: manual\nbuild-depends: [base.bst]\nconfig:\n  build-commands:\n  - |\n    {command}\n"
    (elements / f"{name}.bst").write_text(text)
    return f"{name}.bst"


asked = [element("long", "echo long; sleep 60"), element("long2", "echo long2; sleep 2; sleep 61")]
asked += [element(f"q{n}", f"echo q{n}; sleep 1; echo done{n}") for n in range(1, 5)]
if "fail" in HOW:
    asked.append(element("bad", "echo bad; sleep 1; false"))
env = {**os.environ, "PATH": f"{BST}:{os.environ['PATH']}", "HOME": str(OUT), "XDG_CACHE_HOME": str(OUT / "cache")}
env |= {"PYTHONPATH": TREE, "BGA_NO_PROGRESS": "1"}
bst = ["bst", "--no-colors", "--no-interactive", "--builders", "3"]
bst += ["--on-error", "terminate" if "terminate" in HOW else "continue", "build", *asked]
capture = [sys.executable, "-m", "tools.bst_native_build_tracer", "run", "--wrapped-log", str(OUT / "log")]
capture += ["--raw-log", str(OUT / "trace.log"), str(root), str(OUT / "plane2.json"), "--", *bst]
with open(OUT / "out", "w") as out:
    running = subprocess.Popen(
        capture, cwd=TREE, env=env, stdout=out, stderr=out, stdin=subprocess.DEVNULL, start_new_session=True
    )


def finished():
    lines = (OUT / "log").read_text(errors="replace").splitlines() if (OUT / "log").exists() else []
    return sum("SUCCESS" in line and "aching" in line and "build:q" in line for line in lines)


def ended_by_force():
    """SIGKILL to the `bst` that the capture started, by its pid."""
    below, found = [running.pid], []
    while below:
        pid = below.pop()
        for task in pathlib.Path(f"/proc/{pid}/task").glob("*/children"):
            below += [int(child) for child in task.read_text().split()]
        words = pathlib.Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        if pid != running.pid and any(word.endswith(b"/bst") for word in words[:2]):
            found.append(pid)
    for pid in found:
        os.kill(pid, 9)


began = time.time()
while time.time() - began < 100 and running.poll() is None and finished() < 4:
    time.sleep(0.2)
time.sleep(1)
if running.poll() is None and "terminate" not in HOW:
    if "kill" in HOW:
        ended_by_force()
    else:
        running.send_signal(15 if "term" in HOW else 2)
print(HOW, "exit", running.wait(120), f"{time.time() - began:.0f} s")
report = json.loads((OUT / "plane2.json").read_text())
print("by_element", report["by_element"])
print({key: value for key, value in (report.get("invocation_correlation") or {}).items() if key != "resolved"})
