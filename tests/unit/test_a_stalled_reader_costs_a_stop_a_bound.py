"""UX-3230, UX-3434: stderr that nobody reads for a while neither holds a stopped capture nor turns one Ctrl-C into two."""

import contextlib
import os
import time

import pytest

from tests.capture_cells import Cell, until

WAITS = "#!/bin/sh\nbst build core.bst &\nwait\n"
PLAIN = "#!/bin/sh\nbst build core.bst\n"


def _full(writer) -> None:
    os.set_blocking(writer, False)
    for size in (4096, 1):
        with contextlib.suppress(BlockingIOError):
            while True:
                os.write(writer, b"z" * size)
    os.set_blocking(writer, True)


@pytest.mark.parametrize("sig", [2, 15])
@pytest.mark.parametrize("script", [WAITS, PLAIN], ids=["behind", "in front"])
def test_a_full_stderr_holds_a_stopped_capture_for_seconds(tmp_path, script, sig):
    """The script's `bst` echoes there too, and the shim of one behind has no signal of its own."""
    with Cell(tmp_path, wrapper=script, BGA_INTERRUPT_GRACE_SECONDS="40") as cell:
        reader, writer = os.pipe()
        cell.start(stderr=writer)
        cell.built()
        _full(writer)
        os.close(writer)
        began = time.monotonic()
        cell.kill(sig)
        assert cell.proc.wait(60) == 128 + sig and cell.ended() == "stopped"
        assert time.monotonic() - began < 25, "neither the grace nor a report's wait for its reader"
        assert cell.left() == {}
        os.close(reader)


#: Our own line about the SIGTERM waits, as at a stopped terminal.
STALLED = """
from tools import bst_run_wrapped as w
say = w._to_stderr
def slow(line):
    if "sending SIGTERM" in line:
        time.sleep({wait})
    say(line)
w._to_stderr = slow
"""


@pytest.mark.parametrize("presses", [1, 2])
def test_a_line_that_waits_is_no_second_ctrl_c(tmp_path, presses):
    """`bst` needs 3 s after SIGTERM; its shim's line and ours each wait 2 s for a reader."""
    from tests.unit.test_a_build_run_through_a_wrapper_script_is_captured import _nested

    env = {"CELL_STOP_S": "4", "CELL_SECONDS": "50", "BGA_INTERRUPT_GRACE_SECONDS": "3"}
    with Cell(tmp_path, mode="slow", wrapper=PLAIN, **env) as cell:
        _nested(cell, 1, True, "timeout 600")
        outer = cell.project / "wrapper.sh"
        outer.write_text(outer.read_text().rstrip("\n") + " &\nwait\n")
        reader, writer = os.pipe()
        cell.start(stderr=writer)
        cell.built()
        cell.kill(2)
        time.sleep(1.5)
        _full(writer)
        os.close(writer)
        time.sleep(2.5)  # the grace is over, and the lines after it wait
        if presses == 2:
            cell.kill(2)
        status = cell.proc.wait(60)
        os.close(reader)
        assert status == 130 and cell.left() == {}
        assert cell.ended() == ("stopped" if presses == 1 else ""), "a real second one ends the SIGTERM step"


def test_the_signal_goes_before_its_line(tmp_path):
    with Cell(
        tmp_path, mode="slow", patch=STALLED.format(wait=8), wrapper=PLAIN, BGA_INTERRUPT_GRACE_SECONDS="1"
    ) as cell:
        cell.start()
        cell.built()
        began = time.monotonic()
        cell.kill(2)
        until(cell.ended)
        assert time.monotonic() - began < 7, "the build waited for the line"
        assert cell.wait() == 130
