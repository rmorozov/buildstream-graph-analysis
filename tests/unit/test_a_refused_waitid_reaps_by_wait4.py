"""UX-1954: a seccomp filter that refuses waitid (any errno but EINTR, ECHILD) and allows wait4 leaves `reap()`
reaping by waitpid, so `run` and `relay` return the child's status and its END, start unknown; head hung 5/5 (brk401)."""

import errno
import os
import shutil
import subprocess

import pytest
import token_fault

from tools.bst_native_build_tracer import parse_trace_log

SECC_C = r"""
#include <errno.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(int argc, char **argv) {
    (void)argc;
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_waitid, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ERRNO | (atoi(argv[1]) & SECCOMP_RET_DATA)),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {sizeof(f) / sizeof(f[0]), f};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p))
        return 99;
    execvp(argv[2], argv + 2);
    return 98;
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    cc, helper = shutil.which("cc") or shutil.which("gcc"), token_fault.build_helper()
    if cc is None or helper is None:
        pytest.fail("no C compiler: this tree's token.c must build here")
    d = tmp_path_factory.mktemp("secc")
    (d / "secc.c").write_text(SECC_C)
    subprocess.run([cc, "-O2", "-o", str(d / "secc"), str(d / "secc.c")], check=True)
    return str(d / "secc"), helper


def _env(tmp_path, traced):
    env = {k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "BST_TRACE_JOBSERVER_LEDGER")}
    env.pop("BST_TRACE_LOG", None)
    if traced:
        env.update(BST_TRACE_LOG=str(tmp_path / "t.log"), BST_TRACE_ELEMENT="e.bst", BST_TRACE_INVOCATION="s")
    return env


@pytest.mark.parametrize(
    "err", [errno.EPERM, errno.ENOSYS, errno.EACCES, errno.EINVAL], ids=["eperm", "enosys", "eacces", "einval"]
)
@pytest.mark.parametrize("traced", [False, True], ids=["untraced", "traced"])
@pytest.mark.parametrize("mode", ["run", "relay"])
def test_a_refused_waitid_returns_the_childs_status(built, tmp_path, err, traced, mode):
    secc, helper = built
    env = _env(tmp_path, traced)
    if mode == "relay":
        vault = tmp_path / "vault"
        os.mkfifo(vault)
        keep = os.open(vault, os.O_RDWR | os.O_NONBLOCK)
        os.write(keep, b"+++")
        env["MAKEFLAGS"] = f"-j4 --jobserver-auth=fifo:{vault}"
        head = [helper, "relay", "2", "--mode", "ceiling"]
    else:
        head = [helper, "run", "--tool", "t", "--cap", "0", "--budget-ms", "0"]
    argv = [secc, str(err), *head, "--", "sh", "-c", "exit 7"]
    try:
        rc = subprocess.run(argv, env=env, capture_output=True, timeout=20, check=False).returncode
    except subprocess.TimeoutExpired:
        pytest.fail(f"{mode} hung with waitid refused ({errno.errorcode[err]})")
    finally:
        if mode == "relay":
            os.close(keep)
    assert rc == 7, rc
    if traced:
        reaps = [ev for ev in parse_trace_log((tmp_path / "t.log").read_text()) if ev.get("src") == "reap"]
        assert len(reaps) == 1 and reaps[0]["exit_status"] == "7" and "start" not in reaps[0], reaps
        assert reaps[0]["max_rss_kb"] > 500, reaps  # UX-3044
