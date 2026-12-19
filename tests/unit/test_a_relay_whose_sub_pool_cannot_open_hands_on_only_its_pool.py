"""UX-2065: a relay whose sub-pool cannot open hands its command only stdio and the pool.

`bga-token relay 8 -- FDS` under a FIFO vault of three bytes, `--style pair` and `fifo`, at soft fd limits 5..8 (at 4
a dynamic command finds no fd for libc, as under plain make). FDS is a compiled lister of its own open fds, so its
exit reads whether the loader found a free fd. Every limit ends rc 0, the command holds 0-2 and the vault's fd only,
and the vault keeps its seed.
"""

import os
import resource
import subprocess

import pytest
import token_fault

from tools.native_trace import prebuilt

pytestmark = pytest.mark.timeout(120)
SEED = b"+++"
FDS = '#include <fcntl.h>\n#include <stdio.h>\nint main(void){for(int i=0;i<1024;i++)if(fcntl(i,F_GETFD)>=0)printf("%d ",i);return 0;}\n'


@pytest.fixture(scope="module")
def helper():
    path = token_fault.build_helper()
    assert path, "this tree's token.c did not build"
    return path


@pytest.fixture(scope="module")
def fds_bin(tmp_path_factory):
    cc, reason = prebuilt.compiler()
    assert cc, reason
    out = tmp_path_factory.mktemp("fds")
    (out / "fds.c").write_text(FDS)
    built = subprocess.run([*cc, "-O0", "-o", str(out / "fds"), str(out / "fds.c")], capture_output=True, text=True)
    assert built.returncode == 0, built.stderr
    return str(out / "fds")


@pytest.mark.parametrize("style", ["pair", "fifo"])
@pytest.mark.parametrize("soft", [5, 6, 7, 8])
def test_the_command_inherits_only_its_pool(tmp_path, helper, fds_bin, soft, style):
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, SEED)
    hard = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "MAKEFLAGS": f" --jobserver-auth=fifo:{tmp_path / 'vault'}"}
    try:
        proc = subprocess.run(
            [helper, "relay", "8", "--style", style, "--", fds_bin], env=env, capture_output=True, text=True,
            preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard)), timeout=60,
        )  # fmt: skip
        back = os.read(fd, 64)
    finally:
        os.close(fd)
    held = proc.stdout.split()
    assert proc.returncode == 0 and back == SEED, (proc.returncode, back, proc.stderr)
    assert held[:3] == ["0", "1", "2"] and len(held) <= 4, (held, proc.stderr)
