"""UX-1397: an element starved by its siblings is not called "already compute-bound".

holds: windows below the element's own rate (a duration-weighted 75th percentile over >= 30 s sampled with no other
element building, whatever the host idle - UX-1571) while other work held the cores they lacked read as starved, over
15% of the span refusing "compute-bound"; the part of those windows another traced element was building in names it
(review #354), the rest is load outside the build, and aggregates alone attribute no cause; an element alone, at its
own rate, leaving its own cores idle, unsampled-idle or outside its span reads as before; a report from before the
sibling-free reference keeps the old wording; no samples, no intervals or
too few sibling-free seconds read starved-unknown; a report without starved time refuses on BUILD-span overlap only; a
group heads its measured and unmeasured apart.
"""

import pytest

from bga.correlate import ElementJoin, _plane1_siblings, _plane2_view, _recommend, format_correlation
from bga.ingest.models import NormalizedTask, TaskKey, TaskKind
from tools.bst_native_build_tracer import _starved_fields, compute_per_element_parallelism, stream_records

ELEMENT = "components/_private/cmake-stage1.bst"
SIBLING = "components/openssl.bst"
ICU = "components/icu.bst"
TICK = 2.0
HOST = 4.0
ATTRIBUTION = (
    "starved_sibling_wall_s",
    "starved_sibling_lost_s",
    "starved_siblings",
    "starved_unattributed_wall_s",
    "starved_unattributed_lost_s",
)
STARVED_FIELDS = (
    "uncontended_reference",
    "uncontended_cores",
    "starved_wall_s",
    "starved_lost_s",
    "starved_unknown",
    *ATTRIBUTION,
)


def _records(element=ELEMENT, start=0.0, end=1000.0):
    rows = [("make -j4", 1), ("/usr/libexec/gcc/cc1plus -quiet a.cpp", 2)]
    return [
        {"open": False, "element": element, "start_ts": start, "end_ts": end, "cmd": cmd, "pid": pid, "ppid": 0}
        for cmd, pid in rows
    ]


def _windows(*stretches, element=ELEMENT, start=0.0):
    """`(seconds, cores busy, idle host cores)` stretches, laid end to end in one-tick windows from `start`, on a
    `HOST`-core host."""
    out, at = [], start
    for seconds, cores, idle in stretches:
        for _ in range(round(seconds / TICK)):
            out.append((at, at + TICK, cores, idle, HOST))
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
    assert "starved by sibling builds: 10.0 min of its 16.7 min (60.0%) ran below the 3.50 cores busy" in text, text
    assert "it reached with no other element building, while other work held the cores it lacked" in text, text
    assert f"lacked, beside {SIBLING} (10.0 min), {ICU} (5.0 min)" in text, text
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
    # The same sibling alive through the starved stretch, as one build, is the cause.
    row = _row((40.0, 3.5, 1.5), (50.0, 2.0, 0.0), (10.0, 3.5, 1.5), end=100.0, beside=((SIBLING, 40, 100),))
    assert row["starved_sibling_wall_s"] == pytest.approx(50.0), row


def test_no_process_intervals_leave_the_reference_unknown():
    starved = _starved_fields(
        [(0.0, 40.0, 3.5, 1.5), (40.0, 90.0, 2.0, 0.0)],
        (0.0, 100.0),
        ELEMENT,
        None,
    )
    assert starved["starved_unknown"] == "no process intervals to tell when no other element was building", starved
    assert starved["starved_wall_s"] is None and starved["uncontended_cores"] is None, starved
    assert [starved[key] for key in ATTRIBUTION] == [None, None, [], None, None], starved


def _produced(
    *processes, sampled=(), events=(), stretches=((40.0, 3.5, 1.5), (50.0, 2.0, 0.0), (10.0, 3.5, 1.5)), lead=0.0
):
    """A's row (0-100 s, starved 40-90 s) beside `(element, start, end or None)` processes, the production pairing of
    `events` (START/END dicts), and `sampled` CPU windows `(element, t0, t1)`; `lead` s alone at 3.5 cores before 0."""
    records = _records(ELEMENT, -lead, 100.0)
    for pid, (element, lo, hi) in enumerate(processes, 10):
        record = {"open": hi is None, "element": element, "start_ts": lo, "end_ts": hi, "pid": pid, "ppid": 0}
        records.append(record | {"cmd": "make -j4"})
    records += list(stream_records(sorted(events, key=lambda e: e["ts"])))
    windows = _windows(*(((lead, 3.5, 0.5),) if lead else ()), *stretches, start=-lead)
    for element, lo, hi in sampled:
        windows[element] = [(lo, hi, 1.0, 0.5)]
    rows = compute_per_element_parallelism(records, windows)
    return next(row for row in rows if row["element"] == ELEMENT)


