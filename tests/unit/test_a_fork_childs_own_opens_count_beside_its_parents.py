"""UX-1613: a fork child's own opens count beside its parent's, and the window it copied counts once.

The child writes the copied window under its parent's (pid, img) at its first record, then takes its own pid and
img. Each case runs in the hook's WIPEONFORK build and in the pid-only build a kernel before 4.14 gets, except one
pid in two namespaces, which only the page can tell apart.
"""

import ctypes
import os
import re
import resource
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer

NO_SECCOMP = "seccomp cannot install a filter on this host"

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
PROGRAM_C = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <sys/prctl.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
static void o(const char *p) { close(open(p, O_RDONLY)); }
static void at(int d, int n) { for (int i = 0; i < n; i++) close(openat(d, "r1", O_RDONLY)); }
static volatile int stop;
static long spun;
static void *spin(void *arg) { for (; !stop; spun++) o("r1"); return arg; }
static int held[2];
static void *holder(void *arg) { /* a worker's vfork child waits on a pipe, its caller in D meanwhile */
    pid_t c = vfork();
    if (c == 0) { char b; ssize_t r = read(held[0], &b, 1); _exit(r == 1 ? 0 : 1); }
    waitpid(c, NULL, 0);
    return arg;
}
static int vm_child(void *arg) { o("c1"); o("c2"); o("c3"); return arg != NULL; }
static char vm_stack[1 << 16] __attribute__((aligned(16)));
static char vm_stack2[1 << 16] __attribute__((aligned(16)));
static volatile int grandchild_done;
static volatile pid_t middle;
static int grandchild(void *arg) { /* opens once its creator has gone and it hangs under a reaper */
    while (getppid() == middle) usleep(1000);
    o("c1"); o("c2"); o("c3");
    grandchild_done = 1;
    return arg != NULL;
}
static int middle_child(void *arg) {
    middle = getpid();
    clone(grandchild, vm_stack2 + sizeof(vm_stack2), CLONE_VM | SIGCHLD, NULL);
    return arg != NULL;
}
static void *vforker(void *arg) {
    pid_t c = vfork();
    if (c == 0) { o("c1"); _exit(0); }
    waitpid(c, NULL, 0);
    return arg;
}
int main(int argc, char **argv) {
    const char *mode = argv[1];
    printf("pid=%d\n", (int)getpid());
    fflush(stdout);
    if (!strcmp(mode, "dirfd")) { /* parent 1 + 2, child 3 */
        int d = -1; /* no directory, so nothing to join: the open only counts */
        at(d, 1);
        pid_t c = fork();
        if (c == 0) { at(d, 3); exit(0); }
        waitpid(c, NULL, 0);
        at(d, 2);
        return 0;
    }
    if (!strcmp(mode, "daemon")) { /* A and r1, then the daemon re-opens A and opens B; its parent leaves by _exit */
        o("A");
        o("r1");
        if (daemon(1, 1) != 0) return 1;
        o("A");
        o("B");
        return 0;
    }
    if (!strcmp(mode, "mtvfork")) { /* a thread opens nonstop while 300 vfork children open 3 each and _exit */
        pthread_t t;
        pthread_create(&t, NULL, spin, NULL);
        for (int i = 0; i < 300; i++) {
            pid_t c = vfork();
            if (c == 0) { o("c1"); o("c2"); o("c3"); _exit(0); }
            waitpid(c, NULL, 0);
        }
        stop = 1;
        pthread_join(t, NULL);
        printf("made=%ld\n", spun + 900);
        return 0;
    }
    if (!strcmp(mode, "busyvfork")) { /* a worker's vfork child is held while main forks: parent 1 + 2 dirfd, child 3 */
        if (pipe(held) != 0) return 1;
        pthread_t t;
        pthread_create(&t, NULL, holder, NULL);
        usleep(100000);
        int d = -1; /* no directory, so nothing to join: the open only counts */
        at(d, 1);
        pid_t c = fork();
        if (c == 0) { at(d, 3); exit(0); }
        waitpid(c, NULL, 0);
        at(d, 2);
        if (write(held[1], "x", 1) != 1) return 1;
        pthread_join(t, NULL);
        return 0;
    }
    if (!strcmp(mode, "threadvfork")) { /* a worker, not the leader, vforks; its child opens c1, then main execs */
        o("r1");
        pthread_t t;
        pthread_create(&t, NULL, vforker, NULL);
        pthread_join(t, NULL);
        char *a[] = {"/bin/true", NULL};
        execv(a[0], a);
        return 127;
    }
    if (!strcmp(mode, "vforked")) { /* a fork child vforks first; its vfork child opens 1, it 2 */
        o("r1");
        pid_t c = fork();
        if (c == 0) {
            printf("child=%d\n", (int)getpid());
            fflush(stdout);
            if (vfork() == 0) { o("c1"); char *a[] = {"/bin/true", NULL}; execv(a[0], a); _exit(127); }
            if (argc > 2 && !strcmp(argv[2], "early")) { o("c2"); o("c3"); wait(NULL); exit(0); } /* its child unreaped */
            wait(NULL);
            o("c2"); o("c3");
            if (argc > 2) { char *a[] = {"/bin/true", NULL}; execv(a[0], a); }
            exit(0);
        }
        waitpid(c, NULL, 0);
        return 0;
    }
    if (!strcmp(mode, "errno")) { /* the copy's write fails in the child: its own open still reads errno 0 */
        o("r1");
        if (fork() == 0) { errno = 0; int fd = open("r2", O_RDONLY); printf("fd=%d errno=%d\n", fd, errno); exit(0); }
        wait(NULL);
        return 0;
    }
    if (!strcmp(mode, "nommap")) { /* the child's install finds no memory: its open folds into the copy, errno kept */
        o("r1");
        if (fork() == 0) {
            struct sock_filter f[] = {
                BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
                BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_mmap, 0, 1),
                BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | ENOMEM),
                BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
            };
            struct sock_fprog prog = {sizeof(f) / sizeof(f[0]), f};
            if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &prog)) _exit(3);
            errno = 0;
            int fd = open("r2", O_RDONLY);
            printf("child=%d fd=%d errno=%d\n", (int)getpid(), fd, errno);
            fflush(stdout);
            exit(0);
        }
        wait(NULL);
        return 0;
    }
    if (!strcmp(mode, "vmclone")) { /* a CLONE_VM child, its parent in S: one window, 1 + 3 + 1 */
        o("r1");
        pid_t p = clone(vm_child, vm_stack + sizeof(vm_stack), CLONE_VM | SIGCHLD, NULL);
        waitpid(p, 0, 0);
        o("r2");
        return 0;
    }
    if (!strcmp(mode, "vforkvfork")) { /* a vfork child's vfork child opens 3: one window, 1 + 3 + 1 */
        o("r1");
        pid_t c = vfork();
        if (c == 0) {
            pid_t d = vfork();
            if (d == 0) { o("c1"); o("c2"); o("c3"); _exit(0); }
            waitpid(d, 0, 0);
            _exit(0);
        }
        waitpid(c, 0, 0);
        o("r2");
        return 0;
    }
    if (!strcmp(mode, "cloneparent")) { /* a CLONE_PARENT child shares this memory, its parent not this process */
        o("r1");
        clone(vm_child, vm_stack + sizeof(vm_stack), CLONE_VM | CLONE_VFORK | CLONE_PARENT, NULL);
        char *a[] = {"/bin/true", NULL};
        execv(a[0], a);
        return 1;
    }
    if (!strcmp(mode, "pid1")) { /* pid 1 of a namespace: its vfork child opens 3, then it execs */
        o("r1");
        if (vfork() == 0) { o("c1"); o("c2"); o("c3"); _exit(0); }
        char *a[] = {"/bin/true", NULL};
        execv(a[0], a);
        return 1;
    }
    if (!strcmp(mode, "reparented")) { /* a CLONE_VM grandchild outlives its creator, then opens 3; then this execs */
        o("r1");
        pid_t b = clone(middle_child, vm_stack + sizeof(vm_stack), CLONE_VM | SIGCHLD, NULL);
        waitpid(b, 0, 0);
        while (!grandchild_done) usleep(1000);
        char *a[] = {"/bin/true", NULL};
        execv(a[0], a);
        return 1;
    }
    if (!strcmp(mode, "clone")) { /* no atfork handler runs: parent 2 + 1, child 3 */
        o("r1"); o("r2");
        pid_t p = (pid_t)syscall(SYS_clone, SIGCHLD, 0, 0, 0, 0);
        if (p == 0) { o("c1"); o("c2"); o("c3"); exit(0); }
        waitpid(p, 0, 0);
        o("r3");
        return 0;
    }
    /* nspid: P, pid 2 of its namespace, opens 2 + 2 around C1 (pid 1 of a new one), whose C2 (pid 2) opens 1 */
    o("r1"); o("r2");
    if (unshare(CLONE_NEWPID) != 0) return 1;
    if (fork() == 0) {
        if (fork() == 0) { o("r3"); exit(0); }
        wait(NULL);
        _exit(0);
    }
    wait(NULL);
    o("c1"); o("c2");
    return 0;
}
"""


def _kcmp_answers():
    """Whether this host's kcmp works: without it the pid-only build folds a fork child, as pid-only-no-kcmp does."""
    number = {"x86_64": 312, "aarch64": 272}.get(os.uname().machine)
    libc = ctypes.CDLL(None, use_errno=True)
    return number is not None and libc.syscall(number, os.getpid(), os.getpid(), 1, 0, 0) == 0


