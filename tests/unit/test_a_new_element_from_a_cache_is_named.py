"""UX-3622: an element only one run has, taken from stored output, is named wherever a total or a passed gate is."""

import contextlib
import io
import json
import pathlib
import subprocess
import sys
import tempfile

import pytest

from bga.cli import main
from tests.unit.test_reused_elements_are_not_a_speedup import BASE, PARTLY, REPO, TOOK, S, _run

GATES = (
    "--fail-on-regression",
    "--fail-on-inefficient-additions",
    "--max-addition-stretch",
    "1",
    "--fail-on-efficiency-regression",
)


def _json(runs):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(["compare", *runs, "--allow-mismatch", "--format", "json"]) == 0
    return json.loads(out.getvalue())


NAMES = "the candidate took stored output for 1 element that the baseline did not build, so its build time is in no total: new.bst"


@pytest.fixture
def pair(tmp_path, capsys):
    """`(document, text, comment, exit code, stderr)` of the toy build with `new.bst` first in one run."""

    def go(new_us, taken, on="candidate", gates=GATES):
        folder = pathlib.Path(tempfile.mkdtemp(dir=tmp_path))
        plain = _run(folder, "plain", BASE)
        added = _run(folder, "added", {"new.bst": new_us, **BASE}, taken, {"new.bst": "new"})
        runs = [plain, added] if on == "candidate" else [added, plain]
        out = []
        for form in ("json", "text", "ci-comment"):
            assert main(["compare", *runs, "--allow-mismatch", "--format", form]) == 0
            out.append(capsys.readouterr().out)
        code = main(["compare", *runs, "--allow-mismatch", *gates])
        err = capsys.readouterr().err
        main(["compare", *runs, "--allow-mismatch", *gates, "--format", "ci-comment"])
        return json.loads(out[0]), out[1], out[2], capsys.readouterr().out, code, err

    return go


def test_every_surface_names_it_and_the_exit_code_stays(pair):
    document, text, comment, gated, code, err = pair(1 * S, {"new.bst": TOOK})
    assert document["reused_alone"] == {"elements": {"new.bst": "candidate"}, "baseline_us": 0, "candidate_us": S}
    assert "reused" not in document
    assert NAMES in text and NAMES in comment
    assert code == 0 and f"passed (marginal efficiency, whole-build efficiency, regression), but {NAMES}." in err
    rows = [line for line in gated.splitlines() if line.startswith("|") and "pass" in line]
    assert len(rows) == 3 and all("not judged: the build time of new.bst" in row for row in rows), gated


def test_one_that_was_built_is_judged_as_before(pair):
    document, text, _, gated, code, err = pair(90 * S, {})
    assert "reused_alone" not in document and "in no total" not in text + err + gated
    assert code != 0 and "gate FAILED" in err


def test_a_part_and_the_other_side_are_named_too(pair):
    document, text, *_ = pair(1 * S, {"new.bst": PARTLY}, on="baseline")
    assert (
        document["reused_alone"]["partly"] == {"new.bst": "baseline"} and document["reused_alone"]["baseline_us"] == S
    )
    assert "the baseline took stored output for some commands of 1 element that the candidate did not build" in text


def test_an_element_the_candidate_did_not_need_to_build_is_not_named(tmp_path):
    """Both graphs hold `new.bst` and the candidate had it cached: nothing of the change is unjudged."""
    before = {"new.bst": S, **BASE}
    runs = [_run(tmp_path, "a", before, {"new.bst": TOOK}), _run(tmp_path, "b", before)]
    trace = pathlib.Path(runs[1], "trace.json")
    document = json.loads(trace.read_text())
    document["spans"] = [span for span in document["spans"] if not span["task_key"].startswith("new.bst|")]
    trace.write_text(json.dumps(document))
    said = _json(runs)
    assert {row["presence"] for row in said["element_deltas"]["rows"] if row["element_uid"] == "new.bst"} == {
        "not_built_in_candidate"
    }
    assert "reused_alone" not in said
    # The other way round its build time is missing from what the gate reads.
    assert _json(runs[::-1])["reused_alone"]["elements"] == {"new.bst": "candidate"}


