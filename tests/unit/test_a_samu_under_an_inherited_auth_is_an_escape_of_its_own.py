"""UX-1549: samurai has no jobserver client, so under an inherited auth it is an escape row of its own.

Canary: `meson compile` (1.12.1) on a samurai 1.3 backend as the one recipe of a plain make 4.4.1 under the hook,
one injected FIFO pool: the make keeps the pool, samu runs its own width, and the reader names samu alone, reason
`no jobserver client`, width unknown (no `-j`), `width_used` the meter's most tools at once. Synthetic folds hold
an argv width, `samurai`, a samu inside another escape (that escape's row alone), a root handed no auth and a
`samu --version` (no child: no escape).
"""

import os
import shutil
import subprocess

import pytest

from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools.native_trace import pool_escapes

pytestmark = [
    pytest.mark.timeout(240),
    pytest.mark.skipif(shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH"),
]

MESON = (
    "project('p', [])\nforeach i : range(8)\n"
    "  custom_target('o@0@'.format(i), output: 'o@0@'.format(i), command: ['tool', '@OUTPUT@'],\n"
    "    build_by_default: true)\nendforeach\n"
)


def test_a_samu_under_a_plain_make_is_the_one_escape(tmp_path):
    bin_dir, src, work, log = tmp_path / "bin", tmp_path / "src", tmp_path / "work", tmp_path / "tools.log"
    jobserver_peak.fake_tool(bin_dir, "tool", log, sleep=0.6)
    src.mkdir()
    work.mkdir()
    (src / "meson.build").write_text(MESON)
    meson, samu = jobserver_peak.client("meson"), jobserver_peak.client("samu")
    env = {**jobserver_peak.clean_env([bin_dir, os.path.dirname(jobserver_peak.client("make"))]), "NINJA": samu}
    done = subprocess.run([meson, "setup", str(work / "build"), str(src)], env=env, capture_output=True, text=True)
    assert done.returncode == 0 and "Found samurai" in done.stdout, done.stdout + done.stderr
    (work / "Makefile").write_text(f"all:\n\t+{meson} compile -C build\n")
    cc = shutil.which("cc") or shutil.which("gcc")
    hook = tmp_path / "hook.so"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    fifo = str(tmp_path / "pool")
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR)
    os.write(fd, b"+")
    env.update(LD_PRELOAD=str(hook), BST_TRACE_LOG=str(tmp_path / "plane2.log"), BST_TRACE_ELEMENT="e.bst")
    env["MAKEFLAGS"] = f" --jobserver-auth=fifo:{fifo}"
    subprocess.run(["sh", "-c", "make"], cwd=work, env=env, check=True, capture_output=True, timeout=120)
    os.close(fd)
    tools = jobserver_peak.peak(log)[0]
    [row] = tracer.read_jobserver_escapes(str(tmp_path / "plane2.log"))["e.bst"]  # not meson's `samu --version`
    assert os.path.basename(row["cmd"].split()[0]) == "samu" and row["reason"] == pool_escapes.NO_CLIENT, row
    assert row["width"] is None and row["foreign_auths"] == [] and row["descendants"] >= 8, row
    assert tools > 1 and row["width_used"] == tools, (row["width_used"], tools)


def _rows(rows, root_auth="5,5@9:100"):
    """`(pid, ppid, cmd, jsauth)` per process, each 1 s from START; the root `sh -c make` (pid 2) handed `root_auth`."""
    fold = pool_escapes.Fold()
    for pid, ppid, cmd, auth in [(2, 1, "sh -c make", root_auth), *rows]:
        fold.start("inv", ("e.bst", pid, ppid, 0.1 * pid, cmd, auth))
    for pid, *_ in rows:
        fold.end("inv", pid, 0.1 * pid + 1.0, 1000)
    return [(row["cmd"], row["reason"], row["width"]) for row in fold.escapes().get("e.bst", [])]


POOL, OWN = "5,5@9:100", "fifo:/g@9:7"
SAMU = [(3, 2, "make", POOL), (4, 3, "/bin/sh -c samu -C build", POOL)]


@pytest.mark.parametrize(("cmd", "found"), [("samu -C b", None), ("/nix/bin/samurai -j 3", 3), ("ninja", "none")])
def test_a_client_less_driver_is_named_with_its_argv_width(cmd, found):
    rows = _rows([*SAMU, (5, 4, cmd, POOL), *[(10 + i, 5, "cc", POOL) for i in range(4)]])
    assert rows == ([] if found == "none" else [(cmd, pool_escapes.NO_CLIENT, found)]), rows


def test_a_samu_inside_another_escape_is_that_escapes_row():
    rows = _rows([(3, 2, "make -j8", POOL), (4, 3, "/bin/sh -c samu", OWN), (5, 4, "samu", OWN), (6, 5, "cc", OWN)])
    assert rows == [("make -j8", pool_escapes.OWN_POOL, 8)], rows


def test_a_samu_under_a_root_handed_no_auth_or_that_ran_nothing_is_no_escape():
    assert _rows([(3, 2, "make", None), (4, 3, "samu", None), (5, 4, "cc", None)], root_auth=None) == []
    assert _rows([(3, 2, "make", POOL), (4, 3, "samu --version", POOL)]) == []


def test_a_client_less_driver_reads_as_no_make_in_the_finding():
    """Its finding names a build driver with no jobserver client running its own width, never a make of its own."""
    from bga import findings

    fold = pool_escapes.Fold()
    procs = [(2, 1, "sh -c make", POOL), *SAMU, (5, 4, "samu -C b", POOL), (6, 5, "cc", POOL), (7, 5, "cc", POOL)]
    for pid, ppid, cmd, auth in procs:
        fold.start("inv", ("e.bst", pid, ppid, 0.1 * pid, cmd, auth))
    for pid, *_ in procs[1:]:
        fold.end("inv", pid, 0.1 * pid + 1.0, 1000)
    [found] = findings._pool_escape_finding({"jobserver_escapes": fold.escapes()})
    said = " ".join([found["title"], *found["detail"], found["step"]["text"]])
    assert "a make of" not in said and "its make joins" not in said, said
    assert "build driver with no jobserver client running its own width" in found["title"], found["title"]
    assert "no jobserver client running its own width" in found["detail"][0] and "ninja 1.13" in said, said
