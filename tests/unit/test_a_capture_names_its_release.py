"""UX-4007: a capture keeps the release its pipeline declared, and no comparison reads it."""

import json
import pathlib
import shutil
import subprocess
import sys

import pytest

from bga import anonymize, cli, disclosure
from bga.bundle import _Anonymizer
from tools import _run_context_common as common
from tools import bst_extract_run as extract

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = REPO / "tests/fixtures/macro_micro/run"


def _produce(module, tmp_path, monkeypatch, *flags, env=None):
    log = tmp_path / "build.log"
    log.write_text("[00:00:00] SUCCESS Build\n")
    monkeypatch.delenv("BGA_RELEASE", raising=False)
    if env is not None:
        monkeypatch.setenv("BGA_RELEASE", env)
    out = tmp_path / "run-context.json"
    done = subprocess.run(
        [sys.executable, "-m", module, str(log), str(out), "--start-time", "2026-12-27T00:00:00Z", *flags],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert out.exists(), done.stderr
    return json.loads(out.read_text())


@pytest.mark.parametrize(
    "flags, env, kept",
    [
        ((), None, None),
        ((), "", None),
        ((), "  ", None),
        ((), "27.1.0", "27.1.0"),
        ((), " 27.1.0\n", "27.1.0"),
        (("--release", "27.1.1"), None, "27.1.1"),
        (("--release", "27.1.1"), "27.1.0", "27.1.1"),
    ],
)
def test_the_flag_and_the_variable_reach_the_file(tmp_path, monkeypatch, flags, env, kept):
    context = _produce("tools.bst_run_context", tmp_path, monkeypatch, *flags, env=env)
    assert context.get("release") == kept and ("release" in context) == (kept is not None)
    assert "build_class" not in context


@pytest.mark.parametrize("flags, env, kept", [((), "27.1.0", "27.1.0"), (("--release", "27.1.1"), "x", "27.1.1")])
def test_the_producer_a_snapshot_uses_keeps_it_too(tmp_path, monkeypatch, flags, env, kept):
    monkeypatch.setattr(extract, "extract_graph", lambda *a, **k: {"elements": [], "dependencies": []})
    monkeypatch.setenv("BGA_RELEASE", env)
    log = tmp_path / "build.log"
    log.write_text("    Targets:       x.bst\n")
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path), str(log), str(tmp_path / "run"), "--format", "raw", *flags])
    assert extract.main() == 0
    assert json.loads((tmp_path / "run" / "run-context.json").read_text())["release"] == kept


def _run(tmp_path, name, release, kind="night"):
    run = tmp_path / name
    shutil.copytree(RUN, run)
    path = run / "run-context.json"
    context = json.loads(path.read_text())
    common.add_build_class(context, build_type=kind)
    common.add_release(context, release)
    path.write_text(json.dumps(context))
    return run


def test_two_releases_of_one_class_are_one_population(tmp_path, monkeypatch, capsys):
    """Three nights of 27.0.0 are the band of a 28.0.0 night."""
    monkeypatch.delenv("BGA_RELEASE", raising=False)
    (tmp_path / "project.conf").write_text("name: x\n")
    runs = [
        _run(tmp_path / ".bga/runs" / f"2026090{day}T000000Z", "run", release)
        for day, release in enumerate(("27.0.0", "27.0.0", "27.0.0", None, "28.0.0"), 1)
    ]
    assert cli.main(["compare", str(runs[3]), str(runs[4]), "--band-from-class", "--format", "json"]) == 0
    document = json.loads(capsys.readouterr().out)
    assert len(document["baseline_band_sources"]) == 3
    assert document["build_class_comparison"]["status"] == "same"


def test_the_report_names_it_only_where_it_was_declared(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("BGA_RELEASE", raising=False)
    marked, plain = _run(tmp_path, "a", "27.1.0"), _run(tmp_path, "b", None)
    assert cli.main(["analyze", str(marked)]) == 0
    assert "\nRelease: 27.1.0\n" in capsys.readouterr().out
    assert cli.main(["analyze", str(plain)]) == 0
    assert "\nRelease:" not in capsys.readouterr().out
    assert cli.main(["analyze", str(marked), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["run_instance"]["release"] == "27.1.0"


def test_an_anonymized_export_replaces_it(tmp_path):
    trie = disclosure.compile_policy(disclosure.POLICIES["run-context/v9"])
    walk = _Anonymizer(b"k" * 32, anonymize.PseudonymMap(str(tmp_path / "map.json")))
    out = walk.rewrite("run-context/v9", trie, {"release": "acme-27.1.0"})
    assert out["release"] and "acme" not in out["release"] and "27.1" not in out["release"]
