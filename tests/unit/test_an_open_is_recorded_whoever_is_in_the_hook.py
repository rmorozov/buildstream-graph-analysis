"""UX-3010, UX-3011: a handler that jumps or opens, and a process on its creator's thread-local storage, lose no path unsaid.

The real hook; a path counts once its `open` has returned.
"""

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
from tools.native_trace import prebuilt

HOOK = REPO / "tools" / "native_trace" / "hook.c"
CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

ACTOR = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <sched.h>
#include <setjmp.h>
#include <signal.h>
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

enum { SIDE = 40000 };
static char *done; /* a byte an open that has returned, the child's from SIDE on */
static int count;
static const char *pattern;
static sigjmp_buf back;
static volatile sig_atomic_t armed, jumps;

static void name(char *at, char side, int i) { /* no stdio: two processes may be on this storage */
    size_t len = strlen(pattern);
    memcpy(at, pattern, len);
    at[len++] = side;
    for (int unit = 10000; unit > 0; unit /= 10) at[len++] = (char)('0' + i / unit % 10);
    at[len] = '\0';
}

static void opens(char side, int from) {
    char path[64];
    for (int i = 0; i < count; i++) {
        name(path, side, i);
        open(path, O_RDONLY);
        done[from + i] = 1;
    }
}

static void jumps_back(int sig) {
    if (armed) {
        armed = 0;
        jumps++;
        siglongjmp(back, sig);
    }
}
static void returns(int sig) { (void)sig; }
static void sys_jumps(int sig) { siglongjmp(back, sig); }
static void sys_refuses(int sig, siginfo_t *info, void *context) {
    char path[64];
    (void)info;
    name(path, sig == SIGSYS ? 'h' : 'x', 0);
    open(path, O_RDONLY);
    long minus = -EPERM;
#if defined(__x86_64__)
    ((ucontext_t *)context)->uc_mcontext.gregs[REG_RAX] = minus;
#elif defined(__aarch64__)
    ((ucontext_t *)context)->uc_mcontext.regs[0] = (unsigned long)minus;
#endif
}
static void sys_opens(int sig) {
    char path[64];
    pattern = "/no/";
    for (int i = 0; i < 30; i++) {
        name(path, sig == SIGSYS ? 'h' : 'x', i);
        open(path, O_RDONLY);
    }
}

static void on(int sig, void (*handler)(int), int flags) {
    struct sigaction act = {.sa_handler = handler, .sa_flags = flags};
    sigaction(sig, &act, NULL);
}

static unsigned verdict = SECCOMP_RET_TRAP;
static void traps(int nr, int writable_only) { /* `openat` alone may be asked for its flags */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, nr, 0, 3),
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, args[2])),
        BPF_JUMP(BPF_JMP | BPF_JSET | BPF_K, writable_only ? O_WRONLY | O_CREAT : 0, 0, writable_only ? 1 : 0),
        BPF_STMT(BPF_RET | BPF_K, verdict),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog all = {6, f};
    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
    if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &all)) _exit(99);
}

static volatile int started;
static int beside(void *dir) {
    if (dir != NULL && chdir(dir)) syscall(SYS_exit, 1);
    started = 1;
    opens('c', SIDE);
    syscall(SYS_exit, 0);
    return 0;
}
static int forever(void *arg) {
    for (;;) open("/no/forever", O_RDONLY);
    return arg != NULL;
}

