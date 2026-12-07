"""UX-1780..UX-1785: whether a process takes the window reads nothing another thread changes or the program needs.

The steward's breaker repros on `5abfc2df` (`brk1747/`), each run enough times inside one test to red that commit's
`statm` test, in the builds without `kcmp`, where it ran.
"""

import os
import re
import resource
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

PROGRAM_C = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
static void o(const char *p) { int fd = open(p, O_RDONLY); if (fd >= 0) close(fd); }
static volatile int stop;
static long tries, fails;
static int three(void *a) { o("c1"); o("c2"); o("c3"); return a != NULL; }
static int one(void *a) { o("c1"); return a != NULL; }
static int forever(void *a) { for (;;) o("c1"); return a != NULL; }
static void *vforker(void *a) {
    pid_t p = vfork();
    if (p == 0) { o("c1"); o("c2"); o("c3"); _exit(0); }
    waitpid(p, NULL, 0);
    return a;
}
static int rounds = 1;
static void *cloner(void *fn) {
    char *stk = malloc(65536);
    for (int i = 0; i < rounds; i++) {
        pid_t p = clone((int (*)(void *))fn, stk + 65536, CLONE_VM | SIGCHLD, NULL);
        waitpid(p, NULL, __WALL);
    }
    free(stk);
    return NULL;
}
static void *spin(void *a) { /* a parent thread that maps and unmaps 64 GiB, as the statm test did */
    while (!stop) {
        void *m = mmap(NULL, (size_t)1 << 36, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
        if (m != MAP_FAILED) munmap(m, (size_t)1 << 36);
    }
    return a;
}
static void *alloc(void *a) {
    while (!stop) { void *m = malloc((size_t)1 << 30); tries++; fails += m == NULL; free(m); }
    return a;
}
static unsigned long mapped(void) {
    unsigned long pages = 0;
    FILE *f = fopen("/proc/self/statm", "r");
    if (f) { if (fscanf(f, "%lu", &pages) != 1) pages = 0; fclose(f); }
    return pages;
}
int main(int argc, char **argv) {
    const char *mode = argv[1];
    pthread_t a, b;
    static char stk[65536];
    o("r1");
    if (!strcmp(mode, "twovforks")) { /* two threads each vfork a child that opens 3: one window, 1 + 6 + 1 */
        pthread_create(&a, NULL, vforker, NULL);
        pthread_create(&b, NULL, vforker, NULL);
        pthread_join(a, NULL);
        pthread_join(b, NULL);
    } else if (!strcmp(mode, "twoclones")) { /* two threads each CLONE_VM a child that opens 3 */
        pthread_create(&a, NULL, cloner, (void *)three);
        pthread_create(&b, NULL, cloner, (void *)three);
        pthread_join(a, NULL);
        pthread_join(b, NULL);
    } else if (!strcmp(mode, "forkbesideclone")) { /* 50 CLONE_VM siblings open while a fork child opens 3 */
        rounds = 50;
        pthread_create(&a, NULL, cloner, (void *)one);
        usleep(200);
        pid_t p = fork();
        if (p == 0) { o("c1"); o("c2"); o("c3"); exit(0); }
        waitpid(p, NULL, 0);
        pthread_join(a, NULL);
    } else if (!strcmp(mode, "forkbesidespin") || !strcmp(mode, "clonebesidespin")) {
        pthread_create(&a, NULL, spin, NULL);
        usleep(1000);
        pid_t p = mode[0] == 'f' ? fork() : clone(three, stk + sizeof(stk), CLONE_VM | SIGCHLD, NULL);
        if (p == 0) { o("c1"); o("c2"); o("c3"); exit(0); }
        waitpid(p, NULL, 0);
        stop = 1;
        pthread_join(a, NULL);
    } else if (!strcmp(mode, "enomem")) { /* CLONE_VM children open while a thread mallocs 1 GiB */
        pthread_create(&a, NULL, alloc, NULL);
        rounds = 200;
        cloner((void *)three);
        stop = 1;
        pthread_join(a, NULL);
        printf("failed=%ld of %ld\n", fails, tries);
    } else if (!strcmp(mode, "killleak")) { /* CLONE_VM children killed mid-open leave nothing mapped */
        unsigned long before = mapped();
        for (int i = 0; i < 12; i++) {
            pid_t p = clone(forever, stk + sizeof(stk), CLONE_VM | SIGCHLD, NULL);
            usleep(2000);
            kill(p, SIGTERM);
            waitpid(p, NULL, 0);
        }
        printf("grew=%lu\n", mapped() - before);
    }
    o("r2");
    return 0;
}
"""

#: Without kcmp, where `5abfc2df`'s test ran; `pid-only-no-kcmp` folds a fork child, so it takes only the sharing cases.
BUILDS = {"page-no-kcmp": ["-DHOOK_NO_KCMP"], "pid-only-no-kcmp": ["-DHOOK_PID_ONLY", "-DHOOK_NO_KCMP"]}


def _build(where, kind):
    hook = where / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", *BUILDS[kind], "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    (where / "program.c").write_text(PROGRAM_C)
    subprocess.run([CC, "-O2", "-pthread", "-o", str(where / "program"), str(where / "program.c")], check=True)
    return kind, str(hook), str(where / "program")


@pytest.fixture(scope="module", params=list(BUILDS))
def built(request, tmp_path_factory):
    return _build(tmp_path_factory.mktemp("share"), request.param)


@pytest.fixture(scope="module")
def paged(tmp_path_factory):
    """`page-no-kcmp` alone: without the page too, a fork child folds as on main."""
    return _build(tmp_path_factory.mktemp("paged"), "page-no-kcmp")


def _run(built, mode, cwd, limit=None):
    _kind, hook, program = built
    for name in ("r1", "r2", "c1", "c2", "c3"):
        (cwd / name).write_text("")
    log = cwd / "trace.log"
    log.unlink(missing_ok=True)
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    env.pop("BST_TRACE_OPENS_SEEN", None)

    def cap():
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))

    run = subprocess.run(
        [program, mode], env=env, cwd=cwd, check=True, capture_output=True, text=True, preexec_fn=cap if limit else None
    )
    return run.stdout, tracer.parse_open_records(log.read_text())["f.bst"]


@pytest.mark.parametrize("mode", ["twovforks", "twoclones"])
def test_children_sharing_one_window_never_split_it(built, tmp_path, mode):
    """UX-1780 (two vforking threads) and UX-1784's siblings: 20 runs, each one identity."""
    split = [opens["processes"] for opens in (_run(built, mode, tmp_path)[1] for _ in range(20))]
    assert split == [1] * 20, split


def test_a_clone_vm_child_beside_a_mapping_thread_never_takes_the_window(built, tmp_path):
    """UX-1784: a parent thread maps and unmaps 64 GiB while its CLONE_VM child opens; 20 runs."""
    split = [_run(built, "clonebesidespin", tmp_path)[1]["processes"] for _ in range(20)]
    assert split == [1] * 20, split


@pytest.mark.parametrize(("mode", "made"), [("forkbesidespin", 5), ("forkbesideclone", 55)])
def test_a_fork_child_beside_a_changing_parent_takes_its_window(paged, tmp_path, mode, made):
    """UX-1783: the parent's threads map, unmap or run CLONE_VM children meanwhile; 20 runs, none loses an open."""
    counts = [_run(paged, mode, tmp_path)[1]["relative"] for _ in range(20)]
    assert counts == [made] * 20, counts


def test_the_test_spends_none_of_the_programs_address_space(built, tmp_path):
    """UX-1781: a thread's 1 GiB malloc under a 3 GB limit while 200 CLONE_VM children open; 3 runs."""
    outs = [_run(built, "enomem", tmp_path, limit=3_000_000_000)[0] for _ in range(3)]
    assert all(out.startswith("failed=0 ") for out in outs), outs


def test_a_child_killed_inside_the_hook_leaves_nothing_mapped(built, tmp_path):
    """UX-1785: 12 CLONE_VM children killed mid-open; the program's mapped size grows by under a GiB."""
    out, _opens = _run(built, "killleak", tmp_path)
    grew = int(re.search(r"grew=(\d+)", out).group(1))
    assert grew * os.sysconf("SC_PAGE_SIZE") < 1 << 30, out
