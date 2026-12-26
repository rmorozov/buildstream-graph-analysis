"""UX-1438: `tail.json`'s `Plane 2 report` row names the parts of its wall.

Parts are sub-rows of the open phase: never top-level, so `tail_us` sums the
phases alone, and the records part carries the shard count and the largest
shard's record share.
"""

import ast
import inspect

import pytest

from bga import disclosure, progress, schemas
from tests.unit.test_the_records_parse_in_pid_shards import _log
from tools import bst_native_build_tracer as tracer

FIVE = {"records", "correlation", "fold", "opens wait", "declared-vs-used"}


def _report_row(tmp_path, monkeypatch, workers):
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: workers)
    monkeypatch.setenv("BGA_NO_PROGRESS", "1")
    progress.reset_ledger()
    with progress.timed("Plane 2 report"):
        tracer.load_and_summarize(_log(tmp_path / "raw.log"))
    return progress.ledger()["phases"]


def test_the_report_row_carries_its_parts_inside_its_wall(tmp_path, monkeypatch):
    phases = _report_row(tmp_path, monkeypatch, 3)
    assert [row["name"] for row in phases] == ["Plane 2 report"]
    parts = phases[0]["parts"]
    assert {part["name"] for part in parts} == FIVE
    assert sum(part["wall_us"] for part in parts) <= phases[0]["wall_us"]
    assert all(disclosure.VOCABULARIES["tail_part"].admits(part["name"]) for part in parts)


def test_a_part_is_not_a_top_level_row(tmp_path, monkeypatch):
    phases = _report_row(tmp_path, monkeypatch, 1)
    assert progress.tail_us(phases) == phases[0]["wall_us"]
    assert len(phases) == 1


def test_the_records_part_carries_workers_and_the_largest_shards_share(tmp_path, monkeypatch):
    records = next(p for p in _report_row(tmp_path, monkeypatch, 3)[0]["parts"] if p["name"] == "records")
    assert records["workers"] == 3
    assert 1 / 3 <= records["shard_records_max_share"] <= 1
    alone = next(p for p in _report_row(tmp_path, monkeypatch, 1)[0]["parts"] if p["name"] == "records")
    assert alone["workers"] == 1 and "shard_records_max_share" not in alone


def test_a_part_outside_a_phase_is_dropped():
    progress.reset_ledger()
    with progress.part("fold"):
        pass
    with progress.timed("analyze"):
        pass
    assert "parts" not in progress.ledger()["phases"][0]


@pytest.mark.parametrize("part", ["jobserver readers", "pool escapes"])
def test_the_jobservers_parts_sit_inside_the_report_phase(part):
    """`pool escapes` is a pass of its own over the raw log: 5.8 s of a 22.3 s row no part named."""
    tree = ast.parse(inspect.getsource(tracer.main))

    def names(node, attr):
        calls = [n for item in node.items for n in ast.walk(item.context_expr) if isinstance(n, ast.Call)]
        return [
            c.args[0].value
            for c in calls
            if getattr(c.func, "attr", "") == attr and c.args and isinstance(c.args[0], ast.Constant)
        ]

    timed = [n for n in ast.walk(tree) if isinstance(n, ast.With) and "Plane 2 report" in names(n, "timed")]
    assert len(timed) == 1
    inside = [n for n in ast.walk(timed[0]) if isinstance(n, ast.With) and part in names(n, "part")]
    every = [n for n in ast.walk(tree) if isinstance(n, ast.With) and part in names(n, "part")]
    assert len(inside) == len(every) == 1
    assert disclosure.VOCABULARIES["tail_part"].admits(part)


def test_the_escape_read_runs_under_its_part():
    tree = ast.parse(inspect.getsource(tracer.main))
    calls = lambda node: [n for n in ast.walk(node) if getattr(getattr(n, "func", None), "id", "") == "report_escapes"]
    held = [n for n in ast.walk(tree) if isinstance(n, ast.With) and "'pool escapes'" in ast.dump(n.items[0])]
    assert len(calls(tree)) == 1 and [len(calls(n)) for n in held] == [1]


def test_every_launch_refused_reports_the_one_pass_that_ran(tmp_path, monkeypatch):
    monkeypatch.setattr(tracer._Workers, "start", lambda self, *a: None)
    records = next(p for p in _report_row(tmp_path, monkeypatch, 3)[0]["parts"] if p["name"] == "records")
    assert records["workers"] == 1 and "shard_records_max_share" not in records


def test_a_partly_refused_start_counts_the_workers_that_parsed(tmp_path, monkeypatch):
    """Four shards: 2 and 3 refused, 1 started but lost in phase A - one worker parsed, as `fold` counts it."""
    start, parsed = tracer._Workers.start, tracer._Workers.parsed
    monkeypatch.setattr(
        tracer._Workers,
        "start",
        lambda self, job, shard=0, shards=1: start(self, job, shard, shards) if shard < 2 else None,
    )
    monkeypatch.setattr(
        tracer._Workers,
        "parsed",
        staticmethod(lambda job: None if job and job[1].endswith("-1.pickle") else parsed(job)),
    )
    parts = {p["name"]: p for p in _report_row(tmp_path, monkeypatch, 4)[0]["parts"]}
    assert parts["records"]["workers"] == parts["fold"]["workers"] == 1
    assert 1 / 4 <= parts["records"]["shard_records_max_share"] <= 1


def test_an_off_list_part_name_does_not_travel():
    for name in ("/home/someone/project/secret.bst", "fold"):
        document = schemas.stamp(
            {
                "producer": None,
                "build_wall_us": 1,
                "complete": True,
                "phases": [
                    {
                        "name": "Plane 2 report",
                        "wall_us": 9,
                        "peak_rss_bytes": 1,
                        "calls": [],
                        "stage": "after",
                        "parts": [{"name": name, "wall_us": 3}],
                    }
                ],
            },
            schemas.TAIL,
        )
        refused = disclosure.gaps("tail.json", schemas.TAIL, [document])
        assert bool(refused) == (name != "fold"), refused


def test_the_parts_travel_anonymized():
    document = schemas.stamp(
        {
            "producer": None,
            "build_wall_us": 1,
            "complete": True,
            "phases": [
                {
                    "name": "Plane 2 report",
                    "wall_us": 9,
                    "peak_rss_bytes": 1,
                    "calls": [],
                    "stage": "after",
                    "parts": [
                        {"name": "records", "wall_us": 4, "workers": 3, "shard_records_max_share": 0.4},
                        {"name": "fold", "wall_us": 3},
                    ],
                }
            ],
        },
        schemas.TAIL,
    )
    assert disclosure.gaps("tail.json", schemas.TAIL, [document]) == []
