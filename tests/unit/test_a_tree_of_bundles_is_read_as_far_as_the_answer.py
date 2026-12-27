"""UX-4001: `--bundles` reads the newest bundles first and no further than its answer takes.

The gate opens the builds it judges by, checks those to their end, and leaves the rest; a listing reads every
bundle and writes neither the raw log nor the Plane 2 report.
"""

import gzip
import json
import os
import pathlib

import pytest

from bga import bundle, run_store
from bga.exceptions import EXIT_INGESTION, EXIT_OK, EXIT_REGRESSION
from tests.unit.test_the_band_comes_from_the_class import REVIEW, SECOND, _compare, _run_dir

BIG = {"plane2.json": b"{}" * 40_000, "plane2.log.gz": os.urandom(80_000)}
DAYS = range(1, 21)


def _stamp(day):
    return f"202609{day:02d}T000000Z"


def _kept(tmp_path, day, seconds=100, build_type="review", findings=("slow",)):
    snapshot = tmp_path / "home" / ".bga" / "runs" / _stamp(day)
    _run_dir(snapshot / "run", seconds * SECOND, build_type, REVIEW)
    for name, data in BIG.items():
        (snapshot / name).write_bytes(data)
    from bga import producer

    document = {"fingerprint": {"producer": producer.stamp()}, "findings": [{"id": name} for name in findings]}
    (snapshot / "analyze.json").write_text(json.dumps(document))
    path = tmp_path / "kept" / str(day) / bundle.default_output(_stamp(day))
    path.parent.mkdir(parents=True)
    bundle.export(str(snapshot), str(path))
    return path


@pytest.fixture
def tree(tmp_path):
    """Twenty kept builds, a night among the newest."""
    return {day: _kept(tmp_path, day, *((300, "night") if day == 18 else ())) for day in DAYS}


@pytest.fixture
def sides(tmp_path):
    return [
        _run_dir(tmp_path / "job" / stamp / "run", seconds * SECOND, "review", REVIEW)
        for stamp, seconds in (("20261001T000000Z", 100), ("20261002T000000Z", 140))
    ]


@pytest.fixture
def written(monkeypatch):
    """Which member of which build was written, and what stands in a store at each look."""
    seen, real = [], bundle._write_members

    def write(archive, infos, target):
        seen.extend((os.path.basename(target), info.name.removeprefix(bundle.MEMBER_PREFIX)) for info in infos)
        return real(archive, infos, target)

    monkeypatch.setattr(bundle, "_write_members", write)
    return seen


def _gate(tmp_path, sides, *more):
    return _compare(
        *sides, "--band-from-class", "5", "--bundles", str(tmp_path / "kept"), "--fail-on-regression", *more
    )


def _cut(path, keep):
    data = path.read_bytes()
    path.write_bytes(data[: int(len(data) * keep)])


def test_the_gate_opens_the_builds_it_judges_by_and_no_other(tmp_path, tree, sides, written):
    code, output = _gate(tmp_path, sides)

    assert code == EXIT_REGRESSION, output
    assert {stamp for stamp, _ in written} == {_stamp(day) for day in range(15, 21)}
    assert not {name for _, name in written} & set(BIG)


@pytest.mark.parametrize(
    "day, keep, code",
    [(3, 0.9, EXIT_REGRESSION), (18, 0.9, EXIT_INGESTION), (19, 0.9, EXIT_INGESTION), (3, 0.0, EXIT_INGESTION)],
    ids=["not reached", "passed over", "judged by", "no manifest"],
)
def test_a_cut_bundle_refuses_the_gate_where_the_answer_needs_it(tmp_path, tree, sides, day, keep, code):
    _cut(tree[day], keep)
    got, output = _gate(tmp_path, sides)
    assert got == code, output
    assert (str(tree[day]) in output) is (code == EXIT_INGESTION)


def _again(path, change):
    """The bundle with its unpacked bytes changed: every sum of the archive is right."""
    with gzip.open(path) as packed:
        data = packed.read()
    path.write_bytes(gzip.compress(change(data)))


@pytest.mark.parametrize(
    "change",
    [
        lambda data: data.replace(b'"stamp"', b'"stamp', 1),
        lambda data: data.replace(b'"stamp"', b'"st\xffmp"', 1),
        lambda data: data.replace(b"capture/run/graph.json\0", b"capture/run/graph.jsoN\0", 1),
    ],
    ids=["manifest no JSON", "manifest no text", "member's name"],
)
def test_a_damaged_bundle_is_refused_by_its_name(tmp_path, tree, sides, change):
    _again(tree[20], change)
    code, output = _gate(tmp_path, sides)
    assert code == EXIT_INGESTION, output
    assert "1 bundle refused" in output and str(tree[20]) in output


def test_a_changed_build_is_seen_where_its_change_would_pass_it_over(tmp_path, tree, sides):
    """A review that says it is a night: only the sum tells."""
    data = tree[20].read_bytes()
    plain = gzip.decompress(data).replace(b'"review"', b'"revieq"', 1)
    tree[20].write_bytes(gzip.compress(plain)[:-8] + data[-8:])
    code, output = _gate(tmp_path, sides)
    assert code == EXIT_INGESTION and str(tree[20]) in output


def test_a_changed_byte_in_a_build_judged_by_is_seen(tmp_path, tree, sides):
    data = bytearray(tree[20].read_bytes())
    data[-5] ^= 1  # gzip's own sum
    tree[20].write_bytes(data)
    code, output = _gate(tmp_path, sides)
    assert code == EXIT_INGESTION and str(tree[20]) in output


