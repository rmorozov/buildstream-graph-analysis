"""UX-2201: `snapshot --bst-patch jobserver -- VENV/bin/bst ...` hands the named file to the patch preflight, as `capture run` does, whatever PATH holds."""

import os
import shutil
import stat

import pytest

import tools.bst_native_build_tracer as tracer
from tools import bga_doctor
from tools.bga_snapshot import main

PATCH = ("--bst-patch", "jobserver", "--jobserver", "auto")


def _bst(directory):
    directory.mkdir(parents=True, exist_ok=True)
    stub = directory / "bst"
    stub.write_text("#!/bin/sh\necho 'BuildStream 2.0.0+stub'\n", encoding="utf-8")
    stub.chmod(stub.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return stub


@pytest.fixture
def world(tmp_path, monkeypatch, capsys):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "project.conf").write_text("name: p\nmin-version: 2.0\n")
    monkeypatch.chdir(project)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    venv_bst = _bst(project / "venv" / "bin")

    class World:
        pass

    w = World()
    w.project, w.tmp, w.scratch, w.venv_bst = project, tmp_path, scratch, venv_bst
    w.seen = []

    def go(*argv, path_dirs=(), stub=True):
        # PATH is built from the scratch dir and the named dirs only: no host `bst` is reachable
        monkeypatch.setenv("PATH", os.pathsep.join([str(d) for d in path_dirs] + [str(scratch)]))
        if not path_dirs:
            assert shutil.which("bst", path=os.environ["PATH"]) is None

        def refuse(cmd, env, cwd):
            w.seen.append((cmd[0], cwd))
            raise tracer.BstPatchRefused("bga: --bst-patch: stub refuses; nothing ran")

        if stub:
            monkeypatch.setattr(tracer, "bst_patch_preflight", refuse)
        code = main(list(argv))
        return code, capsys.readouterr().err

    w.go = go
    return w


def test_the_named_bst_off_path_reaches_the_preflight(world):
    code, err = world.go(*PATCH, "--", str(world.venv_bst), "build", "t.bst")

    assert (code, world.seen) == (2, [(str(world.venv_bst), str(world.project))])
    assert "not on PATH" not in err and "stub refuses" in err


def test_the_named_bst_on_path_reaches_the_preflight(world):
    code, err = world.go(*PATCH, "--", str(world.venv_bst), "build", "t.bst", path_dirs=[world.venv_bst.parent])

    assert (code, [c for c, _ in world.seen]) == (2, [str(world.venv_bst)])
    assert "not on PATH" not in err


def test_a_second_bst_earlier_on_path_does_not_replace_the_named_one(world):
    other = _bst(world.tmp / "other")
    code, err = world.go(*PATCH, "--", str(world.venv_bst), "build", "t.bst", path_dirs=[other.parent])

    assert (code, [c for c, _ in world.seen]) == (2, [str(world.venv_bst)])
    assert "not on PATH" not in err


def test_a_bare_bst_is_still_judged_by_the_doctor_under_the_patch(world, monkeypatch):
    refusal = {"status": bga_doctor.FAIL, "summary": "bst is not on PATH", "remedy": ""}
    monkeypatch.setattr(bga_doctor, "check_bst", lambda: refusal)
    code, err = world.go(*PATCH, "--", "bst", "build", "t.bst")

    assert code == 2 and world.seen == [] and "not on PATH" in err


def test_stock_snapshot_still_judges_the_command_by_path(world, monkeypatch):
    refusal = {"status": bga_doctor.FAIL, "summary": "bst is not on PATH", "remedy": ""}
    monkeypatch.setattr(bga_doctor, "check_bst", lambda: refusal)
    code, err = world.go("--jobserver", "off", "--", str(world.venv_bst), "build", "t.bst")

    assert code == 2 and world.seen == [] and "not on PATH" in err


def test_the_real_preflight_judges_the_named_file_and_writes_nothing(world):
    before = sorted(os.listdir(world.project))
    code, err = world.go(*PATCH, "--", str(world.venv_bst), "build", "t.bst", stub=False)

    assert code == 2 and "not on PATH" not in err
    assert f"{world.venv_bst.resolve()} is not BuildStream's pip console script" in err
    assert sorted(os.listdir(world.project)) == before


def test_a_relative_path_is_read_against_the_project_as_capture_run_reads_it(world, monkeypatch):
    sub = world.project / "sub"
    sub.mkdir()
    monkeypatch.chdir(sub)
    code, _ = world.go(*PATCH, "--", "./venv/bin/bst", "build", "t.bst")

    # the project, not the cwd: `take_snapshot` hands `capture run` the same `project` as its --project-dir
    assert (code, world.seen) == (2, [("./venv/bin/bst", str(world.project))])


def test_the_refusal_is_asked_against_the_project_not_the_cwd(world, monkeypatch):
    # snapshot's own wrapper gate fires first, so the refusal's cwd is read off the call, not off its text
    asked = []
    real = tracer.bst_patch_refusal

    def spy(jobserver, pool, plan, cmd, cwd=None):
        asked.append(cwd)
        return real(jobserver, pool, plan, cmd, cwd)

    monkeypatch.setattr(tracer, "bst_patch_refusal", spy)
    sub = world.project / "sub"
    sub.mkdir()
    monkeypatch.chdir(sub)
    code, _ = world.go(*PATCH, "--", "./venv/bin/bst", "build", "t.bst")

    assert (code, asked) == (2, [str(world.project)])
