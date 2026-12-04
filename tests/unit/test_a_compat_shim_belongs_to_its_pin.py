"""UX-1480 (PR #361): a compat shim is keyed by its pin's store path, so a moved
pin finds nothing staged instead of the old tool; and the shim line survives a
dest with an apostrophe or a relative dest. A fake tree stands in for the closure.
"""

import os
import platform
import shlex
import subprocess

import pytest

from tools import compat_clients, nix_closure, nix_store_fetch

TOOL = "make"


@pytest.fixture
def fake_tree(monkeypatch):
    """`stage_closure` replaced by a tree holding a loader that echoes its argv."""
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")

    def stage_closure(tree, paths, cache_dir):
        loader = nix_store_fetch.host_arch()["loader"]  # read at call time: a test may move the arch
        lib = os.path.join(tree + nix_closure.STORE, "glibc-0", "lib")
        os.makedirs(lib)
        with open(os.path.join(lib, loader), "w") as handle:
            handle.write('#!/bin/sh\nfor a in "$@"; do echo "[$a]"; done\n')
        os.chmod(os.path.join(lib, loader), 0o755)

    monkeypatch.setattr(nix_closure, "stage_closure", stage_closure)


@pytest.mark.parametrize("arch", ["x86_64", "aarch64"])
def test_a_moved_pin_does_not_find_the_old_shim(tmp_path, fake_tree, monkeypatch, arch):
    """UX-1522: `pins()` reads `ARCH_PINS[arch]` on every arch, so a patched row is the one staged."""
    monkeypatch.setattr(platform, "machine", lambda: arch)
    compat_clients.stage(str(tmp_path), [TOOL], str(tmp_path / "cache"))
    assert compat_clients.shim(TOOL, str(tmp_path))
    store, binary = compat_clients.ARCH_PINS[arch][TOOL]
    monkeypatch.setitem(compat_clients.ARCH_PINS[arch], TOOL, (store.replace("-gnumake-", "-gnumake2-"), binary))
    assert compat_clients.shim(TOOL, str(tmp_path)) is None


def test_each_pin_has_its_own_tree_and_shim_dir(tmp_path):
    keys = {os.path.basename(compat_clients.PINS[tool][0]) for tool in compat_clients.PINS}
    assert len(keys) == len(compat_clients.PINS)
    for tool in compat_clients.PINS:
        key = os.path.basename(compat_clients.PINS[tool][0])
        tree, shim = compat_clients._paths(str(tmp_path), tool)
        assert tree.endswith(f"trees/{key}") and shim.endswith(f"shims/{key}/{tool}")


def _target(dest):
    store, binary = compat_clients.PINS[TOOL]
    return f"{dest}/trees/{os.path.basename(store)}{store}/{binary}"


def _run(shim, cwd="/"):
    done = subprocess.run([shim, "x y"], capture_output=True, text=True, cwd=cwd)
    assert done.returncode == 0, done.stderr
    return done.stdout.splitlines()


@pytest.mark.parametrize("name", ["it's here", "plain"])
def test_the_shim_runs_from_a_dest_with_an_apostrophe(tmp_path, fake_tree, name):
    dest = tmp_path / name
    compat_clients.stage(str(dest), [TOOL], str(tmp_path / "cache"))
    shim = compat_clients.shim(TOOL, str(dest))
    assert _run(shim)[-3:] == [f"[{shim}]", f"[{_target(dest)}]", "[x y]"]


def test_a_relative_dest_is_written_absolute(tmp_path, fake_tree, monkeypatch):
    monkeypatch.chdir(tmp_path)
    compat_clients.stage("rel", [TOOL], str(tmp_path / "cache"))
    shim = compat_clients.shim(TOOL, "rel")
    assert os.path.isabs(shim)
    words = shlex.split(open(shim).read().splitlines()[1])
    assert words[0] == "exec" and all(os.path.isabs(w) for w in (words[1], words[-2]))
    assert _run(shim, cwd="/")[-2] == f"[{_target(tmp_path / 'rel')}]"
