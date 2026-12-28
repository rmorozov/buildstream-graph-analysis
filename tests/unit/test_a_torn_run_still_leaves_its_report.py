"""UX-2632/UX-1682/UX-1611/UX-1796/UX-1610: a killed or full-disk run's torn rows are dropped, counted and never read as values."""

import json
import random

import pytest

from bga import cli, disclosure, plane2
from tools import bst_native_build_tracer as tracer

GOLDEN = "tests/fixtures/golden/mixed_task_kinds"
DEP = {f"/usr/lib/dep{i}.txt" for i in range(8)}


def _record(event, pid, ts, element="a.bst", rest=""):
    ts = ts if isinstance(ts, str) else f"{ts:.9f}"  # as both writers print it
    return f"{event} pid={pid} ppid=1 ts={ts} element={element} inv=s{pid} {rest}cmd=/usr/bin/cc x.c\n"


def _opens(paths, element="a.bst", pid=2, unique=None):
    said = len(paths) if unique is None else unique
    return (
        f"OPENS pid={pid} element={element} inv=s{pid} unique={said} dropped=0 part=1 relative=0 dirfd=0 img=0a\n"
        + ("".join(f"{path}\n" for path in paths))
    )


WHOLE = [
    _record("START", 2, 1.0),
    _opens(["/a1", "/a2"]),
    _record("END", 2, 2.0, rest="utime=0.5 stime=0.25 "),
    _record("START", 3, 1.5, "b.bst"),
    _opens(["/b1", "/b2"], "b.bst", 3),
    _record("END", 3, 3.0, "b.bst", "utime=0.5 stime=0.25 "),
]


def _report(tmp_path, log, rows=None):
    raw = tmp_path / "trace.log"
    raw.write_text(log, encoding="utf-8")
    invocations = None
    if rows is not None:
        (tmp_path / "invocations.jsonl").write_text(rows, encoding="utf-8")
        invocations = str(tmp_path / "invocations.jsonl")
    return tracer.load_and_summarize(str(raw), invocation_log_path=invocations)


def _without(report):
    return {key: value for key, value in report.items() if key != "unreadable"}


ROW = json.dumps({"invocation_id": "s2", "spine_traced": True, "project": "top"}) + "\n"


@pytest.mark.parametrize(
    "torn, count",
    [(ROW[:20], 1), (ROW[:20] + ROW, 1), ("null\n", 1), ("12\n", 1), ('"x"\n', 1), ("", 0)],
    ids=["last", "spliced", "null", "number", "string", "whole"],
)
def test_a_torn_invocation_row_costs_that_row(tmp_path, torn, count):
    report = _report(tmp_path, "".join(WHOLE), ROW * 2 + torn)
    assert report["spine_policy"]["sandboxes"] == 2, "every whole row, none of the torn one"
    assert report.get("unreadable", {}).get("invocation_rows", 0) == count
    assert ("1 sandbox row " in tracer._format_text(report)) == bool(count)


def test_a_torn_invocation_row_does_not_stop_the_junction_read(tmp_path):
    (tmp_path / "project.conf").write_text("name: top\n")
    (tmp_path / "log").write_text(ROW + '{"project": "other"}\n' + ROW[:20])
    assert tracer.needs_element_projects(str(tmp_path / "log"), str(tmp_path)) is True


BAD_LINES = {
    "utime nan": _record("END", 9, 2.0, rest="utime=nan stime=0.1 "),
    "utime inf": _record("END", 9, 2.0, rest="utime=inf stime=0.1 "),
    "cutime nan": _record("END", 9, 2.0, rest="cutime=nan cstime=0.1 "),
    "finite, past the clock": _record("END", 9, 2.0, rest="utime=1e303 stime=0.1 "),
    "ts nan": _record("START", 9, "nan"),
    "ts inf": _record("START", 9, "inf"),
    "ts past the clock": _record("START", 9, "1e300"),
    "a pid past 64 bits": _record("START", 10**25, 1.0),
    "a counter past 64 bits": _record("END", 9, 2.0, rest=f"inblock={10**25} "),
    "no fields": "START pid=\n",
    "a counter that is no number": _record("END", 9, 2.0, rest="utime=0.5 maxrss_kb=nan "),
    "a stamp that is no number": _record("START", 9, "1.2.3"),
}