def _event(kind, pid, ppid, ts, element=SIBLING):
    return {"event": kind, "pid": pid, "ppid": ppid, "ts": ts, "element": element, "cmd": "make -j4"}


def _unknown_of(row):
    return {key: row[key] for key in ("starved_unattributed_wall_s", "starved_unattributed_lost_s")}


def test_a_wrapper_with_a_nested_child_is_alive_for_the_whole_wrapper():
    # Sandboxes are a wrapper with children: B's wrapper 0-100 s, a child inside it at 10-20 s.
    row = _produced((SIBLING, 0.0, 100.0), (SIBLING, 10.0, 20.0), lead=40.0)
    assert row["starved_sibling_wall_s"] == pytest.approx(50.0), row
    assert [(s["element"], s["wall_s"]) for s in row["starved_siblings"]] == [(SIBLING, 50.0)], row


def test_a_long_run_before_short_runs_of_other_elements_is_still_found():
    # B 0-100 s starts first; nineteen short runs of ICU end by 39 s: the sorted ends are not monotonic without a prefix max.
    shorts = [(ICU, 2.0 * k, 2.0 * k + 1.0) for k in range(1, 20)]
    row = _produced((SIBLING, 0.0, 100.0), *shorts, lead=40.0)
    assert row["starved_sibling_wall_s"] == pytest.approx(50.0), row
    assert [(s["element"], s["wall_s"]) for s in row["starved_siblings"]] == [(SIBLING, 50.0)], row


def test_a_sibling_process_with_no_observed_exit_is_unknown_after_its_start_not_a_sibling():
    # B's wrapper START at 20 s lost its END (no reuse): B is possibly building to its span's end at 100 s, 40-90 s unknown.
    row = _produced((SIBLING, 0.0, 10.0), (SIBLING, 20.0, None), (SIBLING, 90.0, 100.0), lead=40.0)
    assert row["starved_sibling_wall_s"] == pytest.approx(0.0) and row["starved_siblings"] == [], row
    assert _unknown_of(row) == pytest.approx(
        {"starved_unattributed_wall_s": 50.0, "starved_unattributed_lost_s": 50 * 3 / 7}
    )
    # With no closed process at all it runs to the last finish the trace saw (A's 100 s).
    row = _produced((SIBLING, 20.0, None), lead=40.0)
    assert row["starved_unattributed_wall_s"] == pytest.approx(50.0), row
    # Verifier H4: B's span ends at 10 s, but a lost exit has no upper bound there: 40-90 s is still unknown, not outside load.
    row = _produced((SIBLING, 0.0, 10.0), (SIBLING, 20.0, None), lead=40.0)
    assert row["starved_sibling_wall_s"] == pytest.approx(0.0), row
    assert row["starved_unattributed_wall_s"] == pytest.approx(50.0), row
    assert set(_advice(row)) == {"starved-cause-not-attributed"}


def test_a_pid_reused_by_a_new_process_ends_the_old_one_at_the_reuse():
    # Review #354 round 3: B's pid 2 starts at 5 s, is reused under another parent at 10 s and ends at 11 s; B next runs at 95 s.
    reused = (
        _event("START", 2, 1, 5.0),
        _event("START", 2, 7, 10.0),
        _event("END", 2, 7, 11.0),
        _event("START", 3, 1, 95.0),
        _event("END", 3, 1, 96.0),
    )
    row = _produced(events=reused)
    assert row["starved_wall_s"] == pytest.approx(50.0), row
    assert row["starved_sibling_wall_s"] == pytest.approx(0.0) and row["starved_siblings"] == [], row
    assert _unknown_of(row) == pytest.approx({"starved_unattributed_wall_s": 0.0, "starved_unattributed_lost_s": 0.0})
    assert set(_advice(row)) == {"starved-by-outside-load"}
    # The reuse instant only bounds the old exit: it is possible on 5-10 s, never certain, so starved 0-10 s is unattributed.
    early = _produced(events=reused, stretches=((10.0, 2.0, 0.0), (90.0, 3.5, 1.5)))
    assert early["starved_sibling_wall_s"] == pytest.approx(0.0) and early["starved_siblings"] == [], early
    assert early["starved_unattributed_wall_s"] == pytest.approx(5.0), early


