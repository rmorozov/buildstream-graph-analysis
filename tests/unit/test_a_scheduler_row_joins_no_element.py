"""UX-2222: a bst-scheduler row joins no element by pid: its host pid is no sandbox's, so a map naming it for one
element credits that element nothing. A scheduler acquire is `unmapped`, as no element owns it (UX-2210 defers it).

The rows are `TokenResources._row`'s, the writer's own (`element=""`, `inv=""`); the walk is `jobserver_harness`'s
with bst patched, its pid map told bst's host pids belong to an element no sandbox has."""

import json
import types

import pytest

from tests import jobserver_harness
from tools.jobserver import bst_scheduler, ledger

SEEDS = 6
PID = 3  # bst's host pid, and a sandbox's START pid for e3.bst


def _ledger(tmp_path, scheduler_element=None):
    """A scheduler's acquire and release as `TokenResources._row` writes them, then a client's, in one ledger."""
    path = str(tmp_path / "ledger.jsonl")
    books = types.SimpleNamespace(fd=-1, ledger=path, audited=True, pid=PID, start=None, fifo="vault")
    tokens = bst_scheduler.TokenResources(None, None, books)
    for event, t in (("acquire", 1.0), ("release", 3.0)):
        assert tokens._row({"event": event, "t": t}) is True
    if scheduler_element is not None:  # the writer's `element` is always "": a row that names one is another's
        with open(path, encoding="utf-8") as handle:
            text = handle.read().replace('"element":""', json.dumps({"element": scheduler_element})[1:-1])
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    client = {"tool": "make", "inv": "i1", "pidns": "ns", "element": "e3.bst", "pid": 7, "tokens": 1}
    with open(path, "a", encoding="utf-8") as handle:
        for event, t in (("acquire", 1.5), ("release", 2.0)):
            handle.write(json.dumps({**client, "event": event, "t": t}) + "\n")
    return ledger.LedgerRows(path)


@pytest.mark.parametrize("named", [None, "e3.bst"])
def test_a_scheduler_row_with_a_colliding_pid_credits_no_element(tmp_path, named):
    rows = _ledger(tmp_path, named)
    pid_map = {PID: "e3.bst", 7: "e3.bst"}
    per_element, unmapped = ledger.tokens_by_element(rows, pid_map)
    assert [(event, holder[0]) for event, holder, _t, _n in per_element["e3.bst"]] == [("acquire", 7), ("release", 7)]
    assert unmapped == 1, "the scheduler's acquire is no element's: unmapped, as the Decision says"
    holds = ledger.summarize_jobserver_holds(rows, pid_map)
    assert holds["by_element"]["e3.bst"]["holds"] == 1, "the client's hold alone"
    assert holds["by_tool"][bst_scheduler.TOOL]["holds"] == 1, "by_tool keeps the scheduler's"


def test_the_writer_names_no_element_on_its_row(tmp_path):
    _ledger(tmp_path)
    first = json.loads((tmp_path / "ledger.jsonl").read_text(encoding="utf-8").split("\n")[1])
    assert (first["tool"], first["element"], first["inv"]) == (bst_scheduler.TOOL, "", "")


def test_the_walk_maps_bst_pids_to_an_element_and_it_is_credited_nothing(tmp_path):
    """`readers_check` raises `Violation` when the injected mapping credits a scheduler row to an element."""
    reached = 0
    for seed in range(SEEDS):
        with pytest.MonkeyPatch.context() as patch:
            harness = jobserver_harness.walk(tmp_path / str(seed), patch, seed, scheduler=True)
        reached += harness.landed["bst pid mapped to an element"]
    assert reached, "no walk had a bst row in its ledger at the check: the injection never ran"
