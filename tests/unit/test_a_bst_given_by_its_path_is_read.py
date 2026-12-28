"""UX-2681: a capture of `$VENV/bin/bst build` has the spans a capture of `bst build` has."""

import json

import pytest

from tools import bst_extract_run
from tools.bst_extract_run import WrapperTraceConverter, chrome_events_to_bga_spans

LOG = """[wrapper][2026-12-23 01:56:50,326] INFO: Executing command: {command}
[wrapper][2026-12-23 01:56:53,034] INFO: [--:--:--][55ad2ca8][   build:m000.bst                      ] START   p/m000/55ad2ca8-build.log
[wrapper][2026-12-23 01:56:55,034] INFO: [00:00:02][55ad2ca8][   build:m000.bst                      ] SUCCESS p/m000/55ad2ca8-build.log
[wrapper][2026-12-23 01:56:56,034] INFO: Return code: 0
"""
TARGETS = "[wrapper][2026-12-23 01:56:56,034] INFO:     Targets:       m000.bst\n"


def _spans(command):
    converter = WrapperTraceConverter(raw_start_time_us=None, raw_start_time_source=None)
    for line in LOG.format(command=command).splitlines():
        converter.process_line(line)
    return chrome_events_to_bga_spans(converter.trace_events)[0]


@pytest.mark.parametrize(
    "command",
    ["bst build m000.bst", "/opt/venv/bin/bst -c x.conf build m000.bst", "env A=1 bst build m000.bst"],
)
def test_the_log_is_a_bst_builds_however_bst_is_spelled(command):
    [span] = _spans(command)
    assert span["task_key"].startswith("m000.bst|BUILD") and span["dur_us"] == 2_000_000


@pytest.mark.parametrize(
    "command",
    [
        "make m000.bst",
        "/opt/bst/run build m000.bst",
        "/opt/bin/notbst build m000.bst",
        "install -m755 x /opt/bin/bst",
    ],
)
def test_a_log_of_anything_else_is_not(command):
    assert _spans(command) == []


BUILD = LOG.format(command="bst build m000.bst").splitlines(True)
SHOW = [line for line in LOG.format(command="bst show m000.bst").splitlines(True) if "build:" not in line]


@pytest.mark.parametrize(
    "lines, unfinished",
    [
        (BUILD, False),
        (BUILD[:3], True),
        (BUILD[:2], True),
        (BUILD + SHOW[:1], False),
        (BUILD[:2] + SHOW, True),
        (BUILD[:2] + BUILD, True),
    ],
    ids=["whole", "no end", "mid element", "whole, a cut show", "cut, a whole show", "cut, a whole build"],
)
def test_a_log_with_no_end_is_an_unfinished_builds(tmp_path, monkeypatch, lines, unfinished):
    """UX-2682: a wrapped log a full disk cut says so itself, however its capture ended."""
    monkeypatch.setattr(bst_extract_run, "extract_graph", lambda *_a, **_k: {"elements": [], "dependencies": []})
    log = tmp_path / "build.log"
    log.write_text("".join(lines) + TARGETS)
    bst_extract_run.extract_run(str(tmp_path), str(log), str(tmp_path / "run"), log_format="wrapped")
    context = json.loads((tmp_path / "run" / "run-context.json").read_text())
    assert context["build_outcome"]["interrupted"] == unfinished
