"""UX-1788: a memory's window is taken once, under its parent's identity by a child sharing it, and a sharing child's
open costs no syscall inside the hook, where a kill would leave its creator's guard set.

The steward's breaker repros on `90910b1f` (`brk380c/`): `vthr.c`, `ffvv.c`; `killvfork.c` reads as the seccomp case.
"""

import ctypes
import os
import re
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
NO_SECCOMP = "seccomp cannot install a filter on this host"

PROGRAM_C = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <pthread.h>
#include <setjmp.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>
static void o(const char *p) { int fd = open(p, O_RDONLY); if (fd >= 0) close(fd); }
static void leave(int code) { syscall(SYS_exit_group, code); } /* past the hook's _exit, which may ask getpid */
#define DENY(nr) BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, nr, 0, 1), BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL)
static int forbid(void) { /* any syscall the hook could make around an open, but the open and close themselves */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        DENY(__NR_getpid), DENY(__NR_getppid), DENY(__NR_gettid), DENY(__NR_kcmp), DENY(__NR_kill),
        DENY(__NR_waitid), DENY(__NR_wait4), DENY(__NR_sched_yield), DENY(__NR_mmap), DENY(__NR_munmap),
        DENY(__NR_mincore), DENY(__NR_madvise), DENY(__NR_getcwd), DENY(__NR_write), DENY(__NR_writev),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {sizeof(f) / sizeof(f[0]), f};
    return prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p);
}
static const char *c1, *c2, *c3;
static int sharer(void *a) { if (forbid()) leave(3); o(c1); o(c2); leave(0); return a != NULL; }
static volatile int step;
static void *thread(void *a) { while (step != 1) usleep(100); o("c2"); o("c3"); step = 2; return a; }
static pthread_barrier_t bar;
static void *vforker(void *a) {
    pthread_barrier_wait(&bar);
    pid_t p = vfork();
    if (p == 0) { o("c1"); o("c2"); o("c3"); _exit(0); }
    waitpid(p, NULL, 0);
    return a;
}
static int one(void *a) { o("c1"); return a != NULL; }
static volatile int stalled;
static void stall(int sig) { stalled = sig; for (;;) pause(); }
static int stalls(void *a) { /* traps on kcmp, mid-take with the latch held, and stays there */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_kcmp, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {sizeof(f) / sizeof(f[0]), f};
    signal(SIGSYS, stall);
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) leave(3);
    o("c1");
    return a != NULL;
}
static volatile int flushing, died, opened;
static void slow_close(int sig, siginfo_t *si, void *uc) { /* the first close is the take's flush: 400 ms, skipped */
    (void)sig, (void)si;
    if (!flushing) { struct timespec t = {0, 400000000}; flushing = 1; nanosleep(&t, NULL); }
#if defined(__x86_64__)
    ((ucontext_t *)uc)->uc_mcontext.gregs[REG_RAX] = 0;
#elif defined(__aarch64__)
    ((ucontext_t *)uc)->uc_mcontext.regs[0] = 0;
#endif
}
static int slow_taker(void *a) { /* takes the copied window, its flush slow; then writes the window it took */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_close, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {sizeof(f) / sizeof(f[0]), f};
    struct sigaction sa = {0};
    sa.sa_sigaction = slow_close;
    sa.sa_flags = SA_SIGINFO;
    sigaction(SIGSYS, &sa, NULL);
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) leave(3);
    o(c1);
    while (!opened) usleep(100); /* leaves after c2: an owner's leaving racing an open is UX-1789's */
    _exit(0);
    return a != NULL;
}
static void *slow_starter(void *a) {
    static char cstk[65536];
    pid_t s = clone(slow_taker, cstk + sizeof(cstk), CLONE_VM | SIGCHLD, NULL);
    waitpid(s, NULL, 0);
    return a;
}
static int dies_in_its_take(void *a) { /* killed at the take's flush's close, the word held */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        DENY(__NR_close),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {sizeof(f) / sizeof(f[0]), f};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) leave(3);
    o(c1);
    leave(0);
    return a != NULL;
}
static void *dier(void *a) { /* a thread's child, so its guard is the thread's: leaves a zombie until c2 is opened */
    static char cstk[65536];
    siginfo_t si;
    pid_t s = clone(dies_in_its_take, cstk + sizeof(cstk), CLONE_VM | SIGCHLD, NULL);
    waitid(P_PID, s, &si, WEXITED | WNOWAIT);
    died = si.si_code == CLD_KILLED;
    while (!opened) usleep(100);
    waitpid(s, NULL, 0);
    return a;
}
static int racer(void *a) { for (int i = 0; i < 2000; i++) o("r1"); return a != NULL; }
static void *races(void *a) { /* a thread's CLONE_VM child, so the four guards differ */
    char *stk = malloc(65536);
    waitpid(clone(racer, stk + 65536, CLONE_VM | SIGCHLD, NULL), NULL, 0);
    return a;
}
static void *thread_take(void *a) { /* a thread of F takes F's copied window and is killed at its flush's close */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_close, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_THREAD),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {sizeof(f) / sizeof(f[0]), f};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) leave(3);
    o(c1);
    return a;
}
static void *thread_open(void *a) { o(c2); return a; } /* neither the dead taker nor the main thread, whose tid is F */
static sigjmp_buf out;
static void jump_out(int sig, siginfo_t *si, void *uc) { /* the take's flush's close: jumped out of, once */
    (void)sig, (void)si;
#if defined(__x86_64__)
    ((ucontext_t *)uc)->uc_mcontext.gregs[REG_RAX] = 0;
#elif defined(__aarch64__)
    ((ucontext_t *)uc)->uc_mcontext.regs[0] = 0;
#endif
    if (!flushing) { flushing = 1; siglongjmp(out, 1); }
}
static void trap(int nr, void (*handler)(int, siginfo_t *, void *)) { /* this thread's syscall nr goes to handler */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (unsigned)nr, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {sizeof(f) / sizeof(f[0]), f};
    struct sigaction sa = {0};
    sa.sa_sigaction = handler;
    sa.sa_flags = SA_SIGINFO | SA_NODEFER;
    sigaction(SIGSYS, &sa, NULL);
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) leave(3);
}
static void *timed_open(void *a) { /* c2 beside a take nobody finishes: prints how long it waited */
    struct timespec t0, t1;
    clock_gettime(CLOCK_MONOTONIC, &t0);
    o(c2);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    printf("ms=%ld\n", (t1.tv_sec - t0.tv_sec) * 1000 + (t1.tv_nsec - t0.tv_nsec) / 1000000);
    return a;
}
static void slow_answer(int sig, siginfo_t *si, void *uc) { /* kcmp: 200 ms, then "the same memory" */
    (void)sig, (void)si;
    struct timespec t = {0, 200000000};
    nanosleep(&t, NULL);
#if defined(__x86_64__)
    ((ucontext_t *)uc)->uc_mcontext.gregs[REG_RAX] = 0;
#elif defined(__aarch64__)
    ((ucontext_t *)uc)->uc_mcontext.regs[0] = 0;
#endif
}
static void *slow_reader(void *a) { /* V2 reads the copied word, then holds that read 200 ms in kcmp */
    pid_t p = vfork();
    if (p == 0) { trap(__NR_kcmp, slow_answer); o(c1); leave(0); }
    waitpid(p, NULL, 0);
    return a;
}
static void *fast_taker(void *a) { /* V1, 50 ms on: takes, opens c2 before V2's CAS and c3 after it */
    usleep(50000);
    pid_t p = vfork();
    if (p == 0) { o(c1); usleep(50000); o(c2); usleep(300000); o(c3); leave(0); }
    waitpid(p, NULL, 0);
    return a;
}
static void *vexec_child(void *a) { /* V takes F's copied window, its flush slow, then opens c1 after F's exec */
    pid_t v = vfork();
    if (v == 0) { trap(__NR_close, slow_close); o(c1); usleep(200000); o(c2); _exit(0); }
    return a;
}
static pid_t staller_pid;
static void *staller(void *a) {
    static char cstk[65536];
    staller_pid = clone(stalls, cstk + sizeof(cstk), CLONE_VM | SIGCHLD, NULL);
    waitpid(staller_pid, NULL, 0);
    return a;
}
static int p1[2], p2[2];
static int stay(void *a) { /* reads EOF once its creator has exec'd, then opens in the memory it alone runs in */
    char b;
    close(p1[1]);
    while (read(p1[0], &b, 1) > 0) {}
    o("c1"); o("c2");
    _exit(0);
    return a != NULL;
}
int main(int argc, char **argv) {
    const char *mode = argv[1];
    static char stk[65536];
    int status = 0;
    o("r1");
    if (!strcmp(mode, "probe")) { pid_t p = fork(); if (p == 0) leave(forbid() ? 3 : 0); waitpid(p, &status, 0); }
    if (!strcmp(mode, "owner")) { c1 = argv[2]; c2 = argv[3]; sharer(NULL); }
    if (!strcmp(mode, "vfork") || !strcmp(mode, "forkvfork")) { /* forkvfork: the vfork child of a fork child */
        c1 = argv[2]; c2 = argv[3];
        pid_t f = !strcmp(mode, "forkvfork") ? fork() : 0;
        if (f == 0) {
            o("r2");
            pid_t v = vfork();
            if (v == 0) sharer(NULL);
            waitpid(v, &status, 0);
            if (!strcmp(mode, "forkvfork")) leave(WIFEXITED(status) ? WEXITSTATUS(status) : 100 + WTERMSIG(status));
        } else {
            waitpid(f, &status, 0);
        }
    }
    if (!strcmp(mode, "clone")) {
        c1 = argv[2]; c2 = argv[3];
        pid_t p = clone(sharer, stk + sizeof(stk), CLONE_VM | SIGCHLD, NULL);
        waitpid(p, &status, 0);
    }
    if (!strcmp(mode, "vthr")) { /* a fresh fork child F: its vfork child V opens c1 first, F's thread c2 c3 meanwhile */
        pid_t f = fork();
        if (f == 0) {
            printf("child=%d\n", (int)getpid());
            fflush(stdout);
            pthread_t t;
            pthread_create(&t, NULL, thread, NULL);
            pid_t v = vfork();
            if (v == 0) { o("c1"); step = 1; while (step != 2) usleep(100); o("r3"); _exit(0); }
            waitpid(v, NULL, 0);
            pthread_join(t, NULL);
            o("r2");
            exit(0);
        }
        waitpid(f, NULL, 0);
    }
    if (!strcmp(mode, "ffvv")) { /* a fresh fork child's two threads vfork at once; their children open c1 c2 c3 */
        pid_t f = fork();
        if (f == 0) {
            printf("child=%d\n", (int)getpid());
            fflush(stdout);
            int n = argc > 2 ? atoi(argv[2]) : 2;
            pthread_t t[16];
            pthread_barrier_init(&bar, NULL, n);
            for (int i = 0; i < n; i++) pthread_create(&t[i], NULL, vforker, NULL);
            for (int i = 0; i < n; i++) pthread_join(t[i], NULL);
            o("r2");
            exit(0);
        }
        waitpid(f, NULL, 0);
    }
    if (!strcmp(mode, "leaves")) { /* exec beside a CLONE_VM child; cat outlives it on a pipe the child holds */
        if (pipe2(p1, O_CLOEXEC) || pipe2(p2, O_CLOEXEC)) return 2;
        clone(stay, stk + sizeof(stk), CLONE_VM | SIGCHLD, NULL);
        dup2(p2[0], 0);
        execl("/bin/cat", "cat", (char *)NULL);
        return 127;
    }
    if (!strcmp(mode, "stalltake")) { /* fork while a CLONE_VM child holds the take */
        pthread_t t; /* the child shares that thread's TLS, so its guard, never the forking thread's */
        pthread_create(&t, NULL, staller, NULL);
        while (!stalled) usleep(100);
        pid_t f = fork();
        if (f == 0) {
            struct timespec t0, t1;
            o("c2"); /* the one wait */
            clock_gettime(CLOCK_MONOTONIC, &t0);
            for (int i = 0; i < 50; i++) o("c2");
            clock_gettime(CLOCK_MONOTONIC, &t1);
            printf("ms=%ld\n", (t1.tv_sec - t0.tv_sec) * 1000 + (t1.tv_nsec - t0.tv_nsec) / 1000000);
            exit(0);
        }
        waitpid(f, &status, 0);
        kill(staller_pid, SIGKILL);
        pthread_join(t, NULL);
    }
    if (!strcmp(mode, "slowtake")) { /* F's thread clones S, whose take of F's copied window flushes slowly */
        c1 = argv[2]; c2 = argv[3];
        pid_t f = fork();
        if (f == 0) {
            pthread_t t;
            pthread_create(&t, NULL, slow_starter, NULL);
            while (!flushing) usleep(100);
            if (argv[4] != NULL && chroot(argv[4]) != 0) exit(6); /* a jail without /proc */
            o(c2); /* mid-take: waits for S rather than taking over a window S then empties */
            opened = 1;
            pthread_join(t, NULL);
            exit(0);
        }
        waitpid(f, &status, 0);
    }
    if (!strcmp(mode, "killtake")) { /* F's CLONE_VM child dies mid-take; F opens c2 before it reaps the zombie */
        c1 = argv[2]; c2 = argv[3];
        pid_t f = fork();
        if (f == 0) {
            pthread_t t;
            pthread_create(&t, NULL, dier, NULL);
            while (!died) usleep(100);
            o(c2);
            opened = 1;
            pthread_join(t, NULL);
            exit(0);
        }
        waitpid(f, &status, 0);
    }
    if (!strcmp(mode, "selfrace")) { /* four CLONE_VM children open r1 2000 times each, at once */
        pthread_t t[4];
        for (int i = 0; i < 4; i++) pthread_create(&t[i], NULL, races, NULL);
        for (int i = 0; i < 4; i++) pthread_join(t[i], NULL);
    }
    if (!strcmp(mode, "threadkill")) { /* F's thread dies mid-take, F alive; another thread of F opens c2 */
        c1 = argv[2]; c2 = argv[3];
        pid_t f = fork();
        if (f == 0) {
            pthread_t t;
            pthread_create(&t, NULL, thread_take, NULL);
            pthread_join(t, NULL);
            pthread_create(&t, NULL, thread_open, NULL);
            pthread_join(t, NULL);
            exit(0);
        }
        waitpid(f, &status, 0);
    }
    if (!strcmp(mode, "jumpout")) { /* F's take is left by siglongjmp; F's thread opens c2 beside it */
        c2 = argv[3];
        pid_t f = fork();
        if (f == 0) {
            pthread_t t;
            trap(__NR_close, jump_out);
            if (sigsetjmp(out, 1) == 0) o(argv[2]);
            pthread_create(&t, NULL, timed_open, NULL);
            pthread_join(t, NULL);
            exit(0);
        }
        waitpid(f, &status, 0);
    }
    if (!strcmp(mode, "dkcmp")) { /* two vfork children of F read its copied word; one takes it */
        c1 = argv[2]; c2 = argv[3]; c3 = argv[4];
        pid_t f = fork();
        if (f == 0) {
            pthread_t a, b;
            printf("child=%d\n", (int)getpid());
            fflush(stdout);
            pthread_create(&a, NULL, slow_reader, NULL);
            pthread_create(&b, NULL, fast_taker, NULL);
            pthread_join(a, NULL);
            pthread_join(b, NULL);
            exit(0);
        }
        waitpid(f, &status, 0);
    }
    if (!strcmp(mode, "vexec")) { /* F's thread's vfork child holds the take while F's main thread execs */
        c1 = argv[2]; c2 = argv[3];
        pid_t f = fork();
        if (f == 0) {
            pthread_t t;
            pthread_create(&t, NULL, vexec_child, NULL);
            while (!flushing) usleep(100);
            execl("/bin/sleep", "sleep", "2", (char *)NULL); /* alive past V's _exit */
            _exit(127);
        }
        waitpid(f, &status, 0);
    }
    if (!strcmp(mode, "cloneret") || !strcmp(mode, "cloneretz")) { /* a CLONE_VM child opens c1 and returns */
        pid_t f = fork();
        if (f == 0) { /* cloneretz: its creator waits without reaping, so it is a zombie at the exec */
            siginfo_t si;
            pid_t c = clone(one, stk + sizeof(stk), CLONE_VM | SIGCHLD, NULL);
            if (!strcmp(mode, "cloneret")) waitpid(c, NULL, 0);
            else waitid(P_PID, c, &si, WEXITED | WNOWAIT);
            o("c2");
            execl("/bin/true", "true", (char *)NULL);
            _exit(127);
        }
        waitpid(f, &status, 0);
    }
    if (WIFSIGNALED(status)) { printf("killed=%d\n", WTERMSIG(status)); return 1; }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 0;
}
"""


def _kcmp_answers():
    """Whether this host's kcmp works: without it every build takes as the no-kcmp one does."""
    number = {"x86_64": 312, "aarch64": 272}.get(os.uname().machine)
    libc = ctypes.CDLL(None, use_errno=True)
    return number is not None and libc.syscall(number, os.getpid(), os.getpid(), 1, 0, 0) == 0


