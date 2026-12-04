"""UX-1654: a DTLTO backend `clang -fthinlto-index=` belongs to the `ld.lld` that spawned it.

holds: a 12-module DTLTO link owns its serial stretch (one owner, not 12 backend signatures) and reads peak
work concurrency 12, not 13; a backend with no lld ancestor stays a compile; an in-process link is unchanged;
`bga-token`, the distributor, is orchestration; the same holds through `Plane2Fold` shards, the link in any of
them; every work ancestor of a backend (the clang driver above the link) stops counting while it waits; a link
spelled `lld` or `ld.lld-17` is a link; a skewed link end, another sandbox's pid, another element's link and
nested links are read right.
"""

import pytest

from tools.bst_native_build_tracer import (
    SERIAL_OWNERS_SHOWN,
    Plane2Fold,
    _uncovered,
    classify_binary,
    compute_per_element_parallelism,
    summarize,
)

ELEMENT = "toolchain/app.bst"
LINK = "/usr/bin/ld.lld -o app -plugin-opt=dtlto-distributor=bga-token m0.o m1.o"
MODULES = 12


def _record(pid, ppid, cmd, start, end, element=ELEMENT):
    return {
        "open": False,
        "element": element,
        "start_ts": start,
        "end_ts": end,
        "cmd": cmd,
        "pid": pid,
        "ppid": ppid,
        "duration_s": end - start,
    }


def _backend(pid, ppid, n, start, end):
    cmd = (
        f"/usr/bin/clang -c --target=x86_64-unknown-linux-gnu -O2 -faddrsig -ffunction-sections m{n}.o "
        f"-fthinlto-index=m{n}.1.{pid}.native.o.thinlto.bc -o m{n}.1.{pid}.native.o"
    )
    return _record(pid, ppid, cmd, start, end)


def _dtlto(parallel):
    """ld.lld 0-100 -> bga-token -> 12 backends: all alive 10-90 at once, or one after another."""
    rows = [_record(1, 0, "/bin/sh -c build", 0.0, 100.0), _record(10, 1, LINK, 0.0, 100.0)]
    rows.append(_record(11, 10, "bga-token dtlto --jobs 12", 5.0, 95.0))
    for n in range(MODULES):
        start = 10.0 if parallel else 10.0 + 6.0 * n
        rows.append(_backend(100 + n, 11, n, start, 90.0 if parallel else start + 6.0))
    return rows


def _row(records, windows=None):
    (row,) = compute_per_element_parallelism(records, windows)
    return row


def _serial(cores):
    return {ELEMENT: [(2.0 * i, 2.0 * i + 2.0, cores, 4.0) for i in range(50)]}


def test_a_dtlto_link_reads_its_backends_as_work_not_beside_the_link():
    row = _row(_dtlto(parallel=True))
    assert row["peak_work_concurrency"] == MODULES, row
    assert row["work_process_count"] == MODULES + 1, row


def test_a_dtlto_link_owns_its_serial_stretch_not_twelve_backend_signatures():
    row = _row(_dtlto(parallel=False), _serial(1.0))
    assert row["serial_owners"][0]["signature"].startswith("/usr/bin/ld.lld -o app"), row
    assert not any("fthinlto-index" in o["signature"] for o in row["serial_owners"]), row["serial_owners"]
    assert row["serial_owners"][0]["wall_s"] == pytest.approx(100.0), row


def test_a_backend_with_no_lld_ancestor_stays_a_compile():
    rows = [_record(1, 0, "/bin/sh -c build", 0.0, 100.0)]
    rows += [_backend(100 + n, 1, n, 10.0 + 6.0 * n, 16.0 + 6.0 * n) for n in range(MODULES)]
    row = _row(rows, _serial(1.0))
    assert len(row["serial_owners"]) == SERIAL_OWNERS_SHOWN, row["serial_owners"]
    assert all("fthinlto-index" in o["signature"] for o in row["serial_owners"]), row["serial_owners"]
    assert row["peak_work_concurrency"] == 1 and row["work_process_count"] == MODULES, row