def test_a_failing_row_says_nothing_of_it_and_a_part_is_named_in_a_passing_one(pair):
    *_, gated, code, _err = pair(1 * S, {"new.bst": PARTLY}, gates=("--fail-on-regression", "--min-efficiency", "0.1"))
    assert code == 0 and gated.count("not judged: the build time of new.bst") == 2
    *_, gated, code, _err = pair(1 * S, {"new.bst": TOOK}, gates=("--min-efficiency", "2"))
    assert code == 5 and "FAIL" in gated and "not judged" not in gated


def test_only_the_gates_that_ran_are_called_passed(tmp_path, capsys):
    """`a.bst` set aside keeps the drop gate from its reading; the floor beside it is read."""
    both = {"new.bst": TOOK, "a.bst": TOOK}
    runs = [
        _run(tmp_path, "a", BASE),
        _run(tmp_path, "b", {"new.bst": S, **BASE, "a.bst": S}, both, dict.fromkeys(both, "new")),
    ]
    for gates, said in (((), None), (("--min-efficiency", "0.1"), "1 gate passed (whole-build efficiency)")):
        assert main(["compare", *runs, "--allow-mismatch", "--fail-on-efficiency-regression", *gates]) == 0
        err = capsys.readouterr().err
        assert "NOT APPLIED" in err and (said in err if said else "passed (" not in err)


def test_a_regression_beside_it_says_its_total_lacks_it(pair):
    *_, code, err = pair(60 * S, {"new.bst": PARTLY}, gates=GATES[:1])
    assert code == 4 and "in no total: new.bst" in err and "passed" not in err


def test_an_element_both_runs_have_is_not_in_it(tmp_path, capsys):
    pair = [_run(tmp_path, "a", BASE), _run(tmp_path, "b", {**BASE, "a.bst": S}, {"a.bst": TOOK}, {"a.bst": "new"})]
    assert main(["compare", *pair, "--format", "json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert document["reused"]["elements"] == {"a.bst": "candidate"} and "reused_alone" not in document


def test_the_page_names_it_beside_the_lead_and_without_one(pair):
    document, *_ = pair(1 * S, {"new.bst": TOOK})
    script = (
        "import { compareLead } from './bga/viewer/findings.js';"
        f"const c = {json.dumps(document)}; console.log(compareLead(c));"
        "console.log(compareLead({...c, verdict_kind: 'different_work'}));"
        "console.log(compareLead({...c, reused_alone: {elements: {}, partly: {'part.bst': 'candidate'}}}));"
        "delete c.reused_alone; console.log(compareLead(c))"
    )
    run = subprocess.run(
        ["node", "--input-type=module", "-e", script], cwd=REPO, capture_output=True, text=True, check=True
    )
    lead, alone, part, without = run.stdout.splitlines()
    assert "Not in either total: what building new.bst takes" in lead and alone.startswith("Not in either total")
    assert "what building part.bst takes" in part
    assert without and "new.bst" not in without


def test_a_stderr_with_no_room_moves_no_exit_code(tmp_path, monkeypatch):
    runs = [
        _run(tmp_path, "plain", BASE),
        _run(tmp_path, "added", {"new.bst": S, **BASE}, {"new.bst": TOOK}, {"new.bst": "new"}),
    ]
    asked = ["compare", *runs, "--allow-mismatch", "--fail-on-regression"]
    with open("/dev/full", "w") as full:
        command = [sys.executable, "-m", "bga.cli", *asked]
        assert subprocess.run(command, stdout=subprocess.DEVNULL, stderr=full, cwd=REPO).returncode == 0
        monkeypatch.setattr(sys, "stderr", full)
        assert main(asked) == 0
        full.flush()  # the interpreter's last act; a line still held would raise here, and exit 120
