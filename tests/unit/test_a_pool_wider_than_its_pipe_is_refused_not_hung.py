"""UX-1453: `open_jobserver` writes `ceiling - 1` tokens into a FIFO no
client reads yet, so a width past the pipe's capacity blocked forever.
It now grows the pipe to fit, or refuses with the kernel's limit named;
it never blocks. Each case carries a pytest-timeout so a hang reds, not stalls.
"""

import fcntl
import os

import pytest

from tests import jobserver_harness
from tools.jobserver import _io
from tools.jobserver import broker as broker_mod

PIPE_MAX = int(open("/proc/sys/fs/pipe-max-size").read())


#: A literal here because the reason scan does not follow another module's name.
FULL_PIPE = "a 16-page pipe: the user's pipe-user-pages-soft is spent"

pytestmark = pytest.mark.timeout(10)


def _open(width, tmp_path, **kw):
    """`open_jobserver`, or a skip when this kernel refuses the same pages to a plain pipe too (`UX-2653`)."""
    try:
        return _io.open_jobserver(width, str(tmp_path), **kw)
    except ValueError:
        if jobserver_harness.pipe_grows_to(width - 1):
            raise
        pytest.skip(FULL_PIPE)


@pytest.mark.parametrize("width", [1, 2, 65536, 65537, 65538, 300_000])
def test_a_width_the_kernel_allows_is_seeded_in_full(tmp_path, width):
    path, fd, tokens = _open(width, tmp_path)
    assert tokens == width - 1
    assert _io._readable_tokens(fd) == width - 1
    assert fcntl.fcntl(fd, fcntl.F_GETPIPE_SZ) >= width - 1
    _io.close_jobserver(path, fd)


def test_a_width_past_pipe_max_size_is_seeded_or_refused_never_hung(tmp_path):
    """Refused for a user; CAP_SYS_RESOURCE may lift pipe-max-size for root."""
    try:
        path, fd, tokens = _io.open_jobserver(PIPE_MAX + 2, str(tmp_path))
    except ValueError as exc:
        assert "pipe-max-size" in str(exc)
        assert os.listdir(tmp_path) == [], "the refused FIFO is removed"
        return
    assert _io._readable_tokens(fd) == tokens == PIPE_MAX + 1
    _io.close_jobserver(path, fd)


def test_a_pipe_the_kernel_will_not_grow_is_refused_not_hung(tmp_path, monkeypatch):
    """`pipe-user-pages-soft` exhausted: F_SETPIPE_SZ fails with EPERM."""
    real = fcntl.fcntl

    def no_grow(fd, cmd, arg=0):
        if cmd == fcntl.F_SETPIPE_SZ:
            raise PermissionError(1, "Operation not permitted")
        return real(fd, cmd, arg)

    monkeypatch.setattr(_io.fcntl, "fcntl", no_grow)
    with pytest.raises(ValueError, match=r"needs 65537 bytes of FIFO; this kernel gives \d+ "):
        _io.open_jobserver(65538, str(tmp_path))
    assert os.listdir(tmp_path) == []


def test_a_small_seed_still_fits_the_pool_its_controller_may_grow_to(tmp_path):
    """Seed 65536 of width 65538: the controller's first add is byte 65537, past a default pipe."""
    path, fd, tokens = _open(65538, tmp_path, seed=65536)
    assert tokens == 65536
    os.set_blocking(fd, False)
    assert os.write(fd, b"+") == 1, "room for every token the pool may hold"
    assert _io._readable_tokens(fd) == 65537
    _io.close_jobserver(path, fd)


def test_a_grant_past_a_proxys_pipe_counts_only_what_landed(tmp_path):
    """One uncapped element under width 65538: its proxy is a default 64 KiB pipe."""
    path, vault, _ = _open(65538, tmp_path)
    proxies = _io.create_jobserver_proxies(str(tmp_path / "px"), {"a.bst": "make"})
    broker = broker_mod.Broker(vault, proxies, {"a.bst": 0})
    broker.note_running("a.bst")
    broker.tick()
    landed = _io._readable_tokens(proxies["a.bst"])
    assert broker.granted["a.bst"] == landed
    assert landed + _io._readable_tokens(vault) == 65537, "the rest went home to the vault"
    broker.note_done("a.bst")
    assert _io._readable_tokens(vault) == 65537


@pytest.mark.parametrize("spent", [True, False])
def test_only_a_kernel_that_refuses_every_pipe_skips(tmp_path, monkeypatch, spent):
    """`UX-2653`: the soft limit spent is a skip; a refusal by `open_jobserver` alone still reds."""
    monkeypatch.setattr(jobserver_harness, "pipe_grows_to", lambda _: not spent)
    monkeypatch.setattr(_io, "_fit_pipe", lambda *_: 8192)
    with pytest.raises((pytest.skip.Exception, ValueError)) as got:
        test_a_width_the_kernel_allows_is_seeded_in_full(tmp_path, 65538)
    assert got.type is (pytest.skip.Exception if spent else ValueError), got.value
