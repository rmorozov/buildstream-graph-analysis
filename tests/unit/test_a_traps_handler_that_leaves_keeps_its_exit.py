"""UX-3100, UX-3101, UX-3102: the hook knows a seccomp trap's handler from every other way into its own calls.

The real hook: a program whose SIGSYS handler leaves ends as it does with no hook, three processes on one storage lose no
path, and a nested trap goes no deeper than on a hook that reads no stack.
"""

import itertools
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools.bst_native_build_tracer import read_opens

HOOK = REPO / "tools" / "native_trace" / "hook.c"
CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

ACTOR = r"""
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
#include <sys/syscall.h>
#include <sys/time.h>
#include <sys/wait.h>
#include <ucontext.h>
#include <unistd.h>

static int is(const char *a, const char *b) { return strcmp(a, b) == 0; }
static sigjmp_buf back;
static const char *leaves;
static int many;
static int entered;

static void name(char *at, const char *stem, int i) { /* no stdio: other processes may be on this storage */
    size_t len = strlen(stem);
    memcpy(at, stem, len);
    for (int unit = 1000; unit > 0; unit /= 10) at[len++] = (char)('0' + i / unit % 10);
    at[len] = '\0';
}
static void opens(const char *stem, int from, int n) {
    char path[256];
    for (int i = from; i < from + n; i++) {
        name(path, stem, i);
        open(path, O_RDONLY);
    }
}

static void traps_of(int nr, unsigned fd, int any) {
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, nr, 0, 3),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, args)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, fd, 0, any ? 0 : 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_TRAP),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog all = {6, f};
    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
    if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &all)) _exit(99);
}
static void traps(int nr) { traps_of(nr, 0, 1); }

static void sys_leaves(int sig) {
    volatile char room[12000]; /* the trap's frame is pages away */
    room[0] = (char)sig;
    if (is(leaves, "_exit")) _exit(161);
    if (is(leaves, "exit")) exit(161);
    if (is(leaves, "exec")) { execl("/no/such", "such", NULL); _exit(161); }
    if (is(leaves, "opens")) { opens("/no/h", 0, 3); _exit(161); }
}
static void on(void (*handler)(int), int flags, const char *by) {
    struct sigaction act = {.sa_handler = handler, .sa_flags = flags};
    if (is(by, "signal")) signal(SIGSYS, handler);
    else if (is(by, "sigaction")) sigaction(SIGSYS, &act, NULL);
    else if (is(by, "info")) { /* the trap says what it is; every signal is held in it */
        act.sa_flags |= SA_SIGINFO;
        sigfillset(&act.sa_mask);
        sigaction(SIGSYS, &act, NULL);
    } else { /* as a language's runtime installs its own; the restorer is what libc gave */
        long kernel[4];
        sigaction(SIGSYS, &act, NULL);
        syscall(SYS_rt_sigaction, SIGSYS, NULL, kernel, 8L);
        signal(SIGSYS, SIG_DFL);
        syscall(SYS_rt_sigaction, SIGSYS, kernel, NULL, 8L);
    }
}

__attribute__((noinline)) static void deeper(int frames, int n) {
    volatile char room[512];
    room[0] = (char)frames;
    if (frames > 0) deeper(frames - 1, n);
    else opens("/no/d", n, 1);
    room[1] = room[0];
}

static int room; /* the handler's own frame: past the hook's reach it hides the trap's */
static int hides; /* its frame no longer reads as a system call's */
static void sys_nests(int sig, siginfo_t *info, void *at) {
    (void)info;
#if defined(__x86_64__)
    if (hides) ((ucontext_t *)at)->uc_mcontext.gregs[REG_RCX] = 0;
#else
    (void)at;
#endif
    volatile char *own = __builtin_alloca(room + 1);
    own[0] = (char)sig;
    entered++;
    opens("/no/h", 0, many);
    own[room] = own[0];
}
static void sys_vforks(int sig) { /* its child leaves where the mask may not be asked for; the opens are its creator's */
    pid_t child = vfork();
    if (child == 0) {
        traps(SYS_rt_sigprocmask);
        _exit(6);
    }
    waitpid(child, &entered, 0);
    entered = WIFEXITED(entered) ? WEXITSTATUS(entered) : sig;
}
static void leaves_now(int sig) { (void)sig; _exit(5); }
static void leaves_told(int sig, siginfo_t *info, void *at) { (void)sig; (void)info; (void)at; _exit(5); }
static void *idles(void *at) { return at; }
static int leaves_filtered(void *at) { /* where the mask may not be asked for */
    (void)at;
    traps(SYS_rt_sigprocmask);
    _exit(6);
}
static void sys_answers(int sig, siginfo_t *info, void *at) { /* its answer first, then a file */
#if defined(__x86_64__)
    ((ucontext_t *)at)->uc_mcontext.gregs[REG_RAX] = -EPERM;
#else
    ((ucontext_t *)at)->uc_mcontext.regs[0] = -EPERM;
#endif
    (void)info;
    opens("/no/h", sig, 1);
}
static void tick_opens(int sig) { opens("/no/t", sig, 1); }

static volatile int ready, go;
static int beside(void *stem) {
    __atomic_fetch_add(&ready, 1, __ATOMIC_SEQ_CST);
    while (!go) {}
    opens(stem, 0, 2000);
    syscall(SYS_exit, 0);
    return 0;
}
static int first(void *at) {
    __atomic_fetch_add(&ready, 1, __ATOMIC_SEQ_CST);
    while (!go) {}
    for (volatile int i = *(int *)at; i > 0; i--) {}
    open("/no/c", O_RDONLY);
    syscall(SYS_exit, 0);
    return 0;
}

static void sys_over(int sig) { /* its first two traps, perhaps, by a jump */
    if (is(leaves, "jumps") && entered++ < 2) siglongjmp(back, sig);
}
static void *after(void *stack) { /* the hook's `close` trapped 5 frames deep, then 3, and paths opened from deeper ones */
    if (stack != NULL) sigaltstack(&(stack_t){.ss_sp = stack, .ss_size = 1 << 18}, NULL);
    on(sys_over, stack != NULL ? SA_ONSTACK : 0, "sigaction");
    opens("/no/p", 0, 1);
    traps(SYS_close);
    if (sigsetjmp(back, 1) == 0) deeper(5, 900);
    if (sigsetjmp(back, 1) == 0) deeper(3, 901);
    for (int i = 0; i < 20; i++) deeper(i + 4, i);
    return NULL;
}

static void beneath(void *(*run)(void *)) { /* on a thread whose handler's stack, given to it, is over its own */
    char *stack = mmap(NULL, 2 << 18, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    pthread_t thread;
    pthread_attr_t attr;
    pthread_attr_init(&attr);
    pthread_attr_setstack(&attr, stack, 1 << 18);
    pthread_create(&thread, &attr, run, stack + (1 << 18));
    pthread_join(thread, NULL);
}

int main(int argc, char **argv) {
    const char *how = argv[1];
    int nr = argc > 2 ? atoi(argv[2]) : 0;
    if (is(how, "leaves")) { /* <call> <how it leaves> <what installs the handler> */
        leaves = argv[3];
        on(sys_leaves, 0, argv[4]);
        opens("/no/p", 0, 5);
        traps(nr);
        syscall(nr, -1, NULL, 0, 0, 0, 0);
        return 1;
    }
    if (is(how, "plain")) {
        opens("/no/p", 0, 5);
        return 0;
    }
    if (is(how, "sharers")) {
        static const char *const stems[] = {"no/a", "no/b", "no/c"};
        char *stack = mmap(NULL, 3 << 18, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        for (int i = 0; i < 3; i++) clone(beside, stack + ((i + 1) << 18), CLONE_VM | SIGCHLD, (void *)stems[i]);
        while (ready < 3) {}
        go = 1;
        while (wait(NULL) > 0) {}
        return 0;
    }
    if (is(how, "first")) { /* two first opens at once */
        static int late;
        late = atoi(argv[3]);
        char *stack = mmap(NULL, 1 << 18, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        int status = 0;
        clone(first, stack + (1 << 18), CLONE_VM | SIGCHLD, &late);
        while (ready < 1) {}
        go = 1;
        for (volatile int i = nr; i > 0; i--) {}
        if (argc > 4) openat(AT_FDCWD, "/no/p", O_RDONLY); else open("/no/p", O_RDONLY);
        wait(&status);
        return status != 0;
    }
    if (is(how, "child")) { /* opens only in the handler, and leaves there */
        leaves = "opens";
        on(sys_leaves, 0, "info");
        int status;
        if (fork() == 0) {
            traps(nr);
            syscall(nr, -1, NULL, 0, 0, 0, 0);
        }
        wait(&status);
        opens("/no/p", 0, 1);
        return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
    }
    if (is(how, "raises")) { /* a handler with every signal held leaves; `raise` has just returned 0, which is `read` */
        struct sigaction act = {.sa_handler = leaves_now};
        sigfillset(&act.sa_mask);
        sigaction(SIGTERM, &act, NULL);
        opens("/no/p", 0, 1);
        raise(SIGTERM);
    }
    if (is(how, "vforks")) {
        on(sys_vforks, 0, "sigaction");
        opens("/no/p", 0, 1);
        traps_of(SYS_close, 77, 0);
        close(77);
        return entered;
    }
    if (is(how, "told")) { /* <sent|let in>: a SIGSYS that no trap raised, or one let in while it is handled */
        int sent = is(argv[2], "sent");
        struct sigaction act = {.sa_sigaction = leaves_told, .sa_flags = SA_SIGINFO | (sent ? 0 : SA_NODEFER)};
        sigaction(SIGSYS, &act, NULL);
        if (sent) raise(SIGSYS);
        traps_of(SYS_write, 77, 0);
        write(77, "", 0);
    }
    if (is(how, "nests")) { /* <files a trap> <the handler's frame> */
        many = nr;
        room = atoi(argv[3]);
        hides = argc > 4;
        sigaction(SIGSYS, &(struct sigaction){.sa_sigaction = sys_nests, .sa_flags = SA_SIGINFO | SA_NODEFER}, NULL);
        traps(SYS_close);
        opens("/no/p", 0, 1);
        printf("%d", entered);
        fflush(stdout);
        syscall(SYS_exit_group, 0);
    }
    if (is(how, "threaded")) { /* it writes no END */
        pthread_t thread;
        pthread_create(&thread, NULL, idles, NULL);
        pthread_join(thread, NULL);
        leaves_filtered(NULL);
    }
    if (is(how, "filtered")) {
        int status = 1;
        char *stack = mmap(NULL, 1 << 18, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        clone(leaves_filtered, stack + (1 << 18), SIGCHLD, NULL);
        wait(&status);
        return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
    }
    if (is(how, "ticks")) { /* blocks within blocks, by a timer; each of their writes is trapped */
        struct sigaction act = {.sa_sigaction = sys_answers, .sa_flags = SA_SIGINFO};
        sigaction(SIGSYS, &act, NULL);
        signal(SIGALRM, tick_opens);
        traps(SYS_writev);
        setitimer(ITIMER_REAL, &(struct itimerval){{0, 50}, {0, 50}}, NULL);
        for (int i = 0; i < 10000; i++) opens("/no/p", i, 1);
        return 0;
    }
    if (is(how, "after")) { /* <returns|jumps> <its stack above> */
        leaves = argv[2];
        if (argc > 3) beneath(after); else after(NULL);
        return 0;
    }
    return 8;
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("traps")
    hooks = {"whole": [], "small": ["-DOPEN_SLOTS=8"], "one": ["-DOPEN_SLOTS=1"]}
    argv = [[CC, "-shared", "-fPIC", "-O2", *more, "-o", where / f"{n}.so", HOOK, "-ldl"] for n, more in hooks.items()]
    (where / "actor.c").write_text(ACTOR)
    argv.append([CC, "-O2", "-pthread", "-rdynamic", "-o", where / "actor", where / "actor.c"])
    assert [each.wait() for each in [subprocess.Popen(a) for a in argv]] == [0] * 4
    return where


def run(built, at, *argv, hook="whole", table=True, opens="1", timeout=60):
    """`(exit status, the reader's entry or None, the log)`."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    if hook is not None:
        env |= {"LD_PRELOAD": str(built / f"{hook}.so"), "BST_TRACE_LOG": str(at / "log"), "BST_TRACE_OPENS": opens}
        env |= {"BST_TRACE_ELEMENT": "e.bst", "BST_TRACE_INVOCATION": "7"}
        env |= {"BST_TRACE_OPENS_REFUSED": str(at / "refused")} | (
            {"BST_TRACE_OPENS_SEEN": str(at / "table")} if table else {}
        )
    ran = subprocess.run([built / "actor", *map(str, argv)], env=env, cwd="/etc", capture_output=True, timeout=timeout)
    (at / "out").write_bytes(ran.stdout)
    text = (at / "log").read_text() if (at / "log").exists() else ""
    return ran.returncode, read_opens(text.splitlines(keepends=True)).finish().get("e.bst"), text


