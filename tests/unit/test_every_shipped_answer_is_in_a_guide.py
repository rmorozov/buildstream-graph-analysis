"""UX-3778: the wrappers' entry points, the helper's modes, the doctor and the replayed failure each have a line in a guide."""

import os
import pathlib
import re

import pytest

from bga.cli import _pool_kind
from bga.replayed_failure import replayed_failure_sentence

REPO = pathlib.Path(__file__).resolve().parents[2]
CLIENT = REPO / "tools/jobserver/client"


def _guide(name):
    return " ".join((REPO / "docs/guides" / name).read_text(encoding="utf-8").split())


def _entry_points():
    return re.findall(r"^(bga_run_\w+)\(\)", (CLIENT / "wrappers/_common.sh").read_text(encoding="utf-8"), re.M)


def _modes():
    source = (CLIENT / "token.c").read_text(encoding="utf-8")
    return sorted(set(re.findall(r'strcmp\(argv\[1\], "(\w+)"\)', source)))


def test_the_sources_are_read():
    assert len(_entry_points()) >= 5 and {"run", "relay", "as"} <= set(_modes())


@pytest.mark.parametrize("name", _entry_points())
def test_the_contract_names_every_entry_point(name):
    page = (REPO / "docs/guides/wrapper-contract.md").read_text(encoding="utf-8")
    first = [line.split("|")[1] for line in page.splitlines() if line.startswith("|")]
    assert any(re.search(rf"`{name}\b", cell) for cell in first)


@pytest.mark.parametrize("mode", _modes())
def test_the_contract_has_a_row_for_every_mode_of_the_helper(mode):
    assert f"| `{mode}` |" in _guide("wrapper-contract.md")


def test_the_jobserver_guide_sends_a_reader_to_the_doctor_and_names_the_lift():
    said = _guide("jobserver.md")
    assert "`bga jobserver doctor`" in said and "bga-token as --hold" in said
    assert "`UX-2063`" in said and "`UX-2063`" in (REPO / "docs/design/jobserver-protocol.md").read_text(
        encoding="utf-8"
    )


def test_the_guide_quotes_the_replayed_failure_as_the_report_says_it():
    said = replayed_failure_sentence(["X"], ["X"])
    assert "X's failure was replayed from BuildStream's cache" in said and "--retry-failed" in said
    guide = _guide("real-project.md")
    assert "X's failure was replayed from BuildStream's cache" in guide and "`bst build --retry-failed`" in guide
    contracts = _guide("json-contracts.md")
    assert all(f"`{key}`" in contracts for key in ("build_outcome", "failed_count", "interrupted", "replayed_failures"))


def test_a_pipe_is_called_one_and_a_fifo_the_other(tmp_path):
    read, write = os.pipe()
    os.mkfifo(tmp_path / "f")
    fifo = os.open(tmp_path / "f", os.O_RDWR)
    try:
        spelled = (f"{read},{write}", f"0{read},{write}", f"fifo:/proc/self/fd/{read}")
        assert {_pool_kind(auth) for auth in spelled} == {"one pipe"}
        assert _pool_kind(f"{fifo},{fifo}") == _pool_kind(f"fifo:{tmp_path}/f") == "one FIFO"
    finally:
        for fd in (read, write, fifo):
            os.close(fd)
