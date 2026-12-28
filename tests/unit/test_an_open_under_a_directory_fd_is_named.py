"""UX-3291: an open under a directory's descriptor is recorded under the directory's own name, and counted only where that fails."""

import os
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer
from tools.native_trace import prebuilt

CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

READER = r"""
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <ucontext.h>
#include <unistd.h>
static int dir = -1, inner = -1, pipes[2];
static int refuse(unsigned action, int too) { /* `readlinkat` and one more, whoever asks */
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_readlinkat, 1, 0),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, too, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, action),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog all = {5, f};
    return prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &all);
}
static void opens_too(int sig, siginfo_t *info, void *at) { /* and answers 5 bytes it never wrote */
    inner = openat(dir, "inner.so", O_RDONLY);
    if (open("usr", O_RDONLY) < 0) inner = -1; /* under the cwd too */
#ifdef __x86_64__
    ((ucontext_t *)at)->uc_mcontext.gregs[REG_RAX] = 5;
#else
    ((ucontext_t *)at)->uc_mcontext.regs[0] = 5;
#endif
}
static void *own_table(void *path) {
    if (unshare(CLONE_FILES)) return path;
    dup2(open(path, O_RDONLY), dir); /* another directory by the same number, in this thread alone */
    return openat(dir, "libfoo.so", O_RDONLY) < 0 ? path : NULL;
}
int main(int argc, char **argv) { /* <how> <directory> <its name there> [<another directory>] */
    const char *how = argv[1];
    dir = strcmp(how, "opendir") == 0 ? dirfd(opendir(argv[2])) : open(argv[2], O_RDONLY | O_DIRECTORY);
    if (strcmp(how, "deleted") == 0) return rmdir(argv[2]) || openat(dir, argv[3], O_RDONLY) != -1 || errno != ENOENT;
    if (strcmp(how, "walk") == 0) return openat(dir, argv[3], O_RDONLY | O_DIRECTORY) < 0;
    if (strcmp(how, "pipe") == 0) return pipe(pipes) || openat(pipes[0], argv[3], O_RDONLY) != -1 || errno != ENOTDIR;
    if (strcmp(how, "refused") == 0 && refuse(SECCOMP_RET_ERRNO | EPERM, SYS_readlinkat)) return 9;
    if (strcmp(how, "thread") == 0) {
        pthread_t t;
        void *bad = argv;
        return pthread_create(&t, NULL, own_table, argv[4]) || pthread_join(t, &bad) || bad != NULL;
    }
    if (strncmp(how, "trap", 4) == 0) {
        struct sigaction a = {.sa_sigaction = opens_too, .sa_flags = SA_SIGINFO | (strstr(how, "deferred") ? 0 : SA_NODEFER)};
        close(openat(dir, "inner.so", O_RDONLY)); /* the hook's page now holds a path */
        if (sigaction(SIGSYS, &a, NULL) || refuse(SECCOMP_RET_TRAP, strstr(how, "mask") ? SYS_rt_sigprocmask : strstr(how, "cwd") ? SYS_getcwd : SYS_readlinkat)) return 9;
        if (strstr(how, "own")) return syscall(SYS_readlinkat, dir, "", NULL, 0) != 5 || inner < 0;
    }
    errno = EDOM;
    int fd = openat(dir, argv[3], O_RDONLY);
    return fd < 0 || errno != EDOM || (strncmp(how, "trap", 4) == 0 && inner < 0);
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("dirfd")
    (where / "reader.c").write_text(READER)
    subprocess.run([CC, "-w", "-pthread", "-o", where / "reader", where / "reader.c"], check=True)
    subprocess.run(prebuilt.hook_argv([CC], str(where / "hook.so")), check=True)
    return where


@pytest.fixture
def staged(tmp_path):
    (tmp_path / "usr" / "lib").mkdir(parents=True)
    (tmp_path / "usr" / "include").mkdir()
    (tmp_path / "alias").symlink_to("usr/lib")
    for name in ("lib/libfoo.so", "lib/inner.so", "include/foo.h"):
        (tmp_path / "usr" / name).write_text("x")
    return tmp_path


def _opened(built, at, argv):
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    env |= {"LD_PRELOAD": str(built / "hook.so"), "BST_TRACE_LOG": str(at / "log")}
    env |= {"BST_TRACE_ELEMENT": "app.bst", "BST_TRACE_INVOCATION": "1", "BST_TRACE_OPENS": "1"}
    done = subprocess.run([*map(str, argv)], cwd=at, env=env, timeout=20, capture_output=True, text=True)
    assert done.returncode == 0, (done.returncode, done.stderr)
    return tracer.parse_open_lines((at / "log").read_text().splitlines(keepends=True))["app.bst"]


@pytest.mark.parametrize(
    ("how", "directory", "name", "file"),
    [
        ("open", "usr/lib", "libfoo.so", "usr/lib/libfoo.so"),
        ("opendir", "usr/lib", "libfoo.so", "usr/lib/libfoo.so"),
        ("open", "alias", "libfoo.so", "usr/lib/libfoo.so"),
        ("open", "alias", "../include/foo.h", "usr/include/foo.h"),
    ],
)
def test_a_file_is_named_under_its_directorys_own_name(built, staged, how, directory, name, file):
    app = _opened(built, staged, [built / "reader", how, staged / directory, name])
    assert str(staged / file) in app["paths"]
    assert (app["dirfd"], app["dropped"]) == (0, 0)


def test_a_deleted_directory_is_counted(built, staged):
    (staged / "gone").mkdir()
    app = _opened(built, staged, [built / "reader", "deleted", staged / "gone", "x"])
    assert (app["dirfd"], app["dropped"]) == (1, 0)
    assert not [path for path in app["paths"] if path.endswith("/x")]


@pytest.mark.parametrize(("how", "name"), [("pipe", "x"), ("walk", "lib")])
def test_what_names_no_file_under_a_directory_is_counted(built, staged, how, name):
    """A pipe's link is no path; a directory a walk opens is no file read of whichever dependencies staged it."""
    app = _opened(built, staged, [built / "reader", how, staged / "usr", name])
    assert (app["dirfd"], app["dropped"]) == (1, 0)
    assert not [path for path in app["paths"] if path.endswith(f"/{name}")]


