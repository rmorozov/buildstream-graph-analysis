"""UX-1542: a make that sets its own width under an injected jobserver auth is named a pool escape.

The compiled hook runs over real makes (4.4.1 and 4.2.1, the pins staged on first use) in three sandboxes sharing one
injected pool: `sh -c -e "make -j8"`, a Makefile saying `MAKEFLAGS += -j4`, and a plain `make`. The trace's
`jsauth=` field is what names them; 4.2.1 keeps a Makefile's `-j4` in the pool (measured: 4.01 s for four
1 s jobs on one token), so it names only the argv case there.
"""

import os
import shutil
import subprocess

import pytest

from bga import findings
from tests import jobserver_peak
from tools import bst_native_build_tracer as tracer
from tools import compat_clients, nix_store_fetch

pytestmark = [
    pytest.mark.timeout(240),
    pytest.mark.skipif(shutil.which("cc") is None and shutil.which("gcc") is None, reason="no C compiler on PATH"),
]

RECIPES = "all: a b c d\na b c d:\n\t@echo $@\n"
CASES = {
    "argv.bst": ("Makefile", "{make} -j8"),
    "makefile.bst": ("GNUmakefile", "{make}"),
    "plain.bst": ("Makefile", "{make}"),
}


def _make42(monkeypatch):
    """The `make-4.2` pin staged as a compat client on first use, its shim named `make`."""
    store = nix_store_fetch.PINS["x86_64"]["paths"]["make-4.2"]["store_path"]
    monkeypatch.setitem(compat_clients.PINS, "make", (store, "bin/make"))
    return jobserver_peak.client("make")


def _hook(tmp_path):
    cc = shutil.which("cc") or shutil.which("gcc")
    hook = tmp_path / "hook.so"
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    return str(hook)


def _pool(tmp_path, style):
    """The sandbox's injected auth, as `bwrap_shim` writes it: one FIFO, `fd,fd` or `fifo:PATH`."""
    fifo = str(tmp_path / "pool")
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR)
    os.write(fd, b"+")
    return fd, (f"{fd},{fd}" if style == "fd" else f"fifo:{fifo}")


def _capture(tmp_path, make, style):
    hook, log = _hook(tmp_path), tmp_path / "plane2.log"
    fd, auth = _pool(tmp_path, style)
    for index, (element, (makefile, command)) in enumerate(CASES.items()):
        work = tmp_path / element
        work.mkdir()
        (work / "Makefile").write_text(RECIPES)
        if makefile == "GNUmakefile":
            (work / makefile).write_text("MAKEFLAGS += -j4\ninclude Makefile\n")
        env = jobserver_peak.clean_env([])
        env.update(
            MAKEFLAGS=f" --jobserver-auth={auth}",
            LD_PRELOAD=hook,
            BST_TRACE_LOG=str(log),
            BST_TRACE_ELEMENT=element,
            BST_TRACE_INVOCATION=f"inv-{index}",
        )
        cmd = ["sh", "-c", "-e", command.format(make=make)]
        subprocess.run(cmd, cwd=work, env=env, pass_fds=(fd,), check=True, capture_output=True, timeout=120)
    os.close(fd)
    return tracer.read_jobserver_escapes(str(log))


def _widths(escapes):
    return {element: [row["width"] for row in rows] for element, rows in escapes.items()}


@pytest.mark.parametrize("style", ["fd", "fifo"])
def test_make_4_4_names_width_8_and_unknown_and_not_the_plain_make(tmp_path, style):
    escapes = _capture(tmp_path, jobserver_peak.client("make"), style)
    assert _widths(escapes) == {"argv.bst": [8], "makefile.bst": [None]}
    for rows in escapes.values():
        assert rows[0]["parent"]["cmd"].startswith("sh -c -e"), rows[0]
        assert rows[0]["descendants"] == 4 and rows[0]["descendant_cpu_us"] is not None, rows[0]


def test_make_4_2_names_the_argv_width_and_keeps_its_makefile_in_the_pool(tmp_path, monkeypatch):
    escapes = _capture(tmp_path, _make42(monkeypatch), "fd")
    assert _widths(escapes) == {"argv.bst": [8]}


def test_the_finding_names_each_element_its_width_and_its_parent(tmp_path):
    escapes = _capture(tmp_path, jobserver_peak.client("make"), "fd")
    [found] = findings._pool_escape_finding({"jobserver_escapes": escapes})
    assert found["id"] == "pool-escape" and found["elements"] == ["argv.bst", "makefile.bst"]
    argv, makefile = found["detail"]
    assert "(width 8)" in argv and "(width unknown)" in makefile, found["detail"]
    assert "parent `sh -c -e" in argv and "4 descendants" in makefile, found["detail"]
