"""UX-3020: after a capture whose build began, `--run-dir` holds this build's extraction or none, and what the user put there."""

import ast
import errno
import inspect
import os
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


LINKS = f"os.remove(p) if os.path.lexists(p := {{at!r}}) else None; os.symlink({{to!r}}, p); {REFUSED}"


def test_one_linked_as_the_extraction_runs_is_not_removed(tmp_path):
    run, kept = _old(tmp_path), tmp_path / "baseline.json"
    kept.write_text("the user's")
    links = LINKS.format(at=str(run / FILES[0]), to=str(kept))
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=1, last=links)) as cell:
        cell.start()
        cell.wait()
        assert kept.read_text() == "the user's" and set(_held(run)) == {"mine.txt"}, cell.said()


@pytest.mark.parametrize("to", ["elsewhere.json", FILES[0]], ids=["nothing", "another run file"])
def test_nothing_is_written_through_a_link(tmp_path, to):
    run = _old(tmp_path)
    (run / FILES[2]).unlink()
    (run / FILES[2]).symlink_to(to)
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=4, last="return")) as cell:
        cell.start()
        cell.wait()
        assert sorted(_held(run)) == sorted([*FILES, "mine.txt"]), cell.said()
        assert not any(path.is_symlink() for path in run.iterdir())


def test_a_fifo_at_one_of_the_names_is_said_and_not_waited_on(tmp_path):
    run = _old(tmp_path)
    (run / FILES[0]).unlink()
    os.mkfifo(run / FILES[0])
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=4, last="return")) as cell:
        cell.start()
        cell.wait()
        assert "not a regular file" in cell.said() and (run / FILES[0]).is_fifo()
        assert sorted(path.name for path in run.iterdir()) == sorted([FILES[0], "mine.txt"])


def test_where_none_may_be_removed_only_the_runs_own_are_emptied(tmp_path, monkeypatch):
    run, linked, hard = _old(tmp_path), tmp_path / "linked", tmp_path / "hard"
    for path, kept in ((run / FILES[1], linked), (run / FILES[2], hard)):
        kept.write_text("the user's")
        path.unlink()
        os.symlink(kept, path) if kept is linked else os.link(kept, path)

    def refused(path, **_more):
        raise PermissionError(errno.EACCES, "Permission denied", path)

    monkeypatch.setattr(os, "unlink", refused)
    tracer._clear_run(str(run))
    assert (run / FILES[0]).read_text() == "" and linked.read_text() == hard.read_text() == "the user's"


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


def test_a_new_one_is_there_only_when_it_is_whole(tmp_path):
    """`bga` takes a snapshot with a `run/` for a finished one, so one half extracted, or killed there, has none."""
    run = tmp_path / "made" / "run"
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=4, last=CUT)) as cell:
        cell.start()
        cell.built(".extracting")
        assert not run.exists() and run.parent.is_dir(), cell.said()
        cell.kill(signal.SIGINT)
        cell.wait()
        assert not run.parent.exists(), "UX-3752: nor the directory made for it"


def test_a_size_of_the_users_there_stays(tmp_path):
    run = _old(tmp_path)
    (run / ".size").write_text("mine")
    drops = "bst_extract_run._drop_size_memo(__import__('pathlib').Path(where))"
    with _cell(tmp_path, run, patch=EXTRACTS.format(n=4, last=drops)) as cell:
        cell.start()
        cell.wait()
        assert _held(run)[".size"] == "mine" and '"this"' in _held(run)["graph.json"], cell.said()


@pytest.mark.parametrize("there", (True, False), ids=("into one that is there", "as a new one"))
def test_a_disk_that_fills_as_they_are_moved_leaves_none_of_them(tmp_path, monkeypatch, there):
    into, moved, how = getattr(os, "replace" if there else "rename"), [], "replace" if there else "rename"

    def full(old, new):
        moved.append(new)
        if len(moved) == (2 if there else 1):
            raise OSError(errno.ENOSPC, "No space left on device")
        into(old, new)

    monkeypatch.setattr(os, how, full)
    run = tmp_path / "made" / "run"
    if there:
        run.mkdir(parents=True)
    with pytest.raises(OSError, match="No space"), tracer._whole_run_or_none(str(run)) as new:
        os.makedirs(new)
        for name in FILES:
            open(os.path.join(new, name), "w").close()
    assert len(moved) == (2 if there else 1)
    assert list(run.iterdir()) == [] if there else not run.parent.exists()


def test_what_cannot_be_tidied_up_costs_no_whole_run(tmp_path, monkeypatch):
    def refused(*_args, **_more):
        raise OSError(errno.EIO, "Input/output error")

    with tracer._whole_run_or_none(str(tmp_path / "run")) as new:
        os.makedirs(new)
        for name in FILES:
            open(os.path.join(new, name), "w").close()
        monkeypatch.setattr(os, "rmdir", refused)
    assert sorted(os.listdir(tmp_path / "run")) == sorted(FILES)


@pytest.mark.parametrize("n, whole", [(4, True), (3, False)])
def test_it_is_complete_when_every_file_is_there(tmp_path, n, whole):
    run = _old(tmp_path)
    for name in FILES[n:]:
        (run / name).unlink()
    (tmp_path / "log").write_text("")
    said = tracer.format_post_build_interrupt(None, str(tmp_path / "log"), str(run), str(tmp_path))
    assert ("The run directory is complete" in said) == whole and ("was not extracted" in said) != whole


@pytest.mark.parametrize("where", ["its log's path", "its pool", "its script", "its bst"])
def test_a_capture_that_starts_no_build_changes_nothing_there(tmp_path, where):
    run = _old(tmp_path)
    held = _held(run)
    script = {"wrapper": "#!/bin/sh\nbst build core.bst\n"} if where == "its log's path" else {"patch": POOL_IS_FULL}
    script = {"wrapper": "#!/bin/sh\nexit 0\n"} if where == "its script" else {} if where == "its bst" else script
    with _cell(tmp_path, run, **script) as cell:
        if where == "its log's path":
            cell.log.mkdir()
        if where == "its bst":
            (cell.where / "bin" / "bst").write_text("#!/nowhere/python\n")
            cell.env["PATH"] = str(cell.where / "bin")  # the search passes it over, to a real `bst` where there is one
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
