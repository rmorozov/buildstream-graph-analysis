"""UX-1550: the hook writes a process's opens before each exec of the family, not only at exit.

A wrapper that opens the jobserver fifo and execs a clang canary records the open. Each call first fails on a
missing path, keeping its errno and writing nothing twice, then reaches the canary with its argv and envp intact;
the reader adds a pid's totals across images (`img=`, never the stack canary): an exec's, and a fork child's own
opens, which never repeat its parent's. A vfork child writes nothing of its parent's arena; an open that only
counts still writes; 20,000 images of one pid read in linear time.
"""

import io
import os
import re
import shutil
import subprocess
import time

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
FAMILY = ("execve", "execv", "execvp", "execvpe", "execl", "execlp", "execle", "fexecve", "execveat")
#: The calls that take an envp: the wrapper hands them its environment with `BGA_CANARY=envp`.
ENVP = {"execve", "execvpe", "execle", "fexecve", "execveat"}
WRAPPER_C = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
int main(int argc, char **argv) {
    const char *mode = argv[1], *canary = argv[3], *gone = "/nonexistent/bga-canary";
    char *envp[256];
    int k = 0;
    for (char **e = environ; *e && k < 254; e++)
        if (strncmp(*e, "BGA_CANARY=", 11))
            envp[k++] = *e;
    envp[k++] = "BGA_CANARY=envp";
    envp[k] = NULL;
    printf("pid=%d\n", (int)getpid());
    fflush(stdout);
    close(open(argv[2], O_RDONLY | O_NONBLOCK));
    close(open("wrapper-rel", O_RDONLY));
    if (!strcmp(mode, "vfork") && argc > 4) {
        pid_t child = vfork();
        if (child == 0) {
            execl(canary, canary, (char *)NULL);
            _exit(127);
        }
        waitpid(child, NULL, 0);
        close(open(argv[4], O_RDONLY));
        return 0;
    }
    if (!strcmp(mode, "fork")) { /* each child makes one relative open of its own and exits (no exec) */
        for (int i = 0; i < 5; i++) {
            if (fork() == 0) {
                close(open("canary-rel", O_RDONLY));
                exit(0);
            }
            wait(NULL);
        }
        if (fork() == 0) { /* and one opens, then execs: its own window goes out before the exec */
            char *args[] = {(char *)canary, NULL};
            close(open("child-exec-rel", O_RDONLY));
            execv(canary, args);
            _exit(127);
        }
        wait(NULL);
        return 0;
    }
    if (!strcmp(mode, "countonly")) { /* after a failed exec, opens that only count: a dirfd's, a dropped one */
        int d = open(".", O_RDONLY | O_DIRECTORY);
        char *args[] = {(char *)canary, NULL};
        execv(gone, args);
        for (int i = 0; i < 3; i++)
            close(openat(d, "wrapper-rel", O_RDONLY));
        char longrel[4200];
        memset(longrel, 'a', sizeof longrel - 1);
        longrel[sizeof longrel - 1] = 0;
        close(open(longrel, O_RDONLY));
        if (argc > 4)
            execv(canary, args);
        return 0;
    }
    for (int pass = 0; pass < 2; pass++) {
        const char *path = pass ? canary : gone;
        char *args[] = {(char *)path, "one", "two words", NULL};
        errno = 0;
        if (!strcmp(mode, "execve")) execve(path, args, envp);
        if (!strcmp(mode, "execv")) execv(path, args);
        if (!strcmp(mode, "execvp")) execvp(path, args);
        if (!strcmp(mode, "execvpe")) execvpe(path, args, envp);
        if (!strcmp(mode, "execl")) execl(path, path, "one", "two words", (char *)NULL);
        if (!strcmp(mode, "execlp")) execlp(path, path, "one", "two words", (char *)NULL);
        if (!strcmp(mode, "execle")) execle(path, path, "one", "two words", (char *)NULL, envp);
        if (!strcmp(mode, "fexecve")) fexecve(pass ? open(path, O_RDONLY | O_CLOEXEC) : -1, args, envp);
        if (!strcmp(mode, "execveat")) execveat(AT_FDCWD, path, args, envp, 0);
        printf("errno=%d\n", errno);
        fflush(stdout);
    }
    return 127;
}
"""
CANARY_C = r"""
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
int main(int argc, char **argv) {
    close(open("canary-rel", O_RDONLY));
    for (int i = 1; i < argc; i++)
        printf("%s|", argv[i]);
    const char *e = getenv("BGA_CANARY");
    printf("\nenv=%s\n", e ? e : "-");
    return 0;
}
"""
#: The breaker's nspid.c: P, pid 2 of its namespace, makes 2 relative opens, unshares a pid namespace and forks
#: C1 (pid 1), which forks C2 (pid 2): C2's execve finds getpid() == the g_pid it inherited from P.
NSPID_C = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>
int main(void) {
    printf("pid=%d\n", (int)getpid());
    fflush(stdout);
    close(open("rel1", O_RDONLY));
    close(open("rel2", O_RDONLY));
    if (unshare(CLONE_NEWPID) != 0)
        return 1;
    if (fork() == 0) {
        if (fork() == 0) {
            char *av[] = {"true", NULL};
            execv("/bin/true", av);
            _exit(127);
        }
        wait(NULL);
        _exit(0);
    }
    wait(NULL);
    return 0;
}
"""
#: The process's stack canary (x86_64 %fs:0x28; 0 elsewhere) and AT_RANDOM's two halves, as 16 hex digits each.
SECRET_C = r"""
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/auxv.h>
int main(void) {
    uint64_t canary = 0, r[2];
#ifdef __x86_64__
    __asm__("mov %%fs:0x28, %0" : "=r"(canary));
#endif
    memcpy(r, (const void *)getauxval(AT_RANDOM), sizeof(r));
    printf("%016llx %016llx %016llx\n", (unsigned long long)canary, (unsigned long long)r[0], (unsigned long long)r[1]);
    return 0;
}
"""
HEADER = re.compile(r"^OPENS pid=(\d+) .*? unique=(\d+) .*? part=(\d+)")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("exec")
    hook, wrapper, canary = where / "hook.so", where / "wrapper", where / "clang"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(hook), tracer._HOOK_C, "-ldl"], check=True)
    for name, source in (("wrapper", WRAPPER_C), ("clang", CANARY_C)):
        (where / f"{name}.c").write_text(source)
        subprocess.run([CC, "-O2", "-o", str(where / name), str(where / f"{name}.c")], check=True)
    return str(hook), str(wrapper), str(canary)


