"""UX-1397: an element starved by its siblings is not called "already compute-bound".

holds: windows beside no idle host core below the element's own free-core rate (a duration-weighted 75th percentile
over >= 30 s of windows with a core idle) read as starved, over 15% of the span refusing "compute-bound"; the part of
those windows another traced element was building in names it (review #354), the rest is load outside the build, and
aggregates alone attribute no cause; an element alone, at its own rate, with a core idle, unsampled-idle or outside its
span reads as before; no samples or too few free seconds read starved-unknown; a report without starved time refuses
on BUILD-span overlap only; a group heads its measured and unmeasured apart.
"""

import pytest

from bga.correlate import ElementJoin, _plane1_siblings, _plane2_view, _recommend, format_correlation
from bga.ingest.models import NormalizedTask, TaskKey, TaskKind
from tools.bst_native_build_tracer import _starved_fields, compute_per_element_parallelism

ELEMENT = "components/_private/cmake-stage1.bst"
SIBLING = "components/openssl.bst"
ICU = "components/icu.bst"
TICK = 2.0
ATTRIBUTION = ("starved_sibling_wall_s", "starved_sibling_lost_s", "starved_siblings")
STARVED_FIELDS = ("uncontended_cores", "starved_wall_s", "starved_lost_s", "starved_unknown", *ATTRIBUTION)


def _records(element=ELEMENT, start=0.0, end=1000.0):
    rows = [("make -j4", 1), ("/usr/libexec/gcc/cc1plus -quiet a.cpp", 2)]
    return [
        {"open": False, "element": element, "start_ts": start, "end_ts": end, "cmd": cmd, "pid": pid, "ppid": 0}
        for cmd, pid in rows
    ]


def _windows(*stretches, element=ELEMENT, start=0.0):
    """`(seconds, cores busy, idle host cores)` stretches, laid end to end in one-tick windows from `start`."""
    out, at = [], start
    for seconds, cores, idle in stretches:
        for _ in range(round(seconds / TICK)):
            out.append((at, at + TICK, cores, idle))
            at += TICK
    return {element: out}


def _row(*stretches, element=ELEMENT, start=0.0, end=1000.0, beside=()):
    """The element's profile; `beside` is `(element, start, end)` of other elements in the same trace."""
    records = _records(element, 0.0, end)
    for other, lo, hi in beside:
        records += _records(other, lo, hi)
    rows = compute_per_element_parallelism(records, _windows(*stretches, element=element, start=start))
    return next(row for row in rows if row["element"] == element)


def _task(element, start_s, finish_s, kind=TaskKind.BUILD):
    key = TaskKey(element_uid=element, task_kind=kind, phase=kind.value)
    return NormalizedTask(task_key=key, ready_us=0, start_us=int(start_s * 1e6), finish_us=int(finish_s * 1e6))


def _joined(row, tasks=()):
    view = _plane2_view({"per_element_parallelism": [row]})[row["element"]]
    return ElementJoin(
        element=row["element"],
        on_critical_path=True,
        critical_path_share=0.567,
        potential_saving_us=888_000_000,
        saving_share=0.248,
        cores_busy=2.6,
        requested_jobs=view.get("requested_jobs"),
        serial_stretch=view.get("serial_stretch"),
        starved=view.get("starved"),
        siblings=_plane1_siblings(list(tasks), {row["element"]}).get(row["element"]),
    )


def _advice(row, tasks=()):
    return {step["id"]: step["text"] for step in _recommend(_joined(row, tasks))}


def _predates(row, fields=STARVED_FIELDS):
    return {key: value for key, value in row.items() if key not in fields}


BESIDE = (_task(ELEMENT, 0, 1000), _task(SIBLING, 300, 1000), _task(ICU, 600, 900))
# 50 s of a 1000 s build overlapped: 5%, under the line.
ALONE = (_task(ELEMENT, 0, 1000), _task("components/zlib.bst", 950, 1100))
STARVED_60 = ((400.0, 3.5, 1.5), (600.0, 2.0, 0.0))
BESIDE_2 = ((SIBLING, 300.0, 1000.0), (ICU, 600.0, 900.0))


