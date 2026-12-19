"""UX-2063 (breaker build pass): jsgate's `__open_2` forwards to glibc's own, so a fortified open keeps its abort
and the hook ahead of jsgate records only what it recorded without jsgate."""

import os
import subprocess

import pytest

from tools.native_trace import prebuilt

FORT = "#include <fcntl.h>\n#include <stdlib.h>\nint main(int c, char **v){return open(v[1], atoi(v[2])) < 0;}\n"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    if not cc:
        pytest.skip(reason)
    out = tmp_path_factory.mktemp("fort")
    (out / "fort.c").write_text(FORT)
    for argv in (
        [*cc, "-O2", "-D_FORTIFY_SOURCE=2", "-o", str(out / "fort"), str(out / "fort.c")],
        prebuilt.jsgate_argv(cc, str(out / "jsgate.so")),
        prebuilt.hook_argv(cc, str(out / "hook.so")),
    ):
        done = subprocess.run(argv, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
    if b"__open_2" not in (out / "fort").read_bytes():
        pytest.skip("this compiler does not fortify open()")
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
    assert "unique=1 " in log.read_text(), log.read_text()
