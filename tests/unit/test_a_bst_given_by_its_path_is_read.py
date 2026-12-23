"""UX-2681: a capture of `$VENV/bin/bst build` has the spans a capture of `bst build` has."""

import pytest

from tools.bst_extract_run import WrapperTraceConverter, chrome_events_to_bga_spans

LOG = """[wrapper][2026-12-23 01:56:50,326] INFO: Executing command: {command}
[wrapper][2026-12-23 01:56:53,034] INFO: [--:--:--][55ad2ca8][   build:m000.bst                      ] START   p/m000/55ad2ca8-build.log
[wrapper][2026-12-23 01:56:55,034] INFO: [00:00:02][55ad2ca8][   build:m000.bst                      ] SUCCESS p/m000/55ad2ca8-build.log
[wrapper][2026-12-23 01:56:56,034] INFO: Return code: 0
"""


def _spans(command):
    converter = WrapperTraceConverter(raw_start_time_us=None, raw_start_time_source=None)
    for line in LOG.format(command=command).splitlines():
        converter.process_line(line)
    return chrome_events_to_bga_spans(converter.trace_events)[0]


@pytest.mark.parametrize(
    "command",
    ["bst build m000.bst", "/opt/venv/bin/bst -c x.conf build m000.bst", "env A=1 ./venv/bin/bst build m000.bst"],
)
def test_the_log_is_a_bst_builds_however_bst_is_spelled(command):
    [span] = _spans(command)
    assert span["task_key"].startswith("m000.bst|BUILD") and span["dur_us"] == 2_000_000


@pytest.mark.parametrize("command", ["make m000.bst", "/opt/bst/run build m000.bst", "/opt/bin/notbst build m000.bst"])
def test_a_log_of_anything_else_is_not(command):
    assert _spans(command) == []
