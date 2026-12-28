"""UX-2230, UX-2592, UX-2712: a capture today's producers write is exported, and what a build owns stays home.

`_current_capture` spells every private name with `falcon` or `osprey`; the archive, decoded, holds neither.
"""

import gzip
import json
import pathlib
import re
import tarfile

import pytest

from bga import anonymize, bundle, findings
from tests.unit import _current_capture as current
from tests.unit.test_an_anonymized_bundle_trips_on_a_leftover_name import _snapshot

KEY = bytes(range(32))
CANONICAL_US = bundle.CANONICAL_ORIGIN_US["wall"]
WALL_US = int(current.WALL_S * 10**6)


def _decoded(path) -> dict:
    out = {}
    with tarfile.open(path, mode="r:gz") as archive:
        for info in archive.getmembers():
            data = archive.extractfile(info).read()
            out[info.name] = (gzip.decompress(data) if info.name.endswith(".gz") else data).decode("utf-8")
    return out


@pytest.fixture(scope="module")
def exported(tmp_path_factory):
    where = tmp_path_factory.mktemp("export")
    block = current.jobserver_block(where)

    def plane2(document):
        document.update(block)
        document["cpu_time"]["per_element_series"] = current.cpu_series()

    def graph(document):
        document["cache_fingerprint"] = current.fingerprint()
        document["elements"][0]["element_kind"] = "falcon_kind"

    snapshot = pathlib.Path(_snapshot(where / "project", "macro_micro", {"plane2.json": plane2, "graph.json": graph}))
    rows = current.host_samples(where)
    (snapshot / "host-samples.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    pmap = anonymize.PseudonymMap(str(where / "map.json"))
    path, _manifest = bundle.export_anonymized(
        str(snapshot), KEY, pmap, str(where / "out.tar.gz"), approve=lambda screen: True
    )
    decoded = _decoded(path)
    anon = {name: json.loads(decoded[f"capture/{name}"]) for name in ("plane2.json", "run/graph.json")}
    return {"block": block, "decoded": decoded, "pmap": pmap, "path": path, **anon}


def test_no_private_name_travels(exported):
    text = "\n".join([*exported["decoded"], *exported["decoded"].values()]).lower()
    assert [w for w in ("falcon", "osprey", "165f5745701d1846", str(WALL_US)[:7]) if w in text] == []


def test_every_figure_travels_beside_its_pseudonym(exported):
    real, anon, pmap = exported["block"], exported["plane2.json"], exported["pmap"]
    name = anonymize.pseudonymize_identifier(current.ELEMENT, KEY, pmap)
    for key in ("jobserver_waits", "jobserver_holds"):
        assert anon[key]["by_element"][name] == real[key]["by_element"][current.ELEMENT]
    assert anon["jobserver_admission_wait_by_element"] == {name: 1200}
    assert anon["jobserver_pool"]["decisions"]["by_cause"] == real["jobserver_pool"]["decisions"]["by_cause"]
    [private] = set(anon["jobserver_holds"]["by_tool"]) - {"ninja", "make-relay"}
    assert pmap.resolve(private) == "binary\0falcon-ld"
    row = anon["jobserver_decisions"][0]
    assert (row["element"], row["decision"], row["policy"], row["nonce"]) == (name, "joined", "make", None)
    assert (
        row["kind"]
        == exported["run/graph.json"]["elements"][0]["element_kind"]
        == next(p for p in pmap.pseudonyms() if pmap.resolve(p) == "binary\0falcon_kind")
    )
    assert exported["run/graph.json"]["cache_fingerprint"]["targets"] == [name]
    assert exported["run/graph.json"]["cache_fingerprint"]["bst_global_options"] == [None] * 3


def test_an_escape_keeps_its_reading_and_loses_its_names(exported):
    real, anon = exported["block"]["jobserver_escapes"], exported["plane2.json"]["jobserver_escapes"]
    before, after = [row for rows in real.values() for row in rows], [row for rows in anon.values() for row in rows]
    kept = ("pid", "reason", "argv", "width", "width_used", "width_used_source", "wall_us", "slots")
    assert [[r.get(k) for k in kept] for r in after] == [[r.get(k) for k in kept] for r in before]
    [over] = [row for row in after if row["reason"] == "sandbox over the ceiling"]
    assert all(re.fullmatch(r"make -C /d-\S+/\S+", c["cmd"]) for c in over["candidates"]), over
    own = next(row for row in after if row["foreign_auths"])
    assert own["foreign_auths"][0] == "7,7" and own["foreign_auths"][1].startswith("b-"), own
    assert any(top["cmd"].startswith("make -j8 -C /d-") for top in own["descendants_top"]), own

    def titles(escapes):
        return [found["title"] for found in findings._pool_escape_finding({"jobserver_escapes": escapes})]

    assert titles(anon) == titles(real) != []


def test_a_series_is_shifted_with_the_capture_and_an_unread_instant_stays_unread(exported):
    real, anon = exported["block"], exported["plane2.json"]
    shift = real["jobserver_pool_series"][0][0] - anon["jobserver_pool_series"][0][0]
    assert anon["jobserver_pool_series"] == [[t - shift, n] for t, n in real["jobserver_pool_series"]]
    held = [e["tokens_held_series"] for e in real["jobserver_tokens_by_element"].values()]
    assert any(t == 0 for series in held for t, _n in series), held
    assert [e["tokens_held_series"] for e in anon["jobserver_tokens_by_element"].values()] == [
        [[t and t - shift, n] for t, n in series] for series in held
    ]
    context = json.loads(exported["decoded"]["capture/run/run-context.json"])
    assert shift % 10**6 == 0 and context["wall_clock"]["start_us"] - CANONICAL_US >= 0
    assert min(context["wall_clock"]["start_us"], anon["jobserver_pool_series"][0][0]) - CANONICAL_US < 10**6
    [cpu] = anon["cpu_time"]["per_element_series"].values()
    [was] = current.cpu_series().values()
    assert [t - cpu[0][0] for t, _c in cpu] == [t - was[0][0] for t, _c in was] and cpu[0][0] < was[0][0]


def test_the_bundle_loads_on_the_far_side(exported, tmp_path):
    target, _manifest = bundle.load(exported["path"], str(tmp_path / "far"))
    assert (pathlib.Path(target) / "plane2.json").is_file()
