"""UX-1681: `report` on a capture's kept raw log, invocation log, Plane 1 log and CPU samples gives the
report `run` derived in-job from the same four files, byte for byte, CPU windows included."""

import json
import pathlib
import subprocess

from tests.unit.test_the_fold_merges_from_sandbox_shards import _capture
from tools import bst_native_build_tracer as tracer

REPO = pathlib.Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "real-project-capture.yml"


def _rederived(capsys, log, invocations, plane1, samples):
    argv = ["report", log, "--json", "--invocations", invocations, "--plane1-log", plane1, "--cpu-samples", samples]
    assert tracer.main(argv) == 0
    return json.loads(capsys.readouterr().out)


def test_report_on_the_kept_files_equals_the_in_job_report(tmp_path, capsys):
    log, invocations, plane1, samples = _capture(tmp_path)
    in_job = tracer.load_and_summarize(
        log, invocation_log_path=invocations, plane1_log_path=plane1, cpu_samples_path=samples
    )
    rederived = _rederived(capsys, log, invocations, plane1, samples)
    assert json.dumps(rederived, indent=2) == json.dumps(json.loads(json.dumps(in_job)), indent=2)


def test_the_samples_change_the_report(tmp_path, capsys):
    """Without this the equality above could hold on a report that never read the samples."""
    log, invocations, plane1, samples = _capture(tmp_path)
    without = tracer.load_and_summarize(log, invocation_log_path=invocations, plane1_log_path=plane1)
    assert _rederived(capsys, log, invocations, plane1, samples) != json.loads(json.dumps(without))


def test_a_missing_samples_file_is_an_error_not_a_report_without_windows(tmp_path, capsys):
    log, invocations, plane1, _samples = _capture(tmp_path)
    assert tracer.main(["report", log, "--json", "--cpu-samples", str(tmp_path / "typo.jsonl")]) == 1
    assert "CPU samples not found" in capsys.readouterr().err


def test_run_keeps_the_samples_where_asked(tmp_path):
    class Args:
        cpu_samples = str(tmp_path / "kept.jsonl")
        project_dir = str(tmp_path)

    assert tracer._cpu_samples_path(Args) == Args.cpu_samples


def test_the_capture_workflow_keeps_the_samples_and_names_the_re_derive_command():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "--cpu-samples capture/element-cpu-samples.jsonl" in text
    assert "bst_native_build_tracer report native-trace.log" in text


def _note(tmp_path, retried):
    """The publish step's note block, run by bash in a capture directory with or without a plain retry."""
    text = WORKFLOW.read_text(encoding="utf-8")
    start = text.index("              # UX-1681: the artifact above already holds")
    end = text.index("} > capture/native-trace.log.omitted") + len("} > capture/native-trace.log.omitted")
    script = text[start:end].replace("${{ github.run_id }}", "1")
    (tmp_path / "capture").mkdir()
    if retried:
        (tmp_path / "capture" / "build-traced.log").write_text("")
    subprocess.run(["bash", "-c", "trace_bytes=9\n" + script], cwd=tmp_path, check=True)
    return (tmp_path / "capture" / "native-trace.log.omitted").read_text(encoding="utf-8")


def test_the_note_names_the_traced_builds_log_after_a_plain_retry(tmp_path):
    """Codex on #389: a retry writes its own build.log; the trace belongs to build-traced.log."""
    note = _note(tmp_path, retried=True)
    assert "--plane1-log build-traced.log" in note and "> native-report-traced-only.json" in note


def test_the_note_names_build_log_when_the_traced_build_stood(tmp_path):
    note = _note(tmp_path, retried=False)
    assert "--plane1-log build.log" in note and "> native-report.json" in note
