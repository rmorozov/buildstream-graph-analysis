"""UX-1453: `open_jobserver` writes `ceiling - 1` tokens into a FIFO no
client reads yet, so a width past the pipe's capacity blocked forever.
It now grows the pipe to fit, or refuses with the kernel's limit named;
it never blocks. Each case carries a pytest-timeout so a hang reds, not stalls.
"""

import fcntl
import os

import pytest

from tools.jobserver import pool

PIPE_MAX = int(open("/proc/sys/fs/pipe-max-size").read())


pytestmark = pytest.mark.timeout(10)


@pytest.mark.parametrize("width", [1, 2, 65536, 65537, 65538, 300_000])
def test_a_width_the_kernel_allows_is_seeded_in_full(tmp_path, width):
    path, fd, tokens = pool.open_jobserver(width, str(tmp_path))
    assert tokens == width - 1
    assert pool._readable_tokens(fd) == width - 1
    assert fcntl.fcntl(fd, fcntl.F_GETPIPE_SZ) >= width - 1
    pool.close_jobserver(path, fd)


def test_a_width_past_pipe_max_size_is_seeded_or_refused_never_hung(tmp_path):
    """Refused for a user; CAP_SYS_RESOURCE may lift pipe-max-size for root."""
    try:
        path, fd, tokens = pool.open_jobserver(PIPE_MAX + 2, str(tmp_path))
    except ValueError as exc:
        assert "pipe-max-size" in str(exc)
        assert os.listdir(tmp_path) == [], "the refused FIFO is removed"
        return
    assert pool._readable_tokens(fd) == tokens == PIPE_MAX + 1
    pool.close_jobserver(path, fd)


def test_a_pipe_the_kernel_will_not_grow_is_refused_not_hung(tmp_path, monkeypatch):
    """`pipe-user-pages-soft` exhausted: F_SETPIPE_SZ fails with EPERM."""
    real = fcntl.fcntl

    def no_grow(fd, cmd, arg=0):
        if cmd == fcntl.F_SETPIPE_SZ:
            raise PermissionError(1, "Operation not permitted")
        return real(fd, cmd, arg)

    monkeypatch.setattr(pool.fcntl, "fcntl", no_grow)
    with pytest.raises(ValueError, match="65536"):
        pool.open_jobserver(65538, str(tmp_path))
    assert os.listdir(tmp_path) == []
