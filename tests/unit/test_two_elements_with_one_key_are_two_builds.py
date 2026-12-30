"""UX-4420: two elements that share a cache key and build at the same time are two builds, each with its own times.

The lines are those of `fdsdk@2a2675bb`: two `filter` elements over one parent, one key, started in the same second.
"""

import pytest

from tools.bst_log_to_chrome_trace import WrapperTraceConverter
from tools.chrome_trace_to_bga_trace import chrome_events_to_bga_spans

FIRST, SECOND = "components/_private/cryptsetup-lvm2-stage1.bst", "components/cryptsetup.bst"


def _line(second, element, status, message, elapsed="--:--:--", key="405d4bc6"):
    return second, f"[{elapsed}][{key}][   build:{element:<30}] {status:<7} {message}"


def _outer(element):
    return f"freedesktop-sdk/{element.replace('/', '-')[:-4]}/405d4bc6-build.log"


OTHER = "components/popt.bst"
#: The second starts 3 s after the first, when another element ends, and is the last to end.
OVERLAP = [
    _line(1, FIRST, "START", _outer(FIRST)),
    _line(1, OTHER, "START", _outer(OTHER), key="aaaaaaaa"),
    _line(4, OTHER, "SUCCESS", _outer(OTHER), "00:00:03", key="aaaaaaaa"),
    _line(4, SECOND, "START", _outer(SECOND)),
    _line(5, FIRST, "START", "Staging artifact"),
    _line(5, SECOND, "START", "Staging artifact"),
    _line(6, FIRST, "SUCCESS", "Staging artifact", "00:00:01"),
    _line(6, SECOND, "SUCCESS", "Staging artifact", "00:00:01"),
    _line(6, FIRST, "SUCCESS", _outer(FIRST), "00:00:05"),
    _line(9, SECOND, "SUCCESS", _outer(SECOND), "00:00:05"),
]


def _spans(lines, wrapped):
    converter = WrapperTraceConverter(raw_start_time_us=0)
    if wrapped:
        converter.process_line_wrapped("[bst] [2026-12-29 14:48:00,000] INFO: Executing command: bst build x.bst")
    for second, line in lines:
        if wrapped:
            converter.process_line_wrapped(f"[bst] [2026-12-29 14:48:{second:02d},000] INFO: {line}")
        else:
            converter.process_line_raw(line)
    spans, dropped = chrome_events_to_bga_spans(converter.trace_events)
    assert dropped == []
    began = min(span["ts_us"] for span in spans)
    seconds = {span["task_key"].split("|")[0]: ((span["ts_us"] - began) / 1e6, span["dur_us"] / 1e6) for span in spans}
    return seconds, spans


@pytest.mark.parametrize("wrapped", [True, False], ids=["wrapped", "raw"])
def test_both_elements_are_built_and_each_has_its_own_times(wrapped):
    seconds, spans = _spans(OVERLAP, wrapped)
    assert seconds == {FIRST: (0.0, 5.0), OTHER: (0.0, 3.0), SECOND: (3.0, 5.0)}
    assert len(spans) == 3


def test_one_element_fetched_and_built_under_one_key_stays_two_tasks():
    fetch = [(at, line.replace("   build:", "   fetch:")) for at, line in OVERLAP if FIRST in line]
    _seconds, spans = _spans([*fetch, *((at + 10, line) for at, line in OVERLAP)], True)
    assert sorted(span["task_key"].split("|")[1] for span in spans) == ["BUILD", "BUILD", "BUILD", "FETCH"]
