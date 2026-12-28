"""UX-2840: a capture that holds any parallelism finding exports anonymized, and an id no producer writes refuses."""

import json
import pathlib
import re

import pytest

from bga import anonymize, bundle, disclosure, plane2
from tests.unit.test_a_jobserver_capture_exports_anonymized import _decoded
from tests.unit.test_an_anonymized_bundle_trips_on_a_leftover_name import _snapshot

REPO = pathlib.Path(__file__).resolve().parents[2]
TRACER = (REPO / "tools/bst_native_build_tracer.py").read_text(encoding="utf-8")


def _finding(finding):
    return lambda report: report["per_element_parallelism"][0].update(findings=[finding])


def _export(tmp_path, plant):
    snapshot = _snapshot(tmp_path / "project", "macro_micro", {"plane2.json": plant})
    pmap = anonymize.PseudonymMap(str(tmp_path / "anon" / "map.json"))
    path, _ = bundle.export_anonymized(
        str(snapshot), bytes(range(32)), pmap, str(tmp_path / "out.tar.gz"), approve=lambda screen: True
    )
    return json.loads(_decoded(path)["capture/plane2.json"])


@pytest.mark.parametrize(
    "finding",
    ["overlap_exceeds_granted_width", "pinned_to_one_job", "granted_width_unknown", "underachieved_requested_jobs"],
)
def test_a_capture_with_the_finding_exports_and_keeps_it(finding, tmp_path):
    rows = _export(tmp_path, _finding(finding))["per_element_parallelism"]
    assert [finding] in [row["findings"] for row in rows]


def test_an_id_no_producer_writes_refuses(tmp_path):
    with pytest.raises(bundle.BundleError, match="not on its allowlist"):
        _export(tmp_path, _finding("falcon_width"))


def test_an_element_scored_against_its_granted_width_exports(tmp_path):
    """UX-2715: `jobs_denominator` holds a word once a capture's graph grants an element a width."""

    def scored(report):
        names = [row["element"] for row in report["per_element_parallelism"]]
        assert plane2.apply_resolved_widths(report, dict.fromkeys(names, 4)) == len(names) > 0

    rows = _export(tmp_path, scored)["per_element_parallelism"]
    assert {row["jobs_denominator"] for row in rows} == {plane2.GRAPH_DENOMINATOR}


def test_the_set_holds_every_id_the_producers_write():
    named = {value for name, value in vars(plane2).items() if name.endswith("_FINDING")}
    written = set(re.findall(r'findings\.append\("(\w+)"\)', TRACER))
    assert len(written) == 2 and len(named) == 3
    assert named | written == disclosure.VOCABULARIES["parallelism_finding"].allowed
