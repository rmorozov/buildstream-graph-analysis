"""UX-1399: two sandboxes under one build root, building at once, resolve by their commands.

The shim digests the commands in bwrap's argv; the tracer digests each element's
`Running commands` block in the build log Plane 1's BUILD START line names.
A digest resolves only the one candidate whose BUILD span holds the sandbox, and only
when every other element whose span holds it is settled: its logs complete, inside the log root.
"""

import json
import math
import os
import random
import shlex
import subprocess
import sys
import threading

from bga import disclosure
from tools.bst_native_build_tracer import (
    _format_sandbox_attribution,
    build_spans_from_wrapped_log,
    correlate_invocations,
    element_command_digests,
    load_and_summarize,
    log_command_digests,
    read_build_log,
    write_bwrap_shim,
)
from tools.native_trace.bwrap_shim import commands_digest, record_invocation

COMMANDS = {
    "a.bst": ["./configure --prefix=/usr", "if true; then\n  make 'CFLAGS=-O2'\nfi"],
    "b.bst": ["meson setup _build", "if true; then\n  ninja -C _build 'install'\nfi"],
}
SAME = {"a.bst": ["make -j1"], "b.bst": ["make -j1"]}
WRAPPED = "[wrapper][2026-11-28 10:00:0{n},000] INFO: [--:--:--][0000abcd][build:{element}] START   {message}"


def _argv(commands):
    """A bwrap argv as BuildStream's batch writes it: one `(set -ex; ...)` item per command."""
    script = "".join(
        f"(set -ex; sh -c -e {shlex.quote(cmd + chr(10))}) || "
        f"(echo Command {shlex.quote(repr(cmd))} failed with exitcode $? >&2 ; exit 1)\n"
        for cmd in commands
    )
    return ["--dir", "/buildstream-build", "--chdir", "/buildstream-build", "sh", "-c", "-e", script]


def _element_log(element, commands):
    block = "\n".join("    " + line for cmd in commands for line in cmd.splitlines())
    return (
        f"[--:--:--] START   [0000abcd] {element}: Build\n"
        f"[--:--:--] START   {element}: Running commands\n\n{block}\n    \n"
        f"+ sh -c -e {commands[0]}\n"
        f"[00:00:05] SUCCESS {element}: Running commands\n"
        f"[00:00:06] SUCCESS [0000abcd] {element}: Build\n"
    )


def _correlate(invocations, spans, durations, logs):
    return correlate_invocations(
        invocations, spans, durations=durations, command_digests=logs.digests, settled=logs.settled
    )


def _capture(tmp_path, commands_of=COMMANDS, missing=(), cut=None):
    """Plane 1's wrapped log with two overlapping BUILD spans, and the elements' build logs."""
    logs = tmp_path / "logs"
    plane1 = ["[wrapper][2026-11-28 09:59:59,000] INFO: [--:--:--][0000abcd][fetch:b.bst] START   proj/b/f.log"]
    for n, (element, commands) in enumerate(commands_of.items()):
        rel = f"proj/{element[0]}/0000abcd-build.20261128-100000.log"
        (logs / rel).parent.mkdir(parents=True)
        if element not in missing:
            text = _element_log(element, commands)
            (logs / rel).write_text((cut or {}).get(element, lambda t: t)(text))
        plane1.append(WRAPPED.format(n=n, element=element, message=rel))
        plane1.append(WRAPPED.format(n=n, element=element, message="Running commands"))
    plane1 += [
        "[wrapper][2026-11-28 10:01:00,000] INFO: [00:01:00][0000abcd][build:a.bst] SUCCESS proj/a/x.log",
        "[wrapper][2026-11-28 10:01:01,000] INFO: [00:01:00][0000abcd][build:b.bst] SUCCESS proj/b/x.log",
    ]
    log = tmp_path / "build.log"
    log.write_text("\n".join(plane1) + "\n")
    spans = build_spans_from_wrapped_log(str(log))
    origin = spans[0]["start"]
    invocations = [
        {"invocation_id": i, "started_at": origin + 10.0 + i, "dir_tag": "buildstream-build"} for i in (1, 2)
    ]
    invocations[0]["commands_digest"] = commands_digest(_argv(commands_of["a.bst"]))
    invocations[1]["commands_digest"] = commands_digest(_argv(commands_of["b.bst"]))
    return str(log), str(logs), spans, invocations