KCMP = _kcmp_answers()

#: The page's builds: the pid-only build reads its pid per open by design, before the guard (UX-1788).
PAGED = {"page": [], "page-no-kcmp": ["-DHOOK_NO_KCMP"]}
#: Where the take's identity is asked of kcmp, and where it cannot be.
BUILDS = {**PAGED, **({"pid-only": ["-DHOOK_PID_ONLY"]} if KCMP else {})}
#: An owner's leaving needs neither.
LEAVING = {**BUILDS, "pid-only-no-kcmp": ["-DHOOK_PID_ONLY", "-DHOOK_NO_KCMP"]}


def _build(where, flags):
    hook = where / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", *flags, "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    (where / "program.c").write_text(PROGRAM_C)
    subprocess.run([CC, "-O2", "-pthread", "-o", str(where / "program"), str(where / "program.c")], check=True)
    return str(hook), str(where / "program")


@pytest.fixture(scope="module", params=list(PAGED))
def paged(request, tmp_path_factory):
    return request.param, *_build(tmp_path_factory.mktemp("paged"), PAGED[request.param])


@pytest.fixture(scope="module", params=list(BUILDS))
def built(request, tmp_path_factory):
    return request.param, *_build(tmp_path_factory.mktemp("built"), BUILDS[request.param])


