"""UX-1788: a seeded walk over one memory's actors, a fault trapped at a syscall the hook makes inside an open.
Claims, per seed: (1) every path an open returned for is in the log under its memory's key, and under no other pid;
(2) every block's `unique=` is its path lines; (3) no open waits more than 100 ms beyond its own stall. Black-box:
only the trace log and the program's own lines are read.

Actors: P opens before forking F; F, two threads of F, V (a thread's vfork child), C (a thread's CLONE_VM child) and
G (F's later fork child, from a thread) open unique paths. Keys: P for P, F for F's memory, G for G. A turn and a lock
serialise the inserts (UX-1749 kept out); a stalled actor hands both on and takes the lock back before the hook
resumes. V and C are made by threads that open nothing, since they share that thread's TLS.

Faults: seccomp RET_TRAP on one syscall of the faulted actor's first open, which is its memory's first; the handler
kills (a thread exits alone), siglongjmps, execs, has a helper SIGSTOP the actor's process or the walk's group for
1.5 s, or answers kcmp EPERM. Excused: an actor's opens after its fault; a killed G's paths; where kcmp is refused or
absent, a sharer's own pid as its memory's key, and in the pid-only build any key (UX-1789).
"""

import concurrent.futures
import ctypes
import os
import pathlib
import random
import re
import shutil
import subprocess
import tempfile

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
NO_SECCOMP = "seccomp cannot install a filter on this host"
NO_KCMP = "kcmp does not answer on this host"

PROGRAM_C = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <pthread.h>
#include <sched.h>
#include <setjmp.h>
#include <signal.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>
#if defined(__x86_64__)
#define ARG(uc, i) ((long[]){(uc)->uc_mcontext.gregs[REG_RDI], (uc)->uc_mcontext.gregs[REG_RSI], \
    (uc)->uc_mcontext.gregs[REG_RDX], (uc)->uc_mcontext.gregs[REG_R10], (uc)->uc_mcontext.gregs[REG_R8]}[i])
