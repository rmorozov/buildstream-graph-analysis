"""UX-3290: the hook records what is read through stdio and the fortified opens, and the reader collapses a path's `..`.

One program reads one file per call; GNU ld without its plugin reads its library through `fopen` alone.
"""

import os
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer
from tools.native_trace import prebuilt

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
CALLS = [
    "fopen",
    "fopen64",
    "freopen",
    "freopen64",
    "__open_2",
    "__open64_2",
    "__openat_2",
    "__openat64_2",
    "a-fork-childs-fopen",
    "__openat_2-at-a-directory-fd",
]
READER = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>
int __open_2(const char *, int);
int __open64_2(const char *, int);
int __openat_2(int, const char *, int);
int __openat64_2(int, const char *, int);
int main(int argc, char **argv) {
    char first[2] = {0};
    FILE *f = fopen(argv[1], "r");
    int ok = argc == 12 && f != NULL && fread(first, 1, 1, f) == 1;
    fclose(f);
    ok &= (f = fopen64(argv[2], "r")) != NULL;
    ok &= (f = freopen(argv[3], "r", f)) != NULL;
    ok &= (f = freopen64(argv[4], "r", f)) != NULL;
    ok &= freopen(NULL, "r", f) != NULL;
    ok &= __open_2(argv[5], O_RDONLY) >= 0;
    ok &= __open64_2(argv[6], O_RDONLY) >= 0;
    ok &= __openat_2(AT_FDCWD, argv[7], O_RDONLY) >= 0;
    ok &= __openat64_2(AT_FDCWD, argv[8], O_RDONLY) >= 0;
    if (fork() == 0) {
        return fopen(argv[9], "r") == NULL;
    }
    int child = 1;
    ok &= wait(&child) > 0 && child == 0;
    ok &= __openat_2(open(argv[11], O_RDONLY), argv[10], O_RDONLY) >= 0;
    ok &= __openat64_2(open(argv[11], O_RDONLY), argv[10], O_RDONLY) >= 0;
    const char *unreadable = (const char *)8;
    errno = 0;
    ok &= fopen(unreadable, "r") == NULL && errno == EFAULT;
    errno = 0;
    ok &= __open_2(unreadable, O_RDONLY) == -1 && errno == EFAULT;
    errno = 0;
    ok &= fopen(unreadable, "q") == NULL && errno == EINVAL;
    errno = 0;
    ok &= fopen((const char *)-8, "r") == NULL && errno == EFAULT;
    errno = EDOM;
    ok &= (f = fopen(argv[1], "r")) != NULL && errno == EDOM;
    errno = 0;
    ok &= fopen("/nonexistent/bga", "r") == NULL && errno == ENOENT;
    return !ok;
}
"""


@pytest.fixture(scope="module")
def hook(tmp_path_factory):
    out = tmp_path_factory.mktemp("hook") / "hook.so"
    cc, reason = prebuilt.compiler()
    assert cc, reason
    subprocess.run(prebuilt.hook_argv(cc, str(out)), check=True, capture_output=True)
    return out


def _opened(hook, argv, cwd):
    log = cwd / "trace.log"
    env = dict(os.environ, LD_PRELOAD=str(hook), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="app.bst")
    env.update(BST_TRACE_INVOCATION="1", BST_TRACE_OPENS="1")
    done = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return tracer.parse_open_lines(log.read_text().splitlines(keepends=True))


def test_each_call_records_the_file_it_reads(hook, tmp_path):
    (tmp_path / "reader.c").write_text(READER)
    subprocess.run([CC, "-o", "reader", "reader.c"], cwd=tmp_path, check=True, capture_output=True)
    files = [tmp_path / call for call in CALLS]
    for file in files:
        file.write_text("x")
    argv = [str(tmp_path / "reader"), *map(str, files[:-1]), files[-1].name, str(tmp_path)]
    app = _opened(hook, argv, tmp_path)["app.bst"]
    assert {call for call, file in zip(CALLS, files) if str(file) in app["paths"]} == set(CALLS[:-1])
    assert app["dirfd"] == 2, "a name under a directory fd is counted, never joined to the cwd"
    assert "/nonexistent/bga" in app["paths"]


def test_a_library_ld_reads_without_its_plugin_is_used(hook, tmp_path):
    (tmp_path / "foo.c").write_text("int foo(void) { return 0; }\n")
    (tmp_path / "main.c").write_text("int foo(void);\nint main(void) { return foo(); }\n")
    dep = tmp_path / "dep" / "usr" / "lib"
    dep.mkdir(parents=True)
    subprocess.run([CC, "-shared", "-fPIC", "-o", str(dep / "libfoo.so"), "foo.c"], cwd=tmp_path, check=True)
    subprocess.run([CC, "-c", "main.c"], cwd=tmp_path, check=True)
    link = [CC, "-fno-use-linker-plugin", "main.o", f"-L{dep}/../lib", "-lfoo", "-o", "main"]
    staged = {"foo.bst": {str(dep / "libfoo.so"), str(dep / "libfoo.so.1")}}
    verdict = tracer.compute_declared_vs_used(_opened(hook, link, tmp_path), {"app.bst": ["foo.bst"]}, staged)
    assert verdict["unused_candidates"] == []
    assert [(row["dependency"], row["opened_files"]) for row in verdict["used"]] == [("foo.bst", 1)]


def test_an_absolute_path_is_collapsed_as_a_relative_one_is():
    spelled = [
        "/usr/lib/gcc/x/13/../../../x/libc.so",
        "/usr//include/./a.h",
        "//etc/hosts",
        "/a/.config/b",
        "/usr/lib/",
        "/",
    ]
    log = [f"OPENS pid=1 element=a.bst inv=1 unique={len(spelled) + 1} dropped=0\n"]
    log += [f"{path}\n" for path in [*spelled, "/usr/include/a.h"]]
    paths = tracer.parse_open_lines(iter(log))["a.bst"]["paths"]
    assert sorted(paths) == ["/", "/a/.config/b", "/etc/hosts", "/usr/include/a.h", "/usr/lib", "/usr/lib/x/libc.so"]
    assert len(paths) == 6


PLUGIN = r"""
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <sys/wait.h>
#include <unistd.h>
static void *reads(void *unused) { /* UX-3294: each name's first use, `pthread_create`'s own beside them */
    static char *none[] = {"none", NULL};
    fopen("/dev/null", "r");
    open("/dev/null", O_RDONLY);
    openat(AT_FDCWD, "/dev/null", O_RDONLY);
    execv("/nonexistent/program", none);
    pid_t child = fork();
    if (child == 0) _exit(0);
    waitpid(child, NULL, 0);
    return unused;
}
__attribute__((constructor)) static void loaded(void) {
    pthread_t t;
    pthread_create(&t, NULL, reads, NULL);
    pthread_join(t, NULL);
}
"""
HOST = r"""
#include <dlfcn.h>
#include <stdio.h>
int main(int argc, char **argv) {
    dlopen("/nonexistent/lib.so", RTLD_NOW);
    FILE *f = fopen(argv[1], "r");
    const char *pending = dlerror();
    puts(f != NULL && pending != NULL ? "pending" : "cleared");
    puts(argc == 2 && dlopen(argv[1], RTLD_NOW) != NULL ? "loaded" : "refused");
    return 0;
}
"""


@pytest.mark.parametrize("opens", ["1", ""], ids=["opens-on", "opens-off"])
def test_the_hook_takes_no_loader_lock_at_a_programs_open(hook, tmp_path, opens):
    """`dlopen` holds the loader's lock while a constructor waits for its thread, and `dlsym` would take it there."""
    (tmp_path / "plugin.c").write_text(PLUGIN)
    (tmp_path / "host.c").write_text(HOST)
    subprocess.run([CC, "-w", "-shared", "-fPIC", "-pthread", "-o", "plugin.so", "plugin.c"], cwd=tmp_path, check=True)
    subprocess.run([CC, "-pthread", "-o", "host", "host.c", "-ldl"], cwd=tmp_path, check=True)
    env = dict(os.environ, LD_PRELOAD=str(hook), BST_TRACE_LOG=str(tmp_path / "log"), BST_TRACE_OPENS=opens)
    argv = [str(tmp_path / "host"), str(tmp_path / "plugin.so")]
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=20)
    assert done.stdout.split() == ["pending", "loaded"], (done.stdout, done.stderr)