@pytest.fixture(scope="module", params=list(LEAVING))
def leaving(request, tmp_path_factory):
    return request.param, *_build(tmp_path_factory.mktemp("leaving"), LEAVING[request.param])


def _run(hook, argv, cwd):
    for name in ("r1", "r2", "r3", "c1", "c2", "c3"):
        (cwd / name).write_text("")
    log = cwd / "trace.log"
    log.unlink(missing_ok=True)
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    env.pop("BST_TRACE_OPENS_SEEN", None)
    run = subprocess.run(argv, env=env, cwd=cwd, capture_output=True, text=True, timeout=60)
    return run, tracer.parse_open_records(log.read_text()).get("f.bst") if log.exists() else None


@pytest.mark.parametrize("mode", ["owner", "vfork", "clone", "forkvfork"])
def test_an_open_in_a_window_already_taken_makes_no_syscall_inside_the_hook(paged, tmp_path, mode):
    """A process killed on any syscall but the open's own, after the window is taken: owner, vfork, CLONE_VM child."""
    _kind, hook, program = paged
    if _run(hook, [program, "probe"], tmp_path)[0].returncode != 0:
        pytest.skip(NO_SECCOMP)
    run, _opens = _run(hook, [program, mode, str(tmp_path / "c1"), str(tmp_path / "c2")], tmp_path)
    assert run.returncode == 0, (run.returncode, run.stdout)