def number_of(call):
    asked = f"#include <sys/syscall.h>\nSYS_{call}\n"
    return subprocess.run(
        [CC, "-E", "-P", "-"], input=asked, capture_output=True, text=True, check=True
    ).stdout.split()[-1]


@pytest.mark.parametrize("opens", ["1", ""], ids=["opens", "no opens"])
@pytest.mark.parametrize("call", ["read", "write", "close", "openat", "writev"])
def test_a_handler_that_leaves_keeps_its_exit(built, tmp_path, call, opens):
    nr = number_of(call)
    for i, (how, by, hook) in enumerate(
        itertools.product(
            ["_exit", "exit", "exec", "opens"], ["sigaction", "signal", "raw", "info"], ["whole", "small"]
        )
    ):
        at = tmp_path / str(i)
        at.mkdir()
        bare = run(built, at, "leaves", nr, how, by, hook=None)[0]
        assert bare == (-31 if call == "openat" and how == "opens" else 161), "an open of its own is trapped"
        status, _, _ = run(built, at, "leaves", nr, how, by, hook=hook, opens=opens)
        assert status == bare, (how, by, hook)


def test_a_block_the_handler_could_not_write_is_said(built, tmp_path):
    run(built, tmp_path, "leaves", number_of("writev"), "_exit", "sigaction")
    assert run(built, tmp_path, "plain")[1]["cut"] == 1