def test_a_separate_thin_link_build_leaves_its_backends_beside_the_link():
    rows = [
        _record(1, 0, "/bin/sh -c build", 0.0, 100.0),
        _record(10, 1, "/usr/bin/ld.lld --thinlto-index-only", 0.0, 8.0),
    ]
    rows += [_backend(100 + n, 1, n, 10.0 + 6.0 * n, 16.0 + 6.0 * n) for n in range(MODULES)]
    row = _row(rows, _serial(1.0))
    backends = [o for o in row["serial_owners"] if "fthinlto-index" in o["signature"]]
    assert len(backends) == len(row["serial_owners"]) - 1 == SERIAL_OWNERS_SHOWN - 1, row["serial_owners"]
    assert row["work_process_count"] == MODULES + 1, row


def test_a_backend_whose_parent_pid_was_a_finished_link_is_not_its_child():
    rows = [_record(1, 0, "/bin/sh -c build", 0.0, 100.0), _record(10, 1, "/usr/bin/ld.lld -o app", 0.0, 8.0)]
    rows += [_record(10, 1, "/bin/sh -c again", 20.0, 100.0), _backend(100, 10, 0, 30.0, 40.0)]
    row = _row(rows, _serial(1.0))
    assert "fthinlto-index" in row["serial_owners"][0]["signature"], row["serial_owners"]


def test_an_in_process_thinlto_link_is_one_work_process():
    rows = [_record(1, 0, "/bin/sh -c build", 0.0, 100.0), _record(10, 1, "/usr/bin/ld.lld -o app m0.o", 5.0, 95.0)]
    row = _row(rows, _serial(1.0))
    assert row["peak_work_concurrency"] == 1 and row["work_process_count"] == 1, row
    assert row["work_process_lifetime_s"] == pytest.approx(90.0), row
    assert row["serial_owners"][0]["signature"].startswith("/usr/bin/ld.lld"), row


def test_the_distributor_is_orchestration():
    assert classify_binary("bga-token") == "orchestration"


def _in(rows, invocation):
    return [{**r, "invocation": invocation} for r in rows]


def _beneath(link_cmd, link_end=100.0, backend_end=90.0, driver=False):
    """make -> [clang driver ->] link -> bga-token -> 12 backends, all in one element."""
    rows = [_record(1, 0, "make -j4", 0.0, 100.0)]
    parent = 1
    if driver:
        rows.append(_record(5, 1, "/usr/bin/clang -flto=thin -fuse-ld=lld -o app m.o", 0.0, 100.0))
        parent = 5
    rows += [_record(10, parent, link_cmd, 0.0, link_end), _record(11, 10, "bga-token dtlto", 5.0, 95.0)]
    return rows + [_backend(100 + n, 11, n, 10.0, backend_end) for n in range(MODULES)]


def test_the_clang_driver_above_the_link_stops_counting_while_it_waits():
    row = _row(_beneath(LINK, driver=True))
    assert row["peak_work_concurrency"] == MODULES and row["work_process_count"] == MODULES + 2, row


@pytest.mark.parametrize("linker", ["/usr/bin/lld", "/usr/bin/ld.lld-17"])
def test_a_link_spelled_lld_or_with_a_version_suffix_is_a_link_and_work(linker):
    assert classify_binary(linker.rsplit("/", 1)[1]) == "work"
    row = _row(_beneath(f"{linker} -o app m.o"))
    assert row["peak_work_concurrency"] == MODULES and row["work_process_count"] == MODULES + 1, row


def test_a_link_that_ends_a_moment_before_its_backends_is_still_their_link():
    row = _row(_beneath(LINK, link_end=89.9), _serial(1.0))
    assert row["peak_work_concurrency"] == MODULES, row
    assert not any("fthinlto-index" in o["signature"] for o in row["serial_owners"]), row["serial_owners"]


def test_a_backend_beneath_an_lld_in_another_sandbox_is_not_its_child():
    rows = _in([_record(1, 0, "make", 0.0, 100.0), _record(10, 1, LINK, 0.0, 100.0)], "box-a")
    rows += _in([_record(1, 0, "make", 0.0, 100.0), _backend(100, 10, 0, 10.0, 20.0)], "box-b")
    row = _row(rows, _serial(1.0))
    assert row["peak_work_concurrency"] == 2, row
    assert sum("fthinlto-index" in o["signature"] for o in row["serial_owners"]) == 1, row["serial_owners"]


