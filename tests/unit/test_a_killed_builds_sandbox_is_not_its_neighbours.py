"""UX-3427, UX-3428: a sandbox of an element with no end line, or one that ended before its START line, is not handed to
the element beside it. Times are seconds after 10:00:00.
"""

import pytest

from tests.unit import test_overlapping_sandboxes_resolve_by_their_commands as overlap
from tests.unit import test_two_sandboxes_of_one_pid_are_two_everywhere as two
from tools.bst_native_build_tracer import (
    ElementLogs,
    _could_be,
    build_spans_from_wrapped_log,
    correlate_invocations,
    element_command_digests,
    load_and_summarize,
)
from tools.native_trace.bwrap_shim import commands_digest

LOG = "proj/{0}/0000abcd-build.20261128-100000.log"
MAKE = ["make -j1"]


def _line(at, element, status, message):
    whole, ms = divmod(round(at * 1000), 1000)
    stamp = f"10:{whole // 60:02d}:{whole % 60:02d},{ms:03d}"
    return f"[wrapper][2026-11-28 {stamp}] INFO: [--:--:--][0000abcd][   build:{element} ] {status}   {message}\n"


def _began(at, element):
    return _line(at, element, "START", LOG.format(element[0])) + _line(at, element, "START", "Staging sources")


def _spans(tmp_path, *lines):
    log = tmp_path / "build.log"
    log.write_text("".join(lines))
    origin = build_spans_from_wrapped_log(str(tmp_path / "zero.log"))[0]["start"]
    return {
        span["element"]: (round(span["start"] - origin, 3), round(span["end"] - origin, 3))
        for span in build_spans_from_wrapped_log(str(log))
    }


@pytest.fixture(autouse=True)
def _zero(tmp_path):
    (tmp_path / "zero.log").write_text(_line(0, "z.bst", "START", "z.log") + _line(1, "z.bst", "SUCCESS", "z.log"))


STAGED = _line(2, "a.bst", "SUCCESS", "Staging sources") + _line(2, "a.bst", "START", "Running commands")
INF = float("inf")


@pytest.mark.parametrize(
    "rest, end",
    (
        ("", INF),
        (STAGED, INF),
        (STAGED + _line(5, "a.bst", "SUCCESS", "Running commands"), INF),
        (STAGED + _line(5, "a.bst", "SUCCESS", "Running commands") + _line(6, "a.bst", "SUCCESS", "proj/a/x.log"), 5),
        (STAGED + _line(5, "a.bst", "FAILURE", "Running commands") + _line(6, "a.bst", "FAILURE", "exit 1"), 5),
        (STAGED + _line(5, "a.bst", "FAILURE", "exit 1") + _began(6, "a.bst"), INF),
    ),
    ids=("began", "in a step", "between steps", "built", "failed", "tried again"),
)
def test_an_element_with_no_end_line_never_ends(tmp_path, rest, end):
    assert _spans(tmp_path, _began(1, "a.bst"), rest) == {"a.bst": (1, end)}


def test_an_element_is_open_since_its_own_start_line(tmp_path):
    later = _line(3, "a.bst", "START", "Running commands"), _line(4, "a.bst", "SUCCESS", "Running commands")
    assert _spans(tmp_path, _line(1, "a.bst", "START", "proj/a/x.log"), *later) == {"a.bst": (1, INF)}


def test_a_try_whose_end_was_no_failure_is_closed_by_the_next_ones(tmp_path):
    """`bst`'s own crash in a build prints BUG, which no reader takes for an end."""
    log = LOG.format("a").replace("100000", "100006")
    again = _line(6, "a.bst", "START", log) + _line(6, "a.bst", "START", "Staging sources")
    ended = _line(7, "a.bst", "SUCCESS", "Staging sources") + _line(8, "a.bst", "SUCCESS", log)
    assert _spans(tmp_path, _began(1, "a.bst"), again, ended) == {"a.bst": (6, 7)}


