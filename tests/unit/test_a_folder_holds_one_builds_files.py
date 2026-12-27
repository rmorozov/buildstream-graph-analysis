"""UX-3752: at any instant the files at the names a capture writes are one build's, and an earlier build's are whole there or
beside them under `.bga-earlier`; a capture that is refused leaves the earlier one as it was.

Whole captures through `main`, over a fake `bst`; the row numbers are the task's nine.
"""

import json
import os
import pathlib
import signal
import stat
from types import SimpleNamespace

import pytest

from tests.capture_cells import WRAPPERS, Cell
from tests.unit.test_an_old_run_directory_is_not_this_builds import EXTRACTS, FILES, REFUSED
from tools import bst_native_build_tracer, capture_folder

INT, KILL = signal.SIGINT, signal.SIGKILL
OLD = '{"old": "build"}\n'
NAMED = {"--raw-log": "raw", "--argv-log": "argv", "--invocation-log": "inv", "--host-samples": "host"}
SIDECARS = (
    ".diagnostics.jsonl",
    ".jobserver_ledger.jsonl",
    ".jobserver_status.json",
    ".jobserver_broker_status.json",
    ".diagnostics.jsonl.stderr/7.stderr",
)
WHOLE = EXTRACTS.format(n=4, last="pass")
#: The `n`-th move of a file by `how` is made and then ends this process, or raises as a full disk does.
AT_MOVE = """
moves, last = [], {n}
def moving(real):
    def move(old, new, *more, **named):
        if {where!r} not in str(old) + str(new):
            return real(old, new, *more, **named)
        moves.append(new)
        if len(moves) == last:
            {then}
        return real(old, new, *more, **named)
    return move
os.rename, os.replace = moving(os.rename), moving(os.replace)
"""
KILLED = "real(old, new, *more, **named); os.kill(os.getpid(), 9)"
FULL = "raise OSError(errno.ENOSPC, 'No space left on device')"
#: A signal as the first run file is removed after that.
CUT_AS_CLEARED = """
unlink = os.unlink
def cut(path, **named):
    if len(moves) == last and "/old/run/" in str(path):
        moves.append(None)
        os.kill(os.getpid(), 2)
        time.sleep(0.01)
    return unlink(path, **named)
os.unlink = cut
"""
NO_SHIM = """
def refused(*_args, **_more): raise t.ShimWillNotRun("the shim will not run")
t.run_wrapper_command = refused
"""


def _cell(tmp_path, patch=WHOLE, seeded=True, run="run", **kw):
    """`(cell, {name: path})`: a capture whose every name an earlier one left a file at, flags of its own or not."""
    at = tmp_path / "old"
    at.mkdir(exist_ok=True)
    extra = [word for flag, name in NAMED.items() for word in (flag, str(at / name))]
    cell = Cell(at, patch=patch, extra=(*extra, "--run-dir", str(at / run)), **{"CELL_SECONDS": "0.1", **kw})
    cell.log = at / "log"
    out, cell.out = str(cell.out), at / "out.json"
    cell.argv = [str(cell.out) if word == out else word for word in cell.argv]
    cell.argv[cell.argv.index("--wrapped-log") + 1] = str(cell.log)
    names = {name: at / name for name in (*NAMED.values(), "log", "out.json", "plane2-resource.json")}
    names |= {end: at / f"out.json{end}" for end in SIDECARS} | {f"run/{name}": at / run / name for name in FILES}
    for name, path in names.items() if seeded else ():
        path.parent.mkdir(exist_ok=True)
        path.write_text(OLD + name)
    return cell, names


def _whose(names) -> dict:
    """`{name: "old", "new" or "empty"}` of the files that are there."""
    found = {}
    for name, path in names.items():
        if path.exists():
            text = path.read_text(errors="replace")
            found[name] = "old" if text == OLD + name else "new" if text else "empty"
    return found


def _one_build(names) -> None:
    whose = _whose(names)
    assert {"old", "new"} - set(whose.values()), whose


def _asides(names) -> set:
    return {
        name
        for name, path in names.items()
        for aside in path.parent.glob(f"{path.name}.bga-earlier*")
        if not aside.name.endswith(("-mine", "-20261226"))
    }


def _all_old(names) -> None:
    assert _whose(names) == dict.fromkeys(names, "old") and not _asides(names)