def test_a_handler_of_a_trap_the_hook_never_meets_is_logged(built, tmp_path):
    status, entry, text = run(built, tmp_path, "leaves", number_of("ptrace"), "_exit", "sigaction")
    assert status == 161 and "\nEND " in text and "/no/p0004" in entry["paths"]


def test_a_signals_handler_that_leaves_has_its_end(built, tmp_path):
    status, entry, text = run(built, tmp_path, "raises")
    assert status == 5 and "\nEND " in text and "/no/p0000" in entry["paths"]


@pytest.mark.parametrize("how", ["sent", "let in"])
def test_a_sigsys_that_ends_nothing_has_its_end(built, tmp_path, how):
    status, _, text = run(built, tmp_path, "told", how)
    assert status == 5 and "\nEND " in text


@pytest.mark.parametrize("how, opens", [("filtered", "1"), ("vforks", "1"), ("threaded", "")])
def test_a_process_that_leaves_is_not_asked_for_its_mask(built, tmp_path, how, opens):
    assert run(built, tmp_path, how, opens=opens)[0] == run(built, tmp_path, how, hook=None)[0] == 6


def test_a_trapped_block_a_timers_block_interrupted_ends_no_program(built, tmp_path):
    for i in range(5):
        assert run(built, tmp_path, "ticks", hook="one")[0] == 0, i