def test_a_reuse_long_after_the_start_does_not_prove_the_old_process_ran_until_then():
    # Verifier H5: B's pid 2 starts at 5 s and is reused at 90 s (END 91 s): its exit is anywhere in 5-90 s.
    late = (_event("START", 2, 1, 5.0), _event("START", 2, 7, 90.0), _event("END", 2, 7, 91.0))
    row = _produced(events=late, lead=40.0)
    assert row["starved_sibling_wall_s"] == pytest.approx(0.0) and row["starved_siblings"] == [], row
    assert _unknown_of(row) == pytest.approx(
        {"starved_unattributed_wall_s": 50.0, "starved_unattributed_lost_s": 50 * 3 / 7}
    )
    assert set(_advice(row)) == {"starved-cause-not-attributed"}


def test_a_sampled_interval_no_recorded_process_covers_is_unknown_even_when_the_element_has_processes():
    # Review #354 round 3: B ran 10-11 s and 95-96 s, and one CPU sample has it on a core at 55-66 s of A's 40-90 s.
    row = _produced((SIBLING, 10.0, 11.0), (SIBLING, 95.0, 96.0), sampled=[(SIBLING, 55.0, 66.0)])
    assert row["starved_sibling_wall_s"] == pytest.approx(0.0) and row["starved_siblings"] == [], row
    assert _unknown_of(row) == pytest.approx(
        {"starved_unattributed_wall_s": 11.0, "starved_unattributed_lost_s": 11 * 3 / 7}
    )
    assert set(_advice(row)) == {"starved-by-outside-load", "starved-cause-not-attributed"}
    # Sampled only where its recorded processes cover it, nothing is unknown.
    covered = _produced((SIBLING, 50.0, 70.0), sampled=[(SIBLING, 55.0, 66.0)])
    assert covered["starved_unattributed_wall_s"] == pytest.approx(0.0), covered
    assert covered["starved_sibling_wall_s"] == pytest.approx(20.0), covered


def test_certain_possible_and_absent_time_are_three_readings_of_one_starved_stretch():
    # B certainly 45-55 s and E certainly 72-76 s; C lost an exit at 70 s (possibly to 100 s); D sampled 60-65 s alone.
    row = _produced(
        (SIBLING, 45.0, 55.0),
        (ICU, 72.0, 76.0),
        ("components/c.bst", 70.0, None),
        sampled=[("components/d.bst", 60.0, 65.0)],
    )
    assert row["starved_sibling_wall_s"] == pytest.approx(14.0), row
    assert [(s["element"], s["wall_s"]) for s in row["starved_siblings"]] == [(SIBLING, 10.0), (ICU, 4.0)], row
    # Possible only: C 70-90 s less E's 72-76 s, plus D's 5 s. Absent: 40-45, 55-60, 65-70 s.
    assert row["starved_unattributed_wall_s"] == pytest.approx(21.0), row
    assert row["starved_unattributed_lost_s"] == pytest.approx(21.0 * 3 / 7), row
    assert row["starved_sibling_wall_s"] + row["starved_unattributed_wall_s"] + 15.0 == pytest.approx(50.0), row
    advice = _advice(row)
    assert set(advice) == {"starved-by-siblings", "starved-cause-not-attributed", "starved-by-outside-load"}, advice
    assert "21.0 s of its 1.7 min (21.0%) ran" in advice["starved-cause-not-attributed"], advice
    assert "while another element may have been building" in advice["starved-cause-not-attributed"], advice
    assert "15.0 s of its 1.7 min (15.0%) ran" in advice["starved-by-outside-load"], advice
    assert "14.0 s of its 1.7 min (14.0%) ran" in advice["starved-by-siblings"], advice


def test_the_sibling_index_is_built_only_for_a_report_with_samples(monkeypatch):
    from tools import bst_native_build_tracer as tracer

    def built(*_args):
        raise AssertionError("the sibling index was built")

    monkeypatch.setattr(tracer, "_ActiveIntervals", built)
    records = _records(ELEMENT, 0.0, 100.0)
    (row,) = compute_per_element_parallelism(records, {})
    assert row["starved_unknown"] == "no CPU samples for this element", row
    with pytest.raises(AssertionError, match="index was built"):
        compute_per_element_parallelism(records, _windows((50.0, 3.5, 1.5), (50.0, 2.0, 0.0)))


