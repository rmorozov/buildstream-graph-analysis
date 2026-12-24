"""UX-3417: a baseline set too short for a band is named with its count, never called none."""

import json
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from test_a_cross_host_verdict_reads_against_the_median_ratio import BASE, HOST_A, _run, _scaled

from bga.cli import main

NONE_SUPPLIED = "no baseline set"


@pytest.mark.parametrize(
    ("count", "said"),
    [
        (0, "no baseline set was supplied, so no measured band was derived"),
        (1, "1 baseline run was supplied and a measured band needs 3"),
        (2, "2 baseline runs were supplied and a measured band needs 3"),
        (3, "the noise band from 3 baseline runs"),
    ],
)
def test_the_reason_names_the_count_supplied(tmp_path, capsys, count, said):
    pair = _run(tmp_path, "base", BASE, HOST_A), _run(tmp_path, "cand", _scaled(1.2), HOST_A)
    flags = list(pair)
    for i in range(count):
        flags += ["--baseline-run", _run(tmp_path, f"b{i}", _scaled(1 + i / 1000), HOST_A)]

    def output(*more):
        assert main(["compare", *flags, *more]) == 0
        return capsys.readouterr().out

    why = json.loads(output("--format", "json"))["verdict_provenance"]["rule"]["sentence"]
    assert said in why, why
    for text in (output(), output("--format", "ci-comment")):
        assert said in text
        assert (NONE_SUPPLIED in text) is (count == 0), text
