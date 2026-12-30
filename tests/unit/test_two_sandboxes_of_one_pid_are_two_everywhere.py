"""UX-3200: sandboxes that had one shim pid, one after another, read as they would with a pid each, in every block.

The oracle is the same capture with a pid per sandbox. The trace is the hook's, all under one `build-root`.
"""

import json
import re

import pytest

from bga import disclosure
from tests.unit import test_overlapping_sandboxes_resolve_by_their_commands as overlap
from tools import bst_native_build_tracer as tracer
from tools.native_trace.bwrap_shim import commands_digest

ELEMENTS = ("a.bst", "b.bst", "c.bst")
ROOT = "buildstream-build"
BEHIND = 1.7e9  # the hook's clock is the wall's less this


def _commands(element):
    return [f"./configure --with={element}", f"make {element}"]


def _plane1(tmp_path, elements):
    logs, lines = tmp_path / "logs", []
    for n, element in enumerate(elements):
        rel = f"proj/{element[0]}/0000abcd-build.20261128-100000.log"
        (logs / rel).parent.mkdir(parents=True)
        (logs / rel).write_text(overlap._element_log(element, _commands(element)))
        lines.append(overlap.WRAPPED.format(n=n, element=element, message=rel))
        lines.append(overlap.WRAPPED.format(n=n, element=element, message="Running commands"))
    for element in elements:
        lines.append(f"[wrapper][2026-11-28 10:02:00,000] INFO: [00:02:00][0000abcd][build:{element}] SUCCESS x.log")
    (tmp_path / "build.log").write_text("\n".join(lines) + "\n")
    return str(tmp_path / "build.log"), str(logs)


def _sandbox(n, inv, tag, began):
    """One sandbox's lines, at their instants: a shell, `n + 1` compilers, and a block of opens after each START."""
    out = []

    def run(pid, ppid, start, end, cmd, cpu, paths):
        head = f"pid={pid} ppid={ppid} ts={{:.6f}} element={tag} inv={inv} rss_kb={{}} argv=whole"
        opens = f"OPENS pid={pid} element={tag} inv={inv} unique={len(paths)} dropped={n} part=0"
        out.append((start, "START " + head.format(start, 0).replace(" rss_kb=0", "") + f" cmd={cmd}"))
        out.append((start, "\n".join([opens, *paths])))
        last = head.format(end, 1000 * (n + 1)).replace(" rss_kb", f" utime={cpu:.6f} stime=0.000000 rss_kb")
        out.append((end, f"END {last} cmd={cmd}"))

    run(2, 1, began, began + 8.0, "/bin/sh -c build", 0.01, [f"/usr/lib/own{n}.so", "/usr/lib/libc.so"])
    run(3, 2, began + 0.1, began + 7.0, f"make -j{n + 2}", 0.01, [f"/usr/include/make{n}.h"])
    for k in range(n + 1):
        at = began + 1 + k
        run(4 + k, 3, at, at + 0.5 + n / 10, f"/usr/bin/cc1 u{k}.c", 0.2 * (n + 1), [f"/usr/include/u{n}{k}.h"])
    return out


