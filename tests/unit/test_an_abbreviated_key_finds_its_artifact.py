"""`UX-2590`: a capture carries BuildStream's abbreviated key, and the ref is named by the full one.

`--artifact-weights` joined the two exactly, so every element of every
real capture read `ref_absent`; its own fixture passed full keys.
"""

import json
import pathlib
import shutil

from bga import artifact_weight

FIXTURES = pathlib.Path(__file__).resolve().parents[1] / "fixtures"
PAIR = FIXTURES / "cutoff_pair"
CACHE = str(PAIR / "cache")


def _keys(build="before"):
    return {e["uid"]: e["cache_key"] for e in json.loads((PAIR / build / "graph.json").read_text())["elements"]}


def test_every_element_of_a_real_capture_finds_its_ref():
    keys = _keys()
    assert {len(key) for key in keys.values()} == {8}
    for uid, key in keys.items():
        ref = artifact_weight.find_ref(CACHE, "dep-usage-example", uid, key)
        assert pathlib.Path(ref).name.startswith(key), uid


def test_the_weights_walk_uses_it(tmp_path):
    """The CAS fixture's own artifact, asked for by the key a capture would carry."""
    key = "b1a5e0000000000000000000000000000000000000000000000000000000cafe"
    out = artifact_weight.weigh_elements(str(FIXTURES / "cas_artifact"), "lab", [("base.bst", key[:8])])
    assert out["elements"]["base.bst"]["source"] == "cas_walk"


def test_a_junctioned_element_is_found_under_its_own_project():
    key = _keys()["user.bst"]
    assert artifact_weight.find_ref(CACHE, "the-parent", "sub.bst:user.bst", key)
    assert artifact_weight.find_ref(CACHE, "the-parent", "user.bst", key) is None


def test_two_refs_one_prefix_names_are_read_as_none(tmp_path):
    shutil.copytree(PAIR / "cache", tmp_path / "cache")
    key = _keys()["user.bst"]
    refs = tmp_path / "cache" / "artifacts" / "refs" / "dep-usage-example" / "user"
    shutil.copy(next(refs.glob(f"{key}*")), refs / f"{key}{'0' * 56}")
    assert artifact_weight.find_ref(str(tmp_path / "cache"), "dep-usage-example", "user.bst", key) is None


def test_no_key_and_no_cache_find_nothing(tmp_path):
    assert artifact_weight.find_ref(CACHE, "dep-usage-example", "user.bst", "") is None
    assert artifact_weight.find_ref(str(tmp_path), "dep-usage-example", "j.bst:user.bst", "abc") is None