#: The WIPEONFORK page, or the pid alone before Linux 4.14; with kcmp, and without it (gVisor, a seccomp EPERM).
BUILDS = {"page": [], "pid-only": ["-DHOOK_PID_ONLY"], "page-no-kcmp": ["-DHOOK_NO_KCMP"]}
if not _kcmp_answers():
    del BUILDS["pid-only"]
#: With neither, a fork child folds as on main; only what must hold whatever the build runs there.
SHARING = {**BUILDS, "pid-only-no-kcmp": ["-DHOOK_PID_ONLY", "-DHOOK_NO_KCMP"]}


def _build(where, flags):
    hook = where / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", *flags, "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    (where / "program.c").write_text(PROGRAM_C)
    subprocess.run([CC, "-O2", "-pthread", "-o", str(where / "program"), str(where / "program.c")], check=True)
    return str(hook), str(where / "program")


@pytest.fixture(scope="module", params=list(BUILDS))
def built(request, tmp_path_factory):
    return request.param, *_build(tmp_path_factory.mktemp("fork"), BUILDS[request.param])


@pytest.fixture(scope="module", params=list(SHARING))
def sharing(request, tmp_path_factory):
    return request.param, *_build(tmp_path_factory.mktemp("share"), SHARING[request.param])


def _opens(hook, argv, cwd, prefix=()):
    for name in ("r1", "r2", "r3", "c1", "c2", "c3", "A", "B"):
        (cwd / name).write_text("")
    log = cwd / "trace.log"
    env = dict(os.environ, HOOK=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    env.pop("BST_TRACE_OPENS_SEEN", None)
    if prefix:
        argv = [*prefix, "sh", "-c", 'LD_PRELOAD="$HOOK" "$@"', "sh", *argv]
    else:
        env["LD_PRELOAD"] = hook
    subprocess.run(argv, env=env, cwd=cwd, check=True, capture_output=True)
    return tracer.parse_open_records(log.read_text())["f.bst"]


def test_a_childs_dirfd_opens_add_to_its_parents(built, tmp_path):
    _kind, hook, program = built
    assert _opens(hook, [program, "dirfd"], tmp_path)["dirfd"] == 6


def test_a_subshells_relative_opens_add_to_its_shells(built, tmp_path):
    _kind, hook, _program = built
    script = "read a < r1; ( read b < r2; read c < r3; read d < c1; exit 0 ); read e < c2; exit 0"
    assert _opens(hook, ["bash", "-c", script], tmp_path)["relative"] == 5


def test_a_raw_clone_childs_opens_add_to_its_parents(built, tmp_path):
    _kind, hook, program = built
    assert _opens(hook, [program, "clone"], tmp_path)["relative"] == 6


@pytest.mark.parametrize("then", ["exit", "exec", "early"])
def test_a_fork_child_that_vforks_first_keeps_its_own_opens(built, tmp_path, then):
    _kind, hook, program = built
    log = tmp_path / "trace.log"
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    for name in ("r1", "c1", "c2", "c3"):
        (tmp_path / name).write_text("")
    argv = [program, "vforked", *([then] if then != "exit" else [])]
    out = subprocess.run(argv, env=env, cwd=tmp_path, check=True, capture_output=True, text=True).stdout
    child = re.search(r"child=(\d+)", out).group(1)
    by_pid = tracer.parse_open_records(log.read_text())["f.bst"]["relative_by_pid"]

    assert _keeps_its_own(by_pid, child), by_pid


def _keeps_its_own(by_pid, child):
    """r1 under the parent; c1 c2 c3 in the fork child's one window, under the vfork child that installed it where
    there is no kcmp to say it shares its parent's memory (UX-1789)."""
    counted = sorted(n for n in by_pid.values() if n)
    return by_pid.get(child, 0) in (0, 3) and counted == [1, 3]


def _under_900_mb():
    resource.setrlimit(resource.RLIMIT_AS, (900 << 20, 900 << 20))


def test_a_fork_child_that_vforks_first_keeps_its_own_opens_under_an_address_space_limit(built, tmp_path):
    """A sharing test must not spend the program's address space, nor give up under a limit."""
    _kind, hook, program = built
    log = tmp_path / "trace.log"
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    for name in ("r1", "c1", "c2", "c3"):
        (tmp_path / name).write_text("")
    argv = [program, "vforked", "exec"]
    run = subprocess.run(
        argv, env=env, cwd=tmp_path, check=True, capture_output=True, text=True, preexec_fn=_under_900_mb
    )
    child = re.search(r"child=(\d+)", run.stdout).group(1)

    assert _keeps_its_own(tracer.parse_open_records(log.read_text())["f.bst"]["relative_by_pid"], child), (
        log.read_text()
    )


def test_a_refused_install_folds_the_child_into_its_parents_window(built, tmp_path):
    """No memory for a fresh window: the child records into the copy under its parent's pid, as main does, its errno 0."""
    _kind, hook, program = built
    for name in ("r1", "r2"):
        (tmp_path / name).write_text("")
    log = tmp_path / "trace.log"
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    run = subprocess.run([program, "nommap"], env=env, cwd=tmp_path, capture_output=True, text=True)
    if run.returncode == 3 or "child=" not in run.stdout:
        pytest.skip(NO_SECCOMP)
    child = re.search(r"child=(\d+)", run.stdout).group(1)
    by_pid = tracer.parse_open_records(log.read_text())["f.bst"]["relative_by_pid"]
    assert run.stdout.endswith("errno=0\n") and "fd=-1" not in run.stdout, run.stdout
    assert child not in by_pid and sorted(n for n in by_pid.values() if n) == [2], by_pid


def test_a_failed_write_of_the_copy_leaves_the_childs_errno(built, tmp_path):
    _kind, hook, program = built
    (tmp_path / "r1").write_text("")
    (tmp_path / "r2").write_text("")
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(tmp_path / "gone" / "log"), BST_TRACE_OPENS="1")
    out = subprocess.run([program, "errno"], env=env, cwd=tmp_path, check=True, capture_output=True, text=True).stdout

    assert out.endswith("errno=0\n") and "fd=-1" not in out, out


