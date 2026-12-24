"""`UX-1806`: `bga churn` names the file or edge that ties a narrow element to a wide one, priced by the cut.

The oracle rewrites the fixture project without the tie and replays the same commits over it.
"""

import json
from collections import Counter

import pytest

from bga.churn import SCHEMA, Replay, history, render_text
from bga.project_graph import ProjectGraph
from bga.schemas import schema
from tests import churn_project

URL = "sources:\n- kind: git\n  url: https://example.invalid/{}.git\n  ref: {}\n"


def _element(body: str = "", kind: str = "manual") -> str:
    return f"kind: {kind}\n{body}"


def _on(how: str, *names: str) -> str:
    return f"{how}:\n" + "".join(f"- {name}\n" for name in names)


def _feeds(name: str, count: int) -> dict:
    """`count` elements that build on `name`."""
    return {f"elements/on-{name}-{i}.bst": _element(_on("build-depends", f"{name}.bst")) for i in range(count)}


#: Each shape beside its clean twin.
FILES = {
    "project.conf": "name: tied\nmin-version: 2.0\nelement-path: elements\n",
    # A bootstrap tool feeds five elements, its runtime twin feeds one, and both read one include.
    "include/tool.yml": "variables:\n  ref: '1'\n",
    "elements/boot-tool.bst": _element("(@): include/tool.yml\n"),
    "elements/tool.bst": _element("(@): include/tool.yml\n"),
    **_feeds("boot-tool", 5),
    **_feeds("tool", 1),
    # The twin: the include's readers reach nothing, so sharing it carries a change nowhere.
    "include/even.yml": "variables:\n  ref: '1'\n",
    "elements/even-a.bst": _element("(@): include/even.yml\n"),
    "elements/even-b.bst": _element("(@): include/even.yml\n"),
    # Headers four elements build on, cut by a tool that changes more often than they do.
    "elements/cutter.bst": _element(),
    "elements/headers.bst": _element(_on("build-depends", "cutter.bst", "steady.bst")),
    "elements/ships-cutter.bst": _element(_on("runtime-depends", "cutter.bst")),  # which does not re-key it
    **_feeds("headers", 4),
    # The twin: a tool that changes as often as what it builds; and one that only a stack holds.
    "elements/steady.bst": _element(),
    "elements/stacked.bst": _element(),
    "elements/holds.bst": _element(_on("build-depends", "stacked.bst"), "stack"),
    **_feeds("holds", 3),
    # And a library, which is no tool: what links it needs it at run time too.
    "elements/lib.bst": _element(),
    "elements/links.bst": _element(_on("depends", "lib.bst")),
    **_feeds("links", 3),
    # The same tie as `depends:` writes it, edited once and reaching furthest.
    "elements/v.bst": _element(URL.format("v", 1)),
    "elements/v-abi.bst": _element(URL.format("v", 2) + _on("depends", "v.bst")),
    **_feeds("v-abi", 8),
    # An interface that needs its implementation at run time.
    "elements/x.bst": _element(URL.format("x", 1)),
    "elements/x-abi.bst": _element(URL.format("x", 2) + _on("runtime-depends", "x.bst")),
    **_feeds("x-abi", 3),
    # The twins: one that does not, and one whose run-time dependency is another repository's.
    "elements/y.bst": _element(URL.format("y", 1)),
    "elements/y-abi.bst": _element(URL.format("y", 2)),
    **_feeds("y-abi", 3),
    "elements/z.bst": _element(URL.format("z", 1) + _on("runtime-depends", "other.bst")),
    "elements/other.bst": _element(URL.format("other", 1)),
    **_feeds("z", 3),
}


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    made = churn_project.Repo(tmp_path_factory.mktemp("tied") / "repo")
    made.root.mkdir(parents=True, exist_ok=True)
    made.git("init", "-q", "-b", "main")
    made.commit("the project", **FILES)
    for path in (
        "include/tool.yml",
        "include/tool.yml",
        "include/even.yml",
        "elements/cutter.bst",
        "elements/cutter.bst",
        "elements/steady.bst",
        "elements/stacked.bst",
        "elements/headers.bst",
        "elements/x.bst",
        "elements/y.bst",
        "elements/other.bst",
        "elements/lib.bst",
        "elements/v.bst",
    ):
        made.touch(path)
    # Cut, these two still re-key what the other file of the commit does.
    both = {
        path: (made.project / path).read_text() + "# both\n" for path in ("include/tool.yml", "elements/boot-tool.bst")
    }
    made.commit("the include and its wide reader", **both)
    both = {
        path: (made.project / path).read_text() + "# both\n" for path in ("elements/x.bst", "elements/on-x-abi-0.bst")
    }
    made.commit("the implementation and one consumer", **both)
    made.touch("elements/y.bst")
    return made


@pytest.fixture(scope="module")
def document(repo):
    return history(str(repo.project), "2025-12-01").document


def _tie(row: dict) -> str:
    return row["paths"][0] if row["shape"] == "shared_file" else f"{row['dependency']} -> {row['element']}"


def _judged(repo) -> list:
    names = repo.git("log", "--format=%x00", "--name-only", "--no-renames").split("\0")[1:]
    return [[line.removeprefix("proj/") for line in block.split("\n") if line] for block in names]


