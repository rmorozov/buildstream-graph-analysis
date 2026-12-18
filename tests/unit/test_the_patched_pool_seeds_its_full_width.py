"""UX-2211 (MVP slice): under `--bst-patch jobserver` the vault opens at
`max(0, capped_width(ceiling, share) - 1)` whatever `--builders` says; an
unpatched run keeps UX-858's seed. Read at `run_traced_build`'s seed.
"""

import json
import os

import pytest

from bga import cli
from tools import bga_snapshot
from tools import bst_native_build_tracer as tracer

CORES = 16
SHARES = (1.0, 0.5, 0.05)


def _seed_through_main(tmp_path, monkeypatch, *, patched, builders, share, jobserver="auto", typed=None):
    """`capture run`'s argv through the cli translation and the tracer's `main`; the seed `run_traced_build` gets."""
    seen = {}

    def fake_run_traced_build(project_dir, cmd, raw_log_path, wrapped_log_path=None, **kwargs):
        seen["seed"] = kwargs["jobserver_seed"]
        return 0

    monkeypatch.delenv(cli.JOBSERVER_SEED_TYPED_ENV, raising=False)
    monkeypatch.delenv("BGA_ADMISSION", raising=False)
    monkeypatch.setattr(tracer, "usable_cpus", lambda: CORES)
    monkeypatch.setattr(tracer, "read_jobserver_metadata_for_build", lambda *a: (8, None, None, {}, {}, {}))
    monkeypatch.setattr(tracer, "run_traced_build", fake_run_traced_build)
    monkeypatch.setattr(tracer, "bst_patch_preflight", lambda cmd, env, project: (list(cmd), "2.8.2"))
    monkeypatch.setattr(tracer, "opening_share", lambda: share)
    raw_log = tmp_path / "raw.log"
    raw_log.write_bytes(b"")
    output = tmp_path / "report.json"
    flags = ["--bst-patch", "jobserver"] if patched else []
    flags += ["--jobserver-seed", str(typed)] if typed is not None else []
    bst = ["bst", *(["--builders", str(builders)] if builders else []), "build", "app.bst"]
    argv = ["capture", "run", "--raw-log", str(raw_log), "--jobserver", jobserver, *flags]
    argv = cli._translate_capture_jobserver([*argv, str(tmp_path), str(output), "--", *bst])
    assert tracer.main(argv[1:]) == 0
    return seen["seed"], tracer._jobserver_block(json.loads(output.read_text()))


@pytest.mark.parametrize(
    "share, seed, bound", [(1.0, 15, "cores"), (0.5, 7, "cgroup"), (0.05, 0, "cgroup")], ids=lambda v: str(v)
)
def test_the_patched_auto_seed_is_the_ceiling_less_one_with_or_without_builders(
    tmp_path, monkeypatch, share, seed, bound
):
    for builders in (16, None):
        got, block = _seed_through_main(tmp_path, monkeypatch, patched=True, builders=builders, share=share)
        assert got == seed, (builders, share)
        assert (block["seed"], block["seed_bound"]) == (seed, bound)


def test_the_floor_holds_at_a_share_below_one_slot(tmp_path, monkeypatch):
    got, _ = _seed_through_main(tmp_path, monkeypatch, patched=True, builders=16, share=0.05)
    assert got == 0


@pytest.mark.parametrize("share, seed", [(1.0, 0), (0.5, 0)])
def test_unpatched_builders_16_on_16_cores_keeps_cores_less_builders(tmp_path, monkeypatch, share, seed):
    got, _ = _seed_through_main(tmp_path, monkeypatch, patched=False, builders=16, share=share)
    assert got == seed


@pytest.mark.parametrize("share, seed", [(1.0, 7), (0.5, 3)])
def test_unpatched_without_builders_opens_at_max_jobs_less_one(tmp_path, monkeypatch, share, seed):
    got, _ = _seed_through_main(tmp_path, monkeypatch, patched=False, builders=None, share=share)
    assert got == seed


def test_a_typed_seed_and_n_are_unchanged_under_the_patch(tmp_path, monkeypatch):
    got, _ = _seed_through_main(tmp_path, monkeypatch, patched=True, builders=16, share=1.0, typed=5)
    assert got == 5
    got, _ = _seed_through_main(tmp_path, monkeypatch, patched=True, builders=16, share=0.5, jobserver="12")
    assert got == 11


def test_the_resolver_ignores_builders_only_under_the_patch():
    cmd = ["bst", "--builders", "16", "build", "app.bst"]
    assert cli.resolve_jobserver_ceiling("auto", cmd, cpu_count=CORES) == ("auto", 16, 0)
    assert cli.resolve_jobserver_ceiling("auto", cmd, cpu_count=CORES, patched=True) == ("auto", 16, 15)


@pytest.mark.parametrize("jobserver", [["--jobserver", "auto"], ["--jobserver=auto"]])
@pytest.mark.parametrize("patch", [["--bst-patch", "jobserver"], ["--bst-patch=jobserver"]])
def test_every_spelling_of_the_flags_reaches_the_resolver(monkeypatch, jobserver, patch):
    monkeypatch.setattr(tracer, "usable_cpus", lambda: CORES)
    tail = ["--", "bst", "--builders", "16", "build", "x.bst"]
    argv = cli._translate_capture_jobserver(["capture", "run", *jobserver, *patch, "proj", "out", *tail])
    seed = [tok for tok in argv if tok.startswith("--jobserver-seed=")] or [argv[argv.index("--jobserver-seed") + 1]]
    assert seed[0].removeprefix("--jobserver-seed=") == "15"


def test_take_snapshot_resolves_the_seed_with_the_flag(tmp_path, monkeypatch):
    calls = []

    def fake(argv):
        calls.append(argv)
        os.makedirs(argv[argv.index("--run-dir") + 1], exist_ok=True)
        return 0

    monkeypatch.setattr(tracer, "main", fake)
    monkeypatch.delenv("BGA_ADMISSION", raising=False)
    project = tmp_path / "proj"
    project.mkdir()
    command = ["bst", "--builders", "16", "build", "x.bst"]
    for patch in (None, "jobserver"):
        bga_snapshot.take_snapshot(str(project), command, {}, jobserver="auto", bst_patch=patch, cpu_count=CORES)
    assert [argv[argv.index("--jobserver-seed") + 1] for argv in calls] == ["0", "15"]


@pytest.mark.parametrize("abbreviation", ["--bst-p", "--bst"])
def test_an_abbreviated_switch_is_refused_not_half_read(tmp_path, monkeypatch, capsys, abbreviation):
    monkeypatch.setattr(tracer, "usable_cpus", lambda: CORES)
    argv = ["capture", "run", "--jobserver", "auto", abbreviation, "jobserver", str(tmp_path), "out.json"]
    argv = cli._translate_capture_jobserver([*argv, "--", "bst", "--builders", "16", "build", "x.bst"])
    with pytest.raises(SystemExit) as refused:
        tracer.main(argv[1:])
    assert refused.value.code == 2 and "unrecognized arguments" in capsys.readouterr().err
    with pytest.raises(SystemExit) as refused:
        bga_snapshot.main(["--project", str(tmp_path), abbreviation, "jobserver", "--", "bst", "build", "x.bst"])
    assert refused.value.code == 2
