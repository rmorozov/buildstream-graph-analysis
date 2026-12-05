"""UX-1539: `python3 -m tests.jobserver_harness FIRST LAST` is the round's seed figure from the tree - it prints the red
count, each red seed, and the rows kept out of the walk by name, and exits 1 on any red seed."""

import pytest

from tests import jobserver_harness
from tests.jobserver_harness import Harness, Violation


@pytest.fixture(autouse=True)
def _kept_out(monkeypatch):
    monkeypatch.setattr(Harness, "kept_out", Harness.kept_out)  # `--release` rebinds the class attribute


def test_a_green_range_exits_0_and_names_every_row_kept_out(capsys):
    assert jobserver_harness.main(["0", "2"]) == 0
    out = capsys.readouterr().out
    assert "0 red of 2" in out
    assert Harness.kept_out, "nothing is kept out: this guard reads nothing"
    assert f"kept out by signature: {', '.join(sorted(Harness.kept_out))}" in out


def test_a_red_seed_is_printed_and_exits_1(monkeypatch, capsys):
    real = jobserver_harness.walk

    def walk(tmp_path, patch, seed, steps=300):
        if seed == 1:
            raise Violation("injected")
        return real(tmp_path, patch, seed, steps)

    monkeypatch.setattr(jobserver_harness, "walk", walk)
    assert jobserver_harness.main(["0", "2"]) == 1
    out = capsys.readouterr().out.splitlines()
    assert "1 red of 2" in out and "1 Violation: injected" in out


def test_a_released_row_leaves_the_exclusion(capsys):
    row = sorted(Harness.kept_out)[0]
    jobserver_harness.main(["0", "1", "--release", row])
    assert row not in capsys.readouterr().out.split("kept out by signature:")[1]
