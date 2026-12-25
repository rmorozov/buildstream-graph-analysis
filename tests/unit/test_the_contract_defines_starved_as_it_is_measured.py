"""`UX-1755`: `json-contracts.md` defines `starved` by the reference, the quantile and the bounds the tracer measures with."""

import pathlib
import re

from tools import bst_native_build_tracer as tracer

GUIDE = pathlib.Path(__file__).resolve().parents[2] / "docs" / "guides" / "json-contracts.md"
HEADING = "#### Time starved of cores"
#: a 4-core host, one window a second: 40 s alone at 3 cores, then 20 s beside another load
ALONE = [(float(t), t + 1.0, 3.0, 1.0, 4.0) for t in range(40)]


class _Nobody:
    """No other element, ever."""

    class certain:
        beside_each = staticmethod(lambda element, windows: ([[] for _ in windows], []))

    maybe = certain


def _section():
    text = GUIDE.read_text(encoding="utf-8")
    assert HEADING in text, "json-contracts.md lost its definition of `starved`"
    return text.split(HEADING, 1)[1].split("\n#", 1)[0]


def _starved(later):
    windows = ALONE + [(40.0 + t, 41.0 + t, *later) for t in range(20)]
    return tracer._starved_fields(windows, (0.0, 60.0), "app.bst", lambda: _Nobody)


def test_the_section_names_the_reference_a_report_carries():
    section = _section()
    assert "`reference`" in section and f"`{tracer.STARVED_REFERENCE_KIND}` is the rule above" in section
    assert "`null` is a Plane 2 report from before" in section
    assert _starved((1.0, 0.0, 4.0))["uncontended_reference"] == tracer.STARVED_REFERENCE_KIND


def test_the_section_states_the_quantile_and_the_seconds():
    section = re.sub(r"\s+", " ", _section())
    assert f"It is the {tracer.STARVED_REFERENCE_QUANTILE * 100:.0f}th percentile" in section
    needed = f"{tracer.STARVED_MIN_FREE_S:.0f} s"
    assert f"it needs {needed} of it" in section and f"under {needed} alone" in section


def test_starved_time_is_what_other_work_used_whatever_else_stood_idle():
    """The section's rule and its worked figure, run: slow alone, slow beside other work, and beside work on a big host."""
    section = re.sub(r"\s+", " ", _section())
    assert "at least half a core and at least half of the gap, whether or not more cores stood idle" in section
    assert (tracer.STARVED_TAKEN_FLOOR, tracer.STARVED_TAKEN_SHARE) == (0.5, 0.5)
    assert _starved((1.5, 2.5, 4.0))["starved_wall_s"] == 0, "nothing else ran"
    for host in (4.0, 64.0):
        taken = _starved((1.5, host - 3.0, host))
        assert (taken["starved_wall_s"], taken["starved_lost_s"]) == (20.0, 10.0), host
    assert "20 s at half speed cost 10 s" in section


def test_the_two_plane2_keys_beside_it_are_named():
    section, fields = _section(), tracer._serial_fields((), (0.0, 1.0), (), ())
    assert "serial_wall_under_jobs_one_s" in fields and "`serial_wall_under_jobs_one_s`" in section
    assert "`compile_cost_by_subtree`" in section