def _capture(tmp_path, count, shared, change=lambda n, row: row, tags=None):
    """`count` sandboxes 20 s apart, all with shim pid 7 when `shared`, else with 7, 8, 9: `(trace, keywords)`."""
    tmp_path.mkdir()
    elements = ELEMENTS[:count]
    plane1, logs = _plane1(tmp_path, elements)
    origin = tracer.build_spans_from_wrapped_log(plane1)[0]["start"]
    trace, rows, samples = [], [], []
    for n, element in enumerate(elements):
        inv, tag, wall = 7 if shared else 7 + n, (tags or {}).get(element, ROOT), origin + 10 + 20 * n
        began = wall - BEHIND
        trace += _sandbox(n, inv, tag, began + 0.2)
        row = {"invocation_id": inv, "started_at": wall, "started_monotonic": began, "dir_tag": tag, "view": f"/v{n}"}
        rows.append(change(n, {**row, "commands_digest": commands_digest(overlap._argv(_commands(element)))}))
        for tick in range(4):  # the first tick was stamped 10 ms before the row was written
            cpu = {"pid": inv, "root": inv, "element": tag, "cpu_us": tick * (n + 1) * 1_000_000, "reaped_us": 0}
            samples.append({"t": round(began - 0.01, 3) + 2 * tick, **cpu})
        fuse = {"daemon_pid": 90 + n, "start": n, "daemon": "buildbox-fuse", "view": f"/v{n}", "cpu_us": 1000 * (n + 1)}
        samples.append({**fuse, "unread_us": 0})
    samples.append(
        {"daemon_pid": 80, "start": 1, "daemon": "buildbox-casd", "view": "", "cpu_us": 5000, "unread_us": 0}
    )
    samples.append({"daemon_reads": 9, "mean_gap_us": 1, "longest_gap_us": 1, "longest_find_gap_us": 1})
    samples[-1]["read_faults"] = 0
    paths = {name: str(tmp_path / name) for name in ("trace.log", "inv.jsonl", "cpu.jsonl")}
    with open(paths["trace.log"], "w") as out:
        out.writelines(text + "\n" for _at, text in sorted(trace, key=lambda line: line[0]))
    for name, entries in (("inv.jsonl", rows), ("cpu.jsonl", samples)):
        with open(paths[name], "w") as out:
            out.writelines(json.dumps(entry) + "\n" for entry in entries)
    named = {"invocation_log_path": paths["inv.jsonl"], "plane1_log_path": plane1, "element_logs_dir": logs}
    return paths["trace.log"], {**named, "cpu_samples_path": paths["cpu.jsonl"]}


def _with_ids_apart(report):
    """The report with each `7.N` spelled as the pid that sandbox has in the capture whose pids are apart."""
    return json.loads(re.sub(r'"7\.(\d)"', lambda m: f'"{6 + int(m[1])}"', json.dumps(report)))


def _both(tmp_path, count, **kwargs):
    made = [_capture(tmp_path / str(shared), count, shared, **kwargs) for shared in (True, False)]
    return [tracer.load_and_summarize(trace, **named) for trace, named in made]


@pytest.mark.parametrize("shards", (1, 3))
@pytest.mark.parametrize("count", (2, 3))
def test_every_block_reads_as_with_a_pid_each(tmp_path, monkeypatch, count, shards):
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: shards)
    shared, apart = _both(tmp_path, count)
    names = set(ELEMENTS[:count])
    assert set(apart["by_element"]) == names, "the oracle must name them all"
    assert set(apart["opens_captured"]) == set(apart["cpu_time"]["per_element"]) == names
    assert set(apart["cpu_time"]["sandbox_daemons"]["per_element"]) == names
    assert set(apart["cpu_time"]["per_element_series"]) == names
    assert _with_ids_apart(shared) == apart


def _nameless(n, row):
    return {**row, "commands_digest": None}


@pytest.mark.parametrize("phase", ("parsed", "result"))
def test_a_worker_that_fails_is_redone_with_the_same_ids(tmp_path, monkeypatch, phase):
    trace, named = _capture(tmp_path / "x", 3, True)
    whole = tracer.load_and_summarize(trace, **named)
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: 3)
    monkeypatch.setattr(tracer._Workers, phase, staticmethod(lambda started: None))
    assert tracer.load_and_summarize(trace, **named) == whole


def test_rows_with_no_usable_id_are_no_shared_pid(tmp_path):
    rows = [{"invocation_id": None, "started_monotonic": at} for at in (1.0, 2.0)] + [{"started_monotonic": 3.0}]
    assert tracer.split_shared_pids(rows) == (rows, {})


def test_a_sandbox_nothing_names_is_its_tags_where_that_is_an_element(tmp_path):
    shared, _apart = _both(tmp_path, 3, change=_nameless, tags={el: el for el in ELEMENTS})
    assert shared["by_element"] == {"a.bst": 3, "b.bst": 4, "c.bst": 5}