def _traced(hook, log, argv):
    env = dict(os.environ, LD_PRELOAD=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="w.bst")
    env.pop("BST_TRACE_OPENS_SEEN", None)
    env["BGA_CANARY"] = "environ"
    for name in ("wrapper-rel", "canary-rel", "child-exec-rel"):
        (log.parent / name).write_text("")
    return subprocess.run(argv, env=env, check=True, capture_output=True, text=True, cwd=log.parent).stdout


def _blocks(log):
    """`[(pid, part, {path})]`, one per OPENS record, in the order written."""
    lines, out = log.read_text().splitlines(), []
    for at, line in enumerate(lines):
        match = HEADER.match(line)
        if match:
            pid, unique, part = (int(g) for g in match.groups())
            out.append((pid, part, set(lines[at + 1 : at + 1 + unique])))
    return out


def test_a_shell_wrapper_that_opens_the_fifo_then_execs_records_the_open(built, tmp_path):
    hook, _wrapper, canary = built
    fifo, log = tmp_path / "jobserver.fifo", tmp_path / "trace.log"
    os.mkfifo(fifo)
    _traced(hook, log, ["/bin/sh", "-c", f'exec 3<>"{fifo}"; exec "{canary}" -c x.c'])

    assert str(fifo) in tracer.parse_open_records(log.read_text())["w.bst"]["paths"]


@pytest.mark.parametrize("call", FAMILY)
def test_each_exec_of_the_family_writes_the_opens_before_it(built, tmp_path, call):
    hook, wrapper, canary = built
    fifo, log = tmp_path / "jobserver.fifo", tmp_path / "trace.log"
    os.mkfifo(fifo)
    out = _traced(hook, log, [wrapper, call, str(fifo), canary])

    pid, errno = re.fullmatch(r"pid=(\d+)\nerrno=(\d+)\none\|two words\|\nenv=(?:envp|environ)\n", out).groups()
    assert int(errno) != 0, "the failed exec's errno was lost"
    assert out.endswith(f"env={'envp' if call in ENVP else 'environ'}\n"), out
    opens = tracer.parse_open_records(log.read_text())["w.bst"]
    assert str(fifo) in opens["paths"]
    assert sum(str(fifo) in paths for _pid, _part, paths in _blocks(log)) == 1, "an open written twice"
    assert opens["relative_by_pid"][pid] == 2, "the wrapper's and the canary's relative opens, one pid"


def test_a_vfork_child_writes_nothing_of_its_parents_arena(built, tmp_path):
    hook, wrapper, canary = built
    before, after, log = tmp_path / "before", tmp_path / "after", tmp_path / "trace.log"
    before.write_text("")
    after.write_text("")
    out = _traced(hook, log, [wrapper, "vfork", str(before), canary, str(after)])
    parent = int(re.match(r"pid=(\d+)\n", out).group(1))

    mine = [(part, paths) for pid, part, paths in _blocks(log) if pid == parent]
    assert len(mine) == 1 and mine[0][0] == 0, mine
    assert {str(before), str(after)} <= mine[0][1]


