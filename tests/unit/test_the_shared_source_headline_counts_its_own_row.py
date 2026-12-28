"""UX-2849: the shared-source finding counts the row its headline names, and a row of unknown keying has no count."""

from types import SimpleNamespace

from bga import findings, sources
from bga.report.text import _format_resource_blast

UIDS = [f"e{i}.bst" for i in range(10)]


def _resource(identity, kind, keying):
    return {"kind": kind, "identity": identity, "keying": keying, "staged_at": None}


ANITYA = _resource("gnu:autoconf", "anitya", "unknown")
TAR = _resource("gnu/autoconf.tar.xz", "tar", "ref")
GNULIB, GNULIB_MODULE = (_resource("savannah/gnulib", kind, "ref") for kind in ("git_repo", "git_module"))


def _blast():
    """`anitya`'s two elements reach nine of ten and took the longest; the tarball's reach seven."""
    elements = {uid: [] for uid in UIDS}
    elements["e0.bst"] = elements["e1.bst"] = [ANITYA]
    elements["e2.bst"], elements["e3.bst"] = [TAR], [TAR, GNULIB]
    elements["e4.bst"], elements["e5.bst"], elements["e6.bst"] = [GNULIB], [GNULIB_MODULE], [GNULIB_MODULE]
    downstream = {"e0.bst": set(UIDS[2:]) - {"e2.bst"}, "e2.bst": set(UIDS[4:9])}
    durations = {uid: 10_000_000 if uid in ("e0.bst", "e1.bst") else 1_000_000 for uid in UIDS}
    rows = sources.resource_blast({"elements": elements}, downstream, {}, durations)
    return {"rows": rows, "element_count": 10, "headline": sources.monorepo_headline(rows, 10)}


def test_the_headline_and_the_body_name_one_count():
    blast = _blast()
    (finding,) = findings._shared_source_findings(SimpleNamespace(resource_blast=blast))
    assert finding["title"].startswith("7 of 10 elements"), finding["title"]
    assert "gnu/autoconf.tar.xz rebuilds 7 of 10" in finding["detail"][0]
    assert finding["evidence"]["resource"] == "gnu/autoconf.tar.xz"
    assert finding["elements"] == ["e2.bst", "e3.bst"]


def test_a_content_row_first_is_not_the_headlines_either():
    blast = _blast()
    first = {**blast["rows"][0], "keying": "content", "identity": "files/stripper", "blast_count": 9}
    blast["rows"].insert(0, first)
    (finding,) = findings._shared_source_findings(SimpleNamespace(resource_blast=blast))
    assert finding["title"].startswith("7 of 10") and finding["evidence"]["keying"] == "ref"


def test_a_row_of_unknown_keying_carries_no_count():
    rows = {row["kind"]: row for row in _blast()["rows"]}
    row = rows["anitya"]
    assert row["direct_count"] == 2 and row["blast_count"] is None and row["measured_us"] is None
    assert row["blast_elements"] == [] and list(rows)[-1] == "anitya"
    text = "\n".join(_format_resource_blast(SimpleNamespace(resource_blast=_blast())))
    line = next(each for each in text.splitlines() if "gnu:autoconf" in each)
    assert line.split() == ["gnu:autoconf", "2", "-", "-"]


def test_two_references_of_one_repository_are_told_apart():
    text = "\n".join(_format_resource_blast(SimpleNamespace(resource_blast=_blast())))
    assert "savannah/gnulib (git_repo)" in text and "savannah/gnulib (git_module)" in text
    assert "gnu/autoconf.tar.xz (" not in text