def test_three_processes_on_one_storage_lose_no_relative_path(built, tmp_path):
    for attempt in range(10):
        at = tmp_path / str(attempt)
        at.mkdir()
        status, entry, _ = run(built, at, "sharers")
        found = [path for path in entry["paths"] if re.search(r"^/etc/no/[abc]\d{4}$", path)]
        assert (status, len(found), entry["dropped"]) == (0, 6000, 0)


@pytest.mark.parametrize("table", [True, False], ids=["table", "no table"])
@pytest.mark.parametrize("call", ["writev", "read", "mmap", "rt_sigprocmask"])
def test_a_child_that_opens_only_in_a_traps_handler_is_said(built, tmp_path, call, table):
    status, entry, _ = run(built, tmp_path, "child", number_of(call), table=table)
    assert status == 161 and "/no/p0000" in entry["paths"] and entry["cut"] + entry["dropped"] > 0


@pytest.mark.parametrize(
    "files, frame, hides, most",
    [(30, 64, [], 62), (1, 20000, [], 4), (1, 900000, [], 4), (1, 64, ["hides"], 4)],
    ids=["", "its frame out of reach", "far out", "a frame rewritten"],
)
def test_traps_within_traps_on_the_main_stack_end(built, tmp_path, files, frame, hides, most):
    status, _, _ = run(built, tmp_path, "nests", files, frame, *hides, hook="one", timeout=8)
    assert status == 0 and 0 < int((tmp_path / "out").read_text()) <= most


