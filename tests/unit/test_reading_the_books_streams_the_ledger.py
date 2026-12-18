"""UX-1462 review: every reduction of the token ledger - the report's books,
moves and leaks, the controller's and broker's `final` rows - streams it:
peak allocation stays flat however many wrapper rows precede the one row
read. 50,000 rows (7 MB) measured with `tracemalloc`; a list of them peaked
at 38 MiB on 30daecb5.
"""

import json
import tracemalloc

import pytest

from tests import jobserver_harness
from tools.jobserver import _io, controller, ledger
from tools.jobserver import audit as audit_mod
from tools.jobserver import broker as broker_mod

CEILING = 4
ROWS = 50_000
PEAK_MAX = 2 * 1024 * 1024  # bytes; one row and its counters, not the file


def _wrapper_rows(handle, n):
    for i in range(n // 2):
        for event in ("acquire", "release"):
            row = {"event": event, "tool": "ld.lld", "pid": 1000 + i, "tokens": 3, "t": i, "inv": "", "pidns": ""}
            handle.write(json.dumps(row | {"element": "a.bst"}) + "\n")


def _peak(call):
    tracemalloc.start()
    try:
        call()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


@pytest.fixture(params=[True, False], ids=["broker-audits", "controller-audits"])
def books(tmp_path, request):
    _, vault, _ = _io.open_jobserver(CEILING, str(tmp_path))
    path = tmp_path / "ledger.jsonl"
    paths = {"cpu": str(tmp_path / "no-psi"), "memory": str(tmp_path / "no-mem"), "broker_owns_audit": request.param}
    pc = controller.PoolController(vault, CEILING, capacity=CEILING, ledger_path=str(path), psi_paths=paths)
    broker = broker_mod.Broker(vault, {}, {}, ledger_path=str(path))
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"t_us": 1, "pool": 3, "action": "add", "reason": "r"}) + "\n")
        handle.write(json.dumps({"action": "hold", "pool": 3, "reason": "rss 1"}) + "\n")
        handle.write(json.dumps({"event": "leaked", "pid": None, "element": "a.bst", "tokens": 2}) + "\n")
        _wrapper_rows(handle, ROWS)
    return pc, broker, str(path)  # UX-1462 review 2: both tails cold, as a never-run audit thread leaves them


def test_the_controller_and_broker_final_rows_stream_the_ledger(books):
    pc, broker, path = books
    peak = _peak(pc.stop)
    assert peak < PEAK_MAX, f"the controller's stop peaked at {peak / 2**20:.1f} MiB"
    peak = _peak(broker.stop)
    assert peak < PEAK_MAX, f"the broker's stop peaked at {peak / 2**20:.1f} MiB"
    controller_row, broker_row = [row for row in ledger.read_jobserver_ledger(path) if row.get("event") == "final"]
    assert (
        controller_row["refills"] == broker_row["refills"] == {"sandbox_exit": 2, "wrapper_audit": 0, "drain_back": 0}
    )
    assert broker_row["pool"] == controller_row["pool"] == CEILING - 1, "the broker read the controller's row"


@pytest.mark.parametrize(
    "reduce",
    [
        ledger.summarize_jobserver_books,
        lambda path: ledger.summarize_jobserver_ledger(path, CEILING),
        ledger.summarize_jobserver_leaks,
        ledger.count_rss_withheld,
    ],
    ids=["books", "moves", "leaks", "rss_withheld"],
)
def test_the_reports_reductions_stream_the_ledger(books, reduce):
    pc, _broker, path = books
    pc._write_final()
    results = []
    peak = _peak(lambda: results.append(reduce(path)))
    assert peak < PEAK_MAX, f"peaked at {peak / 2**20:.1f} MiB over {ROWS} rows"
    assert results[0] not in (None, (0, 0), 0), "the reduction read the rows it was handed"


def test_the_books_are_the_last_final_row(books):
    pc, broker, path = books
    pc._write_final()
    broker._write_final()
    assert ledger.summarize_jobserver_books(path)["conservation"]["lent"] == 0
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": "final", "source": "broker", "lent": 7}) + "\n")
    assert ledger.summarize_jobserver_books(path)["conservation"]["lent"] == 7


def test_a_row_split_across_two_reads_is_read_whole(tmp_path, monkeypatch):
    """UX-1462 review 2: the tail reads 7 bytes at a time here; every row still lands once."""
    jobserver_harness.patch_actors(monkeypatch, "_TAIL_CHUNK", 7)
    path = tmp_path / "ledger.jsonl"
    with open(path, "w", encoding="utf-8") as handle:
        for pid, event in ((1, "acquire"), (2, "acquire"), (3, "acquire"), (2, "release")):
            row = {"event": event, "tool": "ld.lld", "pid": pid, "tokens": pid, "inv": "", "pidns": ""}
            handle.write(json.dumps(row) + "\n")
        handle.write('{"event": "acquire", "tool": "ld.lld", "pid": 4')  # half-written
    tail = audit_mod._HolderTail(str(path))
    assert {key[0]: held[1] for key, held in tail.refresh().items()} == {1: 1, 3: 3}
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(', "tokens": 4}\n')
    assert {key[0]: held[1] for key, held in tail.refresh().items()} == {1: 1, 3: 3, 4: 4}
