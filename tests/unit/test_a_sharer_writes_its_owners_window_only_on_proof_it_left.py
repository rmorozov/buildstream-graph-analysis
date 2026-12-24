"""UX-1788 (brk380f): a process sharing its owner's memory writes the owner's window only on proof the owner left.

No kcmp answer, or a leader gone by pthread_exit, is no proof: a vfork child that execs then writes nothing. A
sharer's write never touches the guard its creator's thread reads, and a pid read in another namespace names nobody.
"""

import collections
import ctypes
import os
import re
import shutil
import subprocess
import threading
import time

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
NO_PIDNS = "unshare cannot make a pid namespace on this host"
SPAWNS = 50
PROGRAM_C = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/mount.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
static void o(const char *p) { int fd = open(p, O_RDONLY); if (fd >= 0) close(fd); }
static void fill(const char *fifo) { /* raw, so the hook sees nothing: the log's pipe is full from here */
    long fd = syscall(SYS_openat, AT_FDCWD, fifo, O_WRONLY | O_NONBLOCK);
    static char zero[4096];
    while (syscall(SYS_write, fd, zero, sizeof(zero)) > 0) ;
    while (syscall(SYS_write, fd, zero, 1) > 0) ;
    syscall(SYS_close, fd);
}
static void *spawn(void *arg) {
    for (int i = 0; i < 50; i++) {
        pid_t c = vfork();
        if (c == 0) { execl("/bin/true", "true", (char *)NULL); _exit(127); }
        waitpid(c, NULL, 0);
    }
    return arg;
}
static volatile int go, ready;
static void *spawn_at_go(void *arg) { while (!go) usleep(100); return spawn(arg); }
static void slow_exit(void) { /* a memfd only this thread's table holds: its exit's last close, after exit_mm */
    static char mb[1 << 20];
    if (unshare(CLONE_FILES)) _exit(5);
    int m = memfd_create("slow", 0);
    for (int i = 0; i < 64; i++) if (write(m, mb, sizeof(mb)) != sizeof(mb)) _exit(6);
}
static void *slow_then_exit(void *arg) { slow_exit(); __atomic_add_fetch(&ready, 1, __ATOMIC_SEQ_CST); while (!go) usleep(100); pthread_exit(arg); }
static volatile pid_t victim;
static void *killer(void *arg) { while (victim == 0) usleep(1000); usleep(300000); kill(victim, SIGKILL); return arg; }
static char stack[1 << 16] __attribute__((aligned(16)));
static int hide;
static int sharer(void *arg) { /* with `hide`, it reads no /proc: a namespace unread, which proves nothing */
    if (hide && (unshare(CLONE_NEWNS) || mount(NULL, "/", NULL, MS_REC | MS_PRIVATE, NULL) ||
                 mount("none", "/proc", "tmpfs", 0, NULL))) _exit(4);
    o("c1");
    _exit(0);
    return arg != NULL;
}
int main(int argc, char **argv) {
    const char *mode = argv[1];
    o("r1");
    if (!strcmp(mode, "spawn")) { spawn(NULL); return 0; }
    if (!strcmp(mode, "chroot")) { if (chroot(".") != 0) return 3; o("r2"); return 0; } /* no /proc in here */
    if (!strcmp(mode, "failexec")) { execl("/nonexistent", "x", (char *)NULL); o("r2"); spawn(NULL); return 0; }
    if (!strcmp(mode, "zleader")) { pthread_t t; pthread_create(&t, NULL, spawn, NULL); pthread_exit(NULL); }
    if (!strcmp(mode, "zslow") || !strcmp(mode, "zslow2")) { /* the leader's exit frees 64 MB past its exit_mm */
        pthread_t t, w;
        if (mode[5]) pthread_create(&w, NULL, slow_then_exit, NULL); /* a lower tid than the spawner's, exiting too */
        pthread_create(&t, NULL, spawn_at_go, NULL);
        slow_exit();
        while (ready < (mode[5] ? 1 : 0)) usleep(100);
        go = 1;
        pthread_exit(NULL);
    }
    if (!strcmp(mode, "rawfork")) { /* a raw fork's child: no wrapper marks it, kcmp alone says another memory */
        pid_t c = (pid_t)syscall(SYS_fork);
        if (c == 0) { o("c1"); _exit(0); }
        waitpid(c, NULL, 0);
        return 0;
    }
    if (!strcmp(mode, "daemon")) { return daemon(1, 1) != 0; } /* the child exits by exit(), never opening */
    if (!strcmp(mode, "vkill")) { /* V dies in its install's copy write; F, whose TLS V shared, opens r2 after */
        pid_t f = fork();
        if (f != 0) { waitpid(f, NULL, 0); return 0; }
        fill(argv[2]);
        pthread_t t;
        pthread_create(&t, NULL, killer, NULL);
        pid_t v = vfork();
        if (v == 0) { victim = (pid_t)syscall(SYS_getpid); o("c1"); sleep(2); _exit(0); }
        waitpid(v, NULL, 0);
        o("r2");
        return 0;
    }
    if (!strcmp(mode, "nsonehide")) { hide = 1; mode = "nsone"; }
    if (!strcmp(mode, "failexecs")) { /* the second and third leave nothing pending */
        for (int i = 0; i < 3; i++) execl("/nonexistent", "x", (char *)NULL);
        o("r2");
        return 0;
    }
    if (!strcmp(mode, "nsone")) { /* C, pid 1 of its own namespace, shares F's memory and leaves first */
        fill(argv[2]);
        pid_t c = clone(sharer, stack + sizeof(stack), CLONE_VM | CLONE_NEWPID | SIGCHLD, NULL);
        usleep(300000);
        o("c2");
        waitpid(c, NULL, 0);
        return c < 0;
    }
    return 2;
}
"""
BUILDS = {"page": [], "pid-only": ["-DHOOK_PID_ONLY"]}
NO_KCMP = {"page-no-kcmp": ["-DHOOK_NO_KCMP"], "pid-only-no-kcmp": ["-DHOOK_PID_ONLY", "-DHOOK_NO_KCMP"]}


def _build(where, flags):
    hook = where / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", *flags, "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    (where / "program.c").write_text(PROGRAM_C)
    subprocess.run([CC, "-O2", "-pthread", "-o", str(where / "program"), str(where / "program.c")], check=True)
    return str(hook), str(where / "program")


@pytest.fixture(scope="module", params=list(BUILDS))
def built(request, tmp_path_factory):
    return _build(tmp_path_factory.mktemp("prove"), BUILDS[request.param])


@pytest.fixture(scope="module", params=list(NO_KCMP))
def unanswered(request, tmp_path_factory):
    return _build(tmp_path_factory.mktemp("unanswered"), NO_KCMP[request.param])


def _env(hook, log):
    env = dict(os.environ, HOOK=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    env.pop("BST_TRACE_OPENS_SEEN", None)
    return env


def _most_blocks(hook, program, mode, cwd):
    """The most OPENS blocks any one pid wrote: the owner's, once a sharer writes the owner's window again."""
    (cwd / "r1").write_text("")
    log = cwd / "trace.log"
    subprocess.run([program, mode], env={**_env(hook, log), "LD_PRELOAD": hook}, cwd=cwd, check=True)
    return max(collections.Counter(re.findall(r"^OPENS pid=(\d+) ", log.read_text(), re.M)).values())


def _through_a_full_pipe(hook, argv, cwd, prefix=()):
    """Run with the log a FIFO whose pipe the program fills; drain it 1 s in. The paths, and the most blocks one pid wrote."""
    for name in ("r1", "r2", "c1", "c2"):
        (cwd / name).write_text("")
    fifo = cwd / "log.fifo"
    os.mkfifo(fifo)
    reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
    out = bytearray()
    cmd = [*prefix, "sh", "-c", 'LD_PRELOAD="$HOOK" exec "$@"', "sh", *argv, str(fifo)]
    proc = subprocess.Popen(cmd, env=_env(hook, fifo), cwd=cwd)

    def drain():
        time.sleep(1)
        while True:
            ended = proc.poll() is not None  # asked before the read: the last block is written as it ends
            try:
                chunk = os.read(reader, 65536)
            except BlockingIOError:
                if ended:
                    break
                time.sleep(0.01)
                continue
            if not chunk and ended:
                break
            out.extend(chunk)

    thread = threading.Thread(target=drain)
    thread.start()
    assert proc.wait(timeout=30) == 0
    thread.join(timeout=30)
    os.close(reader)
    text = out.replace(b"\0", b"").decode()
    most = max(collections.Counter(re.findall(r"^OPENS pid=(\d+) ", text, re.M)).values())
    return tracer.parse_open_records(text)["f.bst"]["paths"], most


def _kcmp_answers():
    """Whether this host's kcmp works, as test_a_copied_window_is_taken_once_and_shared_for_free.py asks it."""
    number = {"x86_64": 312, "aarch64": 272}.get(os.uname().machine)
    libc = ctypes.CDLL(None, use_errno=True)
    return number is not None and libc.syscall(number, os.getpid(), os.getpid(), 1, 0, 0) == 0


