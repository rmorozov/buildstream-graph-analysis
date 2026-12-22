"""`UX-2060`: a SIGKILLed make 4.4 leaves `GMfifo<pid>`, and a later make with that pid stops on it.
Two probe modules under `tests/conftest.py`, each killing a real make: no fifo in the shared TMPDIR, one dir each."""

import os
import pathlib
import subprocess
import sys

import jobserver_peak

TESTS = pathlib.Path(__file__).resolve().parents[1]

PROBE = """
import os, pathlib, subprocess

def test_a_killed_make(tmp_path):
    (tmp_path / "Makefile").write_text("all:\\n\\t@kill -9 $$PPID\\n")
    done = subprocess.run([os.environ["PROBE_MAKE"], "-C", str(tmp_path), "-j2"], capture_output=True, timeout=60)
    assert done.returncode == -9, done
    pathlib.Path(os.environ["PROBE_OUT"], __name__).write_text(os.environ.get("MAKE_TMPDIR", ""))
"""


def test_two_modules_killed_makes_leave_their_fifos_apart(tmp_path):
    shared, out = tmp_path / "shared", tmp_path / "out"
    shared.mkdir()
    out.mkdir()
    probes = [tmp_path / f"test_probe_{name}.py" for name in "ab"]
    for probe in probes:
        probe.write_text(PROBE)
    env = {**os.environ, "TMPDIR": str(shared), "PYTHONPATH": os.pathsep.join([str(TESTS), str(TESTS.parent)])}
    env.pop("MAKE_TMPDIR", None)
    env.update(PROBE_OUT=str(out), PROBE_MAKE=jobserver_peak.client("make"))
    argv = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-p", "no:xdist", "-p", "conftest", "-q"]
    argv += ["-c", os.devnull, "--rootdir", str(tmp_path), "--basetemp", str(tmp_path / "base"), *map(str, probes)]
    done = subprocess.run(argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=240)
    assert done.returncode == 0 and "2 passed" in done.stdout, done.stdout[-2000:] + done.stderr[-2000:]
    assert list(shared.glob("GMfifo*")) == [], "a killed make left its fifo in the TMPDIR every module's make reads"
    dirs = [pathlib.Path((out / probe.stem).read_text()) for probe in probes]
    assert dirs[0] != dirs[1], f"two modules' makes share one MAKE_TMPDIR: {dirs[0]}"
    assert [len(list(d.glob("GMfifo*"))) for d in dirs] == [1, 1], "the killed make's fifo is not in its module's dir"
