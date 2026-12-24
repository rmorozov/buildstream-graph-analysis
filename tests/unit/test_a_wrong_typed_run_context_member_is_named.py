"""UX-3411: a run-context member of the wrong type is refused once, by the file's path and the member's name."""

import json
import pathlib
import shutil

import pytest

from bga import cli
from bga.exceptions import IngestionError
from bga.ingest.loader import _members, load_run_context

MACRO = pathlib.Path(__file__).resolve().parents[2] / "tests/fixtures/macro_micro/run"
WRONG = ("x", 4.5, True, 3, [], {}, ["x"], [3], {"PROCESS": "4"})
FITS = {
    int: lambda v: v == {} or type(v) is int,
    float: lambda v: v == {} or type(v) in (int, float),
    str: lambda v: v == {} or type(v) is str,
    dict: lambda v: type(v) is dict,
    "exclusive_resources": lambda v: v in ({}, [], ["x"]),
    "pipeline_overhead": lambda v: v in ({}, []),
    "resource_capacities": lambda v: v == {},
}


def _run(tmp_path, name, **members):
    run = tmp_path / name
    shutil.copytree(MACRO, run)
    path = run / "run-context.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), **members}))
    return run


def _cases():
    for member, kind in _members().items():
        fits = FITS.get(member) or FITS[getattr(kind, "__origin__", None) or kind]
        yield from ((member, value) for value in WRONG if not fits(value))
    yield from (("wall_clock", {"start_us": value}) for value in ("1", [], True))


@pytest.mark.parametrize("member, value", list(_cases()), ids=lambda v: json.dumps(v))
def test_every_member_is_checked_where_the_file_is_read(tmp_path, member, value):
    path = tmp_path / "run-context.json"
    path.write_text(json.dumps({member: value}))
    with pytest.raises(IngestionError) as refused:
        load_run_context(path)
    assert str(path) in str(refused.value) and member in str(refused.value)


@pytest.mark.parametrize(
    "member, value",
    [
        ("host_manifest", "x"),
        ("native_max_jobs", "4"),
        ("cpu_budget", "8"),
        ("resource_capacities", []),
        ("resource_capacities", {"PROCESS": "4"}),
        ("max_jobs", "4"),
        ("max_jobs", 4.0),
        ("host_cpu_count", "4"),
    ],
)
def test_analyze_and_compare_name_the_file_and_the_member(tmp_path, capsys, member, value):
    good, bad = _run(tmp_path, "good"), _run(tmp_path, "bad", **{member: value})
    for argv in (["analyze", str(bad)], ["compare", str(good), str(bad)]):
        assert cli.main(argv) != 0
        said = capsys.readouterr().err
        assert f"{bad}/run-context.json" in said and member in said, said
        assert "object has no attribute" not in said and "not supported between" not in said, said


def test_what_the_specification_draws_is_read(tmp_path):
    """Part 32.1's own block writes `{}` where a value goes, and `host` as an object."""
    spec = (MACRO.parents[3] / "docs/spec/specification.md").read_text(encoding="utf-8")
    block = spec.split("## 32.1 run-context/v9")[1].split("```json")[1].split("```")[0]
    path = tmp_path / "run-context.json"
    path.write_text(block)
    read = load_run_context(path)
    assert (read.host, read.max_jobs, read.build_class["type"]) == (None, None, "review")
    path.write_text('{"host": {"id": "runner-7"}, "cpu_budget": 2.5, "trace_epsilon_us": 50000.0}')
    read = load_run_context(path)
    assert (read.host, read.cpu_budget) == ({"id": "runner-7"}, 2.5)


def test_a_null_or_absent_member_reads_as_absent(tmp_path):
    path = tmp_path / "run-context.json"
    path.write_text("{}")
    absent = load_run_context(path)
    path.write_text(json.dumps(dict.fromkeys(_members())))
    assert load_run_context(path) == absent


def test_a_list_names_the_item(tmp_path):
    path = tmp_path / "run-context.json"
    path.write_text(json.dumps({"pipeline_overhead": [{}, "x"]}))
    with pytest.raises(IngestionError, match=r'pipeline_overhead\[1\] must be an object, not "x"'):
        load_run_context(path)
