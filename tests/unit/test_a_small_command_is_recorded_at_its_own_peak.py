"""UX-3043: a small command that a large process started is recorded at its own peak, not at the one `ru_maxrss` keeps past an exec.

The real hook, under one program that holds 600 MiB and starts itself again.
"""

import os
import pathlib
import re
import shutil
import subprocess

import pytest

from tools.native_trace import prebuilt, slot_memory

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
HELD_MB = 600

PROGRAM = r"""
#define _GNU_SOURCE
#include <pthread.h>
#include <spawn.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
static void hold(size_t mb) { /* and lets go: a peak, not a size at the end */
    void *held = mmap(NULL, mb << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_POPULATE, -1, 0);
    if (held == MAP_FAILED) exit(3);
    munmap(held, mb << 20);
}
static void *idle(void *at) { return at; }
static void *last(void *at) { pthread_join(*(pthread_t *)at, NULL); exit(0); }
int main(int argc, char **argv) {
    static pthread_t t, leader;
    int status = 1;
    pid_t child;
    if (strcmp(argv[1], "small") == 0) return 0;
    if (strcmp(argv[1], "reserving") == 0) /* addresses, no memory */
        return mmap(NULL, (size_t)HELD_MB << 20, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0) == MAP_FAILED;
    if (strcmp(argv[1], "a job") == 0) { hold(HELD_MB); return 0; }
    if (strcmp(argv[1], "threaded") == 0) { pthread_create(&t, NULL, idle, NULL); pthread_join(t, NULL); return 0; }
    if (strcmp(argv[1], "led by another") == 0) {
        leader = pthread_self();
        pthread_create(&t, NULL, last, &leader);
        pthread_exit(NULL);
    }
    void *held = mmap(NULL, (size_t)HELD_MB << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_POPULATE, -1, 0);
    if (held == MAP_FAILED) return 3;
    char *args[] = {argv[0], argv[2], NULL};
    if (strcmp(argv[1], "spawn") == 0) {
        if (posix_spawn(&child, argv[0], NULL, NULL, args, environ)) return 4;
    } else if ((child = fork()) == 0) {
        execv(argv[0], args);
        _exit(5);
    }
    waitpid(child, &status, 0);
    return status != 0;
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("peak")
    (where / "program.c").write_text(PROGRAM)
    subprocess.run(
        [CC, "-w", "-pthread", f"-DHELD_MB={HELD_MB}", "-o", where / "program", where / "program.c"], check=True
    )
    argv = prebuilt.hook_argv([CC], str(where / "hook.so"))
    subprocess.run(argv, check=True)
    subprocess.run([*argv, '-DSTATUS_PATH="/nonexistent"', "-o", str(where / "blind.so")], check=True)
    return where


def _peak(built, at, *words, hook="hook.so"):
    """The KiB recorded for the process that ended first: the child, where there is one."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    env |= {"LD_PRELOAD": str(built / hook), "BST_TRACE_LOG": str(at / "log")}
    subprocess.run([built / "program", *words], env=env, check=True, timeout=60)
    ends = [line for line in (at / "log").read_text().splitlines() if line.startswith("END ")]
    assert len(ends) == len(words)
    return int(re.search(r" maxrss_kb=(\d+)", ends[0])[1])


@pytest.mark.parametrize("how", ["fork", "spawn"])
@pytest.mark.parametrize("child", ["small", "reserving", "threaded", "led by another"])
def test_a_small_child_of_a_large_process_is_small(built, tmp_path, how, child):
    assert _peak(built, tmp_path, how, child) < 100 << 10


def test_a_job_that_held_it_is_recorded_at_it(built, tmp_path):
    assert HELD_MB << 10 <= _peak(built, tmp_path, "a job") < (HELD_MB + 100) << 10


def test_where_proc_cannot_say_the_kernels_other_figure_stands(built, tmp_path):
    assert _peak(built, tmp_path, "fork", "small", hook="blind.so") > slot_memory.FLOOR_KB


def test_the_hook_asks_from_the_size_that_makes_a_job_large():
    source = pathlib.Path(prebuilt.HERE, "hook.c").read_text()
    assert f"#define LARGE_KB ({slot_memory.FLOOR_KB >> 10}L << 10)" in source