def test_a_fork_childs_vfork_child_takes_its_window_under_the_fork_childs_identity(built, tmp_path):
    """`vthr.c`: F's c2 c3 r2 and V's c1 r3 under F; without kcmp V takes as itself, F's thread's opens with it."""
    kind, hook, program = built
    run, opens = _run(hook, [program, "vthr"], tmp_path)
    child = re.search(r"child=(\d+)", run.stdout).group(1)
    counted = {pid: n for pid, n in opens["relative_by_pid"].items() if n}
    told = KCMP and kind != "page-no-kcmp"
    assert counted.pop(child) == (5 if told else 1) and sorted(counted.values()) == ([1] if told else [1, 4]), opens


def test_two_vfork_children_of_a_fork_child_take_its_window_once(built, tmp_path):
    """`ffvv.c`, 20 runs: the children's six opens in F's one window, UX-1787 losing one at most. Without kcmp each
    child takes in turn, and a hand-off racing an open loses one child's in about 1 of 100 runs (UX-1789)."""
    kind, hook, program = built
    told = KCMP and kind != "page-no-kcmp"
    seen = []
    for _ in range(20):
        _run_, opens = _run(hook, [program, "ffvv"], tmp_path)
        counted = [n for n in opens["relative_by_pid"].values() if n]
        seen.append((len(counted), sum(counted) >= 7 and max(counted) >= 6) if told else sum(counted) >= 7)
    assert seen == [(2, True)] * 20 if told else seen.count(True) >= 18, seen


