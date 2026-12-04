"""UX-1550: a getrandom the kernel refuses does not leave errno set when the traced program's main starts."""

import os
import shutil
import subprocess

import pytest

CC = shutil.which("cc") or shutil.which("gcc")
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HOOK_C = os.path.join(ROOT, "tools", "native_trace", "hook.c")

NO_SECCOMP = "seccomp cannot install a filter on this host"

pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

LAUNCHER = r"""
#include <errno.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>
int main(int argc, char **argv) {
    (void)argc;
    unsigned ret = SECCOMP_RET_ERRNO | ENOSYS;
    if (!strcmp(argv[1], "eperm")) ret = SECCOMP_RET_ERRNO | EPERM;
    if (!strcmp(argv[1], "eagain")) ret = SECCOMP_RET_ERRNO | EAGAIN;
    struct sock_filter f[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, __NR_getrandom, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, ret),
        BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW),
    };
    struct sock_fprog p = {4, f};
    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
    if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) { perror("seccomp"); return 2; }
    execv(argv[2], argv + 2);
    perror("exec");
    return 127;
}
"""

PROBE = r"""
#include <errno.h>
#include <stdio.h>
int main(void) { printf("%d\n", errno); return 0; }
"""


def _cc(tmp_path, name, source, *flags):
    src = tmp_path / f"{name}.c"
    src.write_text(source)
    out = tmp_path / name
    subprocess.run([CC, *flags, "-o", str(out), str(src)], check=True, capture_output=True)
    return str(out)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("errno")
    hook = tmp / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(hook), HOOK_C, "-ldl"], check=True, capture_output=True)
    return str(hook), _cc(tmp, "launcher", LAUNCHER), _cc(tmp, "probe", PROBE)


@pytest.mark.parametrize("refusal", ["enosys", "eperm", "eagain"])
def test_a_refused_getrandom_leaves_errno_zero_at_main(built, refusal):
    hook, launcher, probe = built
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    bare = subprocess.run([launcher, refusal, probe], env=env, capture_output=True, text=True)
    if bare.returncode == 2:
        pytest.skip(NO_SECCOMP)
    assert bare.stdout.strip() == "0", bare
    hooked = subprocess.run([launcher, refusal, probe], env={**env, "LD_PRELOAD": hook}, capture_output=True, text=True)
    assert hooked.stdout.strip() == "0", f"errno at main under the hook with getrandom {refusal}: {hooked.stdout!r}"