def test_a_filter_that_refuses_the_link_leaves_a_count(built, staged):
    app = _opened(built, staged, [built / "reader", "refused", staged / "usr" / "lib", "libfoo.so"])
    assert (app["dirfd"], app["dropped"]) == (1, 0)


@pytest.mark.parametrize(
    "how", ["trap", "trap deferred", "trap mask", "trap mask deferred", "trap own deferred", "trap cwd deferred"]
)
def test_a_trap_whose_handler_opens_there_too_ends(built, staged, how):
    """Its answer names nothing, so nothing is joined to it; SIGSYS is blocked in it, and no second trap may be met."""
    app = _opened(built, staged, [built / "reader", how, staged / "usr" / "lib", "libfoo.so"])
    assert app["dirfd"] >= (1 if "own" in how else 2) and not [
        path for path in app["paths"] if path.endswith("libfoo.so")
    ]


def test_a_thread_with_descriptors_of_its_own_is_read_by_them(built, staged):
    argv = [built / "reader", "thread", staged / "usr" / "include", "", staged / "usr" / "lib"]
    paths = _opened(built, staged, argv)["paths"]
    assert str(staged / "usr/lib/libfoo.so") in paths and str(staged / "usr/include/libfoo.so") not in paths


def test_a_library_copied_through_an_alias_is_not_an_interface(built, staged):
    """The row's own two commands: the header read beside it is all that was said before."""
    lib, header = str(staged / "usr/lib/libfoo.so"), str(staged / "usr/include/foo.h")
    for argv in (
        ["tar", "-C", staged / "alias", "-cf", staged / "out.tar", "libfoo.so"],
        [built / "reader", "opendir", staged / "usr" / "lib", "libfoo.so"],
    ):
        script = f"read -r x <{header}; {' '.join(map(str, argv))}"
        opens = {"app.bst": _opened(built, staged, ["bash", "-c", script])}
        (row,) = tracer.compute_declared_vs_used(opens, {"app.bst": ["foo.bst"]}, {"foo.bst": {lib, header}})["used"]
        assert (row["opened_by_class"]["other"], row["interface_only"]) == (1, False), argv
        assert "interface_doubt" not in row
        (staged / "log").unlink()
