"""UX-2003: a random pseudonym that spells a name's residue is drawn again, not refused by the scan it trips."""

import json
import pathlib
import tarfile

import pytest

from bga import anonymize, bundle
from tests.unit.test_an_anonymized_bundle_trips_on_a_leftover_name import _snapshot

#: Found by exporting `macro_micro` 3,000 times: under it a `cmake` argument draws `f-liba`, `lib-a` less its dash.
KEY = bytes.fromhex("980269351dfcfda94a1e5976a58899753951116de9e82d45cb761abd1c0baea6")


def _export(tmp_path, pmap, name="out", edit=None):
    snapshot = pathlib.Path(_snapshot(tmp_path / name, "macro_micro", edit))
    path = str(tmp_path / f"{name}.tar.gz")
    return bundle.export_anonymized(str(snapshot), KEY, pmap, path, approve=lambda screen: True)[0]


def _map(tmp_path) -> anonymize.PseudonymMap:
    return anonymize.PseudonymMap(str(tmp_path / "anon" / "map.json"))


def _plane2(path) -> str:
    with tarfile.open(path) as archive:
        return archive.extractfile("capture/plane2.json").read().decode("utf-8")


def test_the_pinned_key_draws_a_pseudonym_that_spells_a_name(tmp_path):
    """The premise: with one build allowed, this key's export holds `liba`."""
    pmap, snapshot = _map(tmp_path), _snapshot(tmp_path / "p", "macro_micro")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    built = bundle._built(snapshot, bundle.manifest_for(snapshot), bundle._Anonymizer(KEY, pmap), (), str(scratch))
    assert built.hits == ["capture/plane2.json: lib-a"]
    assert pmap.has("f-liba")


def test_the_export_draws_it_again_and_writes_a_clean_bundle(tmp_path):
    pmap = _map(tmp_path)
    path = _export(tmp_path, pmap)
    assert "f-liba" not in _plane2(path) and not pmap.has("f-liba")
    assert pmap.spells is None
    names = [original.split("\0", 1)[1] for original in json.loads(pathlib.Path(pmap.path).read_text()).values()]
    assert bundle.residue(path, bundle.residue_dictionary({"lib-a", "lib-a.bst"})) == [] and "lib-a" in names


def test_the_next_export_finds_the_redraw_in_the_map(tmp_path):
    """One name, one pseudonym: exporting the capture again adds nothing to the map."""
    first = _plane2(_export(tmp_path, _map(tmp_path)))
    saved = pathlib.Path(tmp_path / "anon" / "map.json").read_text(encoding="utf-8")
    again = _plane2(_export(tmp_path, _map(tmp_path), "again"))
    assert again == first and pathlib.Path(tmp_path / "anon" / "map.json").read_text(encoding="utf-8") == saved


class _Spelled:
    """A map whose first `n` draws for a value each spell a name."""

    def __new__(cls, tmp_path, n):
        pmap = _map(tmp_path)
        seen: list = []
        pmap.spells = lambda candidate: len(seen) < n and not seen.append(candidate)
        pmap.seen = seen
        return pmap


@pytest.mark.parametrize("n", [1, 5])
def test_a_redraw_keeps_the_shape_and_resolves(n, tmp_path):
    pmap = _Spelled(tmp_path, n)
    drawn = anonymize.pseudonymize("lib-a", "file", KEY, pmap)
    assert drawn not in pmap.seen and len(set(pmap.seen)) == n
    assert len(drawn) == len(pmap.seen[0]) and pmap.resolve(drawn) == "file\0lib-a"


@pytest.mark.parametrize("n", [1, 2, 5])
def test_an_export_that_trips_nothing_keeps_the_redraw(n, tmp_path):
    """The scan stopped an earlier capture and does not stop this one: the name keeps the pseudonym that was shared."""
    pmap = _Spelled(tmp_path, n)
    drawn = anonymize.pseudonymize("lib-a", "file", KEY, pmap)
    pmap.spells = None
    assert anonymize.pseudonymize("lib-a", "file", KEY, pmap) == drawn
    (tmp_path / "anon").mkdir()
    pmap.save()
    assert anonymize.pseudonymize("lib-a", "file", KEY, _map(tmp_path)) == drawn


def test_a_name_nothing_clears_keeps_its_first_draw_for_the_scan(tmp_path):
    pmap = _Spelled(tmp_path, 10**6)
    assert anonymize.pseudonymize("lib-a", "file", KEY, pmap) == pmap.seen[0]


def test_a_name_left_in_still_refuses_after_the_second_build(tmp_path, monkeypatch):
    built, calls = bundle._built, []
    monkeypatch.setattr(bundle, "_built", lambda *a: calls.append(1) or built(*a))

    def leak(document):
        document["host_manifest"]["cpu_model"] = "Xeon lib-a.bst edition"

    with pytest.raises(bundle.BundleError, match=r"run-context.json: lib-a"):
        _export(tmp_path, _map(tmp_path), edit={"run-context.json": leak})
    assert len(calls) == 2 and not (tmp_path / "out.tar.gz").exists()
    assert not (tmp_path / "anon" / "map.json").exists()