ASKS_NOTHING = r"""
#include <stdio.h>
#include <stdlib.h>
void *dlsym(void *in, const char *name) { abort(); }
int main(void) {
    char got[2] = {0};
    FILE *f = fopen("read", "r");
    puts(f != NULL && fread(got, 1, 1, f) == 1 ? got : "?");
    return 0;
}
"""
INTERPOSER = r"""
#include <stdio.h>
__attribute__((constructor)) static void with_a_table_to_place(void) {}
static FILE *other(const char *path, const char *mode) { return fmemopen("o", path && mode, "r"); }
#if defined BY_IFUNC
static void *chosen(void) { return other; }
FILE *fopen(const char *path, const char *mode) __attribute__((ifunc("chosen")));
#elif defined UNTYPED
__attribute__((used, visibility("hidden"))) FILE *mine(const char *path, const char *mode) { return other(path, mode); }
#ifdef __x86_64__
__asm__(".text\n.globl fopen\nfopen: jmp mine\n");
#else
__asm__(".text\n.globl fopen\nfopen: b mine\n");
#endif
#else
FILE *fopen(const char *path, const char *mode) { return other(path, mode); }
#endif
"""
LLD = shutil.which("ld.lld")
#: Without randomization a library moves off a base by less than the span two places are told apart by.
FIXED = (
    ["setarch", "-R"] if shutil.which("setarch") and subprocess.run(["setarch", "-R", "true"]).returncode == 0 else []
)
HIGH = "-Wl,-Ttext-segment=0x7ffff0000000"


