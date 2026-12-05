"""UX-1740: a process that leaves by `_exit` or `_Exit` writes its last opens window; a vfork child writes none of its
parent's."""

import ctypes
import os
import re
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

PROGRAM_C = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
static void o(const char *p) { int fd = open(p, O_RDONLY); if (fd >= 0) close(fd); }
int main(int argc, char **argv) {
    (void)argc;
    o("r1");
    if (!strcmp(argv[1], "vfork")) { /* its child opens c1 and leaves by _exit, its window the parent's */
        pid_t v = vfork();
        if (v == 0) { o("c1"); _exit(0); }
        printf("child=%d\n", (int)v);
        fflush(stdout);
        waitpid(v, NULL, 0);
        o("r2");
        return 0;
    }
    pid_t f = fork(); /* a fork child opens c1 c2, then leaves as asked */
    if (f == 0) { o("c1"); o("c2"); if (!strcmp(argv[1], "Exit")) _Exit(0); _exit(0); }
    waitpid(f, NULL, 0);
    o("r2");
    if (!strcmp(argv[1], "Exit")) _Exit(0);
    _exit(0);
}
"""


def _kcmp_answers():
    """Whether this host's kcmp works: without it the pid-only build folds a fork child, which then owns no window."""
    number = {"x86_64": 312, "aarch64": 272}.get(os.uname().machine)
    libc = ctypes.CDLL(None, use_errno=True)
    return number is not None and libc.syscall(number, os.getpid(), os.getpid(), 1, 0, 0) == 0


KCMP = _kcmp_answers()
#: The pid-only build where it tells a fork child apart.
BUILDS = {"page": [], **({"pid-only": ["-DHOOK_PID_ONLY"]} if KCMP else {})}


@pytest.fixture(scope="module", params=list(BUILDS))
def built(request, tmp_path_factory):
    where = tmp_path_factory.mktemp("exit")
    hook = where / "hook.so"
    subprocess.run(
        [CC, "-shared", "-fPIC", "-O2", *BUILDS[request.param], "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True
    )
    (where / "program.c").write_text(PROGRAM_C)
    subprocess.run([CC, "-O2", "-o", str(where / "program"), str(where / "program.c")], check=True)
    return str(hook), str(where / "program")


def _run(built, mode, cwd):
    hook, program = built
    for name in ("r1", "r2", "c1", "c2"):
        (cwd / name).write_text("")
    log = cwd / "trace.log"
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    env.pop("BST_TRACE_OPENS_SEEN", None)
    run = subprocess.run([program, mode], env=env, cwd=cwd, check=True, capture_output=True, text=True)
    return run.stdout, {
        **tracer.parse_open_records(log.read_text())["f.bst"],
        "records": log.read_text().count("OPENS "),
    }


@pytest.mark.parametrize("mode", ["exit", "Exit"])
def test_a_process_and_its_fork_child_leaving_by_exit_write_their_windows(built, tmp_path, mode):
    """r1 r2 in the parent's window, c1 c2 in its fork child's: four relative opens, each written."""
    _out, opens = _run(built, mode, tmp_path)
    assert opens["relative"] == 4, opens["relative_by_pid"]


def test_a_vfork_child_leaving_by_exit_writes_none_of_its_parents_window(built, tmp_path):
    out, opens = _run(built, "vfork", tmp_path)
    child = re.search(r"child=(\d+)", out).group(1)
    """Its c1 counts in its parent's window, which the parent alone writes, once, at its exit."""
    assert child not in opens["relative_by_pid"] and (opens["relative"], opens["records"]) == (3, 1), opens