def test_a_vfork_child_leaves_a_threaded_parents_window_alone(sharing, tmp_path):
    _kind, hook, program = sharing
    log = tmp_path / "trace.log"
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="f.bst")
    for name in ("r1", "c1", "c2", "c3"):
        (tmp_path / name).write_text("")
    out = subprocess.run([program, "mtvfork"], env=env, cwd=tmp_path, check=True, capture_output=True, text=True)
    made = int(re.search(r"made=(\d+)", out.stdout).group(1))
    opens = tracer.parse_open_records(log.read_text())["f.bst"]

    # The vfork children record into their parent's window, racing its thread: main loses 0.7% that way.
    assert opens["processes"] == 1 and opens["relative"] >= 0.9 * made, (opens["processes"], opens["relative"], made)


def test_a_child_sharing_a_running_parents_memory_records_into_its_window(sharing, tmp_path):
    """No thread of the parent waits in D, as a vfork caller's may not yet when its child first opens (UX-1747)."""
    _kind, hook, program = sharing
    opens = _opens(hook, [program, "vmclone"], tmp_path)
    assert (opens["processes"], opens["relative"]) == (1, 5), opens["relative_by_pid"]


def test_a_vfork_childs_vfork_child_records_into_the_window_they_share(sharing, tmp_path):
    _kind, hook, program = sharing
    opens = _opens(hook, [program, "vforkvfork"], tmp_path)
    assert (opens["processes"], opens["relative"]) == (1, 5), opens["relative_by_pid"]


