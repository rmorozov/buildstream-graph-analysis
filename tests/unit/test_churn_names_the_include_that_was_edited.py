"""UX-2852: where most of an element's commits changed an include and not its own file, the row names the include."""

import pytest

from bga.churn import history, render_text
from tests import churn_project

LINUX = "elements/include/linux.yml"
READS = f"kind: manual\n(@): {LINUX}\n"


@pytest.fixture(scope="module")
def document(tmp_path_factory):
    """`linux.yml` edited ten times, `bpf.bst` twice, `own.bst` five times and its include once."""
    repo = churn_project.Repo(tmp_path_factory.mktemp("churn") / "repo")
    repo.root.mkdir()
    repo.git("init", "-q", "-b", "main")
    repo.commit(
        "start",
        **{
            "project.conf": churn_project.FILES["project.conf"],
            LINUX: "variables:\n  version: '6'\n",
            "elements/include/own.yml": "variables:\n  version: '1'\n",
            "elements/bpf.bst": READS,
            "elements/headers.bst": READS,
            "elements/own.bst": "kind: manual\n(@): elements/include/own.yml\n",
        },
    )
    for path, times in ((LINUX, 10), ("elements/bpf.bst", 2), ("elements/own.bst", 5), ("elements/include/own.yml", 1)):
        for _ in range(times):
            repo.touch(path)
    return history(str(repo.project)).document


def test_the_table_names_the_include_most_commits_edited(document):
    rows = {e["name"]: e["edited_through"] for e in document["elements"]}
    assert rows["bpf.bst"] == {"path": LINUX, "commits": 10}
    assert rows["headers.bst"] == rows["bpf.bst"], "one include, both its consumers"
    line = next(each for each in render_text(document).splitlines() if "  bpf.bst" in each)
    assert line.endswith(f"bpf.bst, 10 of them in {LINUX}"), line


def test_an_element_edited_in_its_own_file_names_no_other(document):
    assert next(e for e in document["elements"] if e["name"] == "own.bst")["edited_through"] is None
    line = next(each for each in render_text(document).splitlines() if "  own.bst" in each)
    assert line.endswith("own.bst"), line


def test_many_owners_of_many_files_cost_one_entry_each():
    """1,000 elements stage `src/`, 1,000 files of it changed: a row per element and file held 215 MB."""
    import tracemalloc
    from collections import Counter
    from types import SimpleNamespace

    from bga.churn import _edited_through

    names = {f"e{i:04}.bst" for i in range(1_000)}
    replay = SimpleNamespace(project=SimpleNamespace(element_path="elements"), keyed=lambda paths: names)
    judged = [[f"src/{commit}-{i}.c" for i in range(100)] for commit in range(10)] + [["src/3-7.c"]]
    tracemalloc.start()
    try:
        through = _edited_through(replay, Counter(dict.fromkeys(names, 11)), judged)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert through == dict.fromkeys(names, {"path": "src/3-7.c", "commits": 2})
    assert peak < 5_000_000, peak
