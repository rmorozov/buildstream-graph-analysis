"""UX-4006: `--list` says that a capture is in progress, and two captures of one instant get a directory each."""

import json
import os
import threading
from datetime import datetime, timezone

import pytest

from bga import run_store
from tools.bga_snapshot import CAPTURE_PID_NAME, _in_use, _list

SAID = "(this capture is still in progress)"


@pytest.fixture
def project(tmp_path):
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    return str(tmp_path)


def _row(project, capsys, as_json=False):
    _list(project, as_json=as_json)
    out = capsys.readouterr().out
    return json.loads(out)["snapshots"][0] if as_json else out.splitlines()[1]


@pytest.mark.parametrize("log", [None, "Executing command: bst\nbga-clocks start 1\n", "[00:00:01] BUILD a.bst\n"])
@pytest.mark.parametrize("extracted", [False, True])
def test_a_live_capture_says_only_that(project, capsys, log, extracted):
    snapshot = run_store.new_snapshot_dir(project)
    if log:
        with open(os.path.join(snapshot, run_store.BUILD_LOG_NAME), "w") as handle:
            handle.write(log)
    if extracted:
        os.makedirs(os.path.join(snapshot, "run"))
        with open(os.path.join(snapshot, "run", "run-context.json"), "w") as handle:
            json.dump({"build_outcome": {"failed_elements": ["a.bst"], "failed_count": 1}}, handle)
    with _in_use() as mark:
        mark.mark(snapshot)
        row = _row(project, capsys)
        assert row.count("(") == 1 and row.endswith(f"  {'@last  ' if extracted else ''}{SAID}")
        assert _row(project, capsys, as_json=True)["in_progress"] is True
    assert SAID not in _row(project, capsys)
    assert "in_progress" not in _row(project, capsys, as_json=True)


def test_a_dead_capture_is_not_in_progress(project, capsys):
    snapshot = run_store.new_snapshot_dir(project)
    with open(os.path.join(snapshot, CAPTURE_PID_NAME), "w") as handle:
        handle.write("2147483646")
    assert "produced no elements" in _row(project, capsys)


def test_two_starts_in_one_instant_get_a_directory_each(project, monkeypatch):
    """Each thread is held between the question whether a name is free and the making, wherever the question is asked."""
    now, both, made, asked = datetime(2026, 8, 19, tzinfo=timezone.utc), threading.Barrier(2, timeout=10), [], []
    exists = os.path.exists
    os.makedirs(run_store.runs_dir(project))
    run_store.ensure_store_ignored(project)

    def slow(path):
        found = exists(path)
        if os.path.basename(path) == "20260819T000000Z" and not found:
            asked.append(path)
            both.wait()
        return found

    monkeypatch.setattr(os.path, "exists", slow)
    threads = [threading.Thread(target=lambda: made.append(run_store.new_snapshot_dir(project, now))) for _ in "ab"]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(map(os.path.basename, made)) == ["20260819T000000Z", "20260819T000000Z-01"], asked