def test_rows_1_2_a_capture_refused_before_its_build_leaves_the_earlier_one(tmp_path):
    """No interpreter for `bst`, and then a shim that will not run: both after the earlier files were moved."""
    cell, names = _cell(tmp_path)
    with cell:
        (cell.where / "bin" / "bst").write_text("#!/nowhere/python\n")
        cell.env["PATH"] = str(cell.where / "bin")
        cell.start()
        assert cell.wait() and not cell.mark.exists(), cell.said()
        _all_old(names)
    cell, names = _cell(tmp_path, wrapper=WRAPPERS["wrapper"], patch=NO_SHIM)
    with cell:
        cell.start()
        assert cell.wait() and "the shim will not run" in cell.said()
        _all_old(names)


@pytest.mark.parametrize("wrapper", (None, WRAPPERS["wrapper"]), ids=("--jobserver", "no flag"))
def test_row_3_a_capture_leaves_no_earlier_file_whatever_its_flags(tmp_path, wrapper):
    cell, names = _cell(tmp_path, wrapper=wrapper)
    others = [names["out.json"].with_name(name) for name in ("out.json.bak", "out.json.bga-earlier-mine", "raw.gz")]
    others.append(names["out.json"].with_name("out.json.bga-earlier-20261226"))
    for path in others:
        path.write_text("mine")
    with cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
        assert "old" not in _whose(names).values() and not _asides(names)
        assert {f"run/{name}" for name in FILES} | {"out.json", "log"} <= set(_whose(names))
        assert [path.read_text() for path in others] == ["mine"] * 4


def test_row_4_a_ctrl_c_as_a_refused_extraction_is_cleared_leaves_no_cut_file(tmp_path):
    patch = WHOLE + AT_MOVE.format(n=2, where="/old/run/", then=REFUSED) + CUT_AS_CLEARED
    cell, names = _cell(tmp_path, patch=patch, seeded=False)
    names["run/graph.json"].parent.mkdir()
    with cell:
        cell.start()
        cell.wait()
        assert not list(names["run/graph.json"].parent.iterdir()), cell.said()


def test_row_5_a_build_killed_leaves_nothing_of_the_last_one_at_its_name(tmp_path):
    cell, names = _cell(tmp_path, CELL_SECONDS="60")
    with cell:
        cell.start()
        cell.built()
        cell.kill(KILL)
        cell.wait()
        assert "old" not in _whose(names).values() and _asides(names) == set(names)


def test_row_6_a_full_disk_and_a_ctrl_c_between_the_moves_leave_none(tmp_path):
    cell, names = _cell(tmp_path, patch=WHOLE + AT_MOVE.format(n=2, where=".extracting-", then=FULL) + CUT_AS_CLEARED)
    with cell:
        cell.start()
        assert cell.wait(), cell.said()
        assert not {name for name in _whose(names) if name.startswith("run/")}, cell.said()


@pytest.mark.parametrize("there", (True, False), ids=("a run directory", "none yet"))
def test_row_7_a_second_capture_into_the_folder_is_refused_and_costs_the_first_nothing(tmp_path, there):
    first, names = _cell(tmp_path, seeded=there, CELL_SECONDS="100")
    second, _names = _cell(tmp_path, seeded=False)
    with first, second:
        first.start()
        first.built()
        before = _whose(names)
        for shared in ("--run-dir", "--wrapped-log", *NAMED, str(second.out)):  # any one of them is enough
            argv = [
                word.replace("/old/", "/other/") if word.startswith(str(tmp_path / "old")) else word
                for word in second.argv
            ]
            at = second.argv.index(shared) + (shared[0] == "-")
            alone = Cell(tmp_path)
            alone.argv, argv[at] = argv, second.argv[at]
            argv[1] = str(alone.where / "driver.py")
            with alone:
                (tmp_path / "other").mkdir(exist_ok=True)
                alone.start()
                assert alone.wait() == 1 and "another capture that is running" in alone.said(), alone.said()
        # another capture's log at a name the first moves aside unasked is held as well
        for claimed in (
            names[".jobserver_status.json"],
            names["run/graph.json"],
            pathlib.Path(f"{names['inv']}.recc-metrics.jsonl"),
        ):
            alone = Cell(tmp_path, CELL_SECONDS="0.1")
            alone.argv[alone.argv.index("--wrapped-log") + 1] = str(claimed)
            with alone:
                alone.start()
                assert alone.wait() == 1 and "another capture that is running" in alone.said(), alone.said()
        assert before == _whose(names) and first.proc.poll() is None
        first.kill(INT)
        assert first.wait() == 128 + INT, first.said()
        assert "old" not in _whose(names).values() and {f"run/{name}" for name in FILES} <= set(_whose(names))