@pytest.mark.parametrize("steps", ("", STAGED), ids=("in no step", "in its commands"))
def test_a_crashed_job_ends_its_element_when_it_crashed(tmp_path, steps):
    """A plugin's exception prints BUG and no end of the step it broke. The build goes on, for hours."""
    lines = _line(1, "a.bst", "START", "proj/a/x.log"), steps and _line(1, "a.bst", "START", "Staging sources") + steps
    crash = _line(9, "a.bst", "BUG", "Build")
    assert _spans(tmp_path, *lines, crash, _began(12, "b.bst")) == {"a.bst": (1, 9), "b.bst": (12, INF)}


def test_an_element_named_in_a_failed_elements_printed_log_is_not_building(tmp_path):
    """`bst` prints the tail of that log, indented; a project that tests `bst` itself has such lines in it."""
    inner = _began(2, "inner.bst").replace("INFO: ", "INFO:     ")
    lines = _began(1, "a.bst"), inner, _line(3, "a.bst", "FAILURE", "exit 1")
    assert "inner.bst" not in _spans(tmp_path, *lines)
    crash = _line(3, "b.bst", "BUG", "exit 1").replace("INFO: ", "INFO:     ")
    assert _spans(tmp_path, _began(1, "a.bst"), _began(2, "b.bst"), crash)["b.bst"] == (2, INF)


def test_a_failure_whose_start_was_silenced_leaves_nothing_open(tmp_path):
    """A silenced step prints its FAILURE alone, and the artifact is cached after it."""
    steps = [_line(1, "a.bst", "START", "proj/a/x.log"), _line(1, "a.bst", "START", "Integrating sandbox")]
    steps += [_line(2, "a.bst", "FAILURE", text) for text in ("Running commands", "Integrating sandbox")]
    steps += [_line(2, "a.bst", "START", "Caching artifact"), _line(4, "a.bst", "SUCCESS", "Caching artifact")]
    assert _spans(tmp_path, *steps, _line(4, "a.bst", "FAILURE", "Command failed"))["a.bst"][1] == 4


def test_two_steps_of_one_name_do_not_end_the_build(tmp_path):
    steps = [_line(1, "a.bst", "START", text) for text in ("proj/a/x.log", "Staging", "Staging")]
    assert _spans(tmp_path, *steps, *[_line(2, "a.bst", "SUCCESS", "Staging")] * 2) == {"a.bst": (1, INF)}


def test_a_step_named_like_a_log_is_no_new_try(tmp_path):
    steps = [_line(1, "a.bst", "START", text) for text in ("proj/a/x.log", "Rotating config.log")]
    assert _spans(tmp_path, *steps, _line(2, "a.bst", "SUCCESS", "Rotating config.log")) == {"a.bst": (1, INF)}


def test_a_step_that_begins_and_ends_a_build_alone_is_the_build(tmp_path):
    lines = _line(1, "a.bst", "START", "Building"), _line(4, "a.bst", "SUCCESS", "Building")
    assert _spans(tmp_path, *lines) == {"a.bst": (1, 4)}


def _killed(tmp_path, logs_of, sandbox, commands=MAKE):
    """a.bst began at 1.4 and never ended, b.bst was logged 2.4 to 5.4: whose is the sandbox at `sandbox`?"""
    for element, text in logs_of.items():
        path = tmp_path / "logs" / LOG.format(element[0])
        path.parent.mkdir(parents=True)
        path.write_text(text)
    log = tmp_path / "build.log"
    log.write_text(_began(1.4, "a.bst") + _began(2.4, "b.bst") + _line(5.4, "b.bst", "SUCCESS", "proj/b/x.log"))
    spans = build_spans_from_wrapped_log(str(log))
    spans[1]["end"] = spans[1]["start"] + 3.0
    logs = element_command_digests(str(log), str(tmp_path / "logs")).with_open(spans)
    origin = spans[0]["start"] - 1.4
    row = {"invocation_id": 1, "started_at": origin + sandbox[0]}
    row["commands_digest"] = commands_digest(overlap._argv(commands))
    found = correlate_invocations([row], spans, {"1": sandbox[1] - sandbox[0]}, logs.digests, logs.settled)
    return found["resolved"].get("1", "ambiguous" if found["ambiguous"] else "unmatched"), _could_be(row, spans, logs)


def _whole(element, commands=MAKE):
    return overlap._element_log(element, commands)


