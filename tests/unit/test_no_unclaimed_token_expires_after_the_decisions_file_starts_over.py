"""UX-1656: once the decisions reader starts over on a truncate or a replace, a live sandbox's row may be lost,
so `_expire_unclaimed` refunds nothing before stop: the reader's count, and
a live twin's tokens still owed however many reads go by."""

import os

from tests.unit import test_the_pool_never_holds_more_than_its_ceiling as pool_test
from tools.jobserver import _io


def test_a_truncate_and_a_replace_each_count_as_a_start_over(tmp_path):
    path = tmp_path / "decisions.jsonl"
    path.write_bytes(b'{"element":"a.bst"}\n')
    rows, cursor = _io._read_rows(str(path), _io._START)
    assert len(rows) == 1 and cursor.restarts == 0
    rows, cursor = _io._read_rows(str(path), cursor)
    assert rows == [] and cursor.restarts == 0  # the same file, read to its end: no start over
    path.write_bytes(b"")
    _rows, cursor = _io._read_rows(str(path), cursor)
    assert cursor.restarts == 1
    path.with_suffix(".new").write_bytes(b'{"element":"b.bst"}\n{"element":"c.bst"}\n')
    os.replace(path.with_suffix(".new"), path)
    rows, cursor = _io._read_rows(str(path), cursor)
    assert len(rows) == 2 and cursor.restarts == 2


def test_a_live_twins_tokens_stay_owed_until_the_stop(tmp_path):
    """The restart lost the live twin's row, and its holder is in a pid namespace no look vouches for."""
    broker, vault, client, _ledger, _holders = pool_test._twin_exit_after_a_decisions_restart(
        tmp_path, [(str(os.getpid()), 2, 2)], pidns="pid:[1]"
    )
    for _ in range(5):
        broker.poll()
    assert (broker.debt, _io._readable_tokens(vault)) == ({"a.bst": {"unclaimed": 2}}, 1)
    os.write(client, b"++")
    broker.stop()
    assert (broker.debt, _io._readable_tokens(vault)) == ({}, 3)