LINKED = {
    "libc": (None, "r"),
    "gnu hash": (["-Wl,--hash-style=gnu"], "o"),
    "sysv hash": (["-Wl,--hash-style=sysv"], "o"),
    "no type": (["-DUNTYPED"], "o"),
    "1.5 GiB from its tables to its data": (["-Wl,--section-start=.init_array=0x60000000"], "o"),
}
if LLD:  # ld has no such option
    LINKED["read-only dynamic section"] = (["-fuse-ld=lld", "-Wl,-z,rodynamic"], "o")


@pytest.mark.parametrize(("flags", "read"), LINKED.values(), ids=LINKED)
def test_the_next_fopen_is_found_without_the_loader(hook, tmp_path, flags, read):
    """The program's own `dlsym` aborts; an interposer after the hook, however it is linked, is still called."""
    assert _next_fopen(hook, tmp_path, ASKS_NOTHING, flags) == (0, read)


ASKED = {
    "an ifunc": ["-DBY_IFUNC"],
    "moved off its base": [HIGH],
    "large, and moved by less than its size": [
        "-Wl,-Ttext-segment=0x7fff00000000",
        "-Wl,--section-start=.init_array=0x7fff60000000",
    ],
}


@pytest.mark.parametrize("flags", ASKED.values(), ids=ASKED)
def test_an_interposer_the_hook_cannot_read_is_the_loaders_to_find(hook, tmp_path, flags):
    """An ifunc's resolver is the loader's to call; a small move leaves two places a table may be."""
    asks = ASKS_NOTHING.replace("void *dlsym(void *in, const char *name) { abort(); }", "")
    assert _next_fopen(hook, tmp_path, asks, flags) == (0, "o")


def _next_fopen(hook, tmp_path, program, flags):
    (tmp_path / "read").write_text("r")
    (tmp_path / "own.c").write_text(program)
    (tmp_path / "ip.c").write_text(INTERPOSER)
    (tmp_path / "taken.c").write_text("int taken;\n")
    subprocess.run([CC, "-w", "-rdynamic", "-o", "own", "own.c"], cwd=tmp_path, check=True)
    preload = [str(hook)]
    if flags:
        if any("=0x7fff" in flag for flag in flags):  # the first takes the base both ask for
            subprocess.run([CC, "-shared", "-fPIC", *flags, "-o", "taken.so", "taken.c"], cwd=tmp_path, check=True)
            preload.append(str(tmp_path / "taken.so"))
        subprocess.run([CC, "-w", "-shared", "-fPIC", *flags, "-o", "ip.so", "ip.c"], cwd=tmp_path, check=True)
        preload.append(str(tmp_path / "ip.so"))
    env = dict(os.environ, LD_PRELOAD=":".join(preload), BST_TRACE_LOG=str(tmp_path / "log"), BST_TRACE_OPENS="")
    ran = [
        subprocess.run([*how, str(tmp_path / "own")], cwd=tmp_path, env=env, capture_output=True, text=True, timeout=20)
        for how in ([], FIXED)
    ]
    (answer,) = {(done.returncode, done.stdout.strip()) for done in ran}
    return answer


BLOCKED = r"""
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <sys/stat.h>
#include <unistd.h>
static void *reads(void *unused) { return fopen("fifo", "r") != NULL ? unused : NULL; }
int main(void) {
    pthread_t t;
    if (mkdir("d1", 0755) || mkdir("d2", 0755) || mkfifo("d1/fifo", 0644) || chdir("d1")) return 1;
    pthread_create(&t, NULL, reads, NULL);
    usleep(300000);
    int fd = chdir("../d2") == 0 ? open("../d1/fifo", O_WRONLY) : -1;
    pthread_join(t, NULL);
    return fd < 0;
}
"""


def test_a_relative_path_is_joined_to_the_directory_of_its_call(hook, tmp_path):
    """The record is before the call, which can block while another thread changes the directory."""
    (tmp_path / "blocked.c").write_text(BLOCKED)
    subprocess.run([CC, "-pthread", "-o", "blocked", "blocked.c"], cwd=tmp_path, check=True)
    paths = _opened(hook, [str(tmp_path / "blocked")], tmp_path)["app.bst"]["paths"]
    assert [path for path in paths if path.endswith("fifo")] == [str(tmp_path / "d1" / "fifo")]