@pytest.mark.parametrize("shards", [1, 3])
def test_a_malformed_line_is_dropped_and_counted_once(tmp_path, monkeypatch, shards):
    if shards > 1:
        monkeypatch.setattr(tracer, "PARALLEL_PARSE_MIN_BYTES", 1)
        monkeypatch.setattr(tracer, "parse_workers", lambda *_a, **_k: shards, raising=False)
    clean = _report(tmp_path, "".join(WHOLE))
    assert "unreadable" not in clean, "a whole log says nothing"
    for name, bad in BAD_LINES.items() if shards == 1 else ():
        report = _report(tmp_path, "".join([*WHOLE[:3], bad, *WHOLE[3:]]))
        assert report["unreadable"]["trace_lines"] == 1, name
        assert _without(report) == clean, name
    report = _report(tmp_path, "".join([*WHOLE[:3], *BAD_LINES.values(), *WHOLE[3:]]))
    assert report["unreadable"]["trace_lines"] == len(BAD_LINES) and _without(report) == clean
    assert f"{len(BAD_LINES)} process records" in tracer._format_text(report)


def test_a_usage_that_is_no_number_leaves_the_command_and_no_cpu():
    """What it used is unmeasured, never the part of it that parsed."""
    text = "".join(WHOLE) + _record("START", 9, 5.0) + _record("END", 9, 6.0, rest="utime=0.5 maxrss_kb=x stime=0.1 ")
    [end] = [event for event in tracer.parse_trace_log(text) if event["event"] == "END" and event["pid"] == 9]
    assert end["cmd"] == "/usr/bin/cc x.c" and "cpu_us" not in end


def test_the_jobserver_readers_drop_the_same_lines(tmp_path):
    """UX-1859's own pass over the log runs before the report is written, so a line it raises on loses the report."""
    log = tmp_path / "trace.log"
    escape = "START pid={} ppid=1 ts=1.000000000 element=a.bst inv=s1 jsauth=8,9 argv=whole cmd=make -j4\n"
    log.write_text(escape.format(20))
    clean = tracer.read_jobserver_escapes(str(log))
    assert clean is not None, "an auth was read"
    for name, bad in BAD_LINES.items():
        log.write_text(escape.format(20) + bad.replace("cmd=", "jsauth=8,9 cmd="))
        assert tracer.read_jobserver_escapes(str(log)) == clean, name
        tracer.read_jobserver_tool_pids(str(log))
    log.write_text("START pid=7 ppid=1 ts=1.0 element=b.bst inv=s7 argv=whole cmd=ma" + escape.format(20))
    assert tracer.read_jobserver_escapes(str(log)) == clean, "a record run on from a cut one is read"


def test_each_shard_count_adds_to_the_whole_one(tmp_path):
    raw = tmp_path / "trace.log"
    spliced = _record("START", 6, 8.0)[:40] + _record("START", 7, 8.5)
    raw.write_text("".join([*WHOLE, spliced, *BAD_LINES.values(), _record("START", 5, 9.0)[:30]]))
    for shards in (1, 2, 5):
        counts = [tracer.shard_records(str(raw), shard, shards)[2]["unreadable"] for shard in range(shards)]
        assert sum(counts) == len(BAD_LINES) + 2, (shards, counts)


def test_a_log_whose_only_record_is_cut_is_a_report_of_none(tmp_path):
    report = _report(tmp_path, _record("START", 2, 1.0)[:40])
    assert report["process_count"] == 0 and report["unreadable"]["trace_lines"] == 1
    with pytest.raises(tracer.EmptyTraceError):
        _report(tmp_path, '{"a": 1}')


def _used(opens):
    """The elements an unused-dependency verdict is given for, when `a.bst` and `b.bst` each opened nothing of `dep.bst`."""
    verdict = tracer.compute_declared_vs_used(
        opens, {"a.bst": ["dep.bst"], "b.bst": ["dep.bst"]}, {"dep.bst": DEP}, element_kinds={}
    )
    return {row["element"] for row in verdict["unused_candidates"]}, {
        row["element"] for row in verdict["uncovered_elements"]
    }


def _read(log):
    reader = tracer.read_opens(iter(log.splitlines(keepends=True)))
    cuts = reader.cut_blocks
    return cuts, reader.finish()


def test_a_command_that_names_a_record_is_that_command(tmp_path):
    """A grep over bga's own log is one process, whichever writer said so."""
    for words in ("/bin/echo ", "grep '", 'sh -c "echo ', "echo x\\\\ "):
        for source in ("argv=whole ", "src=spine "):
            line = _record("START", 4, 1.0, "e.bst", source).replace(
                "/usr/bin/cc x.c\n", words + _record("END", 7, 3.0)
            )
            events = list(tracer.stream_trace_events(iter([line])))
            assert [(e["pid"], e["element"]) for e in events] == [(4, "e.bst")], line
            assert _used(_read(line + "".join(WHOLE))[1])[0] == set(), "and no set beside it is trusted"