@pytest.mark.parametrize("n", (1, 4))
def test_a_ctrl_c_as_an_extraction_is_moved_in_undoes_none_of_it(tmp_path, n):
    then = "got = real(old, new, *more, **named); os.kill(os.getpid(), 2); time.sleep(0.01); return got"
    cell, names = _cell(tmp_path, seeded=False, patch=WHOLE + AT_MOVE.format(n=n, where="/old/run", then=then))
    names["run/graph.json"].parent.mkdir()
    with cell:
        cell.start()
        assert cell.wait() == 128 + INT, cell.said()
        assert {f"run/{name}" for name in FILES} <= set(_whose(names)), cell.said()


@pytest.mark.parametrize("n", (1, 2, 3, 4))
@pytest.mark.parametrize("there", (True, False), ids=("a run directory", "none yet"))
def test_row_8_an_extraction_killed_as_it_is_moved_in_is_whole_or_no_run(tmp_path, there, n):
    cell, names = _cell(tmp_path, seeded=False, patch=WHOLE + AT_MOVE.format(n=n, where="/old/run", then=KILLED))
    run = names["run/graph.json"].parent
    if there:
        run.mkdir()
    with cell:
        cell.start()
        cell.wait()
        held = {name for name in FILES if (run / name).exists()}
        assert held == set(FILES) if "graph.json" in held or not there and run.exists() else len(held) < 4


def test_row_9_a_refused_extraction_leaves_no_directory_it_made(tmp_path):
    cell, names = _cell(tmp_path, seeded=False, run="a/b/run", patch=EXTRACTS.format(n=2, last=REFUSED))
    (tmp_path / "old" / "a").mkdir()
    with cell:
        cell.start()
        cell.wait()
        assert not (tmp_path / "old" / "a" / "b").exists() and (tmp_path / "old" / "a").exists(), cell.said()


def test_a_capture_killed_at_any_move_leaves_one_builds_files(tmp_path):
    """And the earlier ones whole, each at its name or aside, until the build began."""
    ends = 0
    for n in range(1, 60):
        where = tmp_path / str(n)
        where.mkdir()
        cell, names = _cell(where, patch=WHOLE + AT_MOVE.format(n=n, where="/old/", then=KILLED))
        with cell:
            cell.start()
            if cell.wait() == 0:
                break
            _one_build(names)
            if not cell.mark.exists():
                assert {name for name, whose in _whose(names).items() if whose == "old"} | _asides(names) == set(names)
            ends += 1
    assert ends > len(names), "each earlier file is a move, and each of the extraction"


def test_a_capture_refused_after_one_was_killed_leaves_both_as_they_were(tmp_path):
    """The killed one's own files are not mixed with those it had moved aside; the next build drops all."""
    cell, names = _cell(tmp_path, CELL_SECONDS="60")
    with cell:
        cell.start()
        cell.built()
        cell.kill(KILL)
        cell.wait()
    folder = lambda: {p: p.read_text() for p in (tmp_path / "old").rglob("*") if p.is_file() and "cell-" not in str(p)}
    names["raw"].write_text("START of the killed one's\n")
    killed = folder()
    cell, names = _cell(tmp_path, seeded=False, wrapper=WRAPPERS["wrapper"], patch=NO_SHIM)
    with cell:
        cell.start()
        assert cell.wait()
        assert {p: text for p, text in folder().items() if text} == {p: text for p, text in killed.items() if text}
    cell, names = _cell(tmp_path, seeded=False)
    with cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
        assert not _asides(names) and "old" not in _whose(names).values()


def test_a_script_no_build_was_seen_in_leaves_its_samples_alone_and_says_where_the_rest_is(tmp_path):
    cell, names = _cell(tmp_path, wrapper="#!/bin/sh\n../bin/bst build core.bst\n", CELL_SECONDS="1.5")
    cell.argv[cell.argv.index("run") + 1 : cell.argv.index("run") + 1] = []
    with cell:
        cell.start()
        assert cell.wait() == 2, cell.said()
        assert _whose(names)["host"] == "new" and "old" not in _whose(names).values()
        assert _asides(names) == set(names) and f"{names['out.json']}.bga-earlier" in cell.said()