def _named(cwd, *names):
    return {str(cwd / name) for name in names}


def test_a_vfork_child_with_no_kcmp_answer_writes_no_copy_of_its_owners_window(unanswered, tmp_path):
    hook, program = unanswered
    assert _most_blocks(hook, program, "spawn", tmp_path) <= 2, f"{SPAWNS} vfork children each wrote the window again"


def test_a_vfork_child_after_its_owners_failed_exec_writes_no_copy(built, tmp_path):
    hook, program = built
    (tmp_path / "r2").write_text("")
    assert _most_blocks(hook, program, "failexec", tmp_path) <= 2, "a failed exec returns the owner to its memory"


def test_a_vfork_child_beside_a_leader_gone_by_pthread_exit_writes_no_copy(built, tmp_path):
    hook, program = built
    assert _most_blocks(hook, program, "zleader", tmp_path) <= 2, "a zombie leader's group still runs in its memory"


@pytest.mark.parametrize("mode", ["zslow", "zslow2"], ids=["leader", "leader and a lower tid"])
def test_a_vfork_child_beside_a_leader_still_exiting_writes_no_copy(built, tmp_path, mode):
    """UX-2311: a leader past dropping its memory and not yet a zombie reads another memory by kcmp and no `Z`; so
    does a thread exiting beside it, which only a scan of every thread answers past."""
    hook, program = built
    assert _most_blocks(hook, program, mode, tmp_path) <= 2, "an exiting leader's group still runs in its memory"


