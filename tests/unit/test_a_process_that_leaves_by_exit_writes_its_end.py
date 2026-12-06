"""UX-1860: a hooked process that leaves by `_exit` or `_Exit` writes its own END, with its rusage and `exit=`.

holds: one END per process - a destructor that runs after the hook's and calls `_exit` writes none; a vfork
child's `_exit` and a CLONE_VM|CLONE_NEWPID child of a hooked pid 1 write none; with BST_TRACE_LOG unset `_exit`
asks the kernel no getpid and no /proc (a seccomp probe that kills on either); a SIGTERM that lands while the
opens window flushes (the log a FIFO the test stops reading) cannot change the status the END already wrote.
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
            BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_getpid, 2, 0),
            BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_newfstatat, 1, 0),
            BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
            BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        };
        struct sock_fprog prog = {sizeof(f) / sizeof(f[0]), f};
        if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog)) return 9;
        _exit(6);
    }
    for (int i = 0; i < atoi(argv[2]); i++) { /* opens: a window far past the pipe's 64 KiB */
        char path[160];
        snprintf(path, sizeof(path), "/nonexistent/ux1860/%0120d", i);
        open(path, O_RDONLY);
    }
    _exit(0);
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
def test_a_program_leaving_by_exit_writes_one_end_with_its_status(built, tmp_path, mode):
    done, events = _ends(built, tmp_path, [str(built[0] / "prog"), mode, "259"])
    pid = events[0][1]
    assert (done.returncode, events) == (3, [("START", pid, None), ("END", pid, "3")])
    (record,) = load_records(str(tmp_path / "plane2.log"))
    assert (record["open"], record["exit_status"], record["cpu_us"] is not None) == (False, "3", True)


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


def test_a_sigterm_while_the_window_flushes_cannot_change_the_written_status(built, tmp_path):
    """The token writes its reap END to a regular file only; `env` points the hooked program at the FIFO."""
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
    records = [r for r in load_records(str(tmp_path / "plane2.log")) if r["pid"] == signalled]
    assert (reap["pid"], [(r["open"], r["exit_status"]) for r in records]) == (
        signalled,
        [(False, reap["exit_status"])],
    )


@pytest.mark.parametrize("mode", ["threads", "race"])
def test_threads_leaving_at_once_write_one_end_whose_status_is_the_kernels(built, tmp_path, mode):
    """Two threads' `_exit(11)`/`_exit(12)`, or a thread's `_exit(11)` beside main's `exit(14)`: the END a run wrote
    names the status its parent reaps, and every run writes one."""
    wrong, log = [], tmp_path / "plane2.log"
    for _ in range(200):
        log.unlink(missing_ok=True)
        done = subprocess.run([str(built[0] / "prog"), mode], env=_env(built, log), check=False)
        ends = [ev for ev in parse_trace_log(log.read_text()) if ev["event"] == "END"]
        if len(ends) != 1 or ends[0].get("exit_status") not in (None, str(done.returncode)):
            wrong.append((done.returncode, [ev.get("exit_status") for ev in ends]))
    assert wrong == []