def test_idle_zero_windows_below_the_uncontended_rate_read_starved_and_name_the_siblings():
    row = _row(*STARVED_60, beside=BESIDE_2)
    assert row["uncontended_cores"] == pytest.approx(3.5) and row["starved_wall_s"] == pytest.approx(600.0), row
    assert row["starved_lost_s"] == pytest.approx(600.0 * (1 - 2.0 / 3.5)) and row["starved_unknown"] is None, row
    # openssl and icu overlap each other for 300 s: the sibling part is their union, each named with its own overlap.
    assert row["starved_sibling_wall_s"] == pytest.approx(600.0), row
    assert row["starved_sibling_lost_s"] == pytest.approx(600.0 * (1 - 2.0 / 3.5)), row
    assert [(s["element"], s["wall_s"]) for s in row["starved_siblings"]] == [(SIBLING, 600.0), (ICU, 300.0)], row
    advice = _advice(row, BESIDE)
    assert set(advice) == {"starved-by-siblings"}, advice
    text = advice["starved-by-siblings"]
    assert "starved by sibling builds: 10.0 min of its 16.7 min (60.0%) ran on a host with no core idle" in text, text
    assert f"below the 3.50 cores busy it reached with one free, beside {SIBLING} (10.0 min), {ICU} (5.0 min)" in text
    assert "— about 4.3 min lost to it" in text, text


def test_a_sibling_that_finished_before_the_starved_windows_is_not_their_cause():
    # Review #354: a 100 s build, a sibling in its first second while a core is free, all 60 starved seconds at the end.
    row = _row((40.0, 3.5, 1.5), (60.0, 2.0, 0.0), end=100.0, beside=((SIBLING, 0.0, 1.0),))
    assert row["starved_wall_s"] == pytest.approx(60.0) and row["starved_sibling_wall_s"] == pytest.approx(0.0), row
    assert row["starved_siblings"] == [], row
    advice = _advice(row, (_task(ELEMENT, 0, 100), _task(SIBLING, 0, 1)))
    assert set(advice) == {"starved-by-outside-load"}, advice
    text = advice["starved-by-outside-load"]
    assert "starved by load outside this build: 60.0 s of its 1.7 min (60.0%)" in text, text
    assert ", with no other element building — about 25.7 s lost to it" in text and SIBLING not in text, text


def test_a_sibling_over_part_of_the_starved_windows_names_only_that_part():
    # Starved 40-100 s; openssl builds 41-71 s, cutting two windows in half: 30 s beside it, 30 s with nothing beside.
    row = _row((40.0, 3.5, 1.5), (60.0, 2.0, 0.0), end=100.0, beside=((SIBLING, 41.0, 71.0),))
    assert row["starved_sibling_wall_s"] == pytest.approx(30.0), row
    assert row["starved_sibling_lost_s"] == pytest.approx(30.0 * (1 - 2.0 / 3.5)), row
    assert [(s["element"], s["wall_s"]) for s in row["starved_siblings"]] == [(SIBLING, pytest.approx(30.0))], row
    advice = _advice(row, (_task(ELEMENT, 0, 100), _task(SIBLING, 41, 71)))
    assert set(advice) == {"starved-by-siblings", "starved-by-outside-load"}, advice
    beside, outside = advice["starved-by-siblings"], advice["starved-by-outside-load"]
    assert "30.0 s of its 1.7 min (30.0%) ran" in beside and f"beside {SIBLING} (30.0 s) — about 12.9 s lost" in beside
    assert "30.0 s of its 1.7 min (30.0%) ran" in outside and "no other element building — about 12.9 s lost" in outside