#define RET(uc, r) ((uc)->uc_mcontext.gregs[REG_RAX] = (r))
#elif defined(__aarch64__)
#define ARG(uc, i) ((long)(uc)->uc_mcontext.regs[i])
#define RET(uc, r) ((uc)->uc_mcontext.regs[0] = (r))
#endif
#define MAGIC 0x5eed0000L /* in a syscall's sixth register: let through, so a handler can make the call itself */
enum { P, F, T1, T2, V, C, G, FORK, NA };
enum { KILL, JUMP, EXEC, STOP, REFUSE, NONE };
#define MAXS 32
struct shared { volatile int turn, busy, leaving, fired, stop_req, resumed, done, dead[NA], handed[MAXS]; };
static struct shared *sh;
static int nsteps, step_actor[MAXS], fault_actor = -1, fault_nr = -1, fault_kind = NONE, group_stop, fault_step = -1;
static char paths[MAXS][320];
static volatile int armed = -1, refused, traps;
static volatile int cur_step[NA];
static volatile pid_t mypid[NA];
static pid_t pgid;
static sigjmp_buf jb[NA];
static long raw(long nr, long a, long b, long c, long d, long e) {
    int saved = errno;
    long r = syscall(nr, a, b, c, d, e, MAGIC);
    if (r == -1) r = -errno;
    errno = saved;
    return r;
}
static long now_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000L + t.tv_nsec; }
static void nap(long ns) { struct timespec t = {ns / 1000000000L, ns % 1000000000L}; nanosleep(&t, NULL); }
static void say(const char *fmt, ...) {
    char b[600];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(b, sizeof(b), fmt, ap);
    va_end(ap);
    if (n > 0) raw(SYS_write, 1, (long)b, n < (int)sizeof(b) ? n : (int)sizeof(b) - 1, 0, 0);
}
static int lock_within(long ns) {
    long end = now_ns() + ns;
    for (;;) {
        int z = 0;
        if (__atomic_compare_exchange_n(&sh->busy, &z, 1, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) return 1;
        if (now_ns() > end) return 0;
        nap(100000);
    }
}
static void unlock(void) { __atomic_store_n(&sh->busy, 0, __ATOMIC_RELEASE); }
static void advance(int s) { /* the turn passes over a dead actor's steps */
    int t = s + 1;
    while (t < nsteps && sh->dead[step_actor[t]]) t++;
    __atomic_store_n(&sh->turn, t, __ATOMIC_RELEASE);
}
static void await_turn(int s) { while (__atomic_load_n(&sh->turn, __ATOMIC_ACQUIRE) < s) nap(100000); }
static void on_sys(int sig, siginfo_t *si, void *ucv) {
    ucontext_t *uc = ucv;
    long nr = si->si_syscall;
    int a = armed;
    (void)sig;
    traps++;
    if (nr == SYS_kcmp && refused) { RET(uc, -EPERM); return; }
    if (a < 0 || sh->fired) { RET(uc, raw(nr, ARG(uc, 0), ARG(uc, 1), ARG(uc, 2), ARG(uc, 3), ARG(uc, 4))); return; }
    sh->fired = 1;
    int s = cur_step[a];
    say("FAULT a=%d s=%d nr=%ld kind=%d pid=%d\n", a, s, nr, fault_kind, (int)mypid[a]);
    if (fault_kind == REFUSE) { refused = 1; RET(uc, -EPERM); return; }
    if (fault_kind == JUMP) siglongjmp(jb[a], 1);
    if (fault_kind == STOP) { /* hands the turn and the lock on, is stopped 1.5 s, takes the lock back */
        long hs = now_ns();
        sh->handed[s] = 1;
        advance(s);
        unlock();
        sh->resumed = 0;
        sh->stop_req = group_stop ? -pgid : mypid[a];
        while (!sh->resumed && now_ns() < hs + 5000000000L) nap(1000000);
        int relocked = lock_within(3000000000L);
        say("STALL a=%d s=%d hs=%ld he=%ld relocked=%d\n", a, s, hs, now_ns(), relocked);
        RET(uc, raw(nr, ARG(uc, 0), ARG(uc, 1), ARG(uc, 2), ARG(uc, 3), ARG(uc, 4)));
        return;
    }
    sh->dead[a] = 1;
    advance(s);
    if (fault_kind == EXEC && (a == V || a == C)) sh->leaving = a; /* its creator unlocks once it has left */
    else unlock();
    if (fault_kind == EXEC) { char *argv[] = {"/bin/true", NULL}; execve("/bin/true", argv, environ); }
    if (a == T1 || a == T2) for (;;) raw(SYS_exit, 0, 0, 0, 0, 0); /* the thread alone */
    raw(SYS_kill, mypid[a], SIGKILL, 0, 0, 0);
    for (;;) pause();
}
static int trap_install(int nr) { /* this task's syscall nr goes to on_sys; an mmap only when anonymous (fd -1) */
    unsigned a4 = offsetof(struct seccomp_data, args) + 4 * 8, a5 = offsetof(struct seccomp_data, args) + 5 * 8;
    struct sock_filter plain[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (unsigned)nr, 0, 3),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, a5),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (unsigned)MAGIC, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_filter anon[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (unsigned)nr, 0, 5),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, a4),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, 0xffffffffu, 0, 3),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, a5),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, (unsigned)MAGIC, 1, 0),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {6, plain};
    if (nr == SYS_mmap) p = (struct sock_fprog){8, anon};
    return prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p);
}
static int do_open(int a, int s) { /* holds the lock across the open; prints the open's own duration */
    lock_within(1L << 62);
    cur_step[a] = s;
    if (s == fault_step) { if (trap_install(fault_nr)) say("NOFILTER\n"); armed = a; }
    long t0 = now_ns();
    int fd = -1;
    if (sigsetjmp(jb[a], 1) == 0) {
        fd = open(paths[s], O_RDONLY);
    } else {
        armed = -1;
        sh->dead[a] = 1;
        unlock();
        if (!sh->handed[s]) advance(s);
        say("JUMPED a=%d s=%d\n", a, s);
        return -1;
    }
    long t1 = now_ns();
    armed = -1;
    if (fd >= 0) raw(SYS_close, fd, 0, 0, 0, 0);
    say("OPEN a=%d s=%d pid=%d t0=%ld t1=%ld ok=%d path=%s\n", a, s, (int)mypid[a], t0, t1, fd >= 0, paths[s]);
    unlock();
    if (!sh->handed[s]) advance(s);
    return 0;
}
static void run_actor(int a) {
    for (int s = 0; s < nsteps; s++) {
        if (step_actor[s] != a) continue;
        if (sh->dead[a]) return;
        await_turn(s);
        if (do_open(a, s) < 0) return;
    }
}
static void leave(int a) { /* a sharer leaves holding the lock, so its leaving write meets no insert */
    lock_within(1L << 62);
    sh->leaving = a;
    _exit(0);
}
static void left(int a) { if (sh->leaving == a) { sh->leaving = -1; unlock(); } }
static int first_step(int a) { for (int s = 0; s < nsteps; s++) if (step_actor[s] == a) return s; return -1; }
static void *thread_actor(void *a) { run_actor((int)(long)a); return NULL; }
static void *vforker(void *x) { /* V shares this thread's TLS, so this thread opens nothing */
    int s = first_step(V);
    if (s < 0) return x;
    await_turn(s);
    pid_t v = vfork();
    if (v == 0) { mypid[V] = (pid_t)raw(SYS_getpid, 0, 0, 0, 0, 0); say("PID a=%d pid=%d\n", V, (int)mypid[V]); run_actor(V); leave(V); }
    left(V);
    waitpid(v, NULL, 0);
    return x;
}
static int c_main(void *x) { mypid[C] = (pid_t)raw(SYS_getpid, 0, 0, 0, 0, 0); say("PID a=%d pid=%d\n", C, (int)mypid[C]); run_actor(C); leave(C); return x != NULL; }
static void *cloner(void *x) { /* C shares this thread's TLS, so this thread opens nothing */
    int s = first_step(C);
    if (s < 0) return x;
    char *stk = malloc(1 << 18);
    await_turn(s);
    pid_t c = clone(c_main, stk + (1 << 18), CLONE_VM | SIGCHLD, NULL);
    waitpid(c, NULL, 0);
    left(C);
    return x;
}
static void helper(void) { /* outside the walk's process group: stops the target 1.5 s, then continues it */
    raw(SYS_setpgid, 0, 0, 0, 0, 0);
    while (!sh->done) {
        int t = sh->stop_req;
        if (!t) { nap(1000000); continue; }
        long s = now_ns();
        raw(SYS_kill, t, SIGSTOP, 0, 0, 0);
        nap(1500000000L);
        raw(SYS_kill, t, SIGCONT, 0, 0, 0);
        say("STOP target=%d s=%ld e=%ld\n", t, s, now_ns());
        sh->stop_req = 0;
        sh->resumed = 1;
    }
    raw(SYS_exit_group, 0, 0, 0, 0, 0);
}
static void *forker(void *x) { /* G forks from a thread that opens nothing, so never copies a guard left set */
    int s = first_step(FORK);
    await_turn(s);
    pid_t g = fork();
    if (g == 0) { mypid[G] = (pid_t)raw(SYS_getpid, 0, 0, 0, 0, 0); say("PID a=%d pid=%d\n", G, (int)mypid[G]); run_actor(G); exit(0); }
    advance(s);
    waitpid(g, NULL, 0);
    return x;
}
static void f_main(void) {
    pthread_t t[5];
    mypid[F] = mypid[T1] = mypid[T2] = (pid_t)raw(SYS_getpid, 0, 0, 0, 0, 0);
    say("PID a=%d pid=%d\n", F, (int)mypid[F]);
    pthread_create(&t[0], NULL, thread_actor, (void *)(long)T1);
    pthread_create(&t[1], NULL, thread_actor, (void *)(long)T2);
    pthread_create(&t[2], NULL, vforker, NULL);
    pthread_create(&t[3], NULL, cloner, NULL);
    pthread_create(&t[4], NULL, forker, NULL);
    run_actor(F);
    for (int i = 0; i < 5; i++) pthread_join(t[i], NULL);
    exit(0);
}
static int named(const char *n) {
    static const struct { const char *n; int nr; } nrs[] = {
        {"mmap", SYS_mmap}, {"getrandom", SYS_getrandom}, {"kcmp", SYS_kcmp}, {"getppid", SYS_getppid},
        {"getpid", SYS_getpid}, {"gettid", SYS_gettid}, {"close", SYS_close}, {"writev", SYS_writev},
    };
    for (unsigned i = 0; i < sizeof(nrs) / sizeof(nrs[0]); i++) if (!strcmp(nrs[i].n, n)) return nrs[i].nr;
    return -1;
}
int main(int argc, char **argv) { /* walk DIR ORDER ACTOR NR KIND SCOPE | probe */
    struct sigaction sa = {0};
    struct rlimit nocore = {0, 0};
    sa.sa_sigaction = on_sys;
    sa.sa_flags = SA_SIGINFO | SA_NODEFER;
    sigaction(SIGSYS, &sa, NULL);
    setrlimit(RLIMIT_CORE, &nocore); /* an exec'd image keeps the filter and dies of SIGSYS */
    sh = mmap(NULL, sizeof(*sh), PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANONYMOUS, -1, 0);
    sh->leaving = -1;
    if (!strcmp(argv[1], "probe")) {
        long want = raw(SYS_getppid, 0, 0, 0, 0, 0);
        if (trap_install(SYS_getppid)) return 3;
        return syscall(SYS_getppid) == want && traps == 1 ? 0 : 4;
    }
    if (argc < 7) return 2;
    static const char *kinds[] = {"kill", "jump", "exec", "stop", "eperm"};
    int counts[NA] = {0};
    nsteps = (int)strlen(argv[2]);
    for (int s = 0; s < nsteps; s++) {
        step_actor[s] = argv[2][s] - '0';
        snprintf(paths[s], sizeof(paths[s]), "%s/a%d_%d", argv[1], step_actor[s], counts[step_actor[s]]++);
    }
    fault_actor = atoi(argv[3]);
    fault_nr = named(argv[4]);
    for (int k = 0; k < 5; k++) if (!strcmp(argv[5], kinds[k])) fault_kind = k;
    group_stop = !strcmp(argv[6], "group");
    fault_step = fault_actor >= 0 ? first_step(fault_actor) : -1;
    pgid = (pid_t)raw(SYS_getpgid, 0, 0, 0, 0, 0);
    mypid[P] = (pid_t)raw(SYS_getpid, 0, 0, 0, 0, 0);
    say("PID a=%d pid=%d\n", P, (int)mypid[P]);
    pid_t h = fork();
    if (h == 0) helper();
    do_open(P, 0); /* step 0 is P's, before the fork */
    pid_t f = fork();
    if (f == 0) f_main();
    waitpid(f, NULL, 0);
    sh->done = 1;
    waitpid(h, NULL, 0);
    return 0;
}
"""

ACTORS = ("P", "F", "T1", "T2", "V", "C", "G")
P, F, T1, T2, V, C, G, FORK = range(8)
SHARERS = (F, T1, T2, V, C)  # F's memory
KINDS = ("kill", "jump", "exec", "stop", "eperm")
NRS = ("mmap", "getrandom", "kcmp", "getppid", "getpid", "gettid", "close", "writev")
#: Exec only leaves a process, never one thread of F; F's main thread is never killed (it reaps the walk).
FAULTED = {"kill": (T1, T2, V, C, G), "jump": (F, T1, T2, V, C, G), "exec": (V, C, G), "stop": (F, T1, T2, V, C, G)}
FAULTED["eperm"] = FAULTED["stop"]
#: The page's build, and the pid-only one where kcmp answers; 40 seeds in all.
BUILDS = {"page": ([], range(0, 20)), "pid-only": (["-DHOOK_PID_ONLY"], range(20, 40))}
SLACK_NS = 100_000_000
SHM = os.access("/dev/shm", os.W_OK | os.X_OK)


def _kcmp_answers():
    number = {"x86_64": 312, "aarch64": 272}.get(os.uname().machine)
    libc = ctypes.CDLL(None, use_errno=True)
    return number is not None and libc.syscall(number, os.getpid(), os.getpid(), 1, 0, 0) == 0


KCMP = _kcmp_answers()


def walk(seed):
    """Seed -> (order, actor, nr, kind, scope): the faulted actor's first open is the trapped one, and it opens first
    in its memory; a fault in G lets the seed pick F's first opener, V among them. Each kind meets 4 syscalls a
    build, all 8 over the two."""
    rng = random.Random(seed)
    k, slot, build = seed % len(KINDS), seed % 20 // len(KINDS), seed // 20 % 2
    kind = KINDS[k]
    actor = rng.choice(FAULTED[kind])
    nr = "kcmp" if kind == "eperm" else NRS[(k + 2 * slot + build) % len(NRS)]
    scope = rng.choice(("actor", "group"))
    first = actor if actor in SHARERS else SHARERS[seed // len(KINDS) % len(SHARERS)]
    rest = [a for a in SHARERS for _ in range(2)]
    rest.remove(first)
    rng.shuffle(rest)
    order = [first, *rest]
    at = rng.randrange(len(order) + 1)
    order.insert(at, FORK)
    for _ in range(2):
        order.insert(rng.randrange(at + 1, len(order) + 1), G)
    return "".join(map(str, [P, *order])), actor, nr, kind, scope


def _build(where, flags):
    hook = where / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", *flags, "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    (where / "walk.c").write_text(PROGRAM_C)
    subprocess.run([CC, "-O2", "-pthread", "-o", str(where / "walk"), str(where / "walk.c")], check=True)
    return str(hook), str(where / "walk")


def _env(hook, log):
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="w.bst")
    env.pop("BST_TRACE_OPENS_SEEN", None)
    return env


def _overlap(t0, t1, spans):
    """Nanoseconds of [t0, t1] inside the union of spans."""
    total, edge = 0, t0
    for s, e in sorted(spans):
        s, e = max(s, edge), min(e, t1)
        if e > s:
            total, edge = total + e - s, e
    return total


def _blocks(text):
    """(pid, unique=, path lines before the next non-path line) per OPENS header."""
    lines, out = text.splitlines(), []
    for i, line in enumerate(lines):
        head = re.match(r"OPENS pid=(\d+) .*?unique=(\d+) ", line)
        if head:
            n = 0
            while i + 1 + n < len(lines) and lines[i + 1 + n].startswith("/"):
                n += 1
            out.append((int(head.group(1)), int(head.group(2)), lines[i + 1 : i + 1 + n]))
    return out


def judge(stdout, log_text, root, pid_only=False, kcmp=True):
    """The claims broken by one run: (1) lost, wrong-key, two-keys; (2) unique; (3) wait; each with a sample."""
    fields = [dict(re.findall(r"(\w+)=(\S+)", line), tag=line.split(" ", 1)[0]) for line in stdout.splitlines()]
    pids = {int(f["a"]): int(f["pid"]) for f in fields if f["tag"] == "PID"}
    if P not in pids or F not in pids or "NOFILTER" in stdout:
        return [f"harness: the walk did not run: {stdout[-200:]!r}"]
    faults = [f for f in fields if f["tag"] == "FAULT"]
    keys = {P: {pids[P]}, G: {pids.get(G)}, **{a: {pids[F]} for a in SHARERS}}
    blind = {pids[a] for a in (V, C) if a in pids} if not kcmp else set()
    blind |= {int(f["pid"]) for f in faults if KINDS[int(f["kind"])] == "eperm" and int(f["a"]) in (V, C)}
    for a in SHARERS:  # a sharer that cannot ask kcmp cannot tell its memory's owner
        keys[a] = keys[a] | blind
    if pid_only and any(KINDS[int(f["kind"])] == "eperm" for f in faults):  # no kcmp, no memory told: any key
        keys = dict.fromkeys(keys, set(pids.values()))
    excused = {G} if any(KINDS[int(f["kind"])] == "kill" and int(f["a"]) == G for f in faults) else set()
    seen = {}
    broken = []
    for pid, unique, paths in _blocks(log_text):
        if unique != len(paths):
            broken.append(f"unique: pid={pid} unique={unique} lines={len(paths)}")
        for path in paths:
            seen.setdefault(path, set()).add(pid)
    spans = [(int(f["s"]), int(f["e"]), int(f["target"])) for f in fields if f["tag"] == "STOP"]
    stalls = {(int(f["a"]), int(f["s"])): (int(f["hs"]), int(f["he"])) for f in fields if f["tag"] == "STALL"}
    for f in (f for f in fields if f["tag"] == "OPEN"):
        a, s, pid, t0, t1 = (int(f[k]) for k in ("a", "s", "pid", "t0", "t1"))
        name = f"{ACTORS[a]}:{os.path.relpath(f['path'], root)}"
        if a not in excused:
            under = seen.get(f["path"], set())
            claim = (
                "lost" if not under else "wrong-key" if not under & keys[a] else "two-keys" if under - keys[a] else ""
            )
            if claim:
                broken.append(f"{claim}: {name} want={sorted(keys[a])} under={sorted(under)}")
        own = [(b, e) for b, e, target in spans if target < 0 or target == pid]
        own += [stalls[(a, s)]] if (a, s) in stalls else []
        waited = t1 - t0 - _overlap(t0, t1, own)
        if waited > SLACK_NS:
            broken.append(f"wait: {name} {(t1 - t0) / 1e6:.1f} ms, {waited / 1e6:.1f} beyond its stall")
    return broken


def run_seed(hook, program, root, seed, pid_only=False):
    order, actor, nr, kind, scope = walk(seed)
    where = root / f"seed{seed}"
    where.mkdir()
    counts = {}
    for a in map(int, order):
        if a != FORK:
            (where / f"a{a}_{counts.get(a, 0)}").write_text("")
            counts[a] = counts.get(a, 0) + 1
    log = where / "trace.log"
    argv = [program, str(where), order, str(actor), nr, kind, scope]
    head = f"seed {seed} ({ACTORS[actor]} {nr} {kind} {scope} order={order})"
    try:
        run = subprocess.run(
            argv, env=_env(hook, log), cwd=where, capture_output=True, text=True, timeout=40, start_new_session=True
        )
    except subprocess.TimeoutExpired:
        return head, ["hang: the walk did not finish in 40 s"]
    head += " fired" if "FAULT " in run.stdout else " unfired"
    broken = [] if run.returncode == 0 else [f"exit: {run.returncode}"]
    broken += judge(run.stdout, log.read_text() if log.exists() else "", where, pid_only, KCMP)
    return head, broken


@pytest.fixture
def quick(tmp_path):
    """Where the walk opens its paths and the hook writes its log: a tmpfs, for G's first open writes the copy it
    inherited, and on a disk that write can wait for the ext4 journal (UX-4600: 334 ms), which is no wait of the
    hook's. `tmp_path` where this host has no writable one."""
    if not SHM:
        yield tmp_path
        return
    with tempfile.TemporaryDirectory(prefix="bga-walk-", dir="/dev/shm") as held:
        yield pathlib.Path(held)


def test_the_walk_keeps_off_the_disk(quick, tmp_path):
    want = "/dev/shm" if SHM else tmp_path
    assert os.stat(quick).st_dev == os.stat(want).st_dev, f"the walk's log is on a disk: {quick}"


@pytest.mark.parametrize("build", list(BUILDS))
def test_every_open_lands_in_the_window_its_memory_installed(build, tmp_path, quick):
    """20 seeds a build, 4 at a time; every broken claim of every seed is reported."""
    flags, seeds = BUILDS[build]
    if build == "pid-only" and not KCMP:
        pytest.skip(NO_KCMP)
    hook, program = _build(tmp_path, flags)
    if subprocess.run([program, "probe"], env=_env(hook, tmp_path / "probe.log"), cwd=tmp_path).returncode != 0:
        pytest.skip(NO_SECCOMP)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda seed: run_seed(hook, program, quick, seed, bool(flags)), seeds))
    red = [f"{head}: {'; '.join(broken[:3])}" for head, broken in results if broken]
    assert not red, f"{len(red)}/{len(results)} seeds red:\n" + "\n".join(red)