@pytest.mark.parametrize("diagnose", (False, True), ids=("nothing left", "its own record left"))
def test_a_script_that_failed_before_its_build_costs_no_earlier_file(tmp_path, diagnose):
    cell, names = _cell(tmp_path, wrapper="#!/bin/sh\nexit 7\n")
    at = cell.argv.index("--host-samples")
    cell.argv[at : at + 2] = ["--diagnose"] if diagnose else []
    del names["host"]
    names[".diagnostics.jsonl"].write_text(OLD + ".diagnostics.jsonl")
    with cell:
        cell.start()
        assert cell.wait() and not cell.mark.exists(), cell.said()
        _one_build(names)
        assert {name for name, of in _whose(names).items() if of == "old"} | _asides(names) == set(names), cell.said()


@pytest.mark.parametrize("wrapper", (None, WRAPPERS["wrapper"]), ids=("a build", "a script"))
@pytest.mark.parametrize("fd", (1, 9))
def test_a_log_that_is_the_callers_own_output_stays_its_file(tmp_path, wrapper, fd):
    """What `--wrapped-log /dev/stdout >> ci.log` names, or `/dev/fd/9`."""
    cell, names = _cell(tmp_path, wrapper=wrapper)
    with cell, names["log"].open("a") as ours:
        inode = os.fstat(ours.fileno()).st_ino
        if fd == 9:
            cell.argv = ["sh", "-c", 'exec "$@" 9>&1 >/dev/null', "sh", *cell.argv]
        cell.start(stdout=ours)
        cell.wait()
        assert names["log"].stat().st_ino == inode and names["log"].stat().st_size and "log" not in _asides(names)


def test_an_earlier_log_the_disk_has_no_room_beside_is_emptied_and_named(tmp_path):
    """Kept, it would stop a build that fitted before."""
    room = (
        "from tools import capture_folder\ncapture_folder._no_room = lambda path: path.endswith('/raw.bga-earlier')\n"
    )
    cell, names = _cell(tmp_path, patch=WHOLE + room, CELL_SECONDS="60")
    with cell:
        cell.start()
        cell.built()
        aside = names["raw"].with_name("raw.bga-earlier")
        assert aside.stat().st_size == 0 and names["log"].with_name("log.bga-earlier").stat().st_size
        assert f"no room for an earlier capture's log beside this one's, so it is gone: {names['raw']}" in cell.said()


def test_nothing_but_a_log_of_its_own_is_emptied_for_room(tmp_path, monkeypatch):
    names = {name: tmp_path / name for name in ("raw", "out.json", "graph.json", "linked", "argv")}
    for path in names.values():
        path.write_text(OLD)
    os.link(names["linked"], tmp_path / "backup")
    monkeypatch.setattr(capture_folder, "_no_room", lambda _path: True)
    logs, run = [str(names["linked"]), str(names["argv"])], [str(names["graph.json"])]
    earlier = capture_folder.Earlier(logs, run, str(names["raw"]), str(names["out.json"]))
    earlier.set_aside()
    assert set(earlier.emptied) == {str(names["raw"]), str(names["argv"])}
    earlier.settle(False)
    assert {name for name, path in names.items() if path.read_text() == OLD} == {"out.json", "graph.json", "linked"}


def test_there_is_room_where_twice_the_file_is_free(tmp_path, monkeypatch):
    log = tmp_path / "log"
    log.write_bytes(b"x" * 100)
    for free, none in ((199, True), (200, False)):
        monkeypatch.setattr(os, "statvfs", lambda _path, free=free: SimpleNamespace(f_bavail=free, f_frsize=1))
        assert capture_folder._no_room(str(log)) is none


def test_the_report_that_could_not_be_written_says_where_the_earlier_one_is(tmp_path):
    patch = (
        WHOLE + "def full(*_args): raise OSError(errno.ENOSPC, 'No space left on device')\nt._replace_whole = full\n"
    )
    cell, names = _cell(tmp_path, patch=patch, wrapper=WRAPPERS["wrapper"])
    with cell:
        cell.start()
        assert cell.wait() == 1 and f"An earlier capture's is at {names['out.json']}.bga-earlier" in cell.said()
        assert "out.json" not in _whose(names) and _asides(names) == {"out.json"}


