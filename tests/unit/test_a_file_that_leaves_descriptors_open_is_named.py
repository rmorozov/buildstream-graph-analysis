"""UX-4604: a test file's open files go when it ends, and one that leaves more than ten in a worker is a red that names it.

Each cell is a real pytest over a generated file with this tree's `tests/descriptors.py`; its last test, in a second
file, reads what the first one left.
"""

import os
import pathlib
import subprocess
import sys

import pytest

TESTS = pathlib.Path(__file__).resolve().parents[1]
FIRST = """
import os, threading, pytest
KEPT, GO = [], threading.Event()
@pytest.fixture(scope="module", autouse=True)
def start():
    os.environ["BEFORE"] = str(len(os.listdir("/proc/self/fd")))
    {worker}
{mark}
def test_it(tmp_path):
    {body}
"""
SECOND = """
import os
def test_what_is_left():
    print("LEFT", len(os.listdir("/proc/self/fd")) - int(os.environ["BEFORE"]))
"""
PIPES = "KEPT.extend(os.pipe() for _ in range({}))"
FIFOS = """for n in range(20):
        os.mkfifo(tmp_path / str(n)); KEPT.append(os.open(tmp_path / str(n), os.O_RDWR))"""
PARKED = f"{FIFOS}\n    threading.Thread(target=GO.wait, daemon=True).start()"
HARNESS = f"{FIFOS}\n    one = threading.Thread(target=GO.wait, daemon=True); one.harness = 1; one.start()"
AGAIN = f"""{FIFOS}
def test_it_again(tmp_path):
    for fd in KEPT:
        os.close(fd)
    {FIFOS}
    threading.Thread(target=GO.wait, daemon=True).start()"""
TAKEN = f"""{FIFOS}
def test_it_again():
    for fd in KEPT:
        os.close(fd)
    KEPT[:] = [os.open(os.devnull, os.O_RDWR) for _ in range(8)]"""
LET_GO = '@pytest.mark.usefixtures("pipes_let_go")'
CELLS = {
    "ten": (PIPES.format(5), "", "pass", 10, None),
    "twelve": (PIPES.format(6), "", "pass", 12, "test_first.py leaves 12 files open"),
    "twelve let go": (PIPES.format(6), LET_GO, "pass", 0, None),
    "its own FIFOs": (FIFOS, "", "pass", 0, None),
    "FIFOs a thread may read": (PARKED, "", "pass", 20, "test_first.py leaves 20 files open"),
    "FIFOs of a harness": (HARNESS, "", "pass", 0, None),
    "numbers taken again under a thread": (AGAIN, "", "pass", 20, "test_first.py leaves 20 files open"),
    "a /dev/null of a test's own": (TAKEN, "", "pass", 8, None),
    "a full worker": (
        PIPES.format(2),
        "",
        "import descriptors; descriptors.MOST_A_WORKER = 3",
        4,
        "most were left by [('test_first.py', 4)",
    ),
}


@pytest.mark.parametrize("cell", CELLS)
def test_the_file_that_leaves_too_much_is_named(tmp_path, cell):
    body, mark, worker, left, says = CELLS[cell]
    (tmp_path / "test_first.py").write_text(FIRST.format(body=body, mark=mark, worker=worker))
    (tmp_path / "test_second.py").write_text(SECOND)
    argv = [sys.executable, "-m", "pytest", "-p", "descriptors", "-p", "no:cacheprovider", "-s", "-q", "--rootdir", "."]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")} | {"PYTHONPATH": str(TESTS)}
    done = subprocess.run([*argv, "."], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=120)
    assert f"LEFT {left}\n" in done.stdout, done.stdout
    assert (done.returncode == 0) == (says is None) and (says is None or says in done.stdout), done.stdout