def test_a_backend_beneath_another_elements_lld_is_not_its_child():
    rows = _in([_record(1, 0, "make", 0.0, 100.0), _record(10, 1, LINK, 0.0, 100.0)], "box")
    rows += _in([_backend(100, 10, 0, 10.0, 20.0)], "box")
    rows[-1]["element"] = "other.bst"
    by_element = {r["element"]: r for r in compute_per_element_parallelism(rows, {"other.bst": _serial(1.0)[ELEMENT]})}
    other = by_element["other.bst"]
    assert "fthinlto-index" in other["serial_owners"][0]["signature"], other["serial_owners"]
    assert by_element[ELEMENT]["work_process_lifetime_s"] == pytest.approx(100.0), by_element[ELEMENT]


def test_nested_links_split_every_work_ancestor_not_just_the_nearest_link():
    rows = [_record(1, 0, "make", 0.0, 100.0), _record(10, 1, LINK, 0.0, 100.0)]
    rows += [_record(11, 10, "bga-token x", 5.0, 95.0), _backend(100, 11, 0, 10.0, 90.0)]
    rows += [_record(20, 100, "/usr/bin/ld.lld -o inner m.o", 20.0, 80.0), _backend(200, 20, 1, 30.0, 70.0)]
    row = _row(rows, _serial(1.0))
    assert row["peak_work_concurrency"] == 2 and row["work_process_count"] == 4, row
    assert row["work_process_lifetime_s"] == pytest.approx(120.0), row


def test_a_busy_stretch_past_the_interval_leaves_no_piece_beyond_it():
    assert _uncovered(0.0, 10.0, [(12.0, 15.0)]) == [(0.0, 10.0)]
    assert _uncovered(0.0, 10.0, [(2.0, 4.0), (3.0, 12.0)]) == [(0.0, 2.0)]


@pytest.mark.parametrize("link_first", [True, False])
def test_a_merged_shard_reads_the_link_whichever_shard_holds_it(link_first):
    records = _dtlto(parallel=True)
    row = next(r for r in summarize(records)["per_element_parallelism"] if r["element"] == ELEMENT)
    assert row["peak_work_concurrency"] == MODULES, row
    other = [
        _record(1, 0, "make -j1", 0.0, 10.0, "other.bst"),
        _record(2, 1, "/usr/bin/cc1 a.c", 0.0, 10.0, "other.bst"),
    ]
    partials = []
    for shard in (records, other) if link_first else (other, records):
        fold = Plane2Fold()
        for record in shard:
            fold.add(dict(record))
        partials.append(fold.partial())
    merged = Plane2Fold.merge(partials).report()["per_element_parallelism"]
    assert {r["element"]: r["peak_work_concurrency"] for r in merged} == {ELEMENT: MODULES, "other.bst": 1}


def test_a_reused_distributor_pid_resolves_to_the_instance_alive_at_the_backends_start():
    """Codex on #376: link A 0-100, its distributor pid 11 at 1-25 with a backend at 10-20; pid 11 reused under B."""
    link_b = "/usr/bin/ld.lld -o other m9.o"
    rows = [_record(1, 0, "/bin/sh -c build", 0.0, 100.0), _record(10, 1, LINK, 0.0, 100.0)]
    rows += [_record(11, 10, "bga-token dtlto", 1.0, 25.0), _backend(100, 11, 0, 10.0, 20.0)]
    rows += [_record(12, 1, link_b, 50.0, 90.0), _record(11, 12, "bga-token dtlto", 55.0, 85.0)]
    row = _row(rows, _serial(1.0))
    assert row["work_process_lifetime_s"] == pytest.approx(140.0), row  # A 100 less its backend 10, B 40, backend 10
    assert not any("fthinlto-index" in o["signature"] for o in row["serial_owners"]), row["serial_owners"]
