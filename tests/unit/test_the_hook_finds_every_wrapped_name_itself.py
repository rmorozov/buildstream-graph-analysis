"""UX-3294: the hook finds each function it wraps in the objects' own tables, and leaves the loader's lock alone.

The real hook, under programs whose `dlsym` or `_r_debug` is their own, and a fork child with a raw `clone` on its storage.
"""

import os
import shutil
import struct
import subprocess
import sys

import pytest

from tools.native_trace import prebuilt

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

NAMES = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
void *dlsym(void *in, const char *name) { write(2, "asked\n", 6); abort(); }
unsigned long getauxval(unsigned long type) { write(2, "asked\n", 6); abort(); }
long _r_debug[8] = {1, 0x4141414141, 3, 4};
static void *idle(void *at) { return at; }
#define IN_A_CHILD(call) { \
    pid_t child = fork(); \
    if (child == 0) { call; _exit(9); } \
    if (child < 0 || waitpid(child, &status, 0) < 0 || status != 0) return printf("%s: %x\n", #call, status); }
int main(int argc, char **argv, char **env) {
    char *args[] = {argv[0], "again", NULL};
    int status = 0;
    pthread_t t;
    if (argc > 1) return 0;
    if (open("/dev/null", O_RDONLY) < 0 || open64("/dev/null", O_RDONLY) < 0 || fopen("/dev/null", "r") == NULL) return 1;
    if (openat(AT_FDCWD, "/dev/null", O_RDONLY) < 0 || openat64(AT_FDCWD, "/dev/null", O_RDONLY) < 0) return 2;
    if (pthread_create(&t, NULL, idle, NULL) || pthread_join(t, NULL)) return 3;
    IN_A_CHILD(execve(argv[0], args, env))
    IN_A_CHILD(execv(argv[0], args))
    IN_A_CHILD(execvp(argv[0], args))
    IN_A_CHILD(execvpe(argv[0], args, env))
    IN_A_CHILD(fexecve(open(argv[0], O_RDONLY), args, env))
    IN_A_CHILD(execl(argv[0], argv[0], "again", (char *)NULL))
    IN_A_CHILD(if (daemon(1, 1) == 0) _exit(0))
#ifdef HAS_EXECVEAT
    IN_A_CHILD(execveat(AT_FDCWD, argv[0], args, env, 0))
#endif
    return 0;
}
"""

EARLIER = """
#include <stdlib.h>
__attribute__((constructor)) static void earlier(void) { unsetenv("GONE"); unsetenv("GONE_TOO"); } /* ahead of the hook's */
"""

SHARED = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <sched.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
static volatile int ready, go, late, execs;
static char *none[] = {"none", NULL};
static void first(void) { if (execs) execv("/no/program", none); else open("/no/file", O_RDONLY); }
static int sharer(void *unused) {
    ready = 1;
    while (!go) {}
    for (volatile int i = late; i > 0; i--) {}
    first();
    syscall(SYS_exit, 0);
    return 0;
}
int main(int argc, char **argv) { /* <the child's delay> <its sharer's> <execs> */
    int status = 1;
    late = atoi(argv[2]);
    execs = atoi(argv[3]);
    if (fork() == 0) {
        char *stack = mmap(NULL, 1 << 18, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        clone(sharer, stack + (1 << 18), CLONE_VM | SIGCHLD, NULL);
        while (!ready) {}
        go = 1;
        for (volatile int i = atoi(argv[1]); i > 0; i--) {}
        first();
        wait(&status);
        syscall(SYS_exit_group, status != 0);
    }
    wait(&status);
    return status != 0;
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("names")
    subprocess.run(prebuilt.hook_argv([CC], str(where / "hook.so")), check=True)
    (where / "names.c").write_text(NAMES)
    (where / "shared.c").write_text(SHARED)
    libc = os.confstr("CS_GNU_LIBC_VERSION") if "CS_GNU_LIBC_VERSION" in os.confstr_names else None
    known = libc is not None and tuple(map(int, libc.split()[-1].split("."))) >= (2, 34)
    flags = ["-DHAS_EXECVEAT"] if known else []
    (where / "earlier.c").write_text(EARLIER)
    subprocess.run([CC, "-shared", "-fPIC", "-o", where / "earlier.so", where / "earlier.c"], check=True)
    objects = [where / "names.c", "-Wl,--no-as-needed", where / "earlier.so"]
    subprocess.run([CC, "-w", "-rdynamic", "-pthread", *flags, "-o", where / "names", *objects], check=True)
    subprocess.run([CC, "-w", "-O2", "-o", where / "shared", where / "shared.c"], check=True)
    return where


def _run(built, at, *argv, opens="1", log=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")} | {"GONE": "1", "GONE_TOO": "1"}
    env |= {"LD_PRELOAD": str(built / "hook.so"), "BST_TRACE_OPENS": opens} | (
        {"BST_TRACE_LOG": str(at / "log")} if log else {}
    )
    return subprocess.run([*map(str, argv)], env=env, timeout=10, capture_output=True, text=True)


@pytest.mark.parametrize("opens", ["1", ""], ids=["opens-on", "opens-off"])
def test_no_wrapped_name_is_asked_of_the_loader(built, tmp_path, opens):
    """The program's `dlsym` and `getauxval` abort, and its `_r_debug` is no list of the loader's."""
    done = _run(built, tmp_path, built / "names", opens=opens)
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


def _loader_of(program):
    """The path its `PT_INTERP` (3) names, from a 64-bit header."""
    elf = program.read_bytes()
    (at,), (size, count) = struct.unpack_from("<Q", elf, 32), struct.unpack_from("<HH", elf, 54)
    heads = (struct.unpack_from("<I4xQQQQ", elf, at + size * i) for i in range(count))
    return next(elf[offset : offset + length - 1].decode() for kind, offset, _, _, length in heads if kind == 3)


def test_a_program_the_loader_is_handed_is_found_too(built, tmp_path):
    """The kernel's own `/proc/self/auxv` names the loader there, as it names the unmapped stub of a packed program."""
    loader = _loader_of(built / "names")
    done = _run(built, tmp_path, loader, built / "names")
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")


@pytest.mark.parametrize("execs", [0, 1], ids=["open", "execv"])
def test_a_fork_child_and_its_sharer_end(built, tmp_path, execs):
    """`dlsym` hung 11 of 500 at the first `open`, 1 at the first `execv`."""
    for i in range(500):
        assert _run(built, tmp_path, built / "shared", i * 7 % 400, i * 13 % 400, execs).returncode == 0, i


REFUSES = r"""
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(void) { /* a `read` ends it from here on */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_read, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog all = {4, f};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &all)) return 9;
    int fd = open("/dev/null", O_RDONLY);
    syscall(SYS_exit_group, fd < 0);
}
"""


@pytest.mark.parametrize("opens, log", [("1", True), ("", True), ("1", False)], ids=["opens-on", "opens-off", "no-log"])
def test_a_first_open_reads_nothing(built, tmp_path, opens, log):
    """Where the loader's list is was read as the hook started, or, with no log, is not read."""
    (tmp_path / "refuses.c").write_text(REFUSES)
    subprocess.run([CC, "-w", "-o", tmp_path / "refuses", tmp_path / "refuses.c"], check=True)
    assert _run(built, tmp_path, tmp_path / "refuses", opens=opens, log=log).returncode == 0


PLUGIN = """
#include <pthread.h>
#include <stdio.h>
static void *reads(void *at) { return fopen("/dev/null", "r") != NULL ? at : NULL; }
__attribute__((constructor)) static void loaded(void) {
    pthread_t t;
    pthread_create(&t, NULL, reads, NULL);
    pthread_join(t, NULL);
}
"""


def test_stdio_asks_no_loader_where_the_program_does_not_name_it(built, tmp_path):
    """Without PT_PHDR first the headers' base is not known: `UX-3290`'s way by `_r_debug` stays."""
    (tmp_path / "plugin.c").write_text(PLUGIN)
    (tmp_path / "host.c").write_text(
        "#include <dlfcn.h>\nint main(int n, char **v) { return dlopen(v[1], RTLD_NOW) == 0; }\n"
    )
    subprocess.run([CC, "-shared", "-fPIC", "-pthread", "-o", "plugin.so", "plugin.c"], cwd=tmp_path, check=True)
    subprocess.run([CC, "-no-pie", "-pthread", "-o", "host", "host.c", "-ldl"], cwd=tmp_path, check=True)
    host = bytearray((tmp_path / "host").read_bytes())
    at = int.from_bytes(host[32:40], sys.byteorder)
    assert (host[4], int.from_bytes(host[at : at + 4], sys.byteorder)) == (2, 6), "64 bits, and PT_PHDR first"
    host[at : at + 56] = bytes(56)
    (tmp_path / "host").write_bytes(host)
    assert _run(built, tmp_path, tmp_path / "host", tmp_path / "plugin.so").returncode == 0


WALKS = r"""
#include HOOK
int main(int argc, char **argv) {
    void *plugin = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    return plugin == NULL || dlsym(plugin, "only_here") == NULL || resolve("only_here") != NULL || resolve("fopen") == NULL || g_loader == NULL;
}
"""


def test_the_walk_stops_at_libc(tmp_path):
    """What a `dlopen` added may be unloaded while it is read, and is not what `RTLD_NEXT` answers with."""
    (tmp_path / "plugin.c").write_text("int only_here(void) { return 0; }\n")
    (tmp_path / "walks.c").write_text(WALKS)
    subprocess.run([CC, "-shared", "-fPIC", "-o", "plugin.so", "plugin.c"], cwd=tmp_path, check=True)
    include = f'-DHOOK="{prebuilt.HERE}/hook.c"'
    subprocess.run([CC, "-w", "-O2", "-pthread", include, "-o", "walks", "walks.c", "-ldl"], cwd=tmp_path, check=True)
    env = os.environ | {"BST_TRACE_LOG": str(tmp_path / "log")}  # without a log the list is not read
    assert subprocess.run([tmp_path / "walks", tmp_path / "plugin.so"], env=env, timeout=20).returncode == 0
