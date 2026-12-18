"""UX-1664: the controller's init refuses a FIFO or a symlink planted at the ledger or its acquires count."""

import os
import threading

import pytest

from tools.jobserver.controller import PoolController


@pytest.mark.parametrize("suffix", ["", ".acquires"])
@pytest.mark.parametrize("kind", ["fifo", "link"])
def test_a_planted_file_is_refused_and_its_target_untouched(tmp_path, suffix, kind):
    ledger = tmp_path / "ledger.jsonl"
    victim = tmp_path / "victim"
    victim.write_text("precious\n")
    planted = str(ledger) + suffix
    if kind == "fifo":
        os.mkfifo(planted)
    else:
        os.symlink(victim, planted)
    r, w = os.pipe()
    os.write(w, b"+++")
    outcome: list = []

    def init():
        try:
            PoolController(r, ceiling=4, ledger_path=str(ledger))
            outcome.append("returned")
        except OSError as exc:
            outcome.append(exc)

    thread = threading.Thread(target=init, daemon=True)
    thread.start()
    thread.join(3)
    os.close(w)
    assert outcome, f"init blocked on a {kind} at {planted}"
    assert isinstance(outcome[0], OSError), f"init followed a {kind} at {planted}"
    assert victim.read_text() == "precious\n"
