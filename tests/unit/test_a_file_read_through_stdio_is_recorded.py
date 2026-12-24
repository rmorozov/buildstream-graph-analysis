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
    "__openat_2-at-a-directory-fd",
]
READER = r"""
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <unistd.h>
int __open_2(const char *, int);
int __open64_2(const char *, int);
int __openat_2(int, const char *, int);
int __openat64_2(int, const char *, int);
int main(int argc, char **argv) {
    char first[2] = {0};
    FILE *f = fopen(argv[1], "r");
    int ok = argc == 11 && f != NULL && fread(first, 1, 1, f) == 1;
    fclose(f);
    ok &= (f = fopen64(argv[2], "r")) != NULL;
    ok &= (f = freopen(argv[3], "r", f)) != NULL;
    ok &= (f = freopen64(argv[4], "r", f)) != NULL;
    ok &= freopen(NULL, "r", f) != NULL;
    ok &= __open_2(argv[5], O_RDONLY) >= 0;
    ok &= __open64_2(argv[6], O_RDONLY) >= 0;
    ok &= __openat_2(AT_FDCWD, argv[7], O_RDONLY) >= 0;
    ok &= __openat64_2(AT_FDCWD, argv[8], O_RDONLY) >= 0;
    ok &= __openat_2(open(argv[10], O_RDONLY), argv[9], O_RDONLY) >= 0;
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
    assert app["dirfd"] == 1, "a name under a directory fd is counted, never joined to the cwd"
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
    spelled = ["/usr/lib/gcc/x/13/../../../x/libc.so", "/usr//include/./a.h", "//etc/hosts", "/a/.config/b", "/"]
    log = [f"OPENS pid=1 element=a.bst inv=1 unique={len(spelled) + 1} dropped=0\n"]
    log += [f"{path}\n" for path in [*spelled, "/usr/include/a.h"]]
    paths = tracer.parse_open_lines(iter(log))["a.bst"]["paths"]
    assert sorted(paths) == ["/", "/a/.config/b", "/etc/hosts", "/usr/include/a.h", "/usr/lib/x/libc.so"]
    assert len(paths) == 5
