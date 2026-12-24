"""UX-3020: after a capture whose build began, `--run-dir` holds this build's extraction or none, and what the user put there."""

import ast
import inspect
import signal

import pytest

from tests.capture_cells import Cell
from tools import bst_extract_run
from tools import bst_native_build_tracer as tracer

FILES = bst_extract_run.RUN_FILES
#: An extraction that writes each of its first `n` files and then ends as `last` says.
EXTRACTS = """
from tools import bst_extract_run
def extract_run(_project, _log, where, **_more):
    os.makedirs(where, exist_ok=True)
    for name in bst_extract_run.RUN_FILES[:{n}]:
        with open(os.path.join(where, name), "w") as handle:
            handle.write('{{"elements": [], "this": "build"}}')
    {last}
bst_extract_run.extract_run = extract_run
"""
POOL_IS_FULL = """
def full(self): raise OSError(errno.ENOSPC, "No space left on device")
lifecycle.Pool.__enter__ = full
"""
REFUSED = "raise OSError(errno.ENOSPC, 'No space left on device')"
EITHER = pytest.mark.parametrize("wrapper", [None, "#!/bin/sh\nbst build core.bst\n"], ids=["direct", "script"])
CUT = "open(mark + '.extracting', 'w').close(); time.sleep(60)"


def _old(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    for name in (*FILES, "mine.txt"):
        (run / name).write_text('{"old": "build"}')
    return run


def _cell(tmp_path, run, **kw):
    return Cell(tmp_path, extra=("--run-dir", str(run)), **{"CELL_SECONDS": "0.1", **kw})


def _held(run) -> dict:
    return {path.name: path.read_text() for path in run.iterdir()}


@pytest.mark.parametrize(
    "patch",
    ["", EXTRACTS.format(n=2, last=REFUSED), EXTRACTS.format(n=4, last="raise SystemExit(3)")],
    ids=["a log with no targets", "refused half way", "ended after its last file"],
)
@EITHER
def test_an_extraction_that_fails_leaves_no_file_of_one(tmp_path, patch, wrapper):
    run = _old(tmp_path)
    with _cell(tmp_path, run, patch=patch, wrapper=wrapper) as cell:
        cell.start()
        cell.wait()
        assert cell.out.exists() and _held(run) == {"mine.txt": '{"old": "build"}'}, cell.said()


@pytest.mark.parametrize("n, last", [(1, REFUSED), (4, "return")], ids=["refused", "whole"])
@EITHER
def test_a_file_the_user_linked_there_is_neither_removed_nor_written(tmp_path, wrapper, n, last):
    run, kept = _old(tmp_path), tmp_path / "baseline.json"
    kept.write_text("the user's")
    (run / FILES[0]).unlink()
    (run / FILES[0]).symlink_to(kept)
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=n, last=last), wrapper=wrapper) as cell:
        cell.start()
        cell.wait()
        assert kept.read_text() == "the user's" and not (run / FILES[0]).is_symlink(), cell.said()
        assert (run / FILES[0]).exists() is (n == 4), cell.said()


def test_a_directory_of_the_users_at_one_of_the_names_stays(tmp_path):
    run = _old(tmp_path)
    (run / FILES[-1]).unlink()
    (run / FILES[-1]).mkdir()
    (run / FILES[-1] / "mine").write_text("x")
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=2, last=REFUSED)) as cell:
        cell.start()
        cell.wait()
        assert (run / FILES[-1] / "mine").read_text() == "x" and not (run / FILES[0]).exists(), cell.said()


@EITHER
def test_one_with_fewer_files_leaves_no_older_one_beside_them(tmp_path, wrapper):
    run = _old(tmp_path)
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=3, last="return {}"), wrapper=wrapper) as cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
        assert sorted(_held(run)) == sorted([*FILES[:3], "mine.txt"]) and '"this"' in _held(run)["graph.json"]


@pytest.mark.parametrize("old", [True, False], ids=["an old one", "none"])
def test_an_interrupt_in_it_leaves_none_and_says_how_to_finish(tmp_path, old):
    run = _old(tmp_path) if old else tmp_path / "run"
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=2, last=CUT)) as cell:
        cell.start()
        cell.built(".extracting")
        cell.kill(signal.SIGINT)
        assert cell.wait() == 128 + signal.SIGINT, cell.said()
        assert (_held(run) == {"mine.txt": '{"old": "build"}'}) if old else not run.exists()
        assert "The run directory was not extracted" in cell.said() and "complete:" not in cell.said()


@pytest.mark.parametrize("n, whole", [(4, True), (3, False)])
def test_it_is_complete_when_every_file_is_there(tmp_path, n, whole):
    run = _old(tmp_path)
    for name in FILES[n:]:
        (run / name).unlink()
    (tmp_path / "log").write_text("")
    said = tracer.format_post_build_interrupt(None, str(tmp_path / "log"), str(run), str(tmp_path))
    assert ("The run directory is complete" in said) == whole and ("was not extracted" in said) != whole


@pytest.mark.parametrize("where", ["its log's path", "its pool", "its script"])
def test_a_capture_that_starts_no_build_changes_nothing_there(tmp_path, where):
    run = _old(tmp_path)
    held = _held(run)
    script = {"wrapper": "#!/bin/sh\nbst build core.bst\n"} if where == "its log's path" else {"patch": POOL_IS_FULL}
    script = {"wrapper": "#!/bin/sh\nexit 0\n"} if where == "its script" else script
    with _cell(tmp_path, run, **script) as cell:
        if where == "its log's path":
            cell.log.mkdir()
        cell.start()
        assert cell.wait() and not cell.mark.exists(), cell.said()
        assert _held(run) == held


@EITHER
def test_a_stopped_build_leaves_no_older_ones(tmp_path, wrapper):
    run = _old(tmp_path)
    with _cell(tmp_path, run, wrapper=wrapper, CELL_SECONDS="30") as cell:
        cell.start()
        cell.built()
        cell.kill(signal.SIGINT)
        assert cell.wait() == 128 + signal.SIGINT, cell.said()
        assert _held(run) == {"mine.txt": '{"old": "build"}'}


def test_a_file_emptied_for_want_of_the_right_to_remove_it_is_no_complete_run(tmp_path):
    run = _old(tmp_path)
    (run / FILES[0]).write_text("")
    (tmp_path / "log").write_text("")
    said = tracer.format_post_build_interrupt(None, str(tmp_path / "log"), str(run), str(tmp_path))
    assert "was not extracted" in said


def test_the_names_are_the_ones_it_writes():
    tree = ast.parse(inspect.getsource(bst_extract_run.extract_run))
    written = [
        node.func.value.right.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "write_text"
    ]
    assert sorted(written) == sorted(FILES)