int main(int argc, char **argv) {
    const char *how = argv[1];
    count = atoi(argv[2]);
    pattern = argv[3];
    char *stack = mmap(NULL, 1 << 18, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    int shared = open(getenv("DONE"), O_RDWR | O_CLOEXEC);
    done = mmap(NULL, 2 * SIDE, PROT_READ | PROT_WRITE, MAP_SHARED, shared, 0);
    close(shared);
    if (!strcmp(how, "timer")) {
        static volatile int i;
        char path[64];
        int before = dup(0);
        if (argc > 4) on(SIGSYS, returns, atoi(argv[4]) ? SA_NODEFER : 0);
        on(SIGALRM, jumps_back, 0);
        setitimer(ITIMER_REAL, &(struct itimerval){{0, 300}, {0, 300}}, NULL);
        for (i = 0; i < count; i++) {
            if (sigsetjmp(back, 1) == 0) {
                armed = 1;
                name(path, 'p', i);
                open(path, O_RDONLY);
                armed = 0;
                done[i] = 1;
            }
        }
        setitimer(ITIMER_REAL, &(struct itimerval){{0, 0}, {0, 0}}, NULL);
        printf("jumps=%d descriptors=%d\n", (int)jumps, dup(0) - before - 1);
        return 0;
    }
    if (!strcmp(how, "plain")) { /* with an argument: SIGSYS has a handler, and is blocked for no trap's sake */
        sigset_t sys;
        sigemptyset(&sys);
        sigaddset(&sys, SIGSYS);
        if (argc > 4) on(SIGSYS, returns, 0);
        if (argc > 4) sigprocmask(SIG_BLOCK, &sys, NULL);
        if (argc > 4) raise(SIGSYS);
        opens('p', 0);
        sigpending(&sys);
        printf("pending=%d", sigismember(&sys, SIGSYS));
        return 0;
    }
    if (!strcmp(how, "beside")) { /* no CLONE_SETTLS: one thread-local storage */
        int child = clone(beside, stack + (1 << 18), CLONE_VM | SIGCHLD, argc > 4 ? argv[4] : NULL);
        while (!started) {}
        opens('p', 0);
        return waitpid(child, NULL, 0) != child;
    }
    if (!strcmp(how, "killed-beside")) {
        for (int i = 0; i < 100; i++) {
            int child = clone(forever, stack + (1 << 18), CLONE_VM | SIGCHLD, NULL);
            usleep(300);
            kill(child, SIGKILL);
            waitpid(child, NULL, 0);
        }
        opens('p', 0);
        return 0;
    }
    if (!strcmp(how, "trap-refuses")) {
        struct sigaction act = {.sa_sigaction = sys_refuses, .sa_flags = SA_SIGINFO};
        verdict = strcmp(argv[5], "traps") ? SECCOMP_RET_KILL_PROCESS : SECCOMP_RET_TRAP;
        sigaction(SIGSYS, &act, NULL);
        traps(atoi(argv[4]), 0);
        opens('p', 0);
        return 0;
    }
    if (!strcmp(how, "trap-opens")) { /* the handler fills the window again, and returns */
        on(SIGSYS, sys_opens, argc > 4 ? SA_NODEFER : 0);
        traps(SYS_writev, 0);
        opens('p', 0);
        syscall(SYS_exit_group, 5);
    }
    if (!strcmp(how, "trap-jumps") || !strcmp(how, "trap-returns")) {
        int nr = !strcmp(argv[4], "openat") ? SYS_openat : SYS_writev;
        sigset_t mask;
        int own = dup2(open("/dev/null", O_WRONLY), nr); /* what a handler that sets no result "returns" */
        on(SIGSYS, !strcmp(how, "trap-jumps") ? sys_jumps : returns, 0);
        opens('p', 0);
        traps(nr, nr == SYS_openat);
        if (sigsetjmp(back, 0) == 0) execl("/no/such", "such", NULL);
        sigprocmask(SIG_BLOCK, NULL, &mask);
        printf("alarm blocked=%d own open=%d\n", sigismember(&mask, SIGALRM), fcntl(own, F_GETFD) >= 0);
        fflush(stdout);
        syscall(SYS_exit_group, 0);
    }
    return 8;
}
"""

BUILDS = {"whole": [], "small": ["-DOPEN_SLOTS=8"]}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("whoever")
    for name, defines in BUILDS.items():
        subprocess.run([CC, "-shared", "-fPIC", "-O2", *defines, "-o", where / f"{name}.so", HOOK, "-ldl"], check=True)
    (where / "actor.c").write_text(ACTOR)
    subprocess.run([CC, "-O2", "-o", where / "actor", where / "actor.c"], check=True)
    return where


SIDE = 40000


def run(built, at, *argv, hook="whole", table=True, opens="1", status=0, cwd="/etc"):
    """`(paths whose open returned, by side; the reader's entry; the log; stdout)`."""
    (at / "done").write_bytes(bytes(2 * SIDE))
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    env |= {"LD_PRELOAD": str(built / f"{hook}.so"), "BST_TRACE_LOG": str(at / "log"), "BST_TRACE_OPENS": opens}
    env |= {"BST_TRACE_ELEMENT": "e.bst", "BST_TRACE_INVOCATION": "7", "DONE": str(at / "done")}
    env |= {"BST_TRACE_OPENS_REFUSED": str(at / "refused")}
    if table:
        env["BST_TRACE_OPENS_SEEN"] = str(at / "table")
    ran = subprocess.run(
        [built / "actor", *map(str, argv)], env=env, cwd=cwd, capture_output=True, text=True, timeout=60
    )
    assert ran.returncode == status, (ran.returncode, ran.stderr)
    done = (at / "done").read_bytes()
    returned = {side: [i for i in range(SIDE) if done[at_ + i]] for side, at_ in (("p", 0), ("c", SIDE))}
    text = (at / "log").read_text() if (at / "log").exists() else ""
    entry = read_opens(text.splitlines(keepends=True)).finish().get("e.bst")
    return returned, entry, text, ran.stdout


def paths(where, side, returned):
    return {f"{where}{side}{i:05d}" for i in returned[side]}


@pytest.mark.parametrize("table", [True, False], ids=["table", "no table"])
@pytest.mark.parametrize("pattern, where", [("/no/", "/no/"), ("no/../", "/etc/")], ids=["absolute", "relative"])
def test_a_handler_that_jumps_out_of_the_hook_loses_no_path(built, tmp_path, pattern, where, table):
    returned, entry, text, said = run(built, tmp_path, "timer", 15100, pattern, table=table)
    opened = paths(where, "p", returned)
    assert len(opened) > 14000 and "jumps=0 " not in said, said
    assert opened <= set(entry["paths"]), f"{len(opened - set(entry['paths']))} of {len(opened)} gone"
    assert entry["dropped"] == 0 and entry["cut"] == 0
    assert "descriptors=0" in said, said


@pytest.mark.parametrize("nodefer", [0, 1], ids=["", "SA_NODEFER"])
def test_a_sigsys_handler_that_is_never_entered_silences_nobody(built, tmp_path, nodefer):
    """A jump out of a block leaves the block's flag set: it proves nothing."""
    returned, entry, text, said = run(built, tmp_path, "timer", 15100, "/no/", nodefer)
    assert "jumps=0 " not in said, said
    assert paths("/no/", "p", returned) <= set(entry["paths"])
    assert "\nEND " in text


def test_a_blocked_sigsys_with_a_handler_and_no_filter_silences_nobody(built, tmp_path):
    """A daemon that blocks every signal and waits, a compiler started by one; the signal it holds back stays pending."""
    returned, entry, text, said = run(built, tmp_path, "plain", 50, "/no/", "blocked", hook="small")
    assert len(returned["p"]) == 50 and paths("/no/", "p", returned) <= set(entry["paths"])
    assert "\nEND " in text and entry["cut"] == 0 and entry["dropped"] == 0
    assert said == "pending=1"


def said_by_the_next(built, at):
    """What the sandbox's next process says of the blocks lost before it."""
    (at / "log").unlink(missing_ok=True)
    return run(built, at, "plain", 1, "/no/n")[1]["cut"]


@pytest.mark.parametrize("other_dir", [None, "/usr"], ids=["absolute", "relative"])
def test_two_processes_on_one_storage_are_both_recorded(built, tmp_path, other_dir):
    """The relative ones are opened from two directories: each path is joined to its own opener's."""
    for attempt in range(5):
        at = tmp_path / str(attempt)
        at.mkdir()
        argv = ["no/../", other_dir] if other_dir else ["/no/"]
        returned, entry, _, _ = run(built, at, "beside", 2000, *argv)
        opened = paths("/etc/" if other_dir else "/no/", "p", returned)
        opened |= paths("/usr/" if other_dir else "/no/", "c", returned)
        logged = {path for path in entry["paths"] if re.search(r"/[pc]\d{5}$", path)}
        assert len(opened) == 4000
        assert opened == logged, f"{len(opened - logged)} gone, {len(logged - opened)} nobody opened"


def test_a_sharer_killed_in_the_hook_does_not_stop_its_creator(built, tmp_path):
    """UX-1786."""
    returned, entry, _, _ = run(built, tmp_path, "killed-beside", 50, "/no/")
    assert len(returned["p"]) == 50 and paths("/no/", "p", returned) <= set(entry["paths"])


def number_of(call):
    ran = subprocess.run(
        [CC, "-E", "-P", "-"],
        input=f"#include <sys/syscall.h>\nSYS_{call}\n",
        capture_output=True,
        text=True,
        check=True,
    )
    return ran.stdout.split()[-1]


@pytest.mark.parametrize(
    "call", ["rt_sigaction-kills", "prctl-kills", "rt_sigprocmask-traps", "writev-traps", "getpid-traps"]
)
def test_a_filter_ends_no_program_it_did_not_end_before(built, tmp_path, call):
    """The handler refuses the call and opens a file; a call that kills is one the hook has never made."""
    name, mode = call.split("-")
    _, _, text, _ = run(built, tmp_path, "trap-refuses", 30, "/no/", number_of(name), mode, hook="small")
    assert "\nEND " in text or name == "getpid"


@pytest.mark.parametrize("nodefer", [[], ["nodefer"]], ids=["", "SA_NODEFER"])
def test_a_handler_of_a_trapped_call_opens_files_and_returns(built, tmp_path, nodefer):
    """No block of either can land, and the sandbox's next one says so."""
    run(built, tmp_path, "trap-opens", 30, "/no/", *nodefer, hook="small", status=5)
    assert said_by_the_next(built, tmp_path) == 1


@pytest.mark.parametrize("call", ["writev", "openat"])
@pytest.mark.parametrize("how", ["trap-jumps", "trap-returns"])
def test_a_trapped_block_leaves_the_mask_and_the_descriptors_alone(built, tmp_path, how, call):
    """... and one the filter answers for is no block: the sandbox's next one says it was lost."""
    _, _, _, said = run(built, tmp_path, how, 3, "/no/", call)
    assert said == "alarm blocked=0 own open=1\n"
    if how == "trap-returns":
        assert said_by_the_next(built, tmp_path) == 1


OWN = {
    "snprintf": "int snprintf(char *b, size_t n, const char *f, ...) { return own() + (n && (*b = 0)) + !f; }\n"
    "int __snprintf_chk(char *b, size_t n, int g, size_t s, const char *f, ...)"
    " { return own() + (n && (*b = 0)) + !f + g * !s; }\n",
    "strlen": "size_t strlen(const char *s) { size_t n = 0; for (own(); s[n]; n++) {} return n; }\n",
}


@pytest.mark.parametrize("name", OWN)
def test_a_program_that_opens_a_file_in_a_libc_name_of_its_own_lives(built, tmp_path, name):
    """The hook formats and measures by hand: such a name would come back into `open` without end."""
    (tmp_path / "own.c").write_text(
        "#include <fcntl.h>\n#include <stdarg.h>\n#include <stddef.h>\n"
        'int own(void) { return open("/no/debug-log", O_RDONLY) >= 0; }\n'
        f"{OWN[name]}"
        'int main(void) { char at[8] = "/no/a0"; for (; at[5] < \'z\'; at[5]++) open(at, O_RDONLY); return 6; }\n'
    )
    flags = ["-O0", "-w", "-fno-builtin", "-U_FORTIFY_SOURCE", "-rdynamic"]
    subprocess.run([CC, *flags, "-o", tmp_path / "own", tmp_path / "own.c"], check=True)
    assert "/no/a0" in log_of_own(built / "small.so", tmp_path, 6)


def log_of_own(hook, at, status):
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    env |= {"LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(at / "log"), "BST_TRACE_OPENS": "1"}
    assert subprocess.run([at / "own"], env=env, timeout=60).returncode == status
    return (at / "log").read_text().splitlines()


def test_a_program_that_exports_an_ifunc_the_hook_calls_starts(tmp_path):
    """The hook as a capture links it: bound at load (`-z now`), the loader refuses this program before its main."""
    subprocess.run(prebuilt.hook_argv([CC], str(tmp_path / "linked.so")), check=True)
    (tmp_path / "own.c").write_text(
        "#include <fcntl.h>\n#include <stddef.h>\n"
        "static void *copy(void *d, const void *s, size_t n) { char *a = d; const char *b = s; while (n--) *a++ = *b++; return d; }\n"
        "static void *(*pick(void))(void *, const void *, size_t) { return copy; }\n"
        'void *memcpy(void *, const void *, size_t) __attribute__((ifunc("pick")));\n'
        'int main(void) { open("/no/a0", O_RDONLY); return 6; }\n'
    )
    argv = [
        CC,
        "-O0",
        "-w",
        "-fno-builtin",
        "-U_FORTIFY_SOURCE",
        "-rdynamic",
        "-o",
        tmp_path / "own",
        tmp_path / "own.c",
    ]
    if subprocess.run(argv, capture_output=True, check=False).returncode != 0:
        pytest.skip("this toolchain has no IFUNC")
    assert "/no/a0" in log_of_own(tmp_path / "linked.so", tmp_path, 6)