def _cut(element, commands=MAKE):
    """The log of a build killed while its commands ran."""
    return _whole(element, commands).partition("[00:00:05]")[0]


def test_a_sandbox_the_killed_element_may_have_run_is_not_its_neighbours(tmp_path):
    logs = {"a.bst": _cut("a.bst"), "b.bst": _whole("b.bst")}
    assert _killed(tmp_path, logs, (0.95, 4.45)) == ("ambiguous", {"a.bst", "b.bst"})


def test_a_killed_element_whose_log_holds_other_commands_leaves_the_neighbour_its_name(tmp_path):
    """`bst` flushes a block before its sandbox starts, so a cut log still says all that ran."""
    logs = {"a.bst": _cut("a.bst", ["ninja"]), "b.bst": _whole("b.bst")}
    assert _killed(tmp_path, logs, (2.5, 4.45))[0] == "b.bst"


def test_a_killed_elements_own_sandbox_keeps_its_name(tmp_path):
    logs = {"a.bst": _cut("a.bst", ["ninja"]), "b.bst": _whole("b.bst")}
    assert _killed(tmp_path, logs, (1.5, 9.0), ["ninja"])[0] == "a.bst"


@pytest.mark.parametrize("a_log", ("inside", None))
def test_a_log_cut_inside_its_block_or_lost_says_nothing(tmp_path, a_log):
    logs = {"b.bst": _whole("b.bst")}
    if a_log:
        logs["a.bst"] = _whole("a.bst", ["ninja"]).partition("    \n")[0]
    named, may = _killed(tmp_path, logs, (2.5, 4.45))
    assert named == "ambiguous" and "a.bst" in may


def test_a_report_of_a_killed_build_names_every_sandbox_its_logs_do(tmp_path):
    trace, named = two._capture(tmp_path / "x", 3, False)
    with open(named["plane1_log_path"]) as handle:
        lines = [line for line in handle if "SUCCESS" not in line or "a.bst" not in line]
    with open(named["plane1_log_path"], "w") as out:
        out.writelines(lines)
    log = tmp_path / "x" / "logs" / "proj" / "a" / "0000abcd-build.20261128-100000.log"
    log.write_text(log.read_text().partition("[00:00:05]")[0])
    correlation = load_and_summarize(trace, **named)["invocation_correlation"]
    assert correlation["resolved"] == {"7": "a.bst", "8": "b.bst", "9": "c.bst"}


# UX-3428: long.bst's span and short.bst's, whose sandbox ran before its START line was printed.
SPANS = [{"element": "long.bst", "start": 0.4, "end": 60.4}, {"element": "short.bst", "start": 11.4, "end": 13.0}]


def _by_timing(started, lasted, **row):
    row = {"invocation_id": 1, "started_at": started, **row}
    return correlate_invocations([row], SPANS, {"1": lasted}, {}, set())


@pytest.mark.parametrize("digest", ({}, {"commands_digest": "0" * 64}), ids=("no digest", "one no log records"))
def test_a_short_sandbox_before_its_start_line_is_ambiguous(digest):
    assert _by_timing(10.2, 0.3, **digest)["ambiguous"] == ["1"]


def test_the_allowance_is_asked_of_the_sandboxs_start(tmp_path):
    """One that began well before short.bst did is long.bst's, though it ended within the allowance."""
    assert _by_timing(5.0, 5.5)["resolved"] == {"1": "long.bst"}


def test_a_sandbox_that_outlasts_the_late_line_is_still_both(tmp_path):
    assert _by_timing(9.0, 3.0)["ambiguous"] == ["1"], "a lag over the allowance is still a candidate by its end"


def test_an_element_is_open_only_while_plane_1_says_so():
    logs = ElementLogs({}, {"m.bst"}, {"c.bst", "m.bst"}, {"a.bst", "d.bst"}, set(), {"b.bst"}, {"c.bst"})
    spans = [
        {"element": el, "start": 0.0, "end": end}
        for el, end in (("a.bst", INF), ("m.bst", INF), ("c.bst", INF), ("e.bst", INF))
    ]  # e.bst's START was cut: no log
    assert logs.with_open([*spans, {"element": "d.bst", "start": 0.0, "end": 9.0}]).settled == {"a.bst", "b.bst"}