@pytest.mark.parametrize("above", [[], ["above"]], ids=["", "its stack above"])
@pytest.mark.parametrize("how", ["returns", "jumps"])
def test_a_trap_that_is_over_refuses_nothing(built, tmp_path, how, above):
    status, entry, _ = run(built, tmp_path, "after", how, *above, hook="one")
    wanted = {f"/no/d{i:04d}" for i in range(20)}
    assert status == 0 and wanted <= set(entry["paths"]), sorted(wanted - set(entry["paths"]))


@pytest.mark.parametrize("names", [[], ["openat"]], ids=["one name", "two names"])
def test_two_first_opens_at_once_end(built, tmp_path, names):
    """UX-3101: 14 and 15 of 600 hung in the loader's lock."""
    for i in range(500):
        status, _, _ = run(built, tmp_path, "first", i * 7 % 400, i * 13 % 400, *names, timeout=20)
        assert status == 0, i


OWN_DLSYM = r"""
#define _GNU_SOURCE
#include <fcntl.h>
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
#ifdef OWNS_THE_LIST
int _r_debug[16] = {7, 7, 7, 7, 7, 7, 7, 7};
#endif
int main(void) { close(open("/dev/null", O_RDONLY)); return 7; }
"""


@pytest.mark.parametrize("more", [[], ["-DOWNS_THE_LIST"]], ids=["dlsym", "and _r_debug"])
@pytest.mark.parametrize("opens", ["1", ""], ids=["opens", "no opens"])
def test_a_program_that_readies_its_own_dlsym_starts(built, tmp_path, opens, more):
    (tmp_path / "own.c").write_text(OWN_DLSYM)
    subprocess.run([CC, "-rdynamic", "-w", *more, "-o", tmp_path / "own", tmp_path / "own.c", "-ldl"], check=True)
    env = {"LD_PRELOAD": str(built / "whole.so"), "BST_TRACE_LOG": str(tmp_path / "log"), "BST_TRACE_OPENS": opens}
    assert subprocess.run([tmp_path / "own"], env=env, timeout=20).returncode == 7
