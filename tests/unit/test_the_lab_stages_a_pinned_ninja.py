"""UX-2330: `tools.vcpu.stage --pinned-ninja` stages compat_clients' pinned ninja and links usr/bin/ninja."""

import os

from tools import compat_clients, nix_closure
from tools.vcpu import stage


def test_the_pinned_ninja_is_staged_and_found(tmp_path, monkeypatch):
    store, binary = compat_clients.pins()["ninja"]
    staged = []

    def fake_closure(dest, roots, cache_dir):
        for root in roots:
            os.makedirs(os.path.dirname(dest + root + "/" + binary), exist_ok=True)
            open(dest + root + "/" + binary, "w").close()
            staged.append(root)
        return []

    monkeypatch.setattr(nix_closure, "stage_closure", fake_closure)
    assert stage.find_ninja(str(tmp_path)) is None
    tmp_path.joinpath("usr", "bin").mkdir(parents=True, exist_ok=True)
    stage.stage_ninja(str(tmp_path))
    assert staged == [store]
    assert stage.find_ninja(str(tmp_path)) == "usr/bin/ninja"
    assert os.path.realpath(tmp_path / "usr" / "bin" / "ninja") == f"{tmp_path}{store}/{binary}"


def test_main_stages_it_only_when_asked_and_none_is_there(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(stage, "stage_ninja", lambda dest: calls.append(dest))
    monkeypatch.setattr(stage, "stage", lambda dest, cc="cc": {"sha256": "x", "folded": []})
    assert stage.main([str(tmp_path)]) == 0 and calls == []
    assert stage.main([str(tmp_path), "--pinned-ninja"]) == 0 and calls == [str(tmp_path)]