def test_two_overlapping_sandboxes_under_one_build_root_resolve_to_their_elements(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    durations = {"1": 5.0, "2": 5.0}
    timing_only = correlate_invocations(invocations, spans, durations=durations)
    assert timing_only["ambiguous"] == ["1", "2"], "the fixture must defeat timing, or it proves nothing"

    read = element_command_digests(log, logs)
    assert (read.missing, read.without) == (set(), set()), "neither a fetch log nor a `Running commands` START is one"
    assert read.settled == {"a.bst", "b.bst"}
    result = _correlate(invocations, spans, durations, read)
    assert result["resolved"] == {"1": "a.bst", "2": "b.bst"}
    assert (result["by_commands"], result["by_commands_and_timing"], result["by_timing"]) == (2, 0, 0)


def test_the_shims_digest_of_a_batched_argv_equals_the_tracers_digest_of_the_log_block(tmp_path):
    path = tmp_path / "a.log"
    path.write_text(_element_log("a.bst", COMMANDS["a.bst"]))
    assert log_command_digests(str(path)) == [commands_digest(_argv(COMMANDS["a.bst"]))]
    assert commands_digest(_argv(COMMANDS["a.bst"])) != commands_digest(_argv(COMMANDS["b.bst"]))


def test_an_integration_batch_of_sh_e_c_items_digests_like_its_log_block(tmp_path):
    commands = ["ldconfig", 'mkdir -p "/usr/lib/locale"\nlocaledef -i en_US -f UTF-8 en_US.UTF-8']
    script = "".join(f"(set -ex; sh -e -c {shlex.quote(cmd)}) || (exit 1)\n" for cmd in commands)
    path = tmp_path / "i.log"
    path.write_text(_element_log("i.bst", commands))
    assert log_command_digests(str(path)) == [commands_digest(["--dir", "/b", "sh", "-c", "-e", script])]


def test_an_unbatched_script_is_its_own_command_and_a_bare_c_flag_is_none(tmp_path):
    path = tmp_path / "u.log"
    path.write_text(_element_log("u.bst", ["make install"]))
    assert log_command_digests(str(path)) == [commands_digest(["--dir", "/b", "sh", "-c", "make install"])]
    assert commands_digest(["--dir", "/b", "sh", "-e", "-c"]) is None


def test_a_quoted_argument_of_a_plain_batch_item_survives_the_digest():
    def item(text):
        return ["sh", "-c", "-e", f"(set -ex; {text}) || (exit 1)\n"]

    assert commands_digest(item("make 'a b'")) != commands_digest(item("make a b"))


def test_a_digest_two_elements_share_is_broken_by_timing(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    shared = {invocations[0]["commands_digest"]: ["a.bst", "b.bst"]}
    durations = {"1": 5.0}
    spans[1]["start"] = spans[0]["end"] - 1.0  # b.bst starts after sandbox 1 ends
    result = correlate_invocations(invocations[:1], spans, durations=durations, command_digests=shared)
    assert result["resolved"] == {"1": "a.bst"}
    assert result["by_commands_and_timing"] == 1


def test_an_absent_digest_falls_back_to_timing_and_the_line_counts_each_mechanism(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    del invocations[1]["commands_digest"]
    lone = dict(invocations[1], invocation_id=3, started_at=spans[1]["end"] - 1.0)
    spans[0]["end"] = spans[1]["end"] - 2.0
    result = correlate_invocations(
        [invocations[0], lone],
        spans,
        durations={"1": 5.0, "3": 0.5},
        command_digests=element_command_digests(log, logs).digests,
        settled=element_command_digests(log, logs).settled,
    )
    assert result["resolved"] == {"1": "a.bst", "3": "b.bst"}
    assert (result["by_commands"], result["by_timing"]) == (1, 1)


def test_the_coverage_line_names_each_count_in_its_place():
    correlation = {
        "resolved": {"1": "a.bst", "2": "b.bst", "3": "c.bst", "4": "d.bst", "5": "e.bst", "6": "f.bst"},
        "ambiguous": ["7", "8"],
        "unmatched": ["9", "10", "11"],
        "by_commands": 3,
        "by_commands_and_timing": 2,
        "by_timing": 1,
        "element_logs_missing": 4,
        "element_logs_without_commands": 5,
        "element_logs_unended": 8,
        "element_logs_no_sandbox": 7,
    }
    assert _format_sandbox_attribution(correlation) == [
        "Sandboxes attributed: 6 of 11 - 3 by their commands, 2 by commands then timing, 1 by timing alone; "
        "2 ambiguous, 3 unmatched; 4 element build log(s) missing or unreadable, "
        "5 without a complete Running commands block, 8 ending before their Build line, 7 complete with no sandbox"
    ]


def test_a_shared_digest_whose_holding_element_has_no_log_is_ambiguous_not_the_other(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path, SAME, missing=("b.bst",))
    spans[0]["end"] = spans[0]["start"] + 5.0  # only b.bst's span holds sandbox 2
    read = element_command_digests(log, logs)
    assert (list(read.digests.values()), read.missing, read.without) == ([["a.bst"]], {"b.bst"}, set())
    result = _correlate(invocations[1:], spans, {"2": 5.0}, read)
    assert result["ambiguous"] == ["2"]
    assert result["resolved"] == {}


def _no_block(text):
    return text.split("[--:--:--] START   a.bst: Running commands")[0]


def _cut_mid_line(text):
    return text[: text.index("make -j1") + len("make -")]


def test_an_overlapping_sibling_without_a_complete_block_makes_a_shared_digest_ambiguous(tmp_path):
    for shape in (_no_block, _cut_mid_line):
        root = tmp_path / shape.__name__
        root.mkdir()
        log, logs, spans, invocations = _capture(root, SAME, cut={"a.bst": shape})
        read = element_command_digests(log, logs)
        assert (list(read.digests.values()), read.missing, read.without) == ([["b.bst"]], set(), {"a.bst"})
        result = _correlate(invocations[:1], spans, {"1": 5.0}, read)
        assert (result["resolved"], result["ambiguous"], result["by_commands"]) == ({}, ["1"], 0), shape.__name__


NO_BLOCK = "[--:--:--] START   [0000abcd] a.bst: Build\n[00:00:01] SUCCESS [0000abcd] a.bst: Build\n"


def test_a_complete_log_with_no_block_ran_no_sandbox_and_does_not_hold_one(tmp_path):
    shapes = (
        ("complete", NO_BLOCK, {"2": "b.bst"}),
        ("failed", NO_BLOCK.replace("SUCCESS", "FAILURE"), {"2": "b.bst"}),
        ("unended", NO_BLOCK.splitlines()[0], {}),
    )
    for shape, ending, held in shapes:
        root = tmp_path / shape
        root.mkdir()
        log, logs, spans, invocations = _capture(root, cut={"a.bst": lambda _text, ending=ending: ending})
        read = element_command_digests(log, logs)
        expected = (set(), {"a.bst"}) if held else ({"a.bst"}, set())
        assert (read.without, read.no_sandbox) == expected, shape
        assert _correlate(invocations[1:], spans, {"2": 5.0}, read)["resolved"] == held, shape


def test_an_element_is_sandbox_free_only_when_every_log_of_it_says_so(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    (tmp_path / "logs" / "free.log").write_text(NO_BLOCK)
    (tmp_path / "logs" / "unended.log").write_text(NO_BLOCK.splitlines()[0])
    with open(log, "a") as handle:  # a second log for each: one no-block, one missing, one unended
        for element, message in (("a.bst", "free.log"), ("x.bst", "free.log"), ("x.bst", "gone.log")):
            handle.write(WRAPPED.format(n=3, element=element, message=message) + "\n")
        for element, message in (("y.bst", "free.log"), ("y.bst", "unended.log")):
            handle.write(WRAPPED.format(n=3, element=element, message=message) + "\n")
        for element, message in (("w.bst", "w-complete.log"), ("w.bst", "w-unended.log")):
            handle.write(WRAPPED.format(n=3, element=element, message=message) + "\n")
    (tmp_path / "logs" / "w-complete.log").write_text(_blocks_log("w.bst", [["echo w1"]]))
    (tmp_path / "logs" / "w-unended.log").write_text(_blocks_log("w.bst", [["echo w2"]], ended=False))
    read = element_command_digests(log, logs)
    assert (read.no_sandbox, read.settled) == (set(), {"a.bst", "b.bst"})


def test_a_block_cut_after_a_terminal_line_still_leaves_the_log_unended(tmp_path):
    path = tmp_path / "x.log"
    path.write_text(NO_BLOCK + "[--:--:--] START   a.bst: Running commands\n\n    make -")
    assert read_build_log(str(path)) == ([], False)


def _blocks_log(element, blocks, ended=True):
    text = f"[--:--:--] START   [0000abcd] {element}: Build\n"
    for commands in blocks:
        body = "\n".join("    " + line for cmd in commands for line in cmd.splitlines())
        text += f"[--:--:--] START   {element}: Running commands\n\n{body}\n+ {commands[0]}\n"
        text += f"[00:00:05] SUCCESS {element}: Running commands\n"
    return text + (f"[00:00:06] SUCCESS [0000abcd] {element}: Build\n" if ended else "")


def test_a_holder_whose_log_ends_after_a_complete_block_may_still_have_run_the_digest(tmp_path):
    configure, make = ["./configure"], ["make -j1"]
    for shape, a_ended, wanted in (("complete", True, {}), ("unended", False, {})):
        root = tmp_path / shape
        root.mkdir()
        a_blocks = [configure, make] if a_ended else [configure]
        cut = {"a.bst": lambda _t, b=a_blocks, e=a_ended: _blocks_log("a.bst", b, e)}
        log, logs, spans, invocations = _capture(root, {"a.bst": configure, "b.bst": make}, cut=cut)
        read = element_command_digests(log, logs)
        assert (read.missing, read.without, read.unended) == (set(), set(), set() if a_ended else {"a.bst"}), shape
        a_make = dict(invocations[1], invocation_id=3)  # a.bst's second sandbox, held by both spans
        assert _correlate([a_make], spans, {"3": 5.0}, read)["resolved"] == wanted, shape
        own = _correlate(invocations[:1], spans, {"1": 5.0}, read)  # a.bst's configure, positively its own
        assert own["resolved"] == {"1": "a.bst"}, shape


def _outside(tmp_path, link_root):
    """Plane 1 naming logs that escape the log root, and one symlink that stays inside it."""
    log, logs, spans, invocations = _capture(tmp_path)
    (tmp_path / "outside.log").write_text(_element_log("z.bst", ["make -j1"]))
    (tmp_path / "logs" / "escape.log").symlink_to(tmp_path / "outside.log")
    (tmp_path / "logs" / "inside.log").symlink_to(
        tmp_path / "logs" / "proj" / "a" / "0000abcd-build.20261128-100000.log"
    )
    (tmp_path / "logs-sibling").mkdir()
    (tmp_path / "logs-sibling" / "x.log").write_text(_element_log("z.bst", ["make -j1"]))
    names = {
        "z1.bst": "../outside.log",
        "z2.bst": str(tmp_path / "outside.log"),
        "z3.bst": "escape.log",
        "z4.bst": "../logs-sibling/x.log",
    }
    with open(log, "a") as handle:
        for element, message in {**names, "i.bst": "inside.log"}.items():
            handle.write(WRAPPED.format(n=3, element=element, message=message) + "\n")
    return element_command_digests(log, str(link_root))


def test_a_log_path_outside_the_log_root_is_unreadable_not_read(tmp_path):
    (tmp_path / "root-link").symlink_to(tmp_path / "logs")
    read = _outside(tmp_path, tmp_path / "root-link")
    assert read.missing == {"z1.bst", "z2.bst", "z3.bst", "z4.bst"}
    assert all(not element.startswith("z") for elements in read.digests.values() for element in elements)
    assert "i.bst" in read.settled, "a symlink that stays inside the root is read"


def test_a_log_that_is_no_regular_file_is_unreadable_not_read(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    fifo = tmp_path / "logs" / "fifo.log"
    os.mkfifo(fifo)
    writer = threading.Thread(target=lambda: fifo.write_text(_element_log("f.bst", ["make -j1"])), daemon=True)
    writer.start()
    with open(log, "a") as handle:
        handle.write(WRAPPED.format(n=3, element="f.bst", message="fifo.log") + "\n")
    try:
        read = element_command_digests(log, logs)
    finally:
        drain = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)  # releases the writer when the FIFO was refused
        writer.join(5)
        os.close(drain)
    assert "f.bst" in read.missing
    assert all("f.bst" not in elements for elements in read.digests.values())


def test_a_unique_digest_outside_every_build_span_is_not_resolved(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    late = dict(invocations[0], started_at=spans[1]["end"] + 100.0)
    result = _correlate([late], spans, {"1": 5.0}, element_command_digests(log, logs))
    assert result["resolved"] == {}
    assert result["ambiguous"] == ["1"]


def test_a_sandbox_that_outlives_its_span_by_its_duration_is_not_resolved(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    tail = dict(invocations[0], started_at=spans[0]["end"] - 2.0)  # ends 3 s after a.bst's span
    result = _correlate([tail], spans, {"1": 5.0}, element_command_digests(log, logs))
    assert (result["resolved"], result["ambiguous"]) == ({}, ["1"])


def test_a_shared_digest_both_spans_hold_or_no_start_is_ambiguous(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    shared = {invocations[0]["commands_digest"]: ["a.bst", "b.bst"]}
    unstarted = {"invocation_id": 4, "commands_digest": invocations[0]["commands_digest"]}
    result = correlate_invocations([invocations[0], unstarted], spans, durations={"1": 5.0}, command_digests=shared)
    assert (result["resolved"], result["ambiguous"], result["unmatched"]) == ({}, ["1", "4"], [])


def test_a_build_log_plane_1_names_twice_is_one_candidate(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    lines = open(log).read().splitlines()
    start_a = next(line for line in lines if "[build:a.bst] START" in line)
    open(log, "a").write(start_a + "\n")
    assert element_command_digests(log, logs).digests[invocations[0]["commands_digest"]] == ["a.bst"]


def test_the_tolerance_admits_the_measured_lead_and_no_more(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    read = element_command_digests(log, logs)
    early = dict(invocations[1], started_at=spans[1]["start"] - 0.46)  # UX-64's widest measured lead
    result = _correlate([early], spans, {"2": 5.0}, read)
    assert result["resolved"] == {"2": "b.bst"}
    ticked = dict(invocations[1], started_at=spans[1]["start"] - 1.46)  # UX-3426: printed a whole tick late as well
    assert _correlate([ticked], spans, {"2": 5.0}, read)["resolved"] == {"2": "b.bst"}
    too_early = dict(invocations[1], started_at=spans[1]["start"] - 1.6)
    result = _correlate([too_early], spans, {"2": 5.0}, read)
    assert (result["resolved"], result["ambiguous"]) == ({}, ["2"])


def _on_the_tick(seed):
    """Twelve sandboxes on four builders, two or three to a digest, logged on `bst`'s 1 s tick and read up to 0.46 s later."""
    draw = random.Random(seed)
    phase, free = draw.random(), [0.0] * 4
    spans, invocations, digests, durations, truth = [], [], {}, {}, {}
    for number in range(12):
        slot = min(range(4), key=free.__getitem__)
        began = free[slot] + draw.uniform(0, 0.3)
        ran, took = began + draw.uniform(0.05, 0.5), draw.choice([0.3, 1, 3, 8])
        free[slot] = ran + took + 0.1
        start, end = (math.ceil(at - phase) + phase + draw.uniform(0, 0.46) for at in (began, free[slot]))
        element, digest, key = f"e{number}.bst", f"d{draw.randrange(5)}", str(number)
        spans.append({"element": element, "start": start, "end": end})
        invocations.append({"invocation_id": key, "started_at": ran, "commands_digest": digest})
        digests.setdefault(digest, []).append(element)
        durations[key], truth[key] = took, element
    return invocations, spans, durations, digests, truth


def test_a_start_line_printed_on_the_tick_never_hands_a_sandbox_to_its_neighbour():
    """UX-3426: at a 1.0 s allowance the true element drops out and one with the same commands is named."""
    named = wrong = 0
    for seed in range(300):
        invocations, spans, durations, digests, truth = _on_the_tick(seed)
        settled = set(truth.values())
        found = correlate_invocations(invocations, spans, durations, digests, settled)["resolved"]
        named += len(found)
        wrong += sum(truth[key] != element for key, element in found.items())
    assert named > 1000
    assert wrong == 0


def test_a_neighbour_with_the_same_commands_a_second_later_is_ambiguous():
    """UX-3426: `a.bst` ends as `b.bst` starts, and either could have run it."""
    spans = [{"element": "a.bst", "start": 10.9, "end": 12.0}, {"element": "b.bst", "start": 12.0, "end": 13.0}]
    ran = {"invocation_id": 1, "started_at": 10.8, "commands_digest": "d"}
    result = correlate_invocations([ran], spans, {"1": 0.9}, {"d": ["a.bst", "b.bst"]}, {"a.bst", "b.bst"})
    assert (result["resolved"], result["ambiguous"]) == ({}, ["1"])


def test_the_shim_records_the_digest_in_its_invocation_row_and_no_null(tmp_path):
    path = tmp_path / "invocations.jsonl"
    digest = commands_digest(_argv(COMMANDS["a.bst"]))
    assert record_invocation(str(path), 7, "buildstream-build", commands_digest=digest)
    assert record_invocation(str(path), 8, "buildstream-build", commands_digest=None)
    first, second = (json.loads(line) for line in path.read_text().splitlines())
    assert first["commands_digest"] == digest
    assert "commands_digest" not in second


def _run_real_shim(tmp_path, rows):
    fake_bwrap = tmp_path / "fake-bwrap"
    fake_bwrap.write_text("#!/bin/sh\nexit 0\n")
    fake_bwrap.chmod(0o755)
    env = dict(
        os.environ,
        BST_TRACE_REAL_BWRAP=str(fake_bwrap),
        BST_TRACE_BIND_SRC=str(tmp_path),
        BST_TRACE_BIND_DST="/tmp/.bst-native-trace",
        BST_TRACE_PRELOAD_SO="/tmp/.bst-native-trace/hook.so",
        BST_TRACE_LOG_DST="/tmp/.bst-native-trace/trace.log",
        BST_TRACE_INVOCATION_LOG=str(rows),
    )
    shim = write_bwrap_shim(str(tmp_path))
    for commands in COMMANDS.values():
        argv = [sys.executable, shim, *_argv(commands)]
        ran = subprocess.run(argv, capture_output=True, text=True, env=env, timeout=120)
        assert ran.returncode == 0, ran.stderr
    return [json.loads(line) for line in rows.read_text().splitlines()]


def test_the_report_resolves_by_the_commands_the_real_shim_recorded(tmp_path):
    log, logs, spans, invocations = _capture(tmp_path)
    (tmp_path / "logs" / "proj" / "d").mkdir()
    (tmp_path / "logs" / "proj" / "d" / "d-build.log").write_text("[--:--:--] START   [0000abcd] d.bst: Build\n")
    (tmp_path / "logs" / "proj" / "e").mkdir()
    (tmp_path / "logs" / "proj" / "e" / "e-build.log").write_text(NO_BLOCK.replace("a.bst", "e.bst"))
    for n in range(3):  # three logs that end after a complete block, without a span
        (tmp_path / "logs" / f"g{n}.log").write_text(_blocks_log(f"g{n}.bst", [[f"echo g{n}"]], ended=False))
    with open(log, "a") as handle:  # c.bst: no log; d.bst, d2.bst: no block, no span; e.bst: no sandbox, holds both
        handle.write(WRAPPED.format(n=2, element="c.bst", message="proj/c/c-build.log") + "\n")
        handle.write(WRAPPED.format(n=2, element="d.bst", message="proj/d/d-build.log") + "\n")
        handle.write(WRAPPED.format(n=2, element="d2.bst", message="proj/d/d-build.log") + "\n")
        handle.write(WRAPPED.format(n=2, element="e.bst", message="proj/e/e-build.log") + "\n")
        for n in range(3):
            handle.write(WRAPPED.format(n=2, element=f"g{n}.bst", message=f"g{n}.log") + "\n")
        handle.write("[wrapper][2026-11-28 10:01:02,000] INFO: [00:01:00][0000abcd][build:e.bst] SUCCESS e\n")
        for element in ("c.bst", "d.bst", "d2.bst", "g0.bst", "g1.bst", "g2.bst"):  # ended before either sandbox
            handle.write(f"[wrapper][2026-11-28 10:00:03,000] INFO: [00:00:01][0000abcd][build:{element}] FAILURE no\n")
    rows = tmp_path / "invocations.jsonl"
    recorded = _run_real_shim(tmp_path, rows)
    assert [row.get("commands_digest") for row in recorded] == [row["commands_digest"] for row in invocations]
    for row, wanted in zip(recorded, invocations):
        row["started_at"] = wanted["started_at"]
    rows.write_text("".join(json.dumps(row) + "\n" for row in recorded))
    raw = tmp_path / "plane2.log"
    raw.write_text(
        "".join(
            f"START pid={n} ppid=1 ts={n}.0 element=buildstream-build inv={row['invocation_id']} cmd=/usr/bin/cc\n"
            f"END pid={n} ppid=1 ts={n}.5 element=buildstream-build inv={row['invocation_id']} exit=0 cmd=/usr/bin/cc\n"
            for n, row in enumerate(recorded, start=10)
        )
    )
    report = load_and_summarize(str(raw), invocation_log_path=str(rows), plane1_log_path=log, element_logs_dir=logs)
    correlation = report["invocation_correlation"]
    assert sorted(correlation["resolved"].values()) == ["a.bst", "b.bst"]
    counts = ("missing", "without_commands", "unended", "no_sandbox")
    assert correlation["by_commands"] == 2
    assert tuple(correlation[f"element_logs_{key}"] for key in counts) == (1, 2, 3, 1)
    # UX-1060: `bga bundle` refuses a plane2.json path its policy does not name.
    member = "plane2.json"
    assert disclosure.gaps(member, disclosure.layout_members()[member], [{"invocation_correlation": correlation}]) == []


def _one_holder(tmp_path, ending, digest):
    """a.bst the only span holding sandbox 1, its log `ending`, the sandbox carrying `digest` (None: absent)."""
    log, logs, spans, invocations = _capture(tmp_path, cut={"a.bst": lambda _text: ending})
    read = element_command_digests(log, logs)
    invocation = dict(invocations[0])
    invocation.pop("commands_digest")
    if digest:
        invocation["commands_digest"] = digest
    return _correlate([invocation], spans[:1], {"1": 5.0}, read), read


def test_a_digest_no_log_records_rules_a_settled_holder_out_of_timing(tmp_path):
    result, read = _one_holder(tmp_path, NO_BLOCK, "f" * 64)
    assert "a.bst" in read.settled and read.no_sandbox == {"a.bst"}
    assert (result["resolved"], result["by_timing"], result["certain"]) == ({}, 0, 0)
    assert (result["unmatched"], result["ambiguous"], result["ruled_out_by_logs"]) == (["1"], [], 1)


def test_an_absent_digest_still_falls_to_timing_whatever_the_holders_log_says(tmp_path):
    result, _read = _one_holder(tmp_path, NO_BLOCK, None)
    assert (result["resolved"], result["by_timing"], result["ruled_out_by_logs"]) == ({"1": "a.bst"}, 1, 0)


def test_a_digest_no_log_records_still_falls_to_timing_among_the_holders_not_settled(tmp_path):
    result, read = _one_holder(tmp_path, NO_BLOCK.splitlines()[0], "f" * 64)
    assert "a.bst" not in read.settled and read.without == {"a.bst"}
    assert (result["resolved"], result["by_timing"], result["ruled_out_by_logs"]) == ({"1": "a.bst"}, 1, 0)


def _saved_report(tmp_path, keys):
    """A fresh report's JSON with its `invocation_correlation` cut to `keys`, as an older head saved it."""
    log, logs, _spans, invocations = _capture(tmp_path)
    rows = tmp_path / "invocations.jsonl"
    rows.write_text("".join(json.dumps(row) + "\n" for row in invocations))
    raw = tmp_path / "plane2.log"
    raw.write_text(
        "".join(
            f"START pid={n} ppid=1 ts={n}.0 element=buildstream-build inv={row['invocation_id']} cmd=/usr/bin/cc\n"
            f"END pid={n} ppid=1 ts={n}.5 element=buildstream-build inv={row['invocation_id']} exit=0 cmd=/usr/bin/cc\n"
            for n, row in enumerate(invocations, start=10)
        )
    )
    report = load_and_summarize(str(raw), invocation_log_path=str(rows), plane1_log_path=log, element_logs_dir=logs)
    fresh = report["invocation_correlation"]
    report["invocation_correlation"] = {key: value for key, value in fresh.items() if keys is None or key in keys}
    path = tmp_path / "saved.json"
    path.write_text(json.dumps(report))
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return subprocess.run(
        [sys.executable, "-m", "tools.bst_native_build_tracer", "report", str(path)],
        capture_output=True,
        text=True,
        cwd=root,
    )


# The key set of a report saved at PR head 483e95a7: no `element_logs_unended`, no `ruled_out_by_logs`.
SAVED_483E95A7 = {
    "resolved", "ambiguous", "unmatched", "certain", "intervals_used", "relabelled_processes", "elements_in_plane1",
    "by_commands", "by_commands_and_timing", "by_timing",
    "element_logs_missing", "element_logs_without_commands", "element_logs_no_sandbox",
}  # fmt: skip


def _attribution_line(run):
    assert run.returncode == 0, run.stderr[-400:]
    return next(line for line in run.stdout.splitlines() if line.startswith("Sandboxes attributed"))


def test_a_report_saved_at_the_previous_head_renders_without_the_count_it_never_recorded(tmp_path):
    line = _attribution_line(_saved_report(tmp_path, SAVED_483E95A7))
    assert line.endswith(
        "; 0 element build log(s) missing or unreadable, 0 without a complete Running commands block, "
        "0 complete with no sandbox"
    )
    assert "ending before" not in line and "ruled out" not in line


def test_a_fresh_report_renders_every_count_it_records(tmp_path):
    line = _attribution_line(_saved_report(tmp_path, None))
    assert "0 ending before their Build line, 0 complete with no sandbox" in line
    assert line.endswith("0 sandboxes ruled out of timing by their element logs")


def _unknown_digest_among(holders, settled):
    """One sandbox with a digest no log records, inside every span of `holders`; `settled` have complete logs."""
    spans = [{"element": name, "start": 0.0, "end": 100.0} for name in holders]
    invocation = {"invocation_id": 1, "started_at": 10.0, "commands_digest": "f" * 64}
    return correlate_invocations([invocation], spans, durations={"1": 5.0}, command_digests={}, settled=set(settled))


def test_an_unknown_digest_among_settled_and_unsettled_holders_is_not_the_one_unsettleds():
    """UX-3581: a settled log may lack a sandbox its element's plugin ran."""
    result = _unknown_digest_among(["S1", "S2", "U1"], {"S1", "S2"})
    assert (result["resolved"], result["ambiguous"], result["ruled_out_by_logs"]) == ({}, ["1"], 0)


def test_an_unknown_digest_among_one_settled_and_two_unsettled_holders_is_ambiguous():
    result = _unknown_digest_among(["S1", "U1", "U2"], {"S1"})
    assert (result["resolved"], result["ambiguous"], result["ruled_out_by_logs"]) == ({}, ["1"], 0)


def test_an_unknown_digest_among_only_settled_holders_is_unmatched_and_counted():
    result = _unknown_digest_among(["S1", "S2"], {"S1", "S2"})
    assert (result["resolved"], result["unmatched"], result["ruled_out_by_logs"]) == ({}, ["1"], 1)
