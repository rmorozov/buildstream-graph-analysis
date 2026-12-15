"""UX-2186: a log with no typed command - raw, `bga wrap`, a snapshot's own
`build.log` - qualifies its `Targets:` header from the log's Pipeline block.
"""

import json
import os
import shutil
import subprocess
import sys

import pytest

from tools import bst_extract_run as mod

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FIXTURE_PROJECT = os.path.join(REPO, "tests", "fixtures", "bst_show_project")

BST_AVAILABLE = shutil.which("bst") is not None
BST_SKIP_REASON = "bst not found on PATH - see docs/spec/ingestion-pipeline.md"

KEY = "9c5d6e59cc12b589673f9a09e8ad7294497096147804a04000cb4d74262dab68"


def _raw_log(header, names, status="cached"):
    entries = "".join(f"      {status} {KEY} {name} \n" for name in names)
    return f"    Targets:       {header}\n\nPipeline\n{entries}{'=' * 79}\n"


def _wrapped_log(header, names, status="cached"):
    prefix = "[wrapper][2026-01-01 00:00:00,000] INFO: "
    lines = ["Executing command: ./build.sh", f"    Targets:       {header}", "Pipeline"]
    lines += [f"   {status} {KEY} {name} " for name in names] + ["=" * 79]
    return "".join(prefix + line + "\n" for line in lines)


def _graph_targets(tmp_path, monkeypatch, text, log_format="raw", argv=None):
    seen = []

    def _fake(project_dir, targets, bst_bin="bst", bst_options=None):
        seen.append(list(targets))
        return {"elements": [], "dependencies": []}

    monkeypatch.setattr(mod, "extract_graph", _fake)
    log = tmp_path / "build.log"
    log.write_text(text)
    if argv is None:
        summary = mod.extract_run(str(tmp_path), str(log), str(tmp_path / "run"), log_format=log_format)
        assert summary["targets"] == seen[0]
    else:
        monkeypatch.setattr(sys, "argv", ["bga extract", *argv, str(tmp_path), str(log), str(tmp_path / "run")])
        assert mod.main() == 0
    return seen[0]


def test_a_raw_log_reaches_bst_show_qualified(tmp_path, monkeypatch):
    text = _raw_log("pkgs/dbus.bst", ["j.bst:k.bst:toolchain.bst", "j.bst:pkgs/dbus.bst"])
    assert _graph_targets(tmp_path, monkeypatch, text) == ["j.bst:pkgs/dbus.bst"]


def test_a_wrapped_log_with_a_two_word_status_reaches_bst_show_qualified(tmp_path, monkeypatch):
    text = _wrapped_log("x.bst, top.bst", ["top.bst", "a.bst:b.bst:x.bst"], status="fetch needed")
    assert _graph_targets(tmp_path, monkeypatch, text, log_format="wrapped") == ["a.bst:b.bst:x.bst", "top.bst"]


def test_two_junctions_shipping_one_name_each_keep_their_own(tmp_path, monkeypatch):
    text = _raw_log("x.bst, x.bst", ["j1.bst:x.bst", "j2.bst:x.bst"])
    assert sorted(_graph_targets(tmp_path, monkeypatch, text)) == ["j1.bst:x.bst", "j2.bst:x.bst"]


def test_a_name_two_projects_ship_is_refused_naming_both(tmp_path, monkeypatch):
    text = _raw_log("pkgs/zlib.bst", ["pkgs/zlib.bst", "j.bst:pkgs/zlib.bst"])
    with pytest.raises(RuntimeError) as refused:
        _graph_targets(tmp_path, monkeypatch, text)
    assert "pkgs/zlib.bst, j.bst:pkgs/zlib.bst" in str(refused.value)
    assert "--target" in str(refused.value)


def test_target_on_the_command_line_resolves_it(tmp_path, monkeypatch):
    text = _raw_log("pkgs/zlib.bst", ["pkgs/zlib.bst", "j.bst:pkgs/zlib.bst"])
    argv = ["--format", "raw", "--target", "j.bst:pkgs/zlib.bst"]
    assert _graph_targets(tmp_path, monkeypatch, text, argv=argv) == ["j.bst:pkgs/zlib.bst"]


def test_a_log_with_no_pipeline_block_stands_as_printed(tmp_path, monkeypatch):
    assert _graph_targets(tmp_path, monkeypatch, "    Targets:       x.bst\n") == ["x.bst"]


@pytest.mark.bst
@pytest.mark.skipif(not BST_AVAILABLE, reason=BST_SKIP_REASON)
def test_a_real_raw_log_of_a_junctioned_build_extracts_its_own_target(tmp_path):
    from tests.unit._bst_env import bst_env, isolated_bst_env

    log = tmp_path / "plain.log"
    env = isolated_bst_env(tmp_path / "home")
    with open(log, "w", encoding="utf-8") as out:
        rc = subprocess.run(
            ["bst", "--no-colors", "build", "subproj-junction.bst:libfoo.bst"],
            cwd=FIXTURE_PROJECT,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
            check=False,
        ).returncode
    assert rc == 0, log.read_text()[-2000:]
    assert "Targets:       libfoo.bst\n" in log.read_text()
    with bst_env(tmp_path / "home"):
        summary = mod.extract_run(FIXTURE_PROJECT, str(log), str(tmp_path / "run"), log_format="raw")
    with open(tmp_path / "run" / "graph.json", encoding="utf-8") as f:
        graph = json.load(f)
    assert summary["targets"] == ["subproj-junction.bst:libfoo.bst"]
    assert [e["uid"] for e in graph["elements"] if e.get("requested_target")] == ["subproj-junction.bst:libfoo.bst"]