def _builds(project, judged: list, touching: set) -> int:
    """The builds re-keyed by the commits that key one of `touching` or change it, over `project`'s own graph."""
    replay = Replay(ProjectGraph(str(project)), [])
    return sum(bin(replay.rekeyed(replay.keyed(files))).count("1") for files in judged if touching & set(files))


#: (tie, a rewrite that cuts it, the changed files its commits are found by)
CUTS = {
    "include/tool.yml": ("elements/boot-tool.bst", "(@): include/tool.yml\n", "", "include/tool.yml"),
    "cutter.bst -> headers.bst": ("elements/headers.bst", "- cutter.bst\n", "", "elements/cutter.bst"),
    "x.bst -> x-abi.bst": ("elements/x-abi.bst", "runtime-depends:\n- x.bst\n", "", "elements/x.bst"),
    "v.bst -> v-abi.bst": ("elements/v-abi.bst", "depends:\n- v.bst\n", "", "elements/v.bst"),
}


def test_each_shape_is_named_and_its_clean_twin_is_not(document):
    assert {_tie(row): row["shape"] for row in document["couplings"]} == {
        "include/tool.yml": "shared_file",
        "cutter.bst -> headers.bst": "build_tool",
        "x.bst -> x-abi.bst": "same_source",
        "v.bst -> v-abi.bst": "same_source",
    }


@pytest.mark.parametrize("tie", CUTS)
def test_the_price_is_what_the_project_without_the_tie_re_keys_less(repo, document, tmp_path, tie):
    path, old, new, changed = CUTS[tie]
    assert old in FILES[path]
    for name, text in {**FILES, path: FILES[path].replace(old, new)}.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    judged = _judged(repo)
    row = next(row for row in document["couplings"] if _tie(row) == tie)
    with_tie, cut = (_builds(project, judged, {changed}) for project in (repo.project, tmp_path))
    assert row["saved_builds"] == with_tie - cut > 0, (with_tie, cut)


def test_reach_is_told_with_the_tie_and_without(document):
    rows = {_tie(row): row for row in document["couplings"]}
    told = {tie: (row["commits"], row["reach"], row["reach_cut"]) for tie, row in rows.items()}
    assert told == {
        "include/tool.yml": (3, 8, 2),  # both readers, five and one above them; then the twin and its one
        "cutter.bst -> headers.bst": (2, 5, 0),
        "x.bst -> x-abi.bst": (2, 3, 0),  # x-abi itself does not re-key: the edge is a run-time one
        "v.bst -> v-abi.bst": (1, 9, 0),
    }
    assert rows["include/tool.yml"]["widest"] == ["boot-tool.bst"]
    assert rows["include/tool.yml"]["sharers"] == ["boot-tool.bst", "tool.bst"]
    assert rows["cutter.bst -> headers.bst"]["element_commits"] == 1


def test_two_wide_readers_are_cut_together(tmp_path):
    """A bootstrap tool and its stage are as wide as each other: a copy for one alone would save nothing."""
    files = {
        "project.conf": FILES["project.conf"],
        "include/tool.yml": "variables:\n  ref: '1'\n",
        **{f"elements/{name}.bst": _element("(@): include/tool.yml\n") for name in ("one", "two", "narrow")},
        **{f"elements/on-{i}.bst": _element(_on("build-depends", "one.bst", "two.bst")) for i in range(5)},
    }
    made = churn_project.Repo(tmp_path / "repo")
    made.root.mkdir(parents=True)
    made.git("init", "-q", "-b", "main")
    made.commit("the project", **files)
    (row,) = history(str(made.project), "2025-12-01").document["couplings"]
    assert (row["widest"], row["reach"], row["reach_cut"]) == (["one.bst", "two.bst"], 8, 1)


def test_the_text_names_the_ties_dearest_first(document):
    text = render_text(document)
    block = text[text.index("Quiet couplings") :].split("\n\n")[0].splitlines()
    assert block[0].startswith("Quiet couplings (top 4 of 4; ")
    order = sorted(document["couplings"], key=lambda row: -row["saved_builds"])
    assert [line.split()[0] for line in block[2:]] == [str(row["saved_builds"]) for row in order]
    assert "include/tool.yml: read by 2 elements, furthest through boot-tool.bst" in text
    assert "headers.bst build-depends on cutter.bst, edited more often (2 to 1)" in text
    assert "x-abi.bst needs x.bst at run time, and both come from one repository" in text


def test_a_tie_no_commit_moved_is_in_the_document_and_costs_nothing(repo):
    late = history(str(repo.project), "HEAD~1").document
    assert sorted((_tie(row), row["saved_builds"]) for row in late["couplings"]) == [
        ("include/tool.yml", 0),
        ("v.bst -> v-abi.bst", 0),
        ("x.bst -> x-abi.bst", 0),
    ]
    assert "Quiet couplings: none that re-keyed a build in this window." in render_text(late)


def test_the_rows_are_described_by_the_contract(document):
    described = schema(SCHEMA)["properties"]["couplings"]["items"]["properties"]
    assert set(described) == {key for row in document["couplings"] for key in row}
    assert json.dumps(document["couplings"])
    assert Counter(row["shape"] for row in document["couplings"]).total() == 4
