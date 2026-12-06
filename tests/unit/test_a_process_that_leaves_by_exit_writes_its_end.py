"""UX-1860: a hooked process that leaves by `_exit` or `_Exit` writes its own END, with its rusage and no `exit=`.

holds: one END per process - a destructor that runs after the hook's and calls `_exit` writes none; a vfork
child's `_exit` and a CLONE_VM|CLONE_NEWPID child of a hooked pid 1 write none; with BST_TRACE_LOG unset `_exit`
asks the kernel no prctl, getpid or /proc (a seccomp probe that kills on each); a process under a seccomp filter
writes no END and keeps its status; an `_exit` racing an exec is one record; a SIGTERM that lands while the opens
window flushes (the log a FIFO the test stops reading) leaves the record no status but the reaper's to disagree with.
"""

import os
import select
import shutil
import signal
import subprocess

import pytest
import token_fault

from tools.bst_native_build_tracer import _HOOK_C, load_records, parse_trace_log

_PROG = r"""
#define _GNU_SOURCE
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
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>

static int child(void *arg) { (void)arg; _exit(7); }
static pthread_barrier_t gate;
static void *leave(void *status) { pthread_barrier_wait(&gate); _exit((int)(long)status); }
static void *idle(void *arg) { for (;;) pause(); return arg; }
static void on_sys(int sig) { (void)sig; }

int main(int argc, char **argv) {
    const char *mode = argv[1];
    if (!strcmp(mode, "exit")) _exit(atoi(argv[2]));
    if (!strcmp(mode, "Exit")) _Exit(atoi(argv[2]));
    if (!strcmp(mode, "return")) return 0;
    if (!strcmp(mode, "threads") || !strcmp(mode, "race")) { /* two `_exit`s at once, or `_exit` beside exit() */
        pthread_t a, b;
        int two = !strcmp(mode, "threads");
        pthread_barrier_init(&gate, NULL, two ? 3 : 2);
        pthread_create(&a, NULL, leave, (void *)11L);
        if (two) pthread_create(&b, NULL, leave, (void *)12L);
        pthread_barrier_wait(&gate);
        if (two) pause();
        exit(14);
    }
    if (!strcmp(mode, "exec")) { /* a thread's `_exit(7)` against main's exec */
        pthread_t a;
        pthread_barrier_init(&gate, NULL, 2);
        pthread_create(&a, NULL, leave, (void *)7L);
        pthread_barrier_wait(&gate);
        usleep(atoi(argv[2]));
        execv(argv[3], argv + 3);
        return 99;
    }
    if (!strcmp(mode, "filter")) { /* openat trapped to a handler, or fatal; then `_exit(3)` or exit(3) */
        struct sock_filter f[] = {
            BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
            BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_openat, 0, 1),
            BPF_STMT(BPF_RET | BPF_K, strcmp(argv[2], "trap") ? SECCOMP_RET_KILL_PROCESS : SECCOMP_RET_TRAP),
            BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
        };
        struct sock_fprog prog = {sizeof(f) / sizeof(f[0]), f};
        signal(SIGSYS, on_sys);
        if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog)) return 9;
        if (!strcmp(argv[3], "exit")) exit(3);
        _exit(3);
    }
    if (!strcmp(mode, "vfork")) {
        pid_t pid = vfork();
        if (pid == 0) _exit(5);
        waitpid(pid, NULL, 0);
        printf("%d\n", (int)pid);
        return 0;
    }
    if (!strcmp(mode, "clone")) {
        static char stack[65536];
        pid_t pid = clone(child, stack + sizeof(stack), CLONE_VM | CLONE_NEWPID | SIGCHLD, NULL);
        int status = 0;
        if (pid < 0 || waitpid(pid, &status, 0) != pid || !WIFEXITED(status) || WEXITSTATUS(status) != 7) return 9;
        return 0;
    }
    if (!strcmp(mode, "seccomp")) {
        struct sock_filter f[] = {
            BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
            BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_getpid, 3, 0),
            BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_newfstatat, 2, 0),
            BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_prctl, 1, 0),
            BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
            BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        };
        struct sock_fprog prog = {sizeof(f) / sizeof(f[0]), f};
        if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog)) return 9;
        _exit(6);
    }
    pthread_t t; /* opens: an idle thread a SIGTERM may land on, and a window far past the pipe's 64 KiB */
    pthread_create(&t, NULL, idle, NULL);
    for (int i = 0; i < atoi(argv[2]); i++) {
        char path[160];
        snprintf(path, sizeof(path), "/nonexistent/ux1860/%0120d", i);
        open(path, O_RDONLY);
    }
    _exit(3);
}
"""

