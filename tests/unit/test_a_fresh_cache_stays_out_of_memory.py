"""UX-3412: `--fresh-cache` makes its cache on a disk, or where the user's TMPDIR says, and names it before the build."""

import os
import tempfile

import pytest

from tests.unit.test_measure_again_pairs_with_a_full_run import _project, capture  # noqa: F401
from tools import bga_snapshot

BUILD = ["--fresh-cache", "--no-compare", "--", "bst", "build", "all.bst"]


@pytest.fixture
def host(tmp_path, monkeypatch, capture):  # noqa: F811
    """`/tmp` stands at `tmp_path/tmp`; `host["memory"]` holds the directories reported as a tmpfs."""
    _project(tmp_path, monkeypatch)
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.delenv(name, raising=False)
    capture["memory"] = {str(tmp_path / "tmp")}
    monkeypatch.setattr(bga_snapshot, "_in_memory", lambda directory: str(directory) in capture["memory"])
    return capture


def test_a_memory_backed_tmp_is_passed_over(tmp_path, host, capsys, monkeypatch):
    said = []
    stand_in = bga_snapshot.take_snapshot
    monkeypatch.setattr(
        bga_snapshot, "take_snapshot", lambda *a, **k: (said.append(capsys.readouterr().err), stand_in(*a, **k))[1]
    )
    assert bga_snapshot.main(BUILD) == 0
    ((cache, held),) = host["caches"]
    assert os.path.dirname(cache) == host["warm"] and held == []
    assert f"Fresh cache for this build: {cache} (" in said[0], "said before the build"
    assert os.listdir(tmp_path / "tmp") == []


def test_a_tmp_on_a_disk_is_used_as_before(tmp_path, host):
    host["memory"] = set()
    assert bga_snapshot.main(BUILD) == 0
    assert os.path.dirname(host["caches"][0][0]) == str(tmp_path / "tmp")


def test_the_users_tmpdir_is_used_and_said_to_be_memory(tmp_path, host, capsys, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    assert bga_snapshot.main(BUILD) == 0
    cache = host["caches"][0][0]
    assert os.path.dirname(cache) == str(tmp_path / "tmp")
    assert f"Fresh cache for this build: {cache} (" in (said := capsys.readouterr().err) and "kept in memory)" in said


def test_a_tmpdir_that_python_could_not_use_names_nothing(tmp_path, host, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path / "missing"))
    assert bga_snapshot.main(BUILD) == 0
    assert os.path.dirname(host["caches"][0][0]) == host["warm"]


def test_a_host_with_no_disk_is_refused_before_the_build(tmp_path, host, capsys, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    host["memory"] |= {host["warm"], str(tmp_path / ".cache"), "/var/tmp"}
    assert bga_snapshot.main(BUILD) == 2
    assert host["caches"] == [] and os.listdir(tmp_path / "tmp") == []
    assert "Set TMPDIR to a directory on a disk. Nothing was captured." in capsys.readouterr().err


def test_a_relative_tmpdir_is_the_users_own(tmp_path, host, monkeypatch):
    monkeypatch.setenv("TMPDIR", ".")
    monkeypatch.setattr(tempfile, "tempdir", ".")
    here = os.getcwd()
    host["memory"].add(here)
    assert bga_snapshot.main(BUILD) == 0
    assert os.path.dirname(host["caches"][0][0]) == here


def test_an_interrupt_before_the_build_leaves_no_directory(tmp_path, host, monkeypatch):
    parent = tmp_path / "made"
    parent.mkdir()

    def interrupted(_project):
        raise KeyboardInterrupt

    monkeypatch.setattr(bga_snapshot.run_store, "list_snapshots", interrupted)
    with pytest.raises(KeyboardInterrupt), bga_snapshot._fresh_cache(str(parent), str(tmp_path)):
        raise AssertionError("the build began")
    assert not parent.exists() and os.environ["XDG_CACHE_HOME"] == host["warm"]


def test_a_relative_cache_home_is_not_taken(tmp_path, host, monkeypatch):
    monkeypatch.setenv("XDG_CACHE_HOME", "relative")
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert bga_snapshot.main(BUILD) == 0 and not os.path.exists("relative")
    assert os.path.dirname(host["caches"][0][0]) == str(tmp_path / "home" / ".cache")


def test_the_kernel_is_asked_which_filesystem_it_is(tmp_path):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as held:
        os.symlink(held, tmp_path / "link")
        assert bga_snapshot._in_memory(held) and bga_snapshot._in_memory(str(tmp_path / "link"))
    assert not bga_snapshot._in_memory("/proc")