def test_a_clone_parent_child_records_into_the_window_it_shares(sharing, tmp_path):
    """Its parent chain leaves out the process whose memory it shares; that one execs straight after."""
    _kind, hook, program = sharing
    paths = _opens(hook, [program, "cloneparent"], tmp_path)["paths"]
    assert {str(tmp_path / n) for n in ("r1", "c1", "c2", "c3")} <= set(paths), sorted(paths)


def test_a_clone_vm_grandchild_under_a_reaper_records_into_the_window_it_shares(sharing, tmp_path):
    """Its creator has left, so neither its parent nor its chain names the process whose memory it shares."""
    _kind, hook, program = sharing
    paths = _opens(hook, [program, "reparented"], tmp_path)["paths"]
    assert {str(tmp_path / n) for n in ("r1", "c1", "c2", "c3")} <= set(paths), sorted(paths)


def test_a_worker_threads_vfork_child_records_into_its_parents_window(sharing, tmp_path):
    _kind, hook, program = sharing
    paths = _opens(hook, [program, "threadvfork"], tmp_path)["paths"]
    assert {str(tmp_path / "r1"), str(tmp_path / "c1")} <= set(paths), sorted(paths)


def test_a_fork_child_beside_another_threads_vfork_takes_its_window(built, tmp_path):
    _kind, hook, program = built
    assert _opens(hook, [program, "busyvfork"], tmp_path)["dirfd"] == 6