def test_a_remainder_under_a_millisecond_is_not_a_second_reading():
    row = _row((40.0, 3.5, 1.5), (60.0, 2.0, 0.0), end=100.0, beside=((SIBLING, 40.0, 99.9995),))
    assert row["starved_wall_s"] - row["starved_sibling_wall_s"] == pytest.approx(0.0005), row
    assert set(_advice(row)) == {"starved-by-siblings"}


def test_aggregates_alone_report_the_contention_without_a_cause():
    row = _predates(_row(*STARVED_60, beside=BESIDE_2), (*ATTRIBUTION, "uncontended_reference"))
    advice = _advice(row, BESIDE)
    assert set(advice) == {"starved-cause-not-attributed"}, advice
    text = advice["starved-cause-not-attributed"]
    assert "contention measured, cause not attributed: 10.0 min of its 16.7 min (60.0%) ran on a host" in text, text
    assert SIBLING not in text and "beside" not in text, text


@pytest.mark.parametrize(("free_s", "starved_s", "refused"), [(900.0, 100.0, False), (700.0, 300.0, True)])
def test_the_fifteen_percent_line_holds_between_none_and_half(free_s, starved_s, refused):
    row = _row((free_s, 3.5, 1.5), (starved_s, 2.0, 0.0), beside=((SIBLING, free_s, 1000.0),))
    assert row["starved_wall_s"] == pytest.approx(starved_s), row
    assert set(_advice(row, BESIDE)) == ({"starved-by-siblings"} if refused else {"already-compute-bound"})


def test_starved_time_with_no_sibling_overlap_is_load_outside_the_build():
    advice = _advice(_row(*STARVED_60), (_task(ELEMENT, 0, 1000),))
    assert set(advice) == {"starved-by-outside-load"}, advice
    text = advice["starved-by-outside-load"]
    assert "starved by load outside this build: 10.0 min of its 16.7 min (60.0%)" in text, text
    assert "with no other element building" in text and "beside" not in text, text


def test_an_element_alone_reads_as_before():
    # Idle 0 at its own rate, or over it (saturating the host itself), is not starved.
    row = _row((500.0, 3.0, 1.0), (300.0, 3.0, 0.0), (200.0, 3.9, 0.0))
    assert row["uncontended_cores"] == pytest.approx(3.0) and row["starved_wall_s"] == pytest.approx(0.0), row
    assert row["starved_unknown"] is None, row
    assert set(_advice(row, ALONE)) == {"already-compute-bound"}


@pytest.mark.parametrize("idle", [1.5, 2.0, None], ids=["idle-to-reach-it", "idle-rich", "idle-unsampled"])
def test_a_window_with_the_idle_to_reach_its_rate_or_unsampled_idle_is_not_starved(idle):
    row = _row((700.0, 3.5, 1.5), (300.0, 2.0, idle))
    assert row["starved_wall_s"] == pytest.approx(0.0), row
    assert set(_advice(row, BESIDE)) == {"already-compute-bound"}


def test_windows_outside_the_span_are_not_counted():
    row = _row((200.0, 1.0, 0.0), (1000.0, 3.0, 2.0), start=-200.0)
    assert row["uncontended_cores"] == pytest.approx(3.0) and row["starved_wall_s"] == pytest.approx(0.0), row


def test_one_spike_is_not_the_reference_rate():
    # 2 s at 3.9 cores alone, then 998 s at 2.0 beside a sibling: not 99.8% starved.
    row = _row((2.0, 3.9, 1.5), (998.0, 2.0, 0.0), beside=((SIBLING, 2.0, 1000.0),))
    assert row["starved_wall_s"] is None and row["uncontended_cores"] is None, row
    want = "2 s sampled with no other element building, under the 30 s a reference rate needs"
    assert row["starved_unknown"] == want, row
    advice = _advice(row, BESIDE)
    assert set(advice) == {"contention-not-measured"}, advice
    assert f"contention not measured: {want}" in advice["contention-not-measured"], advice
    # With 102 s free, the weighted 75th percentile is the 2.0-core rate, not the spike.
    row = _row((2.0, 3.9, 1.5), (100.0, 2.0, 1.5), (898.0, 2.0, 0.0))
    assert row["uncontended_cores"] == pytest.approx(2.0) and row["starved_wall_s"] == pytest.approx(0.0), row


