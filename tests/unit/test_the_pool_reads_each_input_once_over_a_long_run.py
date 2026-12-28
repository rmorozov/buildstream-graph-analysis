"""UX-1524: over a long run each pool reader takes, per tick, the bytes appended since its last call, its own torn
last row and the bytes it re-reads to know the file (`IDENTITY`) - never the file again; the broker's final row
balances, or with the ledger truncated under it (UX-1642) names every restart and is unknown. `tests/jobserver_longrun.py` drives the real actors; 1,000,000 rows is its CLI, scaled here."""

import json
import tracemalloc

import pytest

from tests import jobserver_longrun
from tools.jobserver import _io, memory

ROWS, ELEMENTS, TICKS = 40_000, 1_000, 200
UNCUT = 1151  # the first seed whose ledger the harness never truncates


@pytest.fixture(scope="module", params=[0, 1, 2, UNCUT], ids=lambda seed: f"seed{seed}")
def longrun(request, tmp_path_factory):
    root = tmp_path_factory.mktemp(f"longrun{request.param}")
    return jobserver_longrun.run(str(root), ROWS, ELEMENTS, TICKS, seed=request.param, check_roots=True)


def test_the_seed_injects_every_fault(longrun):
    table, _ = longrun
    assert {row["fault"] for row in table} >= {"append", "truncate", "half"}


@pytest.mark.parametrize("reader", sorted(jobserver_longrun.READERS))
def test_a_reader_takes_only_what_was_appended_since_its_last_tick(longrun, reader):
    table, _ = longrun
    over = [
        (row["tick"], row["fault"], row["victim"], *row[reader]) for row in table if row[reader][0] > row[reader][1]
    ]
    assert not over, f"{reader}: (tick, fault, file, bytes read, bytes it may read): {over[:3]}"
    assert sum(row[reader][0] for row in table) > 0, f"{reader} read nothing: the count is not wired"


def test_the_gate_holds_what_a_whole_read_holds_every_tick(longrun):
    table, _ = longrun
    assert [(row["tick"], row["fault"], row["victim"]) for row in table if not row["roots_ok"]] == []


def test_the_final_row_balances_unless_the_ledger_was_truncated(longrun, request):
    table, finals = longrun
    cuts = sum(row["fault"] == "truncate" and row["victim"] == "ledger" for row in table)
    assert (cuts == 0) == (request.node.callspec.params["longrun"] == UNCUT), cuts  # each branch keeps a seed
    final = finals[-1]
    if cuts:
        assert (final["source"], final["balanced"], final["unknown"]) == ("broker", None, _io._FORGOTTEN), final
        assert final["restarted"] == cuts, final
    else:
        assert (final["source"], final["balanced"], final.get("restarted")) == ("broker", True, None), final


def _rows(pids, element):
    return b"".join(json.dumps({"pid": pid, "element": element}).encode() + b"\n" for pid in pids)


@pytest.fixture
def gate(tmp_path):
    (tmp_path / "trace.log").write_bytes(b"")
    decisions = tmp_path / "decisions.jsonl"
    decisions.write_bytes(b"")
    return memory.MemoryGate(str(tmp_path / "trace.log"), str(decisions), lambda: None, str(tmp_path)), decisions


def test_a_log_truncated_and_regrown_past_the_offset_is_read_from_its_start(gate):
    gate, decisions = gate
    decisions.write_bytes(_rows([1, 2], "old.bst"))
    assert gate._sandboxes() == {1: "old.bst", 2: "old.bst"}
    decisions.write_bytes(_rows(range(10, 14), "new.bst"))  # one tick: emptied, then longer than before
    assert gate._sandboxes() == dict.fromkeys(range(10, 14), "new.bst")


def test_a_log_truncated_shorter_forgets_its_rows(gate):
    gate, decisions = gate
    decisions.write_bytes(_rows(range(1, 5), "old.bst"))
    gate._sandboxes()
    decisions.write_bytes(_rows([9], "new.bst"))
    assert gate._sandboxes() == {9: "new.bst"}


def test_a_log_replaced_by_another_file_is_read_from_its_start(gate, tmp_path):
    """The new file holds the old offset's last `_ROW_CHECK` bytes where they were; only its inode differs."""
    gate, decisions = gate
    long = "l" * memory._ROW_CHECK + ".bst"
    decisions.write_bytes(_rows([1], "old.bst") + _rows([2], long))
    gate._sandboxes()
    other = tmp_path / "other.jsonl"
    other.write_bytes(_rows([8], "old.bst") + _rows([2], long) + _rows([7], "new.bst"))
    other.replace(decisions)
    assert gate._sandboxes() == {8: "old.bst", 2: long, 7: "new.bst"}


def test_a_torn_row_is_read_once_its_rest_lands(gate):
    gate, decisions = gate
    row = _rows([5], "torn.bst")
    decisions.write_bytes(_rows([1], "a.bst") + row[:9])
    assert gate._sandboxes() == {1: "a.bst"}
    with open(decisions, "ab") as handle:
        handle.write(row[9:])
    assert gate._sandboxes() == {1: "a.bst", 5: "torn.bst"}


def test_a_long_log_at_the_first_tick_is_read_in_bounded_memory(gate):
    """Four MiB of rows naming 100 pids: the read's peak is its chunks', not the file's."""
    gate, decisions = gate
    block = _rows(range(100), "e.bst")
    decisions.write_bytes(block * (4 * 2**20 // len(block)))
    tracemalloc.start()
    try:
        roots = gate._sandboxes()
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert roots == dict.fromkeys(range(100), "e.bst")
    assert peak < 2**20, f"peak {peak} B reading a 4 MiB log"