def test_a_fork_child_writes_its_own_opens_not_its_parents(built, tmp_path):
    hook, wrapper, canary = built
    log = tmp_path / "trace.log"
    out = _traced(hook, log, [wrapper, "fork", str(log), canary])
    pid = re.match(r"pid=(\d+)\n", out).group(1)

    assert sum(int(b[0]) == int(pid) for b in _blocks(log)) == 7, "the parent and six children, one block each"
    assert str(tmp_path / "child-exec-rel") in tracer.parse_open_records(log.read_text())["w.bst"]["paths"]
    assert tracer.parse_open_records(log.read_text())["w.bst"]["relative_by_pid"][pid] == 7, (
        "the parent's 1, each child's 1"
    )


@pytest.mark.skipif(shutil.which("bash") is None, reason="this shell is not installed on the host")
def test_a_subshells_opens_add_to_its_parents(built, tmp_path):
    hook = built[0]
    log = tmp_path / "trace.log"
    for name in ("r1", "r2", "r3", "r4", "r5"):
        (tmp_path / name).write_text("x\n")
    script = "read a < r1; ( read b < r2; read c < r3; read d < r4; exit 0 ); read e < r5; exit 0"
    _traced(hook, log, ["bash", "-c", script])

    assert tracer.parse_open_records(log.read_text())["w.bst"]["relative"] == 5, log.read_text()


def test_the_image_id_is_not_the_stack_canary(built, tmp_path):
    hook = built[0]
    (tmp_path / "secret.c").write_text(SECRET_C)
    subprocess.run([CC, "-O0", "-o", str(tmp_path / "secret"), str(tmp_path / "secret.c")], check=True)
    log = tmp_path / "trace.log"
    secrets = set(_traced(hook, log, [str(tmp_path / "secret")]).split())
    (img,) = re.findall(r" img=([0-9a-f]{16})\n", log.read_text())

    assert len(secrets) == 3 and img not in secrets, (img, secrets)


def test_twenty_thousand_images_of_one_pid_read_in_linear_time():
    header = "OPENS pid=300 element=e.bst inv=none unique=0 dropped=0 part=0 relative=1 dirfd=0 img={:016x}\n"
    text = "".join(header.format(i) for i in range(20_000))
    reader, started = tracer.OpensReader(), time.perf_counter()
    for _ in reader.divert(io.StringIO(text)):
        pass
    elapsed = time.perf_counter() - started

    assert reader.finish()["e.bst"]["relative"] == 20_000
    assert elapsed < 3.0, f"{elapsed:.2f}s: a re-sum of every image per header is quadratic (~13 s here)"


@pytest.mark.parametrize("then", ["exit", "exec"])
def test_an_open_that_only_counts_is_written_after_a_failed_exec(built, tmp_path, then):
    hook, wrapper, canary = built
    log = tmp_path / "trace.log"
    out = _traced(hook, log, [wrapper, "countonly", str(log), canary, *(["exec"] if then == "exec" else [])])
    pid = re.match(r"pid=(\d+)\n", out).group(1)

    opens = tracer.parse_open_records(log.read_text())["w.bst"]
    assert (opens["dirfd_by_pid"][pid], opens["dropped_by_pid"][pid]) == (3, 1), log.read_text()


def test_one_pid_in_two_namespaces_writes_its_window_once(built, tmp_path):
    hook = built[0]
    if subprocess.run(["unshare", "-rpf", "--mount-proc", "true"], capture_output=True).returncode != 0:
        pytest.skip("unshare cannot make a pid namespace on this host")
    (tmp_path / "nspid.c").write_text(NSPID_C)
    subprocess.run([CC, "-O2", "-o", str(tmp_path / "nspid"), str(tmp_path / "nspid.c")], check=True)
    for name in ("rel1", "rel2"):
        (tmp_path / name).write_text("")
    log = tmp_path / "trace.log"
    env = dict(os.environ, HOOK=hook, BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1", BST_TRACE_ELEMENT="w.bst")
    argv = ["unshare", "-rpf", "--mount-proc", "sh", "-c", 'LD_PRELOAD="$HOOK" ./nspid']
    pid = re.match(r"pid=(\d+)\n", subprocess.run(argv, env=env, cwd=tmp_path, capture_output=True, text=True).stdout)

    assert sum(b[0] == int(pid.group(1)) for b in _blocks(log)) == 2, "P's own, the exec'd true's; C2's is empty"
    assert tracer.parse_open_records(log.read_text())["w.bst"]["relative_by_pid"][pid.group(1)] == 2
