"""UX-1404: the capture's cuts are a dispatch input, written once."""

import re
import subprocess
from pathlib import Path

import yaml

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/real-project-capture.yml"

THE_EIGHT = (
    "components/_private/python3-flit-core.bst components/openssl.bst components/expat.bst "
    "components/bison.bst components/icu.bst components/doxygen.bst components/which.bst "
    "components/ninja.bst"
)


def _doc() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


def _inputs() -> dict:
    return _doc()[True]["workflow_dispatch"]["inputs"]


def _step() -> dict:
    steps = _doc()["jobs"]["capture"]["steps"]
    return next(s for s in steps if s.get("name") == "Compute the rebuild set")


def _cuts_expr() -> str:
    return _doc()["env"]["CUTS"]


def test_cuts_is_a_dispatch_input():
    assert "cuts" in _inputs()


def test_the_inputs_stay_within_the_limit():
    assert len(_inputs()) == 10  # UX-1858's `gate` is the tenth, the dispatch form's cap


def test_the_step_hardcodes_no_cut():
    run = _step()["run"]
    assert not re.search(r"--cut\s+[\"']?components/", run)
    assert "$CUTS" in run


def test_the_step_shell_is_bash():
    assert _step().get("shell") == "bash"


def test_the_env_reads_the_input_before_its_default():
    expr = _cuts_expr()
    assert expr.index("github.event.inputs.cuts") < expr.index("||")


def test_the_default_is_the_eight():
    default = re.search(r"\|\|\s*'([^']*)'", _cuts_expr()).group(1)
    assert default.split() == THE_EIGHT.split()


def _run_step(cuts: str, tmp_path: Path):
    script = tmp_path / "run.sh"
    script.write_text(_step()["run"], encoding="utf-8")
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    (tmp_path / "capture").mkdir(exist_ok=True)
    (fake / "python3").write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n', encoding="utf-8")
    (fake / "python3").chmod(0o755)
    env = {"PATH": f"{fake}:/usr/bin:/bin", "CUTS": cuts, "TARGET": "components/t.bst"}
    return subprocess.run(
        ["bash", "-eo", "pipefail", str(script)], cwd=tmp_path, env=env, capture_output=True, text=True, check=False
    )


def test_whitespace_only_cuts_fails_with_a_named_error(tmp_path):
    done = _run_step("   ", tmp_path)
    assert done.returncode != 0
    assert "cuts names no element" in done.stderr


def test_the_eight_expand_to_cut_args_plus_target(tmp_path):
    done = _run_step(THE_EIGHT, tmp_path)
    assert done.returncode == 0, done.stderr
    cuts = [a for a in done.stdout.split() if a.endswith(".bst")]
    assert cuts == [*THE_EIGHT.split(), "components/t.bst"]