def test_a_gap_between_two_builds_of_a_sibling_is_not_contention():
    # Review #354 round 2: B builds 0-10 s and 90-100 s, absent for the 50 s of A's starved windows.
    row = _row(
        (40.0, 3.5, 1.5), (50.0, 2.0, 0.0), (10.0, 3.5, 1.5), end=100.0, beside=((SIBLING, 0, 10), (SIBLING, 90, 100))
    )
    assert row["starved_wall_s"] == pytest.approx(50.0) and row["starved_sibling_wall_s"] == pytest.approx(0.0), row
    assert row["starved_sibling_lost_s"] == pytest.approx(0.0) and row["starved_siblings"] == [], row
    # The same sibling alive across the gap, as one build, is the cause.
    row = _row((40.0, 3.5, 1.5), (50.0, 2.0, 0.0), (10.0, 3.5, 1.5), end=100.0, beside=((SIBLING, 0, 100),))
    assert row["starved_sibling_wall_s"] == pytest.approx(50.0), row


def test_a_sibling_with_no_intervals_leaves_the_cause_unknown():
    starved = _starved_fields(
        [(0.0, 40.0, 3.5, 1.5), (40.0, 90.0, 2.0, 0.0)],
        (0.0, 100.0),
        ELEMENT,
        None,
    )
    assert starved["starved_wall_s"] == pytest.approx(50.0), starved
    assert [starved[key] for key in ATTRIBUTION] == [None, None, []], starved


def _produced(*processes, sampled=()):
    """A's row (0-100 s, starved 40-90 s) beside `(element, start, end or None)` processes; `sampled`: `(element, t0, t1)`."""
    records = _records(ELEMENT, 0.0, 100.0)
    for pid, (element, lo, hi) in enumerate(processes, 10):
        done = hi is not None
        record = {"open": not done, "element": element, "start_ts": lo, "end_ts": hi, "pid": pid, "ppid": 0}
        records.append(record | {"cmd": "make -j4"})
    windows = _windows((40.0, 3.5, 1.5), (50.0, 2.0, 0.0), (10.0, 3.5, 1.5))
    for element, lo, hi in sampled:
        windows[element] = [(lo, hi, 1.0, 0.5)]
    rows = compute_per_element_parallelism(records, windows)
    return next(row for row in rows if row["element"] == ELEMENT)


def test_a_wrapper_with_a_nested_child_is_alive_for_the_whole_wrapper():
    # Sandboxes are a wrapper with children: B's wrapper 0-100 s, a child inside it at 10-20 s.
    row = _produced((SIBLING, 0.0, 100.0), (SIBLING, 10.0, 20.0))
    assert row["starved_sibling_wall_s"] == pytest.approx(50.0), row
    assert [(s["element"], s["wall_s"]) for s in row["starved_siblings"]] == [(SIBLING, 50.0)], row


def test_a_long_run_before_short_runs_of_other_elements_is_still_found():
    # B 0-100 s starts first; nineteen short runs of ICU end by 39 s: the sorted ends are not monotonic without a prefix max.
    shorts = [(ICU, 2.0 * k, 2.0 * k + 1.0) for k in range(1, 20)]
    row = _produced((SIBLING, 0.0, 100.0), *shorts)
    assert row["starved_sibling_wall_s"] == pytest.approx(50.0), row
    assert [(s["element"], s["wall_s"]) for s in row["starved_siblings"]] == [(SIBLING, 50.0)], row


def test_a_sibling_process_with_no_observed_exit_is_alive_to_the_end_of_its_span():
    # B's wrapper START at 20 s lost its END: B's closed processes end at 10 s and 100 s, so it is alive 20-100 s.
    row = _produced((SIBLING, 0.0, 10.0), (SIBLING, 20.0, None), (SIBLING, 90.0, 100.0))
    assert row["starved_sibling_wall_s"] == pytest.approx(50.0), row
    # With no closed process at all it runs to the last finish the trace saw (A's 100 s).
    row = _produced((SIBLING, 20.0, None))
    assert row["starved_sibling_wall_s"] == pytest.approx(50.0), row