def test_full_width_alone_is_the_reference_and_half_width_beside_a_sibling_reads_starved():
    # UX-1571: alone at 4.0 a 4-core host has no core idle, and that is still the element's own rate.
    row = _row((400.0, 4.0, 0.0), (600.0, 2.0, 0.0), beside=((SIBLING, 400.0, 1000.0),))
    assert row["uncontended_cores"] >= 3.9 and row["starved_wall_s"] == pytest.approx(600.0), row
    assert row["starved_sibling_wall_s"] == pytest.approx(600.0) and row["starved_unknown"] is None, row
    assert row["starved_lost_s"] == pytest.approx(300.0), row


def test_alone_short_of_its_rate_with_the_idle_to_reach_it_is_not_starved():
    # UX-1571, L's llvm: alone, 3.9 cores most of the time and 3.5 beside the 0.5 core it left idle.
    row = _row((700.0, 3.9, 0.1), (300.0, 3.5, 0.5))
    assert row["uncontended_cores"] >= 3.5 and row["starved_wall_s"] == pytest.approx(0.0), row
    assert set(_advice(row, ALONE)) == {"already-compute-bound"}


def test_under_thirty_seconds_with_no_other_element_building_reads_starved_unknown():
    row = _row((20.0, 4.0, 0.0), (980.0, 2.0, 0.0), beside=((SIBLING, 20.0, 1000.0),))
    want = "20 s sampled with no other element building, under the 30 s a reference rate needs"
    assert row["starved_wall_s"] is None and row["uncontended_cores"] is None, row
    assert row["starved_unknown"] == want, row
    # A sibling's lost exit at 20 s may run to the trace's end: possible time is not sibling-free either.
    lost = {"open": True, "element": SIBLING, "start_ts": 20.0, "end_ts": None, "cmd": "make -j4", "pid": 9, "ppid": 0}
    rows = compute_per_element_parallelism(_records() + [lost], _windows((20.0, 4.0, 0.0), (980.0, 2.0, 0.0)))
    (row,) = [row for row in rows if row["element"] == ELEMENT]
    assert row["starved_unknown"] == want, row


@pytest.mark.parametrize(
    "narrow",
    [((400.0, 3.9, 0.1), (300.0, 1.0, 2.8)), ((500.0, 4.0, 0.0), (300.0, 1.0, 2.9))],
    ids=["3.9-then-1.0", "4.0-then-1.0"],
)
def test_alone_a_narrow_phase_that_left_cores_idle_is_not_starved(narrow):
    # UX-1571 review: idle 2.8 cores beside a 1.0-core phase - the element left them unused, nothing starved it.
    row = _row(*narrow, end=sum(seconds for seconds, _, _ in narrow))
    assert row["uncontended_cores"] >= 3.9 and row["starved_wall_s"] == pytest.approx(0.0), row


def test_outside_load_holding_the_gap_reads_starved():
    row = _row((400.0, 3.9, 0.1), (300.0, 2.0, 0.0), end=700.0)
    assert row["starved_wall_s"] == pytest.approx(300.0) and row["starved_sibling_wall_s"] == pytest.approx(0.0), row
    assert set(_advice(row, ALONE)) == {"starved-by-outside-load"}


@pytest.mark.parametrize(
    ("cores", "idle", "starved"),
    [(1.9, 1.0, True), (1.9, 1.2, False), (3.5, 0.0, True), (3.5, 0.1, False)],
    ids=["half-the-gap-held", "under-half-held", "half-a-core-held", "under-half-a-core"],
)
def test_the_cores_held_by_other_work_must_reach_half_the_gap_and_half_a_core(cores, idle, starved):
    # Reference 3.9 on a 4-core host: other work holds 4 - idle - cores of the gap 3.9 - cores.
    row = _row((700.0, 3.9, 0.1), (300.0, cores, idle))
    assert row["uncontended_cores"] == pytest.approx(3.9), row
    assert row["starved_wall_s"] == pytest.approx(300.0 if starved else 0.0), row