_LATE = "#include <unistd.h>\n__attribute__((destructor)) static void late(void) { _exit(4); }\n"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    cc, helper = shutil.which("cc") or shutil.which("gcc"), token_fault.build_helper()
    if cc is None or helper is None:
        pytest.fail("no C compiler: the hook and this tree's token.c must build here")
    out = tmp_path_factory.mktemp("ux1860")
    (out / "prog.c").write_text(_PROG)
    (out / "late.c").write_text(_LATE)
    subprocess.run([cc, "-shared", "-fPIC", "-O2", "-o", str(out / "hook.so"), _HOOK_C, "-ldl"], check=True)
    subprocess.run([cc, "-shared", "-fPIC", "-o", str(out / "late.so"), str(out / "late.c")], check=True)
    subprocess.run([cc, "-O2", "-Wl,-z,now", "-pthread", "-o", str(out / "prog"), str(out / "prog.c")], check=True)
    return out, helper


def _env(built, log, **extra):
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "BST_TRACE_JOBSERVER_LEDGER")}
    env.update(LD_PRELOAD=str(built[0] / "hook.so"), BST_TRACE_ELEMENT="e.bst", BST_TRACE_INVOCATION="s", **extra)
    if log is not None:
        env["BST_TRACE_LOG"] = str(log)
    return env


def _ends(built, tmp_path, argv, preload=None):
    log = tmp_path / "plane2.log"
    env = _env(built, log)
    if preload:
        env["LD_PRELOAD"] = preload
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60, check=False)
    ours = [ev for ev in parse_trace_log(log.read_text()) if ev["cmd"].startswith(str(built[0] / "prog"))]
    return done, [(ev["event"], ev["pid"], ev.get("exit_status")) for ev in ours]


@pytest.mark.parametrize("mode", ["exit", "Exit"])
def test_a_program_leaving_by_exit_writes_one_end_and_no_status(built, tmp_path, mode):
    done, events = _ends(built, tmp_path, [str(built[0] / "prog"), mode, "259"])
    pid = events[0][1]
    assert (done.returncode, events) == (3, [("START", pid, None), ("END", pid, None)])
    (record,) = load_records(str(tmp_path / "plane2.log"))
    assert (record["open"], record.get("exit_status"), record["cpu_us"] is not None) == (False, None, True)


def test_a_vfork_childs_exit_writes_no_end(built, tmp_path):
    done, events = _ends(built, tmp_path, [str(built[0] / "prog"), "vfork"])
    pid = events[0][1]
    assert (done.returncode, events) == (0, [("START", pid, None), ("END", pid, None)]), done.stdout


def test_a_clone_vm_newpid_child_of_a_hooked_pid_1_writes_no_end(built, tmp_path):
    if subprocess.run(["unshare", "-Urpf", "--mount-proc", "true"], capture_output=True, check=False).returncode:
        pytest.skip("unshare cannot make a pid namespace on this host")
    argv = ["unshare", "-Urpf", "--mount-proc", str(built[0] / "prog"), "clone"]
    done, events = _ends(built, tmp_path, argv)
    assert (done.returncode, events) == (0, [("START", 1, None), ("END", 1, None)]), done.stderr


def test_a_destructor_after_the_hooks_that_calls_exit_gives_one_end(built, tmp_path):
    preload = f"{built[0] / 'hook.so'} {built[0] / 'late.so'}"  # this order finalizes the hook first
    done, events = _ends(built, tmp_path, [str(built[0] / "prog"), "return"], preload=preload)
    pid = events[0][1]
    assert (done.returncode, events) == (4, [("START", pid, None), ("END", pid, None)])


def test_an_inert_preloads_exit_asks_no_getpid_and_no_proc(built, tmp_path):
    inert = subprocess.run([str(built[0] / "prog"), "seccomp"], env=_env(built, None), check=False)
    traced = subprocess.run([str(built[0] / "prog"), "seccomp"], env=_env(built, tmp_path / "log"), check=False)
    assert (inert.returncode, traced.returncode) == (6, -signal.SIGSYS)  # the probe sees the traced path's calls


