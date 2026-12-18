"""UX-2223: a patched capture's run context, report and capture-context name the patch and the BuildStream it matched; a stock one carries nothing."""

import json
import os

import pytest

from bga import anonymize, cli, disclosure
from bga.bundle import _Anonymizer
from tools import bga_snapshot
from tools import bst_native_build_tracer as tracer
from tools.jobserver import bst_patch

VERSIONS = ("2.8.2", "unknown", "2.8.2.dev0+gabc")


def _traced(tmp_path, monkeypatch, *, patched, version="2.8.2", carried=None):
    """`capture run`'s argv through the tracer's `main`, preflight stubbed to `version`; `(exit, report, block, stderr)`."""
    monkeypatch.setattr(tracer, "run_traced_build", lambda *a, **k: 0)
    monkeypatch.setattr(tracer, "read_jobserver_metadata_for_build", lambda *a: (8, None, None, {}, {}, {}))
    monkeypatch.setattr(tracer, "bst_patch_preflight", lambda cmd, env, project: (list(cmd), version))
    monkeypatch.delenv(cli.JOBSERVER_SEED_TYPED_ENV, raising=False)
    monkeypatch.delenv("BGA_ADMISSION", raising=False)
    raw_log = tmp_path / "raw.log"
    raw_log.write_bytes(b"")
    output = tmp_path / "report.json"
    flags = ["--bst-patch", "jobserver"] if patched else []
    argv = ["capture", "run", "--raw-log", str(raw_log), "--jobserver", "4", *flags]
    argv += ["--bst-patch-version", carried] if carried is not None else []
    argv = cli._translate_capture_jobserver([*argv, str(tmp_path), str(output), "--", "bst", "build", "app.bst"])
    code = tracer.main(argv[1:])
    report = json.loads(output.read_text()) if output.exists() else {}
    return code, report, tracer._jobserver_block(report)


@pytest.mark.parametrize("version", VERSIONS)
def test_a_patched_run_context_reads_bst_patch_and_the_version_it_matched(tmp_path, monkeypatch, version):
    code, report, block = _traced(tmp_path, monkeypatch, patched=True, version=version)

    assert code == 0
    assert (block["bst_patch"], block["bst_patch_version"]) == ("jobserver", version)
    assert (report["bst_patch"], report["bst_patch_version"]) == ("jobserver", version)


def test_a_stock_capture_has_neither_key(tmp_path, monkeypatch):
    code, report, block = _traced(tmp_path, monkeypatch, patched=False)

    assert code == 0
    assert not {"bst_patch", "bst_patch_version"} & (report.keys() | block.keys())


def test_the_tracer_refuses_a_buildstream_that_changed_since_capture_context_named_it(tmp_path, monkeypatch, capsys):
    code, report, _ = _traced(tmp_path, monkeypatch, patched=True, version="2.8.2", carried="2.8.1")

    assert code == tracer.NO_BST_BUILD_EXIT and report == {}
    assert tracer.BST_PATCH_CHANGED.format("2.8.1", "2.8.2") in capsys.readouterr().err


def test_a_carried_version_that_agrees_runs(tmp_path, monkeypatch):
    code, report, _ = _traced(tmp_path, monkeypatch, patched=True, version="2.8.2", carried="2.8.2")

    assert (code, report["bst_patch_version"]) == (0, "2.8.2")


def _snapshot(tmp_path, monkeypatch, **kw):
    """`take_snapshot` with the tracer stubbed; `(capture-context text, the argv the tracer was handed)`."""
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    seen = {}

    def fake(capture_main, argv, snapshot, keep_raw):
        seen["argv"] = argv
        return 0

    monkeypatch.setattr(bga_snapshot, "_run_capture", fake)
    snapshot, _ = bga_snapshot.take_snapshot(str(project), ["bst", "build", "x.bst"], {}, jobserver="4", **kw)
    return (tmp_path / snapshot / "capture-context.txt").read_text(), seen["argv"]


@pytest.mark.parametrize("version", VERSIONS)
def test_a_patched_capture_context_names_the_patch_and_hands_the_tracer_the_same_version(
    tmp_path, monkeypatch, version
):
    text, argv = _snapshot(tmp_path, monkeypatch, bst_patch="jobserver", bst_patch_version=version)

    assert f"bst_patch: jobserver {version}" in text.splitlines()
    assert argv[argv.index("--bst-patch-version") + 1] == version


def test_a_stock_capture_context_has_no_bst_patch_line_and_the_tracer_no_version(tmp_path, monkeypatch):
    text, argv = _snapshot(tmp_path, monkeypatch)

    assert "bst_patch" not in text
    assert "--bst-patch-version" not in argv


def test_a_patched_capture_without_a_version_says_unknown_in_both(tmp_path, monkeypatch):
    text, argv = _snapshot(tmp_path, monkeypatch, bst_patch="jobserver")

    assert "bst_patch: jobserver unknown" in text.splitlines()
    assert argv[argv.index("--bst-patch-version") + 1] == "unknown"


class TestPreflightReturnsTheVersionTheCheckNamed:
    def _run(self, tmp_path, stderr_line):
        python = tmp_path / "pybin" / "python3.12"
        python.parent.mkdir()
        python.write_text(f"#!/bin/sh\nprintf '%s\\n' '{stderr_line}' >&2\nexit 0\n")
        python.chmod(0o755)
        script = tmp_path / "venv" / "bst"
        script.parent.mkdir()
        script.write_text(f"#!{python}\nfrom buildstream._frontend import cli\n")
        script.chmod(0o755)
        env = {"PATH": f"{script.parent}{os.pathsep}/usr/bin{os.pathsep}/bin"}
        return bst_patch.preflight(["bst", "build", "x.bst"], env, str(tmp_path))

    @pytest.mark.parametrize("version", VERSIONS)
    def test_the_check_line_version_is_returned_with_the_argv(self, tmp_path, version):
        line = f"bga: bst-patch: check passed on BuildStream {version}; 29 hooked sources matched"
        argv, got = self._run(tmp_path, line)

        assert got == version and argv[1] == bst_patch.__file__

    @pytest.mark.parametrize(
        "line",
        [
            "",
            "bga: bst-patch: check passed on BuildStream ; 29 hooked sources matched",
            "bga: bst-patch: check passed on BuildStream 2.8.2",
            "check passed on BuildStream 2.8.2; 29 hooked sources matched",
        ],
        ids=["absent", "no version", "no semicolon", "no prefix"],
    )
    def test_a_passing_check_with_no_usable_line_reads_unknown(self, tmp_path, line):
        assert self._run(tmp_path, line)[1] == "unknown"


@pytest.mark.parametrize("version", VERSIONS)
def test_no_version_the_check_can_name_makes_the_export_refuse(tmp_path, version):
    block = {"mode": "n", "ceiling": 4, "bst_patch": "jobserver", "bst_patch_version": version}
    assert disclosure.gaps("run-context.json", "run-context/v9", [{"jobserver": block}]) == []
    pmap = anonymize.PseudonymMap(str(tmp_path / "map.json"))
    trie = disclosure.compile_policy(disclosure.POLICIES["run-context/v9"])
    out = _Anonymizer(b"k" * 32, pmap).rewrite("run-context/v9", trie, {"jobserver": block})["jobserver"]
    kept = version in ("2.8.2", "unknown")
    assert (out["bst_patch_version"] == version) is kept
    assert out["bst_patch"] == "jobserver"