# bootstrap/gcc.bst's row in D's native report (615ab47f-cold-b4j4), taken over windows with a host core free.
D_GCC = {
    "element": "bootstrap/gcc.bst",
    "element_span_s": 2278.570402356,
    "uncontended_cores": 1.4685314685318367,
    "starved_wall_s": 440.41700000000037,
    "starved_lost_s": 275.932952380994,
    "starved_sibling_wall_s": 440.41700000000037,
    "starved_sibling_lost_s": 275.93295238099415,
    "starved_siblings": [
        {"element": "bootstrap/binutils.bst", "wall_s": 277.32113942200067},
        {"element": "bootstrap/coreutils.bst", "wall_s": 239.3187781229999},
        {"element": "bootstrap/bash.bst", "wall_s": 144.35453782700006},
    ],
    "starved_unattributed_wall_s": 0.0,
    "starved_unattributed_lost_s": 0.0,
    "starved_unknown": None,
}


def test_a_report_from_before_the_sibling_free_reference_keeps_its_own_wording():
    text = _advice(D_GCC)["starved-by-siblings"]
    assert "ran on a host with no core idle, below the 1.47 cores busy it reached with one free, beside" in text, text
    assert "no other element building" not in text, text
    row = _row(*STARVED_60, beside=BESIDE_2)
    assert row["uncontended_reference"] == "sibling_free", row
    old = _advice({key: value for key, value in row.items() if key != "uncontended_reference"}, BESIDE)
    assert "ran on a host with no core idle, below the 3.50 cores busy it reached with one free" in str(old), old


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


def test_the_sibling_index_is_built_once_for_all_the_starved_elements(monkeypatch):
    from tools.bst_native_build_tracer import _PerElementParallelism

    calls = []
    build = _PerElementParallelism._active
    monkeypatch.setattr(_PerElementParallelism, "_active", lambda self: calls.append(1) or build(self))
    other = "components/other.bst"
    # Each alone at 3.5 for 50 s and at 2.0 on a full host for the 50 s they overlap.
    records = _records(ELEMENT, 0.0, 100.0) + _records(other, -50.0, 50.0)
    windows = _windows((50.0, 2.0, 0.0), (50.0, 3.5, 1.5))
    windows |= _windows((50.0, 3.5, 1.5), (50.0, 2.0, 0.0), element=other, start=-50.0)
    rows = compute_per_element_parallelism(records, windows)
    assert [row["starved_wall_s"] for row in rows] == [pytest.approx(50.0)] * 2, rows
    assert len(calls) == 1, calls


def test_each_window_finds_its_siblings_in_one_sweep_not_a_rescan():
    """8,000 disjoint sibling samples beside 8,000 starved windows rescanned every sample per window: 3.6 s."""
    from tools.bst_native_build_tracer import _Runs

    n = 8000
    runs = _Runs((float(i), i + 1.0, SIBLING) for i in range(n))
    found, visits = runs.beside_each(ELEMENT, [(i + 0.25, i + 0.75, 4.0) for i in range(n)])
    assert [len(near) for near in found] == [1] * n
    assert visits <= 3 * n, visits


def test_the_sweep_finds_what_a_scan_of_every_run_finds():
    """Long runs (a lost exit to the trace's end) beside short samples, windows out of order and overlapping."""
    import random

    from tools.bst_native_build_tracer import _Runs

    rng = random.Random(1397)
    for _ in range(200):
        runs = []
        for _ in range(rng.randint(0, 30)):
            a = rng.uniform(0, 100)
            runs.append(
                (a, a + rng.choice((rng.uniform(0, 3), rng.uniform(0, 100))), rng.choice((ELEMENT, SIBLING, ICU)))
            )
        windows = []
        for _ in range(rng.randint(1, 20)):
            a = rng.uniform(0, 100)
            windows.append((a, a + rng.uniform(0.01, 20), 4.0))
        found, _ = _Runs(runs).beside_each(ELEMENT, windows)
        for (a, b, _), near in zip(windows, found):
            want = sorted(r for r in runs if r[2] != ELEMENT and r[0] < b and r[1] > a)
            assert sorted(near) == want, (a, b, near, want)


def test_a_late_element_does_not_revisit_the_runs_that_ended_before_it():
    """UX-1571 review: a query starts at the first run of each length class that can reach it, never at run 0."""
    from tools.bst_native_build_tracer import _Runs

    early = [(float(i), i + 0.5, SIBLING) for i in range(5000)] + [(0.0, 9000.0, ICU)]
    found, visits = _Runs(early).beside_each(ELEMENT, [(8000.0 + i, 8000.5 + i, 4.0) for i in range(10)])
    assert [len(near) for near in found] == [1] * 10
    assert visits <= 40, visits