def test_a_raw_fork_child_in_a_pid_namespace_reading_the_hosts_proc_keeps_its_opens(built, tmp_path):
    """UX-2311 (breaker): a host tid the scan reads answers kcmp -1 here, which is no proof the child shares memory."""
    hook, program = built
    if subprocess.run(["unshare", "-rpf", "true"], capture_output=True).returncode != 0:
        pytest.skip(NO_PIDNS)
    if not _kcmp_answers():  # without kcmp a raw fork child folds into its parent's window by design
        pytest.skip("kcmp does not answer on this host")
    (tmp_path / "r1").write_text("")
    (tmp_path / "c1").write_text("")
    log = tmp_path / "trace.log"
    env = {**_env(hook, log), "LD_PRELOAD": hook}
    subprocess.run(["unshare", "-rpf", program, "rawfork"], env=env, cwd=tmp_path, check=True)
    assert str(tmp_path / "c1") in tracer.parse_open_records(log.read_text())["f.bst"]["paths"]


def test_a_daemon_child_that_never_opens_writes_its_parents_copy(built, tmp_path):
    hook, program = built
    (tmp_path / "r1").write_text("")
    log = tmp_path / "trace.log"
    subprocess.run([program, "daemon"], env={**_env(hook, log), "LD_PRELOAD": hook}, cwd=tmp_path, check=True)
    for _ in range(50):  # the daemon outlives its parent by a moment
        if log.exists() and str(tmp_path / "r1") in log.read_text():
            break
        time.sleep(0.05)
    assert str(tmp_path / "r1") in tracer.parse_open_records(log.read_text())["f.bst"]["paths"]


def test_a_vfork_child_killed_in_its_copy_write_leaves_its_creators_opens_recorded(built, tmp_path):
    hook, program = built
    paths, _most = _through_a_full_pipe(hook, [program, "vkill"], tmp_path)
    assert _named(tmp_path, "r2") <= set(paths), sorted(paths)


def test_an_owner_in_a_chroot_with_no_proc_still_writes_its_window(built, tmp_path):
    if subprocess.run(["unshare", "-rpf", "true"], capture_output=True).returncode != 0:
        pytest.skip(NO_PIDNS)
    hook, program = built
    for name in ("r1", "r2"):
        (tmp_path / name).write_text("")
    env = {**_env(hook, "trace.log"), "LD_PRELOAD": hook}  # relative: the chroot is the cwd
    subprocess.run(["unshare", "-r", program, "chroot"], env=env, cwd=tmp_path, check=True)
    assert str(tmp_path / "r1") in (tmp_path / "trace.log").read_text().splitlines(), "the owner wrote no window"


def test_an_owners_leave_with_nothing_pending_resets_nothing(built, tmp_path):
    hook, program = built
    (tmp_path / "r1").write_text("")
    (tmp_path / "r2").write_text("")
    log = tmp_path / "trace.log"
    subprocess.run([program, "failexecs"], env={**_env(hook, log), "LD_PRELOAD": hook}, cwd=tmp_path, check=True)
    parts = re.findall(r"^OPENS .* part=(\d+) ", log.read_text(), re.M)
    assert parts == ["0", "1"], f"{parts}: an empty window was reset, erasing what a sharer records meanwhile"


@pytest.mark.parametrize("mode", ["nsone", "nsonehide"], ids=["proc", "hidden"])
@pytest.mark.parametrize("prefix", [("unshare", "-r"), ("unshare", "-rpf", "--mount-proc")], ids=["host", "pid1"])
def test_a_sharer_in_another_pid_namespace_neither_owns_nor_writes_its_creators_window(tmp_path, prefix, mode):
    if subprocess.run([*prefix, "unshare", "-p", "true"], capture_output=True).returncode != 0:
        pytest.skip(NO_PIDNS)
    hook, program = _build(tmp_path, BUILDS["page"])
    paths, most = _through_a_full_pipe(hook, [program, mode], tmp_path, prefix=prefix)
    assert _named(tmp_path, "c1", "c2") <= set(paths), sorted(paths)
    unconfirmed = mode == "nsonehide" and "-rpf" in prefix  # pid 1 with no namespace read may be the owner
    assert most == (2 if unconfirmed else 1), "an unconfirmed owner writes, emptying none"