def test_a_file_keeps_its_links_its_owner_and_its_mode(tmp_path):
    """The raw log is written into its own inode, and a link is written through, as before."""
    cell, names = _cell(tmp_path, CELL_SECONDS="1")
    linked, twin = tmp_path / "elsewhere", tmp_path / "twin"
    linked.write_text(OLD)
    os.link(names["raw"], twin)
    names["argv"].unlink()
    names["argv"].symlink_to(linked)
    for name in ("log", "out.json", "raw"):
        names[name].chmod(0o640)
        if os.geteuid() == 0:
            os.chown(names[name], 1234, 1234)
    with cell:
        cell.start()
        cell.built()
        assert (tmp_path / "elsewhere.bga-earlier").read_text() == OLD
        assert cell.wait() == 0, cell.said()
        assert os.path.samefile(names["raw"], twin) and names["argv"].is_symlink()
        assert not linked.exists() or OLD not in linked.read_text()
        for name in ("log", "out.json", "raw"):
            found = names[name].stat()
            assert stat.S_IMODE(found.st_mode) == 0o640 and found.st_uid == (
                1234 if os.geteuid() == 0 else os.geteuid()
            )


def test_a_device_is_locked_by_none_and_a_name_by_one(tmp_path):
    done = []

    @capture_folder.releasing
    def main(argv):
        capture_folder.lock(["/dev/null", None, *argv])
        if not done:
            done.append(1)
            assert main(["/dev/null", str(tmp_path / "b")]) == 0
            (tmp_path / "link").symlink_to(tmp_path / "a")
            with pytest.raises(capture_folder.AnotherCapture, match="Nothing was changed"):
                main([str(tmp_path / "link")])
        return 0

    assert main([str(tmp_path / "a")]) == 0
    assert main([str(tmp_path / "a"), str(tmp_path / "a")]) == 0, "given up at the end of each"


def test_a_links_own_name_is_locked_but_not_that_of_the_callers_output(tmp_path):
    """A script's log takes the link's place; `/dev/stdout` is one name and each capture's own file."""
    log, stdout = tmp_path / "log", tmp_path / "stdout"
    (tmp_path / "dir").symlink_to(tmp_path)
    log.symlink_to(tmp_path / "target")
    with (tmp_path / "ours").open("w") as ours, (tmp_path / "theirs").open("w") as theirs:
        stdout.symlink_to(ours.name)

        @capture_folder.releasing
        def main(_argv):
            capture_folder.lock([str(tmp_path / "dir" / "log"), str(stdout)])
            log.unlink()
            log.touch()
            stdout.unlink()
            stdout.symlink_to(theirs.name)
            capture_folder.lock([str(stdout)])
            with pytest.raises(capture_folder.AnotherCapture):
                capture_folder.lock([str(log)])

        main([])


def test_two_captures_may_share_the_callers_log_but_none_may_name_it(tmp_path):
    with (tmp_path / "ci.log").open("a") as log:
        lock = capture_folder.lock

        @capture_folder.releasing
        def main(_argv):
            lock([f"/proc/self/fd/{log.fileno()}"])
            lock([f"/proc/self/fd/{log.fileno()}"])
            log.close()
            with pytest.raises(capture_folder.AnotherCapture):
                lock([str(tmp_path / "ci.log")])

        main([])


@pytest.mark.parametrize("wrapper", (None, WRAPPERS["wrapper"]), ids=("a build", "a script"))
def test_a_log_named_through_a_linked_directorys_parent_is_where_the_kernel_puts_it(tmp_path, wrapper):
    (tmp_path / "else" / "x").mkdir(parents=True)
    (tmp_path / "d").symlink_to(tmp_path / "else" / "x")
    (tmp_path / "wrapped").write_text(OLD)
    cell, _names = _cell(tmp_path, seeded=False, wrapper=wrapper)
    cell.argv[cell.argv.index("--wrapped-log") + 1] = str(tmp_path / "d" / ".." / "wrapped")
    (tmp_path / "else" / "wrapped").symlink_to("target")

    @capture_folder.releasing
    def main(_argv):
        capture_folder.lock([str(tmp_path / "wrapped")])
        capture_folder.lock([str(tmp_path / "d" / ".." / "wrapped")])
        with pytest.raises(capture_folder.AnotherCapture, match="else/"):
            capture_folder.lock([str(tmp_path / "else" / "wrapped")])

    main([])
    with cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
    assert (tmp_path / "wrapped").read_text() == OLD and (tmp_path / "else" / "wrapped").stat().st_size