def test_a_sigterm_after_the_end_leaves_the_record_no_status_against_the_kernels(built, tmp_path):
    """`_exit(3)`, its idle thread SIGTERMed after the END; the token writes its reap END to a regular file only,
    `env` points the hooked program at the FIFO."""
    fifo, logged = tmp_path / "plane2.fifo", tmp_path / "reap.log"
    os.mkfifo(fifo)
    fd = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    program = ["env", f"BST_TRACE_LOG={fifo}", str(built[0] / "prog"), "opens", "4000"]
    run = [built[1], "run", "--tool", "t", "--cap", "0", "--budget-ms", "0", "--", *program]
    proc = subprocess.Popen(run, env=_env(built, logged, BST_TRACE_OPENS="1"), stderr=subprocess.DEVNULL)
    text, signalled = b"", None
    while proc.poll() is None or select.select([fd], [], [], 0)[0]:
        if select.select([fd], [], [], 0.05)[0]:
            text += os.read(fd, 1 << 16)
        if signalled is None:
            ends = [ev for ev in parse_trace_log(text.decode().rpartition("\n")[0] + "\n") if ev["event"] == "END"]
            if ends:  # its flush is blocked on the pipe this loop has stopped reading
                signalled = os.kill(ends[0]["pid"], signal.SIGTERM) or ends[0]["pid"]
    os.close(fd)
    starts, _, reaped = logged.read_text().partition("END ")
    (tmp_path / "plane2.log").write_text(starts + text.decode() + "END " + reaped)
    (reap,) = [ev for ev in parse_trace_log("END " + reaped) if ev.get("src") == "reap"]
    own = [ev.get("exit_status") for ev in parse_trace_log(text.decode()) if ev["event"] == "END"]
    records = [r for r in load_records(str(tmp_path / "plane2.log")) if r["pid"] == signalled]
    assert (reap["pid"], reap["exit_status"], own, [(r["open"], r.get("exit_status")) for r in records]) == (
        signalled,
        "signal:15",
        [None],
        [(False, None)],
    )


@pytest.mark.parametrize("mode", ["threads", "race"])
def test_threads_leaving_at_once_write_one_end_and_no_status(built, tmp_path, mode):
    """Two threads' `_exit(11)`/`_exit(12)`, or a thread's `_exit(11)` beside main's `exit(14)`: every run writes one
    END, and it names no status the parent's reap could disagree with."""
    wrong, log = [], tmp_path / "plane2.log"
    for _ in range(200):
        log.unlink(missing_ok=True)
        done = subprocess.run([str(built[0] / "prog"), mode], env=_env(built, log), check=False)
        ends = [ev for ev in parse_trace_log(log.read_text()) if ev["event"] == "END"]
        if len(ends) != 1 or ends[0].get("exit_status") is not None:
            wrong.append((done.returncode, [ev.get("exit_status") for ev in ends]))
    assert wrong == []


@pytest.mark.parametrize("how", ["_exit", "exit"])
@pytest.mark.parametrize("act", ["trap", "kill"])
def test_a_process_under_a_seccomp_filter_writes_no_end_and_keeps_its_status(built, tmp_path, act, how):
    """openat trapped to a SIGSYS handler or fatal: the hook writes no END, so neither blocks nor dies on it."""
    done, events = _ends(built, tmp_path, [str(built[0] / "prog"), "filter", act, how])
    if done.returncode == 9:
        pytest.skip("seccomp cannot install a filter on this host")
    assert (done.returncode, [ev[0] for ev in events]) == (3, ["START"]), done.stderr


def test_an_exit_racing_an_exec_is_one_record(built, tmp_path):
    """A thread's `_exit(7)` against main's execv of `prog return` 0-900 us later, 200 runs, its exit_group held 20 ms
    by strace where it can: one record a run, exec_chain 2 where the exec won (rc 0) and 1 where `_exit` won (rc 7)."""
    prog, log, seen, wrong = str(built[0] / "prog"), tmp_path / "plane2.log", set(), []
    wrap = [
        "strace",
        "-f",
        "-qq",
        "-o",
        "/dev/null",
        "-e",
        "trace=exit_group",
        "-e",
        "inject=exit_group:delay_enter=20000",
    ]
    if shutil.which("strace") is None or subprocess.run([*wrap, "true"], capture_output=True, check=False).returncode:
        wrap = []  # the bare race: an END under a successful exec is rarer, never excused
    for run in range(200):
        log.unlink(missing_ok=True)
        argv = [*wrap, prog, "exec", str(300 * (run % 4)), prog, "return"]
        done = subprocess.run(argv, env=_env(built, log), capture_output=True, timeout=60, check=False)
        shape = [(r["open"], r["exec_chain"]) for r in load_records(str(log)) if r["cmd"].startswith(prog)]
        seen.add(done.returncode)
        if shape != [(False, {0: 2, 7: 1}.get(done.returncode))]:
            wrong.append((done.returncode, shape))
    assert wrong == [], (seen, wrong[:5])