def test_a_sibling_sampled_building_with_no_recorded_process_leaves_the_cause_unknown():
    unrecorded = _produced((ICU, 0.0, 10.0), sampled=[(SIBLING, 30.0, 60.0)])
    assert unrecorded["starved_wall_s"] == pytest.approx(50.0), unrecorded
    assert [unrecorded[key] for key in ATTRIBUTION] == [None, None, []], unrecorded
    # Sampled only outside the starved windows, the other siblings' intervals still decide.
    elsewhere = _produced((ICU, 0.0, 10.0), sampled=[(SIBLING, 0.0, 30.0)])
    assert elsewhere["starved_sibling_wall_s"] == pytest.approx(0.0), elsewhere


def test_a_remainder_under_a_millisecond_is_not_a_second_reading():
    row = _row((40.0, 3.5, 1.5), (60.0, 2.0, 0.0), end=100.0, beside=((SIBLING, 40.0, 99.9995),))
    assert row["starved_wall_s"] - row["starved_sibling_wall_s"] == pytest.approx(0.0005), row
    assert set(_advice(row)) == {"starved-by-siblings"}


def test_aggregates_alone_report_the_contention_without_a_cause():
    row = _predates(_row(*STARVED_60, beside=BESIDE_2), ATTRIBUTION)
    advice = _advice(row, BESIDE)
    assert set(advice) == {"starved-cause-not-attributed"}, advice
    text = advice["starved-cause-not-attributed"]
    assert "contention measured, cause not attributed: 10.0 min of its 16.7 min (60.0%) ran on a host" in text, text
    assert SIBLING not in text and "beside" not in text, text


@pytest.mark.parametrize(("free_s", "starved_s", "refused"), [(900.0, 100.0, False), (700.0, 300.0, True)])
def test_the_fifteen_percent_line_holds_between_none_and_half(free_s, starved_s, refused):
    row = _row((free_s, 3.5, 1.5), (starved_s, 2.0, 0.0), beside=((SIBLING, 0.0, 1000.0),))
    assert row["starved_wall_s"] == pytest.approx(starved_s), row
    assert set(_advice(row, BESIDE)) == ({"starved-by-siblings"} if refused else {"already-compute-bound"})


def test_starved_time_with_no_sibling_overlap_is_load_outside_the_build():
    advice = _advice(_row(*STARVED_60), (_task(ELEMENT, 0, 1000),))
    assert set(advice) == {"starved-by-outside-load"}, advice
    text = advice["starved-by-outside-load"]
    assert "starved by load outside this build: 10.0 min of its 16.7 min (60.0%)" in text, text
    assert "with no other element building" in text and "beside" not in text, text


def test_an_element_alone_reads_as_before():
    # One idle core exactly is free; idle 0 at its own rate, or over it (saturating the host itself), is not starved.
    row = _row((400.0, 3.0, 1.0), (300.0, 3.0, 0.0), (300.0, 3.9, 0.0))
    assert row["uncontended_cores"] == pytest.approx(3.0) and row["starved_wall_s"] == pytest.approx(0.0), row
    assert row["starved_unknown"] is None, row
    assert set(_advice(row, ALONE)) == {"already-compute-bound"}


@pytest.mark.parametrize("idle", [1.0, 1.4, None], ids=["one-idle-core", "idle-rich", "idle-unsampled"])
def test_a_window_with_a_core_idle_or_unsampled_idle_is_not_starved(idle):
    row = _row((700.0, 3.5, 1.5), (300.0, 2.0, idle))
    assert row["starved_wall_s"] == pytest.approx(0.0), row
    assert set(_advice(row, BESIDE)) == {"already-compute-bound"}


def test_windows_outside_the_span_are_not_counted():
    row = _row((200.0, 1.0, 0.0), (1000.0, 3.0, 2.0), start=-200.0)
    assert row["uncontended_cores"] == pytest.approx(3.0) and row["starved_wall_s"] == pytest.approx(0.0), row