def test_an_owner_that_execs_hands_its_window_to_the_child_still_in_its_memory(leaving, tmp_path):
    """The child's c1 c2, opened after its creator's exec, are written at its `_exit` under its own pid."""
    _kind, hook, program = leaving
    _run_, opens = _run(hook, [program, "leaves"], tmp_path)
    assert {str(tmp_path / "c1"), str(tmp_path / "c2")} <= set(opens["paths"]), sorted(opens["paths"])


def test_a_fork_child_writes_the_window_its_clone_vm_child_took_and_left_by_returning(built, tmp_path):
    """Without kcmp the child takes it as itself, then returns past `_exit`; the fork child's exec writes c1 c2, the
    child reaped or still a zombie.
    With neither kcmp nor the page the fork child folds into its parent's window, as on main."""
    _kind, hook, program = built
    for mode in ("cloneret", "cloneretz"):
        _run_, opens = _run(hook, [program, mode], tmp_path)
        assert {str(tmp_path / "c1"), str(tmp_path / "c2")} <= set(opens["paths"]), (mode, sorted(opens["paths"]))


def test_a_fork_child_of_a_stalled_take_waits_for_it_once(tmp_path_factory, tmp_path):
    """The pid-only latch, copied held into a fork child: it waits once, then 50 opens wait not at all."""
    if not KCMP:
        pytest.skip("kcmp does not answer on this host")
    hook, program = _build(tmp_path_factory.mktemp("stall"), BUILDS["pid-only"])
    if _run(hook, [program, "probe"], tmp_path)[0].returncode != 0:
        pytest.skip(NO_SECCOMP)
    run, _opens = _run(hook, [program, "stalltake"], tmp_path)
    assert run.returncode == 0 and int(re.search(r"ms=(\d+)", run.stdout).group(1)) < 1000, run


