"""UX-3270: the example's first arm has no server configured, and bazel-remote is only ever the pinned file.

The six arms need BuildStream and the network; `shared_cache.py` reads them, and their output is in the guide.
"""

import contextlib
import hashlib
import importlib.util
import io
import os
import signal
import sys
from pathlib import Path

import pytest

from tools import bazel_remote

EXAMPLE = Path(__file__).resolve().parents[2] / "examples/19-recc-cache-only"


@pytest.fixture
def example(monkeypatch):
    monkeypatch.setattr(sys, "path", [str(EXAMPLE), *sys.path])
    spec = importlib.util.spec_from_file_location("shared_cache", EXAMPLE / "shared_cache.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_machine_alone_has_the_examples_own_configuration(example, tmp_path):
    example.Machine(str(tmp_path), "alone")
    alone = (tmp_path / "alone/buildstream.conf").read_text()
    assert alone == (EXAMPLE / "xdg_config_home/buildstream.conf").read_text()
    assert "service" not in alone


def test_the_run_starts_with_that_machine_and_records_what_reads_wrong(example, tmp_path, monkeypatch):
    built = []

    class Machine:
        def __init__(self, out, name, block="", lines="1800"):
            built.append((name, block))
            self.bst = lambda *args, log: 0

        def build(self, log="build.log"):
            return {"hits": 0, "misses": 257, "units": 257, "rc": 0}

    def no_server(*args):
        raise RuntimeError("past the machine alone")

    monkeypatch.setattr(example, "Machine", Machine)
    monkeypatch.setattr(example.bazel_remote, "stage", no_server)
    said = io.StringIO()
    with pytest.raises(RuntimeError), contextlib.redirect_stdout(said):
        example.run(str(tmp_path))
    assert built == [("alone", "")]
    assert [line.split()[0] for line in said.getvalue().splitlines()] == ["ok", "FAIL"]  # the second build had no hit


def test_the_callers_own_configuration_and_cache_are_not_used(example, tmp_path):
    env = example.Machine(str(tmp_path), "alone").env
    assert {env[f"XDG_{name}_HOME"].startswith(str(tmp_path)) for name in ("CONFIG", "CACHE", "DATA")} == {True}


def test_an_arm_that_reads_wrong_fails_the_run(example, tmp_path, monkeypatch):
    monkeypatch.setattr(example, "run", lambda out: [("alone", {}, []), ("reader", {}, ["hits 0, want 257"])])
    assert example.main([str(tmp_path / "out")]) == 1


def test_a_stop_unwinds_the_run_and_the_caller_gets_its_handlers_back(example, tmp_path, monkeypatch):
    stops = (signal.SIGTERM, signal.SIGHUP)
    before = [signal.getsignal(number) for number in stops]
    for number in stops:
        monkeypatch.setattr(example, "run", lambda out, number=number: signal.raise_signal(number))
        with pytest.raises(SystemExit) as end:
            example.main([str(tmp_path / number.name)])
        assert end.value.code == 128 + number
    assert [signal.getsignal(number) for number in stops] == before


def test_a_directory_with_something_in_it_is_refused(example, tmp_path):
    (tmp_path / "mine").touch()
    assert example.main([str(tmp_path)]) == 2
    assert os.listdir(tmp_path) == ["mine"]


class TestThePin:
    @pytest.fixture
    def served(self, monkeypatch):
        monkeypatch.setattr(bazel_remote.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(b"release"))

    def test_another_file_is_never_written(self, served, tmp_path):
        with pytest.raises(SystemExit, match="not the pinned file"):
            bazel_remote.stage(str(tmp_path), "x86_64")
        assert os.listdir(tmp_path) == []

    def test_the_pinned_file_replaces_a_stranger(self, served, tmp_path, monkeypatch):
        monkeypatch.setitem(bazel_remote.PINS, "x86_64", ("amd64", hashlib.sha256(b"release").hexdigest()))
        (tmp_path / "bazel-remote").write_bytes(b"something else")
        path = Path(bazel_remote.stage(str(tmp_path), "x86_64"))
        path.chmod(0o644)
        assert bazel_remote.stage(str(tmp_path), "x86_64") == str(path)
        assert path.read_bytes() == b"release" and path.stat().st_mode & 0o100

    def test_an_unpinned_machine_is_refused(self):
        with pytest.raises(SystemExit, match="riscv64"):
            bazel_remote.stage("unused", "riscv64")
