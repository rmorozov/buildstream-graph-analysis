"""UX-1536: a ledger line the holder tail cannot read is counted, and the verdict's owner names the count at
stop in a `malformed_rows` row (`file: ledger`). End to end, the breaker's `swallow.py bash` shape: bash's
leading `\\n`, the real `bga-token` helper's frame torn after K bytes, then bash's row body glued on.
"""

import os
import pathlib
import resource
import shutil
import subprocess

import pytest
import token_fault

from tools.jobserver import _io, audit
from tools.jobserver import broker as broker_mod
from tools.jobserver import controller as controller_mod
from tools.jobserver._jsonl import iter_jsonl_rows

WIDTH = 5
COMMON = pathlib.Path(__file__).resolve().parents[2] / "tools/jobserver/client/wrappers/_common.sh"


@pytest.fixture(scope="module")
def helper():
    built = token_fault.build_helper()
    if built is None:
        pytest.fail("this tree's token.c did not build")
    return built


def _controller(tmp_path, broker_owns_audit: bool):
    """A pool never started (stop's rows alone are Python's); built first, as it opens its ledger afresh."""
    fifo, vault, _ = _io.open_jobserver(WIDTH, str(tmp_path))
    ledger = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem")}
    paths["broker_owns_audit"] = broker_owns_audit
    return fifo, vault, ledger, controller_mod.PoolController(vault, WIDTH, None, str(ledger), paths)


def _swallow(tmp_path, helper, fifo, ledger, cut: int) -> None:
    """Append what bash and a torn helper leave: `\\n`, the helper's first `cut` bytes, bash's row body."""
    if not shutil.which("bash"):
        pytest.skip("this shell is not installed on the host")
    shell = tmp_path / "shell.jsonl"
    env = {**os.environ, "MAKEFLAGS": f"-j{WIDTH} --jobserver-auth=fifo:{fifo}", "BST_TRACE_ELEMENT": "e.bst"}
    script = f'. "{COMMON}"; bga_tool=make; bga_held=0; bga_ledger unavailable'
    subprocess.run(["bash", "-c", script], env=env | {"BST_TRACE_JOBSERVER_LEDGER": str(shell)}, check=True, timeout=30)
    body = shell.read_bytes()
    assert body.startswith(b"\n{") and body.endswith(b"}\n"), body
    with open(ledger, "ab") as handle:
        handle.write(b"\n")  # bash's first write: the frame's leading newline alone
    limit = ledger.stat().st_size + cut

    def torn():
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    argv = [helper, "run", "--tool", "A", "--cap", "1", "--", "true"]
    env |= {"BST_TRACE_JOBSERVER_LEDGER": str(ledger), "BST_TRACE_JOBSERVER_AUDITED": "1"}
    subprocess.run(argv, env=env, preexec_fn=torn, check=True, timeout=30)
    assert ledger.stat().st_size == limit, "the helper's frame was not torn"
    with open(ledger, "ab") as handle:
        handle.write(body[1:])  # bash's second write: the row, glued behind the torn prefix


def _named(ledger) -> list:
    return [(row["file"], row["rows"]) for row in iter_jsonl_rows(str(ledger)) if row.get("event") == "malformed_rows"]


@pytest.mark.parametrize("cut", [5, 30])
def test_the_controller_names_the_ledger_line_it_lost(tmp_path, helper, cut):
    fifo, _vault, ledger, controller = _controller(tmp_path, False)
    _swallow(tmp_path, helper, fifo, ledger, cut)
    controller.stop()
    rows = list(iter_jsonl_rows(str(ledger)))
    assert [row for row in rows if row.get("event") == "unavailable"] == [], "the shell row read: no loss to name"
    assert _named(ledger) == [("ledger", 1)], ledger.read_bytes()
    assert rows[-1]["event"] == "final" and rows[-1]["balanced"] is True, rows[-1]


def test_the_broker_names_the_ledger_line_it_lost_and_the_controller_does_not(tmp_path, helper):
    fifo, vault, ledger, controller = _controller(tmp_path, True)
    _swallow(tmp_path, helper, fifo, ledger, 30)
    controller.stop()
    assert _named(ledger) == []  # the broker owns the verdict
    broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger)).stop()
    assert _named(ledger) == [("ledger", 1)], ledger.read_bytes()


@pytest.mark.parametrize("cut", [0, 1], ids=["whole", "landed-through-its-brace"])
def test_a_clean_ledger_names_nothing(tmp_path, cut):
    _fifo, _vault, ledger, controller = _controller(tmp_path, False)
    frame = _io._ledger_frame({"event": "unavailable", "tool": "make", "pid": 1, "tokens": 0, "t": 1.0})
    with open(ledger, "ab") as handle:
        handle.write(frame[: len(frame) - cut])
    tail = audit._HolderTail(str(ledger))
    assert tail.refresh() == {} and tail.lost == 0  # one read: a row landed through its `}` is no torn line
    controller.stop()
    assert _named(ledger) == []


@pytest.mark.parametrize("broker_owns_audit", [False, True], ids=["controller", "broker"])
def test_a_row_torn_at_the_end_when_the_pool_stops_is_named_once(tmp_path, broker_owns_audit):
    """The verifier's `ptorn.py`: stop's own row would complete the torn line after the tail read it."""
    _fifo, vault, ledger, controller = _controller(tmp_path, broker_owns_audit)
    torn = _io._ledger_frame({"event": "acquire", "tool": "cc", "pid": 1, "tokens": 0, "t": 1.0})[:20]
    with open(ledger, "ab") as handle:
        handle.write(torn)
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(ledger)) if broker_owns_audit else None
    if broker:
        assert broker._holders.refresh() == {}  # it read the torn line too
    controller.stop()
    if broker:
        broker.stop()
    assert _named(ledger) == [("ledger", 1)], ledger.read_bytes()
