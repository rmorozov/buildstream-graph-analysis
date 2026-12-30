"""UX-1860: a process alone at `_exit` or `_Exit` writes its END, with its rusage; beside a thread, a reading (UX-4321).

holds: a dash loop closes with its CPU in `binary_cost`; a leader beside a live thread, a timer's or one ever made through
the PLT, writes ` src=leave`, any other thread nothing; a joined one past the PLT, a plain END; a vfork child and a
CLONE_VM child none of their parent's; a SIGSYS or alternate-stack handler's `_exit` keeps its status; a storm, an exec
race and a seeded walk never give two ENDs to one image, a plain END beside a live thread, or a hang.
"""

import contextlib
import os
import random
import shutil
import signal
import subprocess
import sys
import time

import pytest

from tools.bst_native_build_tracer import _HOOK_C, compute_binary_cost, load_records, parse_trace_log

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

PROBE_C = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
typedef int (*create_fn)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
static char big[6000], stack[65536];
static volatile int go;
static void *idle(void *a) { for (;;) pause(); return a; }
static void *ret(void *a) { return a; }
static void *leave3(void *a) { (void)a; _exit(3); }
static void *execs(void *a) { (void)a; char *av[] = {"true", big, 0}; go = 1; execv("/bin/true", av); return 0; }
static void h_exit4(int s) { (void)s; _exit(4); }
static void h_exit5(int s) { (void)s; _exit(5); }
static void h_exec(int s) { (void)s; char *av[] = {"true", 0}; execv("/bin/true", av); }
static void tick(union sigval v) { (void)v; }
static long threads(void) { /* field 20 of /proc/self/stat */
    char b[1024]; int fd = open("/proc/self/stat", O_RDONLY); long n = read(fd, b, sizeof b - 1); close(fd);
    b[n > 0 ? n : 0] = 0; char *p = strrchr(b, ')');
    for (int f = 2; p && f < 20; f++) p = strchr(p + 1, ' ');
    return p ? strtol(p + 1, 0, 10) : -1;
}
static void settle(long want) { for (int i = 0; i < 20000 && threads() != want; i++) usleep(50); }
/* A thread made past the PLT, as glibc makes its own: the hook's pthread_create never sees it. */
static void spawn(int plt, void *(*fn)(void *), pthread_t *t) {
    create_fn f = pthread_create;
    if (!plt) {
        void *libc = dlopen("libc.so.6", RTLD_LAZY | RTLD_NOLOAD);
        f = libc ? (create_fn)dlsym(libc, "pthread_create") : 0;
        if (!f && (libc = dlopen("libpthread.so.0", RTLD_LAZY))) f = (create_fn)dlsym(libc, "pthread_create");
        if (!f) _exit(77);
    }
    if (f(t, 0, fn, 0)) _exit(77);
}
static void filter(int nr, unsigned action) {
    struct sock_filter f[] = {BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
                              BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, nr, 0, 1), BPF_STMT(BPF_RET | BPF_K, action),
                              BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW)};
    struct sock_fprog p = {4, f};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) _exit(2);
}
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static int nschild(void *a) {
    if (a && (mount(0, "/", 0, MS_REC | MS_PRIVATE, 0) || mount("proc", "/proc", "proc", 0, 0))) _exit(8);
    _exit(2);
}
static void timer(void) {
    timer_t id; struct sigevent se; memset(&se, 0, sizeof se);
    se.sigev_notify = SIGEV_THREAD; se.sigev_notify_function = tick;
    struct itimerspec it = {{0, 1000000}, {0, 1000000}};
    if (timer_create(CLOCK_MONOTONIC, &se, &id) || timer_settime(id, 0, &it, 0)) _exit(77);
    usleep(20000);
}
static void leave(const char *how, int rc) { if (!strcmp(how, "Exit")) _Exit(rc); if (!strcmp(how, "exit")) exit(rc); _exit(rc); }
int main(int argc, char **argv) {
    const char *m = argv[1];
    pthread_t t;
    if (!strcmp(m, "timer")) { timer(); _exit(3); }
    if (!strncmp(m, "thread_exit", 11)) { spawn(m[11] != 0, leave3, &t); for (;;) pause(); }
    if (!strncmp(m, "joined_", 7)) { spawn(!strcmp(m, "joined_plt"), ret, &t); pthread_join(t, 0); settle(1); _exit(3); }
    if (!strncmp(m, "race", 4)) { spawn(!strcmp(m, "race"), leave3, &t); exit(0); }
    if (!strcmp(m, "execrace")) { memset(big, 'x', sizeof big - 1); spawn(0, execs, &t); while (!go); _exit(5); }
    if (!strcmp(m, "vfork")) { pid_t p = vfork(); if (p == 0) _exit(2); waitpid(p, 0, 0); printf("child=%d\n", p); fflush(stdout); _exit(3); }
    if (!strncmp(m, "vmns", 4) || !strcmp(m, "forkns")) { /* cloned in the parent's start tick */
        int ns = strcmp(m, "vmns") != 0;
        if (!strcmp(m, "vmnsthreads")) { spawn(1, ret, &t); pthread_join(t, 0); }
        int flags = CLONE_NEWPID | (ns ? CLONE_NEWNS : 0) | (strcmp(m, "forkns") ? CLONE_VM : 0) |
                    (!strcmp(m, "vmnsvfork") ? CLONE_VFORK : 0);
        pid_t p = clone(nschild, stack + sizeof stack, flags | SIGCHLD, ns ? (void *)stack : 0);
        int st = 0; waitpid(p, &st, 0); printf("reaped=%.9f\n", now()); fflush(stdout);
        usleep(20000); _exit(WIFEXITED(st) ? WEXITSTATUS(st) == 2 ? 3 : WEXITSTATUS(st) : 9);
    }
    if (!strcmp(m, "trap")) { signal(SIGSYS, h_exit4); filter(!strcmp(argv[2], "read") ? SYS_read : SYS_openat, SECCOMP_RET_TRAP); leave(argv[3], 3); }
    if (!strcmp(m, "kill")) {
        int nr = !strcmp(argv[2], "getpid") ? SYS_getpid : !strcmp(argv[2], "newfstatat") ? SYS_newfstatat : SYS_openat;
        filter(nr, SECCOMP_RET_KILL_PROCESS);
        _exit(3);
    }
    if (!strcmp(m, "altm")) {
        size_t sz = strtoul(argv[2], 0, 10);
        char *s = mmap(0, sz + 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        mprotect(s, 4096, PROT_NONE); /* a guard page under the alternate stack */
        stack_t ss = {.ss_sp = s + 4096, .ss_size = sz, .ss_flags = 0};
        struct sigaction sa; memset(&sa, 0, sizeof sa); sa.sa_handler = h_exit5; sa.sa_flags = SA_ONSTACK;
        if (sigaltstack(&ss, 0) || sigaction(SIGSEGV, &sa, 0)) _exit(77);
        volatile int *p = 0; *p = 1;
        return 0;
    }
    if (!strcmp(m, "walk")) { /* walk <threads: pj|pl|dj|dl ...|-> <timer 0|1> <handler none|exit|exec> <leave> */
        const char *spec = argv[2];
        int left = 0;
        if (!strcmp(argv[4], "exit")) signal(SIGUSR1, h_exit4);
        if (!strcmp(argv[4], "exec")) signal(SIGUSR1, h_exec);
        for (const char *s = spec; s[0] == 'p' || s[0] == 'd'; s += 2) {
            spawn(s[0] == 'p', s[1] == 'j' ? ret : idle, &t);
            if (s[1] == 'j') pthread_join(t, 0); else left++;
        }
        if (argv[3][0] == '1') timer();
        else settle(1 + left);
        if (write(1, "r", 1) != 1) _exit(77);
        for (volatile int i = 0; i < 200000; i++);
        leave(argv[5], 3);
    }
    leave(m, 3);
    (void)argc;
}
"""


#: A thread made past the PLT calls exit(): the hook's destructor writes the END, then a later DSO's destructor
#: pthread_exit()s that thread and main, alone again, `_exit`s.
ONCE_C = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
typedef int (*create_fn)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
static long threads(void) {
    char b[1024]; int fd = open("/proc/self/stat", O_RDONLY); long n = read(fd, b, sizeof b - 1); close(fd);
    b[n > 0 ? n : 0] = 0; char *p = strrchr(b, ')');
    for (int f = 2; p && f < 20; f++) p = strchr(p + 1, ' ');
    return p ? strtol(p + 1, 0, 10) : -1;
}
static void *leaver(void *a) { (void)a; exit(0); }
int main(void) {
    create_fn f = (create_fn)dlsym(dlopen("libc.so.6", RTLD_LAZY | RTLD_NOLOAD), "pthread_create");
    pthread_t t;
    if (!f || f(&t, 0, leaver, 0)) return 77;
    while (threads() != 1) usleep(1000);
    _exit(3);
}
"""
LIBBAR_C = r"""
#define _GNU_SOURCE
#include <pthread.h>
#include <sys/syscall.h>
#include <unistd.h>
__attribute__((destructor)) static void bar_fini(void) { if (syscall(SYS_gettid) != getpid()) pthread_exit(0); }
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("exitend")
    builds = [("hook.so", []), ("hook_pid_only.so", ["-DHOOK_PID_ONLY"])]
    builds.append(("hook_no_next.so", ["-DHOOK_PTHREAD_NO_NEXT"]))
    for name, flags in builds:
        subprocess.run([CC, "-shared", "-fPIC", "-O2", *flags, "-o", str(where / name), _HOOK_C, "-ldl"], check=True)
    (where / "probe.c").write_text(PROBE_C)
    probe = [CC, "-O2", "-pthread", "-o", str(where / "probe"), str(where / "probe.c"), "-Wl,--no-as-needed"]
    glibc = subprocess.run([*probe, "-l:libpthread.so.0", "-ldl"]).returncode == 0  # loaded, for the fallback
    if not glibc:
        subprocess.run([*probe, "-ldl"], check=True)
    (where / "libbar.c").write_text(LIBBAR_C)
    (where / "once.c").write_text(ONCE_C)
    libbar = [CC, "-shared", "-fPIC", "-O2", "-pthread", "-o", str(where / "libbar.so"), str(where / "libbar.c")]
    subprocess.run(libbar, check=True)
    subprocess.run(  # no symbol of libbar is used: --no-as-needed keeps it NEEDED, so its destructor runs
        [CC, "-O2", "-pthread", "-o", str(where / "once"), str(where / "once.c"), f"-L{where}", "-Wl,--no-as-needed"]
        + ["-lbar", f"-Wl,-rpath,{where}", "-ldl"],
        check=True,
    )
    hooks = (str(where / "hook_pid_only.so"), str(where / "hook_no_next.so"))
    return str(where / "hook.so"), str(where / "probe"), str(where / "once"), *hooks, glibc


def _env(hook, log):
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    if log is not None:
        env.update(LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="e.bst")
    else:
        env.update(LD_PRELOAD=hook)
    return env


def _run(built, tmp_path, argv, log=True):
    path = tmp_path / "trace.log"
    path.unlink(missing_ok=True)
    done = subprocess.run(argv, env=_env(built[0], path if log else None), capture_output=True, text=True, timeout=10)
    events = parse_trace_log(path.read_text()) if path.exists() else []
    return done, events


def _ends(events, pid=None):
    return [ev for ev in events if ev["event"] == "END" and (pid is None or ev["pid"] == pid)]


def _sources(events):
    return [ev["src"] for ev in _ends(events)]


def _images(events):
    """Each image's events, split at its pid's every START."""
    images, current = [], {}
    for ev in events:
        if ev["event"] == "START" or ev["pid"] not in current:
            current[ev["pid"]] = []
            images.append(current[ev["pid"]])
        current[ev["pid"]].append(ev)
    return images


def test_a_dash_loop_under_an_element_closes_with_its_cpu_in_binary_cost(built, tmp_path):
    dash = shutil.which("dash")
    if dash is None:
        pytest.skip("this shell is not installed on the host")
    loop = "i=0; while [ $i -lt 200000 ]; do i=$((i+1)); done; exit 3"
    done, _events = _run(built, tmp_path, [dash, "-c", loop])
    (record,) = load_records(str(tmp_path / "trace.log"))
    cost = compute_binary_cost([record])["e.bst"]
    assert (done.returncode, record["open"], record["cpu_us"] > 0) == (3, False, True), record
    assert cost["available"] and cost["by_cpu"][0]["cpu_us"] == record["cpu_us"], cost


@pytest.mark.parametrize("how", ["os._exit", "_Exit", "_exit"])
def test_a_lone_process_leaving_by_exit_writes_one_end(built, tmp_path, how):
    argv = [sys.executable, "-c", "import os; os._exit(3)"] if how == "os._exit" else [built[1], how]
    done, events = _run(built, tmp_path, argv)
    (end,) = _ends(events)
    assert done.returncode == 3 and end["cpu_us"] is not None, events


@pytest.mark.parametrize(
    ("mode", "sources"), [("timer", ["leave"]), ("joined_plt", ["leave"]), ("thread_exit", []), ("thread_exit_plt", [])]
)
def test_beside_a_thread_the_leader_writes_a_reading_and_any_other_none(built, tmp_path, mode, sources):
    """A SIGEV_THREAD timer's thread, a joined thread made by the PLT; a live thread's own `_exit`."""
    done, events = _run(built, tmp_path, [built[1], mode])
    assert (done.returncode, _sources(events)) == (3, sources), events


def test_a_pthread_create_rtld_next_misses_is_made_through_the_loaded_libpthread(built, tmp_path):
    """Glibc before 2.34 with libpthread loaded RTLD_LOCAL, built in: the thread is made (77 when refused)."""
    if not built[5]:
        pytest.skip("no glibc on this host")
    done, events = _run((built[4],), tmp_path, [built[1], "joined_plt"])
    assert (done.returncode, _sources(events)) == (3, ["leave"]), (done, events)


def test_a_thread_joined_past_the_plt_then_exit_writes_one_end(built, tmp_path):
    """The fixture polls stat to one thread first: `pthread_join` returns before num_threads drops."""
    done, events = _run(built, tmp_path, [built[1], "joined_direct"])
    assert (done.returncode, _sources(events)) == (3, ["hook"]), events


@pytest.mark.parametrize("mode", ["race", "race_direct"], ids=["plt", "past-plt"])
def test_a_threads_exit_racing_mains_exit_gives_one_end_at_most(built, tmp_path, mode):
    """Rc 0 is main's exit_group, after its destructor's END; which thread wrote an END under rc 3 is not in the log."""
    for _ in range(40):
        done, events = _run(built, tmp_path, [built[1], mode])
        ends = _ends(events)
        assert done.returncode in (0, 3) and len(ends) <= 1, (done, events)
        assert done.returncode == 3 or len(ends) == 1, ("rc 0 without main's END", events)
        assert all(end["cpu_us"] is not None for end in ends), events


def test_an_end_written_by_a_thread_that_left_is_the_only_one(built, tmp_path):
    """The once flag: the destructor's END on a thread a later destructor ends, then main alone at `_exit`."""
    done, events = _run(built, tmp_path, [built[2]])
    assert (done.returncode, len(_ends(events))) == (3, 1), (done, events)


def test_an_exec_racing_exit_follows_no_end_but_a_reading(built, tmp_path):
    for _ in range(60):
        done, events = _run(built, tmp_path, [built[1], "execrace"])
        heads = [(ev["event"], ev.get("start")) for ev in events]
        after = [i for i in range(1, len(heads)) if heads[i - 1][0] == "END" and heads[i] == ("START", heads[i - 1][1])]
        assert done.returncode in (0, 5) and all(events[i - 1]["src"] == "leave" for i in after), events
        assert len(records := load_records(str(tmp_path / "trace.log"))) == 1 or all(r["open"] for r in records), (
            records
        )


def test_a_vfork_childs_exit_writes_none_of_its_parents_end(built, tmp_path):
    done, events = _run(built, tmp_path, [built[1], "vfork"])
    child = int(done.stdout.split("child=")[1])
    (end,) = _ends(events)
    assert (done.returncode, end["pid"] != child) == (3, True), events


def _pid_one():
    for argv in (["unshare", "-pf", "--mount-proc"], ["unshare", "-Urpf", "--mount-proc"]):
        if shutil.which("unshare") and subprocess.run([*argv, "true"], capture_output=True).returncode == 0:
            return argv
    return None


@pytest.mark.parametrize(
    ("mode", "hook", "trials"),
    [
        ("vmns", 0, 15),
        ("vmnsproc", 0, 50),
        ("vmnsvfork", 0, 50),
        ("vmnsthreads", 0, 15),
        ("forkns", 0, 15),
        ("forkns", 3, 25),
    ],
    ids=["host-proc", "own-proc", "own-proc-vfork", "threads", "fork-own-proc", "fork-own-proc-pid-only"],
)
def test_a_pid_namespace_child_of_pid_1_writes_none_of_its_parents_end(built, tmp_path, mode, hook, trials):
    """A hooked pid 1's CLONE_NEWPID child, cloned in its start tick, `_exit`s: one END, the parent's, later."""
    unshare = _pid_one()
    if unshare is None:
        pytest.skip("unshare cannot make a pid namespace on this host")
    for _ in range(trials):
        done, events = _run((built[hook],), tmp_path, [*unshare, built[1], mode])
        reaped = float(done.stdout.split("reaped=")[1])
        ends = _ends(events, pid=1)
        assert (done.returncode, len(ends), all(end["ts"] > reaped for end in ends)) == (3, 1, True), events


@pytest.mark.parametrize("call", ["openat", "read"])
@pytest.mark.parametrize("how", ["_exit", "exit"])
def test_a_sigsys_handler_that_exits_keeps_its_status(built, tmp_path, call, how):
    """A TRAP on a call the END path makes, its SIGSYS handler `_exit(4)`: rc 4, never 159."""
    done, _events = _run(built, tmp_path, [built[1], "trap", call, how])
    if done.returncode == 2:
        pytest.skip("seccomp cannot install a filter on this host")
    assert done.returncode == 4, done


def test_an_alternate_stack_handler_that_exits_writes_one_end(built, tmp_path):
    """A SIGSEGV handler on an 8 KiB SA_ONSTACK stack (legacy SIGSTKSZ) `_exit(5)`s."""
    done, events = _run(built, tmp_path, [built[1], "altm", "8192"])
    assert (done.returncode, len(_ends(events))) == (5, 1), (done, events)


@pytest.mark.parametrize("call", ["getpid", "openat"])
def test_with_the_log_unset_a_kill_filter_leaves_the_exit_status(built, tmp_path, call):
    done, _events = _run(built, tmp_path, [built[1], "kill", call], log=False)
    if done.returncode == 2:
        pytest.skip("seccomp cannot install a filter on this host")
    assert done.returncode == 3, done


def test_a_kill_filter_on_newfstatat_after_start_leaves_the_status_and_the_end(built, tmp_path):
    """Not pid 1, `_exit` asks no namespace: the call the constructor alone made stays unmade."""
    done, events = _run(built, tmp_path, [built[1], "kill", "newfstatat"])
    if done.returncode == 2:
        pytest.skip("seccomp cannot install a filter on this host")
    assert (done.returncode, len(_ends(events))) == (3, 1), (done, events)


def test_a_foreign_proc_writes_no_end_and_its_own_proc_closes(built, tmp_path):
    """Pid 1 reading the host's /proc finds another pid there: no END; with its own /proc, closed."""
    unshare = _pid_one()
    if unshare is None:
        pytest.skip("unshare cannot make a pid namespace on this host")
    done, events = _run(built, tmp_path, [*unshare[:-1], built[1], "_exit"])
    assert (done.returncode, _ends(events, pid=1)) == (3, []), events
    done, events = _run(built, tmp_path, [*unshare, "sh", "-c", "exit 3"])
    assert (done.returncode, len(_ends(events, pid=1))) == (3, 1), events


def _storm(built, log, argv):
    """SIGUSR1 sent until the probe leaves; None on a hang past 10 s."""
    proc = subprocess.Popen(argv, env=_env(built[0], log), stdout=subprocess.PIPE)
    proc.stdout.read(1)
    deadline = time.monotonic() + 10
    while proc.poll() is None:
        if time.monotonic() > deadline:
            proc.kill()
            proc.wait()
            return None
        with contextlib.suppress(ProcessLookupError):
            os.kill(proc.pid, signal.SIGUSR1)
    proc.stdout.close()
    return proc.returncode


def test_a_storm_on_a_handler_that_exits_never_hangs_or_writes_two_ends(built, tmp_path):
    log = tmp_path / "trace.log"
    codes = [_storm(built, log, [built[1], "walk", "-", "0", "exit", "_exit"]) for _ in range(40)]
    images = _images(parse_trace_log(log.read_text()))
    assert set(codes) <= {3, 4} and all(len(_ends(image)) <= 1 for image in images), codes


def _walk(seed):
    rng = random.Random(seed)
    threads = "".join(rng.choice("pd") + rng.choice("jl") for _ in range(rng.randint(0, 3))) or "-"
    timer, handler = rng.choice("01"), rng.choice(["none", "exit", "exec"])
    return threads, timer, handler, rng.choice(["_exit", "Exit", "exit"]), handler != "none" and rng.random() < 0.7


@pytest.mark.parametrize("seed", range(40))
def test_the_seeded_walk_gives_one_end_per_image_and_only_a_reading_beside_a_live_thread(built, tmp_path, seed):
    threads, timer, handler, leave, storm = _walk(seed)
    log = tmp_path / "trace.log"
    argv = [built[1], "walk", threads, timer, handler, leave]
    if storm:
        code = _storm(built, log, argv)
    else:
        code = subprocess.run(argv, env=_env(built[0], log), capture_output=True, timeout=10).returncode
    images = _images(parse_trace_log(log.read_text()))
    first = _sources(images[0])
    live = "l" in threads or timer == "1"
    legal = {3} | ({4} if handler == "exit" and storm else set()) | ({0} if handler == "exec" and storm else set())
    assert code in legal and all(len(_ends(image)) <= 1 for image in images), (code, images)
    assert not (live and leave != "exit" and "hook" in first), ("an `_exit` END beside a live thread", images)
    if threads == "-" and timer == "0" and handler == "none":
        assert first == ["hook"], images