@pytest.mark.parametrize("jailed", [False, True])
def test_an_open_beside_a_slow_take_waits_for_it_rather_than_releasing_it(built, tmp_path, jailed):
    """A CLONE_VM child's take flushes for 400 ms; its creator's c2 then lands in the window it took, never erased.
    Jailed, the creator waits from a chroot without /proc, its own records written under the jail."""
    _kind, hook, program = built
    if _run(hook, [program, "probe"], tmp_path)[0].returncode != 0:
        pytest.skip(NO_SECCOMP)
    jail = tmp_path / "jail"
    (jail / str(tmp_path).lstrip("/")).mkdir(parents=True)
    argv = [program, "slowtake", str(tmp_path / "c1"), str(tmp_path / "c2"), *([str(jail)] if jailed else [])]
    run, _opens = _run(hook, argv, tmp_path)
    if run.returncode == 6:
        pytest.skip("chroot needs CAP_SYS_CHROOT")
    logs = [tmp_path / "trace.log", jail / str(tmp_path).lstrip("/") / "trace.log"]
    opens = tracer.parse_open_records("".join(p.read_text() for p in logs if p.exists()))["f.bst"]
    assert run.returncode == 0 and {str(tmp_path / "c1"), str(tmp_path / "c2")} <= set(opens["paths"]), (run, opens)