def test_a_sandbox_with_no_row_withholds_every_set(tmp_path):
    """Its opens keep the raw label, which may be another element's name."""
    whole = json.dumps({"invocation_id": "s2", "element": "a.bst"}) + "\n"
    said = []
    real = tracer.OpensReader.finish

    def finish(reader, *args):
        said.append(reader.unnamed_cuts)
        return real(reader, *args)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tracer.OpensReader, "finish", finish)
        _report(tmp_path, "".join(WHOLE), whole)
        _report(tmp_path, "".join(WHOLE), whole + whole[:20])
        (tmp_path / "invocations.jsonl").unlink()
        tracer.load_and_summarize(str(tmp_path / "trace.log"), invocation_log_path=str(tmp_path / "invocations.jsonl"))
        tracer.load_and_summarize(str(tmp_path / "trace.log"))
    assert said == [0, 1, 1, 0], "whole, torn, asked for and lost, never asked for"


def test_a_block_the_log_ends_inside_withholds_every_set():
    """A disk that stays full refuses every later block whole, so the cut one is all that shows."""
    block = _opens(["/a3", "/a4"])
    for at in (block.index("unique"), len(block) - 2, len(block) - 4, block.index("/a3")):
        assert _used(_read("".join(WHOLE) + block[:at])[1]) == (set(), {"a.bst", "b.bst"}), block[:at]
    after = _record("START", 7, 5.0, "c.bst")
    assert _used(_read("".join(WHOLE) + block[:-2] + after)[1]) == ({"b.bst"}, {"a.bst"}), "a kill cut that one alone"


def test_a_whole_log_withholds_nothing():
    cuts, opens = _read("".join(WHOLE))
    assert cuts == 0 and _used(opens) == ({"a.bst", "b.bst"}, set())


def test_no_cut_of_a_block_yields_a_partial_path_or_a_whole_set():
    """Every cut of `a.bst`'s last block, at the log's end and with each kind of append run on from it."""
    before = "".join(WHOLE)
    block = _opens(["/usr/include/errno.h", "/usr/include/stdio.h"])
    whole = {"/a1", "/a2", "/usr/include/errno.h", "/usr/include/stdio.h"}
    nexts = ["", _record("START", 7, 5.0, "c.bst"), _record("END", 7, 5.0, "c.bst"), _opens(["/c1", "/c2"], "c.bst", 7)]
    for at in range(1, len(block)):
        for after in nexts:
            cuts, opens = _read(before + block[:at] + after)
            where = (block[:at][-30:], after[:12])
            assert set(opens["a.bst"]["paths"]) <= whole, where
            if at >= len("OPENS "):
                assert cuts == 1, where
                assert "a.bst" in _used(opens)[1], where
            if after.startswith("OPENS"):
                assert set(opens["c.bst"]["paths"]) == {"/c1", "/c2"}, where


def test_two_cuts_in_a_row_leave_no_set_read_as_whole():
    """Every cut of `a.bst`'s last block, then every cut of `b.bst`'s, then a whole record or the log's end."""
    before, first, second = "".join(WHOLE), _opens(["/a3", "/a4"]), _opens(["/b3", "/b4"], "b.bst", 3)
    for at in range(len("OPENS "), len(first)):
        for then in range(1, len(second)):
            for after in ("", _record("START", 7, 5.0, "c.bst")):
                _, opens = _read(before + first[:at] + second[:then] + after)
                where = (first[:at][-20:], second[:then][-20:], after[:5])
                assert _used(opens) == (set(), {"a.bst", "b.bst"}), where
                assert set(opens["a.bst"]["paths"]) <= {"/a1", "/a2", "/a3", "/a4"}, where
                assert set(opens["b.bst"]["paths"]) <= {"/b1", "/b2", "/b3", "/b4"}, where


def test_two_cut_blocks_of_one_element_are_two_and_an_export_may_carry_them(tmp_path):
    cut = _opens(["/a3", "/a4"])[:-2] + _opens(["/a5", "/a6"], pid=3)[:-2]
    report = _report(tmp_path, "".join(WHOLE) + cut)
    assert report["opens_captured"]["a.bst"]["cut"] == 2 and "cut" not in report["opens_captured"]["b.bst"]
    report["lost_records"] = ["argv.jsonl"]
    said = [str(gap) for gap in disclosure.gaps("plane2.json", "plane2/v3", [report])]
    assert not [gap for gap in said if "lost" in gap or "unreadable" in gap or "cut" in gap], said


