"""UX-3771: a capture's last lines say whether a build ran and ended, and name what they could not get."""

import json
import os
import subprocess
import sys

import pytest

from bga import disclosure
from tools import bst_extract_run
from tools import bst_native_build_tracer as tracer
from tools.bst_log_to_chrome_trace import WrapperTraceConverter
from tools.jobserver import _jsonl
from tools.native_trace.bwrap_shim import record_jobserver_decision

LINE = "[wrapper][2026-12-26 11:56:47,051] INFO: "
FAILED = (
    "Executing command: {bst} build m.bst",
    "[--:--:--][        ][    main:core activity                 ] START   Loading elements",
    "[00:00:00][        ][    main:core activity                 ] {end} Loading elements",
    "",
    "m.bst [line 1 column 0]: No element plugin registered for kind 'nosuchplugin'",
    "bga-clocks end wall=1.0 monotonic=1.0",
    "Return code: {code}",
)


def _log(tmp_path, bst="/v/bin/bst", end="FAILURE", code=255, lines=FAILED):
    path = tmp_path / "build.log"
    path.write_text("".join(LINE + line.format(bst=bst, end=end, code=code) + "\n" for line in lines))
    return str(path)


def test_extract_gives_bsts_own_error(tmp_path):
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    with pytest.raises(RuntimeError, match="It said: m.bst .* No element plugin registered for kind 'nosuchplugin'$"):
        bst_extract_run.extract_run(str(tmp_path), _log(tmp_path), str(tmp_path / "out"))


@pytest.mark.parametrize(
    "how",
    [
        {"code": 0, "end": "SUCCESS"},
        {"bst": "./ci.sh", "end": "SUCCESS"},
        {"bst": "./ci.sh bst", "end": "SUCCESS"},
        {"lines": FAILED[:3], "end": "SUCCESS"},
    ],
)
def test_a_build_that_did_not_fail_or_was_no_bst_is_not_quoted(how, tmp_path):
    assert bst_extract_run.bst_refusal(_log(tmp_path, **how)) is None


def test_the_last_commands_error_is_the_one_quoted(tmp_path):
    lines = [*FAILED[:-1], "Return code: 255", *(line.replace("nosuchplugin", "other") for line in FAILED)]
    said = bst_extract_run.bst_refusal(_log(tmp_path, lines=lines))
    assert "'other'" in said and "nosuchplugin" not in said
    after = ["Executing command: /v/bst show m.bst", "m.bst cached", "Return code: 0"]
    assert bst_extract_run.bst_refusal(_log(tmp_path, lines=[*FAILED, *after])) is None


RAN = "[00:00:09][1bf52aba][   build:m.bst                         ] FAILURE Running commands"


@pytest.mark.parametrize(
    "lines",
    [[RAN, *FAILED[2:]], [FAILED[2], "Printing the last 20 lines from log file:"], [*FAILED[:2], RAN, *FAILED[2:]]],
)
def test_a_log_that_lost_its_head_or_built_something_is_not_quoted(lines, tmp_path):
    assert bst_extract_run.bst_refusal(_log(tmp_path, lines=lines)) is None


def test_a_crash_is_quoted_by_its_last_line(tmp_path):
    crash = ["Traceback (most recent call last):", '  File "x", line 6, in <module>', "    main()", "OSError: no room"]
    lines = [FAILED[0], *crash, "Return code: 1"]
    assert bst_extract_run.bst_refusal(_log(tmp_path, lines=lines)) == "OSError: no room"


@pytest.mark.parametrize("name", sorted(_jsonl._DECISION_FIELDS))
def test_every_field_of_a_decision_row_can_be_exported(name):
    assert f"jobserver_decisions[].{name}" in disclosure._JOBSERVER


@pytest.mark.parametrize(
    "command, cut",
    [
        ("bst artifact checkout a.bst --directory build", 0),
        ("bst -o x y shell --build a.bst", 0),
        ("/v/bst source fetch build", 0),
        ("sh -c bst show a.bst && bst build a.bst", 1),
        ("sh -c cd p;bst build a.bst; bst show a.bst", 1),
        ('bash -c "bst build a.bst && bst show a.bst"', 1),
        ("sh -c (bst build a.bst) && bst show a.bst", 1),
        ("sh -c cd build;bst show a.bst", 0),
        ("bst build a.bst", 1),
        ("/v/bst -o x y build a.bst", 1),
        ("bst --a-flag-of-tomorrow v build a.bst", 1),
    ],
)
def test_only_a_build_with_no_end_is_unfinished(command, cut):
    converter = WrapperTraceConverter()
    converter.process_line_wrapped(f"{LINE}Executing command: {command}")
    assert bool(converter.cut_builds) == bool(cut)


def _copy(tmp_path, roots, kinds):
    live = tmp_path / "live.jsonl"
    live.write_text(
        json.dumps({"element": "zlib.bst", "decision": "joined", "build_root": "buildstream/x", "pid": 1}) + "\n"
    )
    tracer.write_decisions_with_sandbox_make(str(live), str(tmp_path / "copy.jsonl"), roots, kinds)


def test_rows_that_go_by_a_short_name_say_so(tmp_path, capsys):
    _copy(tmp_path, {}, {"j.bst:zlib.bst": "make"})
    assert tracer.SHORT_NAMES_ONLY in capsys.readouterr().err
    for roots, kinds in (
        ({}, {"zlib.bst": "make"}),
        ({"buildstream/x": ["j.bst:zlib.bst"]}, {"j.bst:zlib.bst": "make"}),
    ):
        _copy(tmp_path, roots, kinds)
        assert tracer.SHORT_NAMES_ONLY not in capsys.readouterr().err


@pytest.mark.parametrize(
    "kind, make, forced, said",
    [
        ("pyproject", "GNU Make 4.3", None, 1),
        ("pyproject", "GNU Make 4.3", ("fd", "command_line"), 0),  # its auth was kept
        ("pyproject", "GNU Make 4.4.1", None, 0),
        ("make", "GNU Make 4.3", None, 0),
    ],
)
def test_a_wheel_kept_out_of_the_pool_is_named(kind, make, forced, said, tmp_path):
    log = tmp_path / "decisions.jsonl"
    opts = ["--setenv", "MAKEFLAGS", "-j4"]
    context = {"element_kind": kind, "make_probe": {"version": make}, "forced_auth": forced}
    assert record_jobserver_decision(str(log), opts, "wheel.bst", 4, context)
    row = json.loads(log.read_text())
    assert bool(row.get("wheel_scrubbed")) == bool(said)
    lines = [line for line in tracer.lto_preflight_warnings([row]) if "Python wheel" in line]
    assert len(lines) == said and all("wheel.bst" in line and "make >=4.4" in line for line in lines)


def test_a_log_that_is_a_pipe_is_not_opened_again(tmp_path):
    os.mkfifo(tmp_path / "log")
    code = "import sys; from tools.bst_extract_run import bst_refusal; print(bst_refusal(sys.argv[1]))"
    run = subprocess.run([sys.executable, "-c", code, tmp_path / "log"], capture_output=True, text=True, timeout=30)
    assert run.stdout == "None\n", run.stderr