def test_an_open_beside_a_take_whose_taker_died_releases_it(built, tmp_path):
    """A CLONE_VM child killed mid-take, a zombie not yet reaped: its creator takes, its c2 written."""
    _kind, hook, program = built
    if _run(hook, [program, "probe"], tmp_path)[0].returncode != 0:
        pytest.skip(NO_SECCOMP)
    run, opens = _run(hook, [program, "killtake", str(tmp_path / "c1"), str(tmp_path / "c2")], tmp_path)
    assert run.returncode == 0 and str(tmp_path / "c2") in opens["paths"], (run, opens)


def test_sharing_processes_opening_at_once_lose_no_count(built, tmp_path):
    """UX-1787: the owner's r1 and its four sharing children's 8000, every one counted."""
    _kind, hook, program = built
    _run_, opens = _run(hook, [program, "selfrace"], tmp_path)
    assert opens["relative"] == 8001, opens["relative_by_pid"]


def test_a_take_whose_thread_died_in_a_live_process_is_released(built, tmp_path):
    """A thread killed mid-take, its process alive: another of its threads takes, its c2 written."""
    _kind, hook, program = built
    if _run(hook, [program, "probe"], tmp_path)[0].returncode != 0:
        pytest.skip(NO_SECCOMP)
    run, opens = _run(hook, [program, "threadkill", str(tmp_path / "c1"), str(tmp_path / "c2")], tmp_path)
    assert run.returncode == 0 and str(tmp_path / "c2") in opens["paths"], (run, opens)


def test_an_open_beside_a_take_nobody_finishes_waits_a_second_at_most(built, tmp_path):
    """F's take is left by siglongjmp, its taker alive in F's memory: F's thread opens c2 after a bounded wait,
    recorded as main's fold would, never blocking the build."""
    _kind, hook, program = built
    if _run(hook, [program, "probe"], tmp_path)[0].returncode != 0:
        pytest.skip(NO_SECCOMP)
    run, opens = _run(hook, [program, "jumpout", str(tmp_path / "c1"), str(tmp_path / "c2")], tmp_path)
    waited = int(re.search(r"ms=(\d+)", run.stdout).group(1))
    assert run.returncode == 0 and waited < 3000 and str(tmp_path / "c2") in opens["paths"], (waited, run, opens)


@pytest.mark.parametrize("kind", ["page", "pid-only"])
def test_two_vfork_children_reading_one_copied_word_take_it_once(tmp_path_factory, tmp_path, kind):
    """V2 holds its read of F's copied word 200 ms in a trapped kcmp while V1 takes it: F keeps one image."""
    if not KCMP:
        pytest.skip("kcmp does not answer on this host")
    hook, program = _build(tmp_path_factory.mktemp("dkcmp"), BUILDS[kind])
    if _run(hook, [program, "probe"], tmp_path)[0].returncode != 0:
        pytest.skip(NO_SECCOMP)
    names = [str(tmp_path / n) for n in ("c1", "c2", "c3")]
    run, _opens = _run(hook, [program, "dkcmp", *names], tmp_path)
    child = re.search(r"child=(\d+)", run.stdout).group(1)
    images = set(re.findall(rf"^OPENS pid={child} .* img=(\w+)$", (tmp_path / "trace.log").read_text(), re.M))
    assert run.returncode == 0 and len(images) == 1, (images, run)


def test_an_owner_that_execs_mid_take_still_writes_the_window(built, tmp_path):
    """F's thread's vfork child V holds the take (a 400 ms flush) when F execs: c1 and V's later c2 are written."""
    _kind, hook, program = built
    if _run(hook, [program, "probe"], tmp_path)[0].returncode != 0:
        pytest.skip(NO_SECCOMP)
    run, opens = _run(hook, [program, "vexec", str(tmp_path / "c1"), str(tmp_path / "c2")], tmp_path)
    assert run.returncode == 0 and {str(tmp_path / "c1"), str(tmp_path / "c2")} <= set(opens["paths"]), (run, opens)
