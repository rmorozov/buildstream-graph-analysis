"""UX-2063 (breaker build pass): jsgate's `__open_2` forwards to glibc's own, so a fortified open keeps its abort
and the hook ahead of jsgate records what it records without jsgate: the program and the file (UX-3290). UX-2392: a GNU make's fortified openat of a FIFO is lifted off a closed stdio fd as its open is."""

import os
import subprocess

import pytest

from tools.native_trace import prebuilt

FORT = "#include <fcntl.h>\n#include <stdlib.h>\nint main(int c, char **v){return open(v[1], atoi(v[2])) < 0;}\n"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("fort")
    (out / "fort.c").write_text(FORT)
    for argv in (
        [*cc, "-O2", "-D_FORTIFY_SOURCE=2", "-o", str(out / "fort"), str(out / "fort.c")],
        prebuilt.jsgate_argv(cc, str(out / "jsgate.so")),
        prebuilt.hook_argv(cc, str(out / "hook.so")),
    ):
        done = subprocess.run(argv, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
    assert b"__open_2" in (out / "fort").read_bytes(), "this compiler did not fortify open(): the cells read nothing"
    return out


def _run(built, preload, *args, **env):
    return subprocess.run(
        [str(built / "fort"), *args], env=dict(os.environ, LD_PRELOAD=preload, **env), capture_output=True, text=True
    )


def test_a_fortified_open_without_a_mode_still_aborts_under_jsgate(built):
    target = built / "newf"
    done = _run(built, str(built / "jsgate.so"), str(target), str(os.O_CREAT | os.O_WRONLY))
    assert (done.returncode, "invalid open" in done.stderr) == (-6, True), (done.returncode, done.stderr)


@pytest.mark.parametrize("preload", ["hook.so", "hook.so jsgate.so"])
def test_the_hook_records_the_same_opens_with_jsgate_behind_it(built, preload, tmp_path):
    log = tmp_path / "log"
    paths = " ".join(str(built / p) for p in preload.split())
    env = dict(BST_TRACE_ELEMENT="e", BST_TRACE_INVOCATION="i", BST_TRACE_LOG=str(log), BST_TRACE_OPENS="1")
    done = _run(built, paths, str(built / "fort.c"), "0", **env)
    assert done.returncode == 0, done.stderr
    assert "unique=2 " in log.read_text(), log.read_text()


MAKE = """#define _GNU_SOURCE
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
const char *marks[] = {"GNU Make", "jobserver-auth"};
int main(int c, char **v) {
    mkfifo(v[1], 0600);
    int flags = atoi(v[2]), at = strcmp(v[3], "openat") ? open(v[1], flags) : openat(AT_FDCWD, v[1], flags);
    return at < 0 || marks[0][0] != 'G' ? 99 : at;
}
"""


@pytest.mark.parametrize("call", ["open", "openat"])
@pytest.mark.parametrize("fd", [0, 1, 2])
def test_a_makes_fortified_open_of_a_fifo_lands_above_stdio(built, tmp_path, call, fd):
    cc, _ = prebuilt.compiler()
    (tmp_path / "make.c").write_text(MAKE)
    argv = [*cc, "-O2", "-D_FORTIFY_SOURCE=2", "-o", str(tmp_path / "make"), str(tmp_path / "make.c")]
    done = subprocess.run(argv, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert b"__openat_2" in (tmp_path / "make").read_bytes(), "this compiler did not fortify openat()"
    env = dict(os.environ, LD_PRELOAD=str(built / "jsgate.so"))
    flags = str(os.O_RDWR | os.O_NONBLOCK)
    done = subprocess.run(
        [str(tmp_path / "make"), "ff", flags, call], cwd=tmp_path, env=env, preexec_fn=lambda: os.close(fd)
    )
    assert 3 <= done.returncode < 99, f"the FIFO landed on fd {done.returncode}"
