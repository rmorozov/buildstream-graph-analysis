"""UX-1856: example 10's escapes are named gate off and held gate on; `check_pool_escapes.py` fails either way round."""

import importlib.util
import json
import pathlib

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = REPO / "examples/10-jobserver/check_pool_escapes.py"
_spec = importlib.util.spec_from_file_location("check_pool_escapes", SCRIPT)
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)

OFF = "jsgate.so is not staged in the bind (BST_TRACE_JSGATE=off)"
ARGV, MAKEFILE = {"width": 8, "pid": 3}, {"width": None, "pid": 4}


def _plane2(escapes, gate):
    return {"jobserver_escapes": escapes, "jobserver_gate": {"ceiling": 4, "gate": gate}}


def _files(tmp_path, **over):
    """The five arguments as CI's step writes them, each replaceable by name."""
    docs = {
        "escapes": _plane2({"p/escape-argv.bst": [ARGV], "p/escape-makefile.bst": [MAKEFILE]}, OFF),
        "auto": _plane2({}, "staged"),
        "analyze": {"findings": [{"id": "pool-escape", "elements": ["escape-argv.bst", "escape-makefile.bst"]}]},
        "relayed": _plane2({"escape-makefile.bst": [MAKEFILE]}, OFF),
        "gated": _plane2({}, "staged"),
    }
    docs.update(over)
    paths = []
    for name, doc in docs.items():
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(doc))
        paths.append(str(path))
    return ["check_pool_escapes.py", *paths]


def test_the_ci_captures_pass(tmp_path):
    assert check.main(_files(tmp_path)) == 0


@pytest.mark.parametrize(
    "over",
    [
        {"gated": _plane2({"escape-argv.bst": [ARGV]}, "staged")},
        {"gated": _plane2({"escape-makefile.bst": [MAKEFILE]}, "staged")},
        {"gated": _plane2({}, OFF)},
        {"escapes": _plane2({"escape-argv.bst": [ARGV], "escape-makefile.bst": [MAKEFILE]}, "staged")},
        {"relayed": _plane2({"escape-makefile.bst": [MAKEFILE]}, "staged")},
    ],
    ids=["gated-argv-named", "gated-makefile-named", "gated-not-staged", "escapes-gated", "relayed-gated"],
)
def test_a_gated_escape_or_a_gate_in_a_gate_off_capture_fails(tmp_path, over, capsys):
    assert check.main(_files(tmp_path, **over)) == 1
    assert "check_pool_escapes:" in capsys.readouterr().err


def test_the_ci_step_runs_the_escape_captures_gate_off_and_hands_the_gated_one_to_the_check():
    jobs = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())["jobs"]
    [step] = [s for s in jobs["bst-examples"]["steps"] if s.get("name", "").startswith("Capture 10-jobserver's pool")]
    captures = [line for line in step["run"].splitlines() if "bga capture run" in line]
    assert [("BST_TRACE_JSGATE=off" in line, line.split("--run-dir ")[1].split()[0]) for line in captures] == [
        (True, '"$OUT/run-escapes"'),
        (True, '"$OUT/run-relayed"'),
        (False, '"$OUT/run-gated"'),
    ]
    assert '"$OUT/plane2-relayed.json" "$OUT/plane2-gated.json"' in step["run"]
