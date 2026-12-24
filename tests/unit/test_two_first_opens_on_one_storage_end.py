"""UX-3101: two processes made by a raw `clone` on one thread-local storage do not hang in the loader's lock at their first opens.

The real hook. It looks no name up before the program asks for it, and two of its lookups never meet in the loader.
"""

import os
import pathlib
import shutil
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
HOOK = REPO / "tools" / "native_trace" / "hook.c"
CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

ACTOR = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile int ready, go;
static int first(void *at) {
    __atomic_fetch_add(&ready, 1, __ATOMIC_SEQ_CST);
    while (!go) {}
    for (volatile int i = *(int *)at; i > 0; i--) {}
    open("/no/c", O_RDONLY);
    syscall(SYS_exit, 0);
    return 0;
}

int main(int argc, char **argv) { /* <its delay> <the other's> <by another name> */
    static int late;
    late = atoi(argv[2]);
    char *stack = mmap(NULL, 1 << 18, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    int status = 0;
    clone(first, stack + (1 << 18), CLONE_VM | SIGCHLD, &late);
    while (ready < 1) {}
    go = 1;
    for (volatile int i = atoi(argv[1]); i > 0; i--) {}
    if (argc > 3) openat(AT_FDCWD, "/no/p", O_RDONLY); else open("/no/p", O_RDONLY);
    wait(&status);
    return status != 0;
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("storage")
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", where / "hook.so", HOOK, "-ldl"], check=True)
    (where / "actor.c").write_text(ACTOR)
    subprocess.run([CC, "-O2", "-w", "-o", where / "actor", where / "actor.c"], check=True)
    return where


def run(built, at, *argv, opens="1"):
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    env |= {"LD_PRELOAD": str(built / "hook.so"), "BST_TRACE_LOG": str(at / "log"), "BST_TRACE_OPENS": opens}
    return subprocess.run([*map(str, argv)], env=env, timeout=20).returncode


@pytest.mark.parametrize("names", [[], ["openat"]], ids=["one name", "two names"])
def test_two_first_opens_at_once_end(built, tmp_path, names):
    """14 and 15 of 600 hung."""
    for i in range(500):
        assert run(built, tmp_path, built / "actor", i * 7 % 400, i * 13 % 400, *names) == 0, i


OWN_DLSYM = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <signal.h>
#include <unistd.h>
static void *(*ready)(void *, const char *);
void *dlvsym(void *, const char *, const char *);
void *dlsym(void *in, const char *name) { return ready(in, name); } /* crashes until its constructor ran */
static void *real(void *in, const char *name) {
    static const char *const versions[] = {"GLIBC_2.2.5", "GLIBC_2.17"};
    void *found = dlvsym(in, name, versions[0]);
    return found ? found : dlvsym(in, name, versions[1]);
}
__attribute__((constructor)) static void readies(void) { ready = real; }
#ifdef OPENS_WITHIN
static void opens(int sig) { close(openat(AT_FDCWD, "/dev/null", O_RDONLY | (sig & 0))); }
static void *interrupted(void *in, const char *name) { ready = real; raise(SIGUSR1); return real(in, name); }
int main(void) { signal(SIGUSR1, opens); ready = interrupted; close(open("/dev/null", O_RDONLY)); return 7; }
#else
int main(void) { close(open("/dev/null", O_RDONLY)); return 7; }
#endif
"""


@pytest.mark.parametrize("more", [[], ["-DOPENS_WITHIN"]], ids=["", "and opens within it"])
@pytest.mark.parametrize("opens", ["1", ""], ids=["opens", "no opens"])
def test_a_program_that_readies_its_own_dlsym_ends(built, tmp_path, opens, more):
    (tmp_path / "own.c").write_text(OWN_DLSYM)
    subprocess.run([CC, "-rdynamic", "-w", *more, "-o", tmp_path / "own", tmp_path / "own.c", "-ldl"], check=True)
    assert run(built, tmp_path, tmp_path / "own", opens=opens) == 7