def test_captures_that_share_no_file_they_write_are_all_let_in(tmp_path):
    """One device or one's own output as the report, and links to one file that each replaces."""
    (tmp_path / "null").symlink_to("/dev/full")  # `/dev/null` is this process's own stdin
    (tmp_path / "ours").touch()
    for n in "ab":
        (tmp_path / n).mkdir()
        for name in (*FILES, "log"):
            (tmp_path / n / name).symlink_to(tmp_path / "shared")

    def names(n, direct=False, **more):
        at = {"output": f"{n}/out", "wrapped_log": f"{n}/log", "raw_log": f"{n}/raw", "run_dir": n}
        at |= {"argv_log": f"{n}/argv", "host_samples": None, "invocation": f"{n}/inv"}
        flags = {"diagnose": False, "no_inject": False, "jobserver": None, "plan": None}
        at, flags = ({key: more.get(key, usual) for key, usual in some.items()} for some in (at, flags))
        args = SimpleNamespace(**{key: name and str(tmp_path / name) for key, name in at.items()}, **flags)
        return bst_native_build_tracer._locked_names(args, direct, args.invocation, None)

    @capture_folder.releasing
    def main(more):
        capture_folder.lock(*names("a", **more))
        capture_folder.lock(*names("b", **more))

    with (tmp_path / "ours").open("w") as ours:
        for same in (None, "null", f"/proc/self/fd/{ours.fileno()}"):
            main({"output": same, "invocation": same, "wrapped_log": same} if same else {})
            for flag in ("diagnose", "no_inject", "jobserver") if same else ():
                both_write = "jobserver_ledger" if flag == "jobserver" else "diagnostics"
                with pytest.raises(capture_folder.AnotherCapture, match=both_write):
                    main({"output": same, flag: True})
    with pytest.raises(capture_folder.AnotherCapture, match="shared"):
        main({"direct": True})


def test_a_link_between_a_name_and_its_file_is_locked(tmp_path):
    (tmp_path / "first").symlink_to("second")
    (tmp_path / "second").symlink_to("file")
    (tmp_path / "loop").symlink_to("loop")

    @capture_folder.releasing
    def main(_argv):
        capture_folder.lock([str(tmp_path / "first"), str(tmp_path / "loop")])
        with pytest.raises(capture_folder.AnotherCapture, match="second"):
            capture_folder.lock([], [str(tmp_path / "second")])

    main([])


def test_a_report_that_is_a_device_costs_no_other_captures_files(tmp_path):
    (tmp_path / "null").symlink_to("/dev/full")
    theirs = tmp_path / f"null{SIDECARS[0]}"
    theirs.write_text(OLD)
    earlier = bst_native_build_tracer._earlier_files([], [], str(tmp_path / "raw"), str(tmp_path / "null"), [])
    earlier.set_aside()
    assert theirs.read_text() == OLD


@pytest.mark.parametrize("there", (False, True), ids=("none yet", "a run directory"))
@pytest.mark.parametrize("name", ("missing/../n/run", "missing/../run", "run/../run2", "n/run/.", "n/run/"))
def test_a_run_directory_is_made_under_any_spelling(tmp_path, name, there):
    asked = f"{tmp_path}/x/{name}"
    if there:
        os.makedirs(os.path.realpath(asked))
        pathlib.Path(os.path.realpath(asked), "theirs").touch()
    with bst_native_build_tracer._whole_run_or_none(asked) as new:
        os.makedirs(new)
        for file in FILES:
            pathlib.Path(new, file).write_text(OLD)
    assert set(os.listdir(asked)) == {*FILES, *(["theirs"] if there else [])}


def test_a_run_directory_through_a_linked_directorys_parent_is_where_the_kernel_puts_it(tmp_path):
    (tmp_path / "else" / "x").mkdir(parents=True)
    (tmp_path / "d").symlink_to(tmp_path / "else" / "x")
    cell, _names = _cell(tmp_path, seeded=False)
    cell.argv[cell.argv.index("--run-dir") + 1] = str(tmp_path / "d" / ".." / "n" / "run")
    with cell:
        cell.start()
        assert cell.wait() == 0, cell.said()
    assert {path.name for path in (tmp_path / "else" / "n" / "run").iterdir()} == set(FILES), cell.said()


def test_a_name_too_long_to_move_aside_is_emptied_as_before(tmp_path):
    long = tmp_path / ("n" * 250)
    long.write_text(OLD)
    earlier = capture_folder.Earlier([str(long)], [], str(tmp_path / "raw"), None)
    earlier.set_aside()
    assert not earlier.moved and earlier.stayed == {str(long)}
    assert earlier.settle(False, False) is None and pathlib.Path(long).read_text() == OLD


def test_json_of_the_new_report_is_whole(tmp_path):
    cell, names = _cell(tmp_path)
    with cell:
        cell.start()
        assert cell.wait() == 0 and "schema" in json.loads(names["out.json"].read_text()), cell.said()
