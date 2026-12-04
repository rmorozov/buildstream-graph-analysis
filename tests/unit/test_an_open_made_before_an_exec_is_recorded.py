"""UX-1550: the hook writes a process's opens before each exec of the family, not only at exit.

A wrapper that opens the jobserver fifo and execs a clang canary records the open. Each call first fails on a
missing path, keeping its errno and writing nothing twice, then reaches the canary with its argv and envp intact;
the reader adds a pid's per-image totals. A vfork child, which shares its parent's arena, writes nothing of it.
"""

import os
import re
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
FAMILY = ("execve", "execv", "execvp", "execvpe", "execl", "execlp", "execle", "fexecve", "execveat")
#: The calls that take an envp: the wrapper hands them its environment with `BGA_CANARY=envp`.
ENVP = {"execve", "execvpe", "execle", "fexecve", "execveat"}
WRAPPER_C = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
int main(int argc, char **argv) {
    const char *mode = argv[1], *canary = argv[3], *gone = "/nonexistent/bga-canary";
    char *envp[256];
    int k = 0;
    for (char **e = environ; *e && k < 254; e++)
        if (strncmp(*e, "BGA_CANARY=", 11))
            envp[k++] = *e;
    envp[k++] = "BGA_CANARY=envp";
    envp[k] = NULL;
    printf("pid=%d\n", (int)getpid());
    fflush(stdout);
    close(open(argv[2], O_RDONLY | O_NONBLOCK));
    close(open("wrapper-rel", O_RDONLY));
    if (!strcmp(mode, "vfork") && argc > 4) {
        pid_t child = vfork();
        if (child == 0) {
            execl(canary, canary, (char *)NULL);
            _exit(127);
        }
        waitpid(child, NULL, 0);
        close(open(argv[4], O_RDONLY));
        return 0;
    }
    for (int pass = 0; pass < 2; pass++) {
        const char *path = pass ? canary : gone;
        char *args[] = {(char *)path, "one", "two words", NULL};
        errno = 0;
        if (!strcmp(mode, "execve")) execve(path, args, envp);
        if (!strcmp(mode, "execv")) execv(path, args);
        if (!strcmp(mode, "execvp")) execvp(path, args);
        if (!strcmp(mode, "execvpe")) execvpe(path, args, envp);
        if (!strcmp(mode, "execl")) execl(path, path, "one", "two words", (char *)NULL);
        if (!strcmp(mode, "execlp")) execlp(path, path, "one", "two words", (char *)NULL);
        if (!strcmp(mode, "execle")) execle(path, path, "one", "two words", (char *)NULL, envp);
        if (!strcmp(mode, "fexecve")) fexecve(pass ? open(path, O_RDONLY | O_CLOEXEC) : -1, args, envp);
        if (!strcmp(mode, "execveat")) execveat(AT_FDCWD, path, args, envp, 0);
        printf("errno=%d\n", errno);
        fflush(stdout);
    }
    return 127;
}
"""
CANARY_C = r"""
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int argc, char **argv) {
    close(open("canary-rel", O_RDONLY));
    for (int i = 1; i < argc; i++)
        printf("%s|", argv[i]);
    const char *e = getenv("BGA_CANARY");
    printf("\nenv=%s\n", e ? e : "-");
    return 0;
}
"""
HEADER = re.compile(r"^OPENS pid=(\d+) .*? unique=(\d+) .*? part=(\d+)")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("exec")
    hook, wrapper, canary = where / "hook.so", where / "wrapper", where / "clang"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    for name, source in (("wrapper", WRAPPER_C), ("clang", CANARY_C)):
        (where / f"{name}.c").write_text(source)
        subprocess.run([CC, "-O2", "-o", str(where / name), str(where / f"{name}.c")], check=True)
    return str(hook), str(wrapper), str(canary)


def _traced(hook, log, argv):
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="w.bst")
    env.pop("BST_TRACE_OPENS_SEEN", None)
    env["BGA_CANARY"] = "environ"
    for name in ("wrapper-rel", "canary-rel"):
        (log.parent / name).write_text("")
    return subprocess.run(argv, env=env, check=True, capture_output=True, text=True, cwd=log.parent).stdout


def _blocks(log):
    """`[(pid, part, {path})]`, one per OPENS record, in the order written."""
    lines, out = log.read_text().splitlines(), []
    for at, line in enumerate(lines):
        match = HEADER.match(line)
        if match:
            pid, unique, part = (int(g) for g in match.groups())
            out.append((pid, part, set(lines[at + 1 : at + 1 + unique])))
    return out


def test_a_shell_wrapper_that_opens_the_fifo_then_execs_records_the_open(built, tmp_path):
    hook, _wrapper, canary = built
    fifo, log = tmp_path / "jobserver.fifo", tmp_path / "trace.log"
    os.mkfifo(fifo)
    _traced(hook, log, ["/bin/sh", "-c", f'exec 3<>"{fifo}"; exec "{canary}" -c x.c'])

    assert str(fifo) in tracer.parse_open_records(log.read_text())["w.bst"]["paths"]


@pytest.mark.parametrize("call", FAMILY)
def test_each_exec_of_the_family_writes_the_opens_before_it(built, tmp_path, call):
    hook, wrapper, canary = built
    fifo, log = tmp_path / "jobserver.fifo", tmp_path / "trace.log"
    os.mkfifo(fifo)
    out = _traced(hook, log, [wrapper, call, str(fifo), canary])

    pid, errno = re.fullmatch(r"pid=(\d+)\nerrno=(\d+)\none\|two words\|\nenv=(?:envp|environ)\n", out).groups()
    assert int(errno) != 0, "the failed exec's errno was lost"
    assert out.endswith(f"env={'envp' if call in ENVP else 'environ'}\n"), out
    opens = tracer.parse_open_records(log.read_text())["w.bst"]
    assert str(fifo) in opens["paths"]
    assert sum(str(fifo) in paths for _pid, _part, paths in _blocks(log)) == 1, "an open written twice"
    assert opens["relative_by_pid"][pid] == 2, "the wrapper's and the canary's relative opens, one pid"


def test_a_vfork_child_writes_nothing_of_its_parents_arena(built, tmp_path):
    hook, wrapper, canary = built
    before, after, log = tmp_path / "before", tmp_path / "after", tmp_path / "trace.log"
    before.write_text("")
    after.write_text("")
    out = _traced(hook, log, [wrapper, "vfork", str(before), canary, str(after)])
    parent = int(re.match(r"pid=(\d+)\n", out).group(1))

    mine = [(part, paths) for pid, part, paths in _blocks(log) if pid == parent]
    assert len(mine) == 1 and mine[0][0] == 0, mine
    assert {str(before), str(after)} <= mine[0][1]
