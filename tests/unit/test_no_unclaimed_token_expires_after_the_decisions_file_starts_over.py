"""UX-1656: once the decisions reader starts over on a truncate or a replace, a live sandbox's row may be lost,
so `_expire_unclaimed` refunds nothing before stop; seeds 2701 and 3042 of the harness walk, and the reader's count."""

import os

import pytest

from tests import jobserver_harness
from tools.jobserver import _io


@pytest.mark.parametrize("seed", [2701, 3042])
def test_the_walk_that_reds_without_it_is_green(tmp_path, monkeypatch, seed):
    jobserver_harness.walk(tmp_path, monkeypatch, seed)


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