def test_analyze_says_what_the_capture_left_out(tmp_path, capsys):
    report = _report(tmp_path, "".join([*WHOLE, *BAD_LINES.values()]))
    lines = plane2.shortfall(report | {"lost_records": ["argv.jsonl"]})
    assert f"{len(BAD_LINES)} process records" in lines[0] and "argv.jsonl" in lines[1]
    assert plane2.shortfall(_report(tmp_path, "".join(WHOLE))) == []
    assert plane2.coverage_additions(report)["unreadable"]["trace_lines"] == len(BAD_LINES)
    (tmp_path / "plane2.json").write_text(json.dumps(report).replace("a.bst", "base.bst"))
    assert cli.main(["analyze", GOLDEN, "--plane2", str(tmp_path / "plane2.json"), "--format", "json"]) == 0
    out, err = capsys.readouterr()
    assert lines[0] in err and json.loads(out)["plane2_coverage"]["unreadable"]["trace_lines"] == len(BAD_LINES)


def test_a_cut_header_marks_the_element_it_names_or_every_one():
    head = _opens([], "b.bst", 3, unique=2)
    _, opens = _read("".join(WHOLE) + head[: head.index("inv=") + 5] + _record("START", 7, 5.0))
    assert _used(opens) == (set(), {"a.bst", "b.bst"}), "without its sandbox a junctioned element has another name"
    named, opens = _read("".join(WHOLE) + head[: head.index("unique")] + _record("END", 7, 5.0))
    assert named == 1 and _used(opens) == ({"a.bst"}, {"b.bst"})
    _, opens = _read("".join(WHOLE) + head[: head.index("bst") + 1] + _record("START", 7, 5.0))
    assert _used(opens) == (set(), {"a.bst", "b.bst"}), "a name cut short is nobody's: any set may be short"


def test_a_cut_start_or_end_withholds_every_set():
    """The disk was full there: a block written meanwhile left nothing, and its element reads whole."""
    cut = _record("END", 7, 5.0)[:30]
    for after in ("", _record("START", 8, 6.0), _opens(["/a3"])):
        assert _used(_read("".join(WHOLE) + cut + after)[1]) == (set(), {"a.bst", "b.bst"}), after


def test_a_path_with_a_newline_is_not_a_cut_block():
    assert _read("".join(WHOLE) + _opens(["/x\nfile"], unique=2))[0] == 0


def test_a_record_run_on_from_a_cut_one_is_read_as_its_own(tmp_path):
    """UX-1610: the cut record is dropped and counted; the append after it is whole."""
    cut = _record("START", 4, 1.0, "e.bst")
    after = _record("START", 5, 2.0, "f.bst")
    for at in range(1, len(cut) - 1):
        (tmp_path / "t.log").write_text(cut[:at] + after, encoding="utf-8")
        with open(tmp_path / "t.log", encoding="utf-8") as handle:
            events = list(tracer.stream_trace_events(handle))
        if cut[:at].endswith("cc "):  # as argv reads: kept, and no set is trusted beside it
            assert [e["pid"] for e in events] == [4] and _read(cut[:at] + after + "".join(WHOLE))[1]["a.bst"][
                "unnamed_cuts"
            ]
            continue
        assert [(e["pid"], e["element"], e["cmd"]) for e in events] == [(5, "f.bst", "/usr/bin/cc x.c")], cut[:at]
        store, _, counts, parsed = tracer.shard_records(str(tmp_path / "t.log"))
        assert parsed == 1 and counts["unreadable"] == 1, cut[:at]
    (tmp_path / "t.log").write_text("/usr/inc" + after, encoding="utf-8")
    assert tracer.shard_records(str(tmp_path / "t.log"))[3] == 1, "a record run on from a cut path"
    (tmp_path / "t.log").write_text(cut[:-3] + _record("END", 6, 1.5, "g.bst")[:-3] * 2 + after, encoding="utf-8")
    _, _, counts, parsed = tracer.shard_records(str(tmp_path / "t.log"))
    assert (parsed, counts["unreadable"]) == (1, 3), "three cut in a row, and the whole one after them"


def test_a_random_tear_never_raises_and_never_passes_unsaid(tmp_path):
    """Any writes cut short, each at a random byte, the appends after them whole."""
    for seed in range(200):
        rnd = random.Random(seed)
        torn = [rnd.randrange(1, len(write)) if rnd.random() < 0.4 else len(write) for write in WHOLE]
        report = _report(tmp_path, "".join(write[:at] for write, at in zip(WHOLE, torn)))
        said = report.get("unreadable", {})
        cut = sum(at < len(write) for write, at in zip(WHOLE, torn))
        assert bool(sum(said.values())) == bool(cut) and sum(said.values()) <= cut, (
            seed,
            torn,
        )  # two on one line are one
        assert set(report["by_element"]) <= {"a.bst", "b.bst"}, seed
