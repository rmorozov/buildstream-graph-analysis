"""UX-1005 track C: `bga.cli._resolve_admission_wait` is the bridge
between a Plane 2 report's `jobserver_ledger` and `Analyzer.normalize`,
resolved ahead of `analyze()` so the wait can leave the BUILD span
(`bga/normalize/timestamps.py::normalize_trace`) rather than reach the
page unadjusted."""

import argparse
import json

import pytest

from bga.cli import _resolve_admission_wait
from bga.ingest.models import Graph, Trace
from bga.normalize.timestamps import normalize_trace
from bga.plane2 import SCHEMA
from tests.unit.test_normalize import _span
from tools.jobserver.ledger import ledger_reductions


def _args(**overrides):
    base = {"plane2": None, "no_plane2": False, "directory": None}
    base.update(overrides)
    return argparse.Namespace(**base)


def test_reads_the_admission_wait_off_an_explicit_plane2_report(tmp_path):
    report = tmp_path / "plane2.json"
    report.write_text(
        json.dumps(
            {
                "jobserver_ledger": [
                    {"event": "admission_wait", "element": "a.bst", "wait_us": 300},
                    {"event": "admission_wait", "element": "a.bst", "wait_us": 100},
                ],
            }
        )
    )

    result = _resolve_admission_wait(_args(plane2=str(report)))

    assert result == {"a.bst": 400}


def test_reads_the_admission_wait_a_v4_report_publishes(tmp_path):
    """UX-1524: `plane2/v4` carries the reduction and no raw ledger."""
    rows = [
        {"event": "admission_wait", "element": "a.bst", "wait_us": 300},
        {"event": "admission_wait", "element": "a.bst", "wait_us": 100},
        {"event": "admission_wait", "element": "b.bst", "wait_us": 7},
    ]
    report = tmp_path / "plane2.json"
    report.write_text(json.dumps({"schema": SCHEMA, "jobserver": 4, **ledger_reductions(rows, 4)}))

    assert _resolve_admission_wait(_args(plane2=str(report))) == {"a.bst": 400, "b.bst": 7}


def test_no_plane2_report_is_a_no_op():
    assert _resolve_admission_wait(_args()) == {}


def test_no_plane2_declined_is_a_no_op(tmp_path):
    report = tmp_path / "plane2.json"
    report.write_text(
        json.dumps({"jobserver_ledger": [{"event": "admission_wait", "element": "a.bst", "wait_us": 300}]})
    )

    assert _resolve_admission_wait(_args(plane2=str(report), no_plane2=True)) == {}


def test_a_report_with_no_admission_rows_is_empty(tmp_path):
    report = tmp_path / "plane2.json"
    report.write_text(json.dumps({"jobserver_ledger": []}))

    assert _resolve_admission_wait(_args(plane2=str(report))) == {}


@pytest.mark.parametrize("version", ["v3", "v4"])
def test_an_older_captures_wait_still_leaves_its_build_span(tmp_path, version):
    """`UX-2611` removed the mode, not its readers."""
    rows = [{"event": "admission_wait", "element": "a.bst", "wait_us": wait} for wait in (60_000, 40_000)]
    stored = {"jobserver_ledger": rows} if version == "v3" else ledger_reductions(rows, 4)
    path = tmp_path / "plane2.json"
    path.write_text(json.dumps({"schema": SCHEMA.replace("v4", version), "jobserver": 4, **stored}))
    waits = _resolve_admission_wait(_args(plane2=str(path)))
    trace, graph = Trace(spans=[_span("a.bst", 1_000_000, 500_000)]), Graph(elements=[], dependencies=[])
    old, new = (normalize_trace(trace, graph, admission_wait_by_element=wait)[0][0] for wait in (None, waits))
    assert (new.start_us - old.start_us, new.finish_us - old.finish_us) == (100_000, 0)
