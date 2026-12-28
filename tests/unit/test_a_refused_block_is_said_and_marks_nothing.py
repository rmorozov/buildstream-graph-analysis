"""UX-2680, UX-3000: a block the log refused marks no path seen and is said by the sandbox's next one.

The real hook: `/dev/full` is a full disk, `ulimit -f` a short write, a small tmpfs the table's own full disk.
"""

import ctypes
import os
import pathlib
import re
import resource
import shutil
import signal
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools.bst_native_build_tracer import read_opens

HOOK = REPO / "tools" / "native_trace" / "hook.c"
CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

#: Opens each argument, then does what its first one says: a window's writer is `cat` but for these.
ACTOR = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <signal.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

static void deny(int nr) { /* a filter that kills on one call */
    struct sock_filter code[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, nr, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, 0x80000000u /* KILL_PROCESS */),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog prog = {4, code};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog)) _exit(77);
}

static void leaves(int sig) {
    _exit(sig == SIGUSR1 ? 0 : 1);
}

int main(int argc, char **argv) {
    close(open(argv[2], O_RDONLY));
    if (!strcmp(argv[1], "filtered")) {
        int calls[] = {SYS_mknodat, SYS_fchmodat, SYS_unlinkat, SYS_mmap,     SYS_munmap,
                       SYS_fstat,   SYS_ftruncate, SYS_fallocate, SYS_pwrite64, SYS_prlimit64};
        for (unsigned i = 0; i < sizeof(calls) / sizeof(*calls); i++) deny(calls[i]);
        _exit(0);
    } else if (!strcmp(argv[1], "no-writev")) {
        deny(SYS_writev);
        _exit(0);
    } else if (!strcmp(argv[1], "small-stack")) { /* a handler that leaves on 8 KiB: `SIGSTKSZ`, as programs have it */
        long page = sysconf(_SC_PAGESIZE);
        char *low = mmap(NULL, 3 * page, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        mprotect(low + page, 2 * page, PROT_READ | PROT_WRITE);
        stack_t small = {.ss_sp = low + page, .ss_size = 2 * page};
        struct sigaction leave = {.sa_handler = leaves, .sa_flags = SA_ONSTACK};
        sigaltstack(&small, NULL);
        sigaction(SIGUSR1, &leave, NULL);
        raise(SIGUSR1);
    } else if (!strcmp(argv[1], "no-fds")) {
        struct rlimit none = {3, 3};
        setrlimit(RLIMIT_NOFILE, &none);
    } else if (!strcmp(argv[1], "freed")) { /* a refused flush, then room, and no open the hook records after it */
        openat(-1, "none", O_RDONLY); /* names no directory: only counted */
        execv("/no/such", argv);
        unlink(argv[3]);
        syscall(SYS_openat, AT_FDCWD, argv[3], O_RDONLY | O_CREAT, 0600);
    } else if (!strcmp(argv[1], "orphan")) { /* the parent leaves past the wrappers: only the child has its window */
        int up[2];
        if (pipe(up)) return 1;
        if (fork() == 0) {
            char c;
            close(up[1]);
            (void)!read(up[0], &c, 1); /* the parent is gone */
            close(open(argv[3], O_RDONLY));
            syscall(SYS_exit_group, 0);
        }
        syscall(SYS_exit_group, 0);
    }
    return argc < 3;
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("refused")
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", where / "hook.so", HOOK, "-ldl"], check=True)
    (where / "actor.c").write_text(ACTOR)
    subprocess.run([CC, "-O2", "-o", where / "actor", where / "actor.c"], check=True)
    return where


class Sandbox:
    """One sandbox's table and log, and commands run under the hook in it."""

    def __init__(self, built, tmp_path):
        self.built, self.at = built, tmp_path
        self.log, self.table = tmp_path / "log", tmp_path / "opens-seen-7"
        self.refused = tmp_path / "opens-seen-7.refused"

    def dep(self, name):
        path = self.at / name
        path.write_text("x")
        return str(path)

    def run(self, *argv, log=None, element="e.bst", preexec=None, table=None, opens="1"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
        env |= {"LD_PRELOAD": str(self.built / "hook.so"), "BST_TRACE_LOG": str(log or self.log)}
        env |= {"BST_TRACE_OPENS": opens, "BST_TRACE_ELEMENT": element, "BST_TRACE_INVOCATION": "7"}
        env |= {"BST_TRACE_OPENS_SEEN": str(table or self.table), "BST_TRACE_OPENS_REFUSED": str(self.refused)}
        return subprocess.run(argv, env=env, capture_output=True, text=True, preexec_fn=preexec)

    def actor(self, how, *deps, **kwargs):
        return self.run(str(self.built / "actor"), how, *deps, **kwargs)

    def read(self, element="e.bst"):
        """`(paths, cut)` as the report's own reader takes them."""
        with open(self.log, encoding="utf-8") as handle:
            entry = read_opens(handle).finish()[element]
        return set(entry["paths"]), entry["cut"]


@pytest.fixture
def box(built, tmp_path):
    return Sandbox(built, tmp_path)


def test_a_refused_path_is_logged_by_the_next_process_and_the_loss_is_said(box):
    dep, lost = box.dep("dep1"), box.dep("lost")
    assert box.run("cat", dep, lost, log="/dev/full").returncode == 0
    assert box.table.exists() and box.refused.exists()
    box.run("cat", dep)
    paths, cut = box.read()
    assert dep in paths and lost not in paths and cut == 1
    box.run("cat", box.dep("dep2"))
    assert box.read()[1] == 1, "one loss was said twice"


def test_a_whole_log_says_no_loss_and_writes_each_path_once(box):
    dep = box.dep("dep1")
    for _ in range(3):
        box.run("cat", dep)
    assert box.read()[1] == 0 and not box.refused.exists()
    assert box.log.read_text().splitlines().count(dep) == 1


def test_a_short_block_marks_nothing(box):
    """A size limit cuts the block inside its paths; the next process writes them all."""
    deps = [box.dep(f"dep-{i:03d}") for i in range(200)]
    whole = box.at / "whole"
    box.run("cat", *deps, log=whole, table=box.at / "elsewhere")
    limit = whole.stat().st_size - 2000

    def limited():
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    box.run("cat", deps[0], log="/dev/full")  # the table, which the limit would refuse
    box.run("cat", *deps, preexec=limited)
    last = box.log.read_text().splitlines()[-1]
    assert box.log.stat().st_size == limit and last.startswith("/"), last
    box.run("cat", *deps)
    paths, cut = box.read()
    assert set(deps) <= paths and cut >= 1


def test_counters_a_refused_block_carried_are_said_later(box):
    """An exec that fails flushes the window onto a full disk; at exit the disk has room and nothing new was opened."""
    box.log.symlink_to("/dev/full")
    assert box.actor("freed", box.dep("dep1"), str(box.log)).returncode == 0
    assert re.search(r"^OPENS .* unique=0 .* dirfd=1 ", box.log.read_text(), re.M), box.log.read_text()


@pytest.mark.parametrize("log", ["/dev/full", "/no/such/log"])
def test_a_log_that_never_opened_is_a_refusal_too(box, log):
    box.run("cat", box.dep("dep1"), log=log)
    box.run("cat", box.dep("dep2"))
    assert box.read()[1] == 1


def test_a_process_with_no_descriptor_left_still_leaves_the_file(box):
    assert box.actor("no-fds", box.dep("dep1")).returncode == 0
    assert box.refused.exists()
    box.run("cat", box.dep("dep2"))
    assert box.read()[1] == 1


def test_a_snapshot_that_is_refused_says_so(box):
    """A fork child holds the only copy of what its parent opened, and its log is on the full disk."""
    box.actor("orphan", box.dep("dep1"), box.dep("dep2"), log="/dev/full")
    for _ in range(200):
        if box.refused.exists():
            break
        subprocess.run(["sleep", "0.02"], check=True)
    box.run("cat", box.dep("dep3"))
    assert box.read()[1] == 1


@pytest.mark.parametrize("log", [None, "/dev/full"], ids=["lands", "refused"])
def test_a_handler_on_a_small_stack_still_leaves(box, log):
    box.run("cat", box.dep("dep0"), log="/dev/full")
    assert box.actor("small-stack", box.dep("dep1"), log=log).returncode == 0


@pytest.mark.parametrize("log", [None, "/dev/full"], ids=["lands", "refused"])
def test_a_filter_that_kills_new_calls_kills_no_step(box, log):
    """A refusal, and the block that says one, call only `openat`, `writev`, `rt_sigprocmask` and `close`, past the fd limit apart."""
    box.run("cat", box.dep("dep0"), log="/dev/full")
    done = box.actor("filtered", box.dep("dep1"), log=log)
    assert done.returncode == 0, done.returncode  # 77: the filter itself was refused


def test_a_filter_on_writev_ends_no_step_that_records_no_opens(box):
    """`START` and `END` are one buffer each, sent by the plain `write` every program that prints is allowed."""
    done = box.actor("no-writev", box.dep("dep1"), opens="")
    assert done.returncode == 0, done.returncode
    assert re.search(r"^END ", box.log.read_text(), re.M)


def test_a_long_element_name_keeps_its_block(box):
    name = "n" * 4000 + ".bst"
    dep = box.dep("dep1")
    box.run("cat", dep, element=name)
    assert dep in box.read(name)[0]


def test_a_partly_sized_table_is_allocated_before_it_is_used(box):
    """What a refused fallocate leaves on ext4: some of the size, and no promise about the rest."""
    box.table.write_bytes(b"")
    os.truncate(box.table, 102_400)
    dep = box.dep("dep1")
    assert box.run("cat", dep).returncode == 0
    assert box.table.stat().st_size == 8 * 32768 and box.table.stat().st_blocks * 512 >= 8 * 32768


@pytest.fixture
def full_disk(tmp_path):
    """A 64 KiB tmpfs with nothing left on it."""
    where = tmp_path / "small"
    where.mkdir()
    libc = ctypes.CDLL(None, use_errno=True)
    assert libc.mount(b"tmpfs", str(where).encode(), b"tmpfs", 0, b"size=64k") == 0, "mounting a tmpfs needs root"
    (where / "fill").write_bytes(b"x" * 65536)
    yield where
    libc.umount2(str(where).encode(), 2)


@pytest.mark.lab_root  # make test deselects it; CI's root step runs it and fails on its skip
def test_a_full_disk_under_the_table_ends_no_step(box, full_disk):
    dep = box.dep("dep1")
    table = full_disk / "opens-seen-7"
    first = box.run("cat", dep, table=table)
    assert (first.returncode, first.stdout) == (0, "x"), "the hook's own table killed the step it watches"
    assert dep in box.read()[0]
    box.run("cat", dep, table=table, log="/dev/full")
    (full_disk / "fill").unlink()
    box.run("cat", dep, table=table)
    assert box.read()[1] == 1, "a refusal while there was no table went unsaid"


@pytest.mark.lab_root  # make test deselects it; CI's root step runs it and fails on its skip
def test_a_full_disk_under_the_log_is_said_once_it_clears(box, full_disk):
    """The task's own case: the log on the full disk, space freed between two processes."""
    box.log = full_disk / "log"
    dep = box.dep("dep1")
    box.run("cat", dep)
    (full_disk / "fill").unlink()
    box.run("cat", dep)
    paths, cut = box.read()
    assert dep in paths and cut == 1
