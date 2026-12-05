"""UX-1576: the peak-memory row says why an envelope is missing, and an element over half the wall counts its jobs.

holds: 4 builders over 2 measured elements with host memory set names the fewer elements and never "recorded no host
memory"; no host memory keeps that sentence; the in-element line reads 9.3 GiB of 15.6 GiB at -j4 (L), then -j8/16/32
as one process per job and not a bound; the peak reads in MiB; jobs are the resolved width, else the requested one.
"""

from types import SimpleNamespace

import pytest

from bga import element_scaling
from bga.correlate import ElementJoin, _plane2_view, _recommend, compute_memory_envelope
from bga.findings import _host_saturated_finding
from bga.units import MIB, US_PER_S, kb_to_bytes, mb_to_bytes

ELEMENT = "components/llvm.bst"
HOST_BYTES = mb_to_bytes(15983)
PEAK_KB = 2445660
NO_HOST = "recorded no host memory"


def _native():
    span_s, cpu_s = 8180.505172, 31164.409287
    return {
        "per_element_parallelism": [
            {
                "element": ELEMENT,
                "requested_jobs": 4,
                "cpu_sampled_s": span_s,
                "cpu_contended_s": 0.0,
                "element_span_s": span_s,
                "serial_cores_line": 1.25,
                "serial_wall_s": 148.092,
                "serial_share": 0.018,
                "serial_owners": [],
            }
        ],
        "cpu_time": {
            "per_element": {
                ELEMENT: {"cpu_us": cpu_s * 1e6, "wall_span_s": span_s, "cpu_per_wall_second": cpu_s / span_s}
            }
        },
        "peak_memory": {
            "per_element": {
                ELEMENT: {"peak_rss_kb": PEAK_KB},
                "components/spirv-llvm-translator.bst": {"peak_rss_kb": 1903632},
            }
        },
    }


def _joined():
    return ElementJoin(
        element=ELEMENT,
        on_critical_path=True,
        critical_path_share=0.98,
        potential_saving_us=8000 * US_PER_S,
        saving_share=0.98,
        cores_busy=3.81,
        peak_rss_bytes=kb_to_bytes(PEAK_KB),
        requested_jobs=4,
    )


def _peak_row(envelope):
    steps = {s["id"]: s["text"] for s in _recommend(_joined(), envelope)}
    assert f"{kb_to_bytes(PEAK_KB) / MIB:.0f} MiB resident" in steps["peak-memory"]
    return steps["peak-memory"]


def test_fewer_measured_elements_than_builders_is_said_not_blamed_on_the_host():
    envelope = compute_memory_envelope(_native(), 4, HOST_BYTES)
    assert envelope and envelope["at_observed_builders"] is None
    text = _peak_row(envelope)
    assert "2 elements" in text and "fewer than the 4 builders" in text
    assert NO_HOST not in text


def test_no_host_memory_keeps_the_old_sentence():
    envelope = compute_memory_envelope(_native(), 4, None)
    assert envelope == {}
    assert NO_HOST in _peak_row(envelope)


def test_an_envelope_at_the_builders_points_at_it():
    envelope = compute_memory_envelope(_native(), 2, HOST_BYTES)
    text = _peak_row(envelope)
    assert "see the memory envelope above" in text and NO_HOST not in text


def test_no_builders_count_is_not_called_no_host_memory():
    text = _peak_row(compute_memory_envelope(_native(), None, HOST_BYTES))
    assert "no builders count" in text and NO_HOST not in text


def _scaling(row_extra=None, host_memory=HOST_BYTES):
    row = _plane2_view(_native())[ELEMENT] | (row_extra or {})
    return element_scaling.project(row, 8369.683 * US_PER_S, 4, 2, host_memory)


def test_the_in_element_line_reads_9_3_of_15_6_gib_at_j4_on_l():
    text = element_scaling.memory_sentence(_scaling()["memory"])
    assert (
        "if each of 4 jobs held one process at its largest peak (2388 MiB): 9.3 GiB of 15.6 GiB host memory at -j4"
        in text
    )
    assert "-j8 18.7 GiB, -j16 37.3 GiB, -j32 74.6 GiB" in text and "not a bound" in text and "upper bound" not in text
    steps = {s["id"]: s["text"] for s in _recommend(_joined(), {}, _scaling())}
    assert steps["memory-in-element"] == text


def test_jobs_are_the_resolved_width_before_the_requested_one():
    text = element_scaling.memory_sentence(_scaling({"resolved_jobs": 2})["memory"])
    assert "if each of 2 jobs" in text and "4.7 GiB of 15.6 GiB host memory at -j2" in text


def test_without_host_memory_the_line_says_so_and_without_jobs_there_is_none():
    assert "recorded no host memory" in element_scaling.memory_sentence(_scaling(host_memory=None)["memory"])
    assert _scaling({"requested_jobs": None})["memory"] is None


def test_the_finding_carries_the_line():
    native = _native()
    result = SimpleNamespace(
        plane2_report=native,
        total_duration_us=8369.683 * US_PER_S,
        plane2_capacity={"host_cpu_count": 4, "host_physical_cores": 2},
        memory_envelope={"host_memory_bytes": HOST_BYTES},
    )
    (finding,) = _host_saturated_finding(result, _plane2_view(native))
    assert any("9.3 GiB of 15.6 GiB" in line for line in finding["detail"])


@pytest.mark.parametrize(
    "row_extra",
    [{"cores_busy": 2.4}, {"serial_stretch": {"known": False, "reason": "no CPU samples"}}],
    ids=["not-host-bound", "serial-unknown"],
)
def test_the_current_jobs_line_does_not_wait_for_a_projection(row_extra):
    # Codex on #366: the -j line needs jobs, a peak and host memory, not a CPU projection.
    scaling = _scaling(row_extra)
    assert scaling["projections"] == []
    text = element_scaling.memory_sentence(scaling["memory"])
    assert text.startswith("if each of 4 jobs held one process at its largest peak (2388 MiB): 9.3 GiB of 15.6 GiB")
    assert "-j8" not in text, text
    steps = {s["id"]: s["text"] for s in _recommend(_joined(), {}, scaling)}
    assert steps["memory-in-element"] == text and "host-saturated" not in steps, steps