def test_a_sandbox_nothing_names_takes_no_other_ones_name(tmp_path):
    shared, _apart = _both(tmp_path, 3, change=lambda n, row: _nameless(n, row) if n == 1 else row)
    assert shared["by_element"] == {"a.bst": 3, "unknown": 4, "c.bst": 5}
    correlation = shared["invocation_correlation"]
    assert (correlation["resolved"], correlation["unmatched"]) == ({"7.1": "a.bst", "7.3": "c.bst"}, ["7.2"])


def test_a_reused_pid_its_start_alone_would_name_is_not_named(tmp_path):
    """b.bst's span is cut to hold nothing, so an instant would name the nameless sandbox a.bst: a queue moves both."""
    trace, named = _capture(tmp_path / "x", 2, True, change=lambda n, row: _nameless(n, row) if n == 1 else row)
    text = open(named["plane1_log_path"]).read()
    with open(named["plane1_log_path"], "w") as out:
        out.write(re.sub(r"10:02:00(?=.*b\.bst)", "10:00:05", text))
    assert tracer.load_and_summarize(trace, **named)["by_element"] == {"a.bst": 3, "unknown": 4}


@pytest.mark.parametrize("bare", (0, 1, 2))
def test_a_pid_with_a_row_that_has_no_clock_is_told_apart_by_nothing(tmp_path, bare):
    def drop(n, row):
        return {key: value for key, value in row.items() if n != bare or key != "started_monotonic"}

    shared, _apart = _both(tmp_path, 3, change=drop)
    assert shared["by_element"] == {"unknown": 12}


def test_a_record_older_than_every_row_of_its_pid_keeps_the_pid(tmp_path):
    windows = {"7": [10.0, 20.0]}
    at = [tracer.own_sandbox(windows, "7", ts) for ts in (9.9, 10.0, 19.9, 20.0, 99.0)]
    assert at == ["7", "7.1", "7.1", "7.2", "7.2"]
    assert [tracer.own_sandbox(windows, inv, 15.0) for inv in ("8", None)] == ["8", None]


def test_a_row_whose_pid_is_spelled_as_a_told_apart_one_costs_no_report(tmp_path):
    trace, named = _capture(tmp_path / "x", 2, True)
    with open(named["invocation_log_path"], "a") as out:
        out.write(json.dumps({"invocation_id": "7.9", "dir_tag": "a.bst"}) + "\n")
    assert tracer.load_and_summarize(trace, **named)["by_element"] == {"a.bst": 3, "b.bst": 4}


def test_the_jobservers_reads_name_each_sandbox(tmp_path):
    """The pool's reads count two invocations of the one name, and keep the raw bytes of a name (UX-1600)."""
    trace, named = _capture(tmp_path / "x", 2, True)
    text = open(trace, "rb").read().replace(ROOT.encode(), b"caf\xe9.bst")
    open(trace, "wb").write(text)
    reads = tracer.JobserverReads()
    tracer.load_and_summarize(trace, **named, jobserver_reads=reads)
    assert reads.invocations == {"caf\udce9.bst": {"7.1", "7.2"}}


def test_no_shared_pid_asks_no_reader_for_windows(tmp_path, monkeypatch):
    trace, named = _capture(tmp_path / "x", 3, False)
    asked, real = [], tracer.shard_records
    monkeypatch.setattr(tracer, "shard_records", lambda *a, **k: asked.append(k) or real(*a, **k))
    tracer.load_and_summarize(trace, **named)
    assert asked == [{"join": True}]


def test_the_disclosure_policy_places_both_ids(tmp_path):
    shared, _apart = _both(tmp_path, 3, change=lambda n, row: _nameless(n, row) if n == 1 else row)
    member = "plane2.json"
    said = [{"invocation_correlation": shared["invocation_correlation"]}]
    assert disclosure.gaps(member, disclosure.layout_members()[member], said) == []