def test_the_sum_is_read_where_the_archive_ends_on_a_block(tmp_path):
    path = _kept(tmp_path, 1)
    manifest = bundle.read_manifest(str(path))
    plain = gzip.decompress(path.read_bytes())
    data = bytearray(gzip.compress(plain + bytes(-len(plain) % (1 << 16))))
    path.write_bytes(data)
    bundle._read_through(str(path), manifest, str(tmp_path / "out"), {})
    data[-5] ^= 1
    path.write_bytes(data)
    with pytest.raises(bundle.BundleError, match="truncated or corrupt"):
        bundle._read_through(str(path), manifest, str(tmp_path / "out"), {})


def test_a_baseline_by_class_and_its_band_read_a_build_once(tmp_path, sides, written):
    for day in range(1, 7):
        _kept(tmp_path, day, *((300, "night") if day == 6 else ()))
    code, output = _compare(
        "@class", sides[1], "--band-from-class", "4", "--bundles", str(tmp_path / "kept"), "--fail-on-regression"
    )
    assert code == EXIT_REGRESSION, output
    in_the_store = [one for one in written if one[0] != _stamp(5)]  # the baseline is opened as a bundle of its own
    assert _stamp(6) in dict(in_the_store) and len(in_the_store) == len(set(in_the_store))


def test_a_findings_age_comes_from_the_bundles_too(tmp_path, tree, sides):
    """`analyze.json` lies past the raw log, and the builds behind the window are not known."""

    def ages():
        code, output = _compare(
            *sides, "--band-from-class", "5", "--bundles", str(tmp_path / "kept"), "--format", "json"
        )
        assert code == EXIT_OK, output
        return {(row["age"], row["age_exact"]) for row in json.loads(output)["findings_diff"]["persisting"]}

    from bga.compare import compare_runs

    named = [f["id"] for f in compare_runs(*sides).findings_diff["persisting"]]
    assert named
    for day in DAYS:
        tree[day].unlink()
        tree[day].parent.rmdir()
    snapshots = tmp_path / "home" / ".bga" / "runs"
    for day in DAYS:
        document = json.loads((snapshots / _stamp(day) / "analyze.json").read_text())
        document["findings"] = [{"id": name} for name in named]
        (snapshots / _stamp(day) / "analyze.json").write_text(json.dumps(document))
        tree[day].parent.mkdir()
        bundle.export(str(snapshots / _stamp(day)), str(tree[day]))
    assert ages() == {(7, False)}


def test_a_listing_is_the_stores_own_and_writes_no_raw_log(tmp_path, tree, written, capsys):
    from tools.bga_snapshot import main

    (tmp_path / "home" / "project.conf").write_text("name: home\n")
    documents = []
    for where in (["--project", str(tmp_path / "home")], ["--bundles", str(tmp_path / "kept")]):
        assert main([*where, "--list", "--format", "json"]) == 0
        documents.append(json.loads(capsys.readouterr().out))
    for document in documents:
        assert all(row.pop("path") for row in document["snapshots"]) and document.pop("project")
    assert documents[0] == documents[1]
    assert not {name for _, name in written} & set(BIG)


def test_two_captures_under_one_stamp_refuse_the_tree(tmp_path, tree, sides):
    twin = tmp_path / "kept" / "twin" / bundle.default_output(_stamp(1))
    twin.parent.mkdir()
    snapshot = tmp_path / "home" / ".bga" / "runs" / _stamp(1)
    (snapshot / "plane2.json").write_bytes(b"{}")
    bundle.export(str(snapshot), str(twin))
    code, output = _gate(tmp_path, sides)
    assert code == EXIT_INGESTION
    assert f"snapshot {_stamp(1)} is also" in output


@pytest.mark.parametrize("where", ["0", "twin"])
@pytest.mark.parametrize("twin", ["the same", "packed again", "another build", "cut"])
def test_one_stamp_twice_is_one_capture_or_a_refusal(tmp_path, tree, sides, twin, where):
    from tools.bga_snapshot import main

    other = tmp_path / "kept" / where / bundle.default_output(_stamp(20))
    other.parent.mkdir()
    other.write_bytes(tree[20].read_bytes())
    if twin == "packed again":
        other.write_bytes(gzip.compress(gzip.decompress(tree[20].read_bytes()), 1))
    if twin == "another build":  # of the same sizes, so of the same manifest
        _again(other, lambda data: data.replace(b'"review"', b'"revieq"', 1))
    if twin == "cut":
        _cut(other, 0.9)
    sound = twin in ("the same", "packed again")
    code, output = _gate(tmp_path, sides)
    assert code == (EXIT_REGRESSION if sound else EXIT_INGESTION), output
    assert (str(other) in output) is not sound
    assert main(["--bundles", str(tmp_path / "kept"), "--list"]) == (0 if sound else 2)


def test_a_member_outside_the_snapshot_is_refused_when_read(tmp_path):
    path = _kept(tmp_path, 1)
    manifest = bundle.read_manifest(str(path))
    manifest["members"] = [m for m in manifest["members"] if m["path"] != "run/graph.json"]
    with pytest.raises(bundle.BundleError, match="not in its manifest"):
        bundle._read_through(str(path), manifest, str(tmp_path / "out"), {"run/trace.json": True})
    manifest["members"].append({"path": "run/graph.json"})
    manifest["members"].append({"path": "run/more.json"})
    with pytest.raises(bundle.BundleError, match=r"does not hold \(run/more.json\)"):
        bundle._read_through(str(path), manifest, str(tmp_path / "out"), {})
    assert pathlib.Path(run_store.runs_dir(str(tmp_path))).exists() is False