def test_a_daemon_records_its_parents_opens_and_its_own(built, tmp_path):
    _kind, hook, program = built
    _opens(hook, [program, "daemon"], tmp_path)
    for _ in range(50):  # the daemon outlives its parent by a moment
        paths = tracer.parse_open_records((tmp_path / "trace.log").read_text())["f.bst"]["paths"]
        if str(tmp_path / "B") in paths:
            break
        subprocess.run(["sleep", "0.05"], check=True)
    assert {str(tmp_path / name) for name in ("A", "r1", "B")} <= set(paths), "r1 is in the copied window alone"


def test_a_child_with_its_parents_pid_in_another_namespace_counts_apart(tmp_path):
    """The page's build alone: the pid-only build cannot tell one pid in two namespaces apart."""
    hook, program = tmp_path / "hook.so", tmp_path / "program"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    (tmp_path / "program.c").write_text(PROGRAM_C)
    subprocess.run([CC, "-O2", "-pthread", "-o", str(program), str(tmp_path / "program.c")], check=True)
    if subprocess.run(["unshare", "-rpf", "--mount-proc", "true"], capture_output=True).returncode != 0:
        pytest.skip("unshare cannot make a pid namespace on this host")
    opens = _opens(str(hook), [str(program), "nspid"], tmp_path, prefix=("unshare", "-rpf", "--mount-proc"))
    assert opens["relative_by_pid"]["2"] == 5, opens["relative_by_pid"]


def test_a_vfork_child_of_pid_1_records_into_its_window(tmp_path):
    """Without kcmp, the owner at pid 1 is still an ancestor; it execs straight after its child."""
    if subprocess.run(["unshare", "-rpf", "--mount-proc", "true"], capture_output=True).returncode != 0:
        pytest.skip("unshare cannot make a pid namespace on this host")
    hook, program = _build(tmp_path, SHARING["page-no-kcmp"])
    paths = _opens(hook, ["unshare", "-rpf", "--mount-proc", program, "pid1"], tmp_path)["paths"]
    assert {str(tmp_path / n) for n in ("r1", "c1", "c2", "c3")} <= set(paths), sorted(paths)
