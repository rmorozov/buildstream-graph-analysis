"""UX-3828: a FIFO a test leaves open in its own directory gives its pages back when the test ends.

holds: its number is `/dev/null`'s then, so nothing else gets it; a pipe with no name and a FIFO of a wider fixture's
stay as they were.
"""

import os
import stat

import pytest


@pytest.fixture(scope="class")
def left(tmp_path_factory):
    """{what: its descriptor}, read once the test's own fixtures are down."""
    wider = tmp_path_factory.mktemp("wider") / "fifo"
    os.mkfifo(wider)
    fds = {"wider": os.open(wider, os.O_RDWR)}
    yield fds
    read = {what: (os.readlink(f"/proc/self/fd/{fd}"), stat.S_ISFIFO(os.fstat(fd).st_mode)) for what, fd in fds.items()}
    for fd in fds.values():
        os.close(fd)
    assert read.pop("own") == ("/dev/null", False), "a test's own FIFO is still open"
    assert all(fifo for _, fifo in read.values()), read


class TestWhatATestLeaves:
    def test_is_let_go_when_it_is_its_own_fifo(self, tmp_path, left):
        os.mkfifo(tmp_path / "pool")
        left["own"] = os.open(tmp_path / "pool", os.O_RDWR)
        left["reader"], left["writer"] = os.pipe()
        assert stat.S_ISFIFO(os.fstat(left["own"]).st_mode)