def test_one_spike_is_not_the_reference_rate():
    # 2 s at 3.9 cores with a core idle, then 998 s at 2.0 beside none: not 99.8% starved.
    row = _row((2.0, 3.9, 1.5), (998.0, 2.0, 0.0))
    assert row["starved_wall_s"] is None and row["uncontended_cores"] is None, row
    assert row["starved_unknown"] == "2 s sampled with a host core idle, under the 30 s a reference rate needs", row
    advice = _advice(row, BESIDE)
    assert set(advice) == {"contention-not-measured"}, advice
    assert "contention not measured: 2 s sampled with a host core idle" in advice["contention-not-measured"], advice
    # With 102 s free, the weighted 75th percentile is the 2.0-core rate, not the spike.
    row = _row((2.0, 3.9, 1.5), (100.0, 2.0, 1.5), (898.0, 2.0, 0.0))
    assert row["uncontended_cores"] == pytest.approx(2.0) and row["starved_wall_s"] == pytest.approx(0.0), row


def test_no_samples_reads_starved_unknown():
    (row,) = compute_per_element_parallelism(_records(), {})
    assert row["starved_unknown"] == "no CPU samples for this element" and row["starved_wall_s"] is None, row
    advice = _advice(row, BESIDE)
    assert "contention not measured: no CPU samples for this element, beside" in advice["contention-not-measured"]


@pytest.mark.parametrize(
    ("tasks", "refused"),
    [
        (BESIDE, "11.7 min of its 16.7 min (70.0%)"),
        ((_task(ELEMENT, 0, 1000), _task(SIBLING, 800, 1200)), "3.3 min of its 16.7 min (20.0%)"),
        (ALONE, None),
        (
            (_task(ELEMENT, 0, 1000), _task(SIBLING, 0, 1000, TaskKind.PULL), _task(SIBLING, 0, 900, TaskKind.FETCH)),
            None,
        ),
    ],
    ids=["70%", "20%", "5%", "pull-and-fetch"],
)
def test_an_old_report_refuses_on_build_overlap_and_reads_as_before_without_it(tasks, refused):
    advice = _advice(_predates(_row((1000.0, 2.6, 1.4))), tasks)
    if refused is None:
        assert set(advice) == {"already-compute-bound"}, advice
        return
    assert set(advice) == {"contention-not-measured"}, advice
    text = advice["contention-not-measured"]
    assert f"contention not measured: the native report has no starved time, beside {SIBLING}" in text, text
    assert refused in text, text


def _entry(element, row, tasks):
    joined = _joined(row, tasks)
    return vars(joined) | {"recommendations": _recommend(joined), "cpu_coverage": 1.0}


def test_a_group_heads_its_measured_and_unmeasured_members_apart():
    entries = []
    for element, measured in (("a.bst", True), ("b.bst", False), ("c.bst", True), ("d.bst", False)):
        row = _row(*STARVED_60, element=element, beside=((SIBLING, 300.0, 1000.0),))
        tasks = (_task(element, 0, 1000), _task(SIBLING, 300, 1000))
        entries.append(_entry(element, row if measured else _predates(row), tasks))
    coverage = {"joined_elements": 4, "plane1_elements": 4, "plane2_elements": 4, "plane1_only_with_impact": []}
    text = format_correlation({"actionable": entries, "coverage": coverage, "note": "-"}).split("What to do next")[1]
    (measured,) = [line for line in text.splitlines() if "starved by sibling builds" in line]
    (unmeasured,) = [line for line in text.splitlines() if "contention not measured" in line]
    assert measured.startswith("    - starved by sibling builds, so this does not call them compute-bound: a.bst"), text
    assert "c.bst 10.0 min of its 16.7 min" in measured and "b.bst" not in measured and "d.bst" not in measured, text
    assert unmeasured.startswith("    - contention not measured, so this does not call them compute-bound: b.bst"), text
    assert "d.bst the native report has no starved time" in unmeasured and "a.bst" not in unmeasured, text
