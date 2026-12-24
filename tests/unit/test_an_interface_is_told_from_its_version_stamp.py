"""`UX-1804`: `bga interface-churn` counts how often a repository's interface files change, and marks version stamps.

The fixture is a whole repository of its own, never a shallow clone of this one: a `Makefile` every release bumps,
headers that move now and then, and a line of history that left before the range starts.
"""

import json
import subprocess

import pytest

from bga.cli import main
from bga.interface_churn import read, render
from bga.project_graph import ProjectError
from bga.schemas import INTERFACE_CHURN
from tests import churn_project

GLOBS = ["include/**", "Makefile"]


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    made = churn_project.Repo(tmp_path_factory.mktemp("source") / "repo")
    made.project = made.root  # the repository's own top
    made.root.mkdir(parents=True)
    git = made.git
    git("init", "-q", "-b", "main")
    made.commit("first", **{"Makefile": "V=0\n", "include/a.h": "a\n", "include/sub/b.h": "b\n", "src/x.c": "x\n"})
    git("branch", "old")
    git("tag", "v0")
    made.commit("implementation", **{"src/x.c": "x1\n"})
    made.commit("release 1", Makefile="V=1\n")
    git("tag", "v1")
    git("tag", "v1-again")
    made.commit("a header, twice", **{"include/a.h": "a1\n", "src/x.c": "x2\n"})
    made.commit("and once more", **{"include/a.h": "a2\n"})
    made.commit("a nested one, tried", **{"include/sub/b.h": "b1\n"})
    made.commit("and taken back", **{"include/sub/b.h": "b\n"})
    made.commit("release 2", Makefile="V=2\n")
    git("tag", "-a", "v2", "-m", "annotated")
    git("tag", "-a", "v2-signed", "v2", "-m", "a tag of a tag")
    git("checkout", "-q", "old")
    made.commit("a fix on the old line", **{"include/a.h": "old\n"})
    git("tag", "v0.1")
    git("checkout", "-q", "main")
    git("merge", "-q", "-s", "ours", "-m", "the old line, joined", "old")
    git("mv", "include/sub/b.h", "include/sub/c.h")
    made.commit("a rename")
    made.commit("release 3", Makefile="V=3\n")
    git("tag", "v3")
    git("tag", "nightly", "HEAD~1")
    made.commit("after the last release", **{"src/x.c": "x3\n"})
    return made


@pytest.fixture(scope="module")
def document(source):
    return read(str(source.root), "v0..v3", GLOBS, "v*")


def _file(document, path):
    return next(row for row in document["files"] if row["path"] == path)


class TestTheStampIsToldFromTheHeader:
    def test_the_file_every_release_changes_is_a_stamp_and_a_header_is_not(self, source):
        straight = read(str(source.root), "v0..v3", GLOBS, "v[123]")
        makefile, header = _file(straight, "Makefile"), _file(straight, "include/a.h")
        assert (makefile["releases"], makefile["release_share"], makefile["stamp"]) == (3, 1.0, True)
        assert (header["releases"], header["release_share"], header["stamp"]) == (1, 1 / 3, False)

    def test_one_release_without_it_is_enough_to_be_no_stamp(self, document):
        # v0.1 is a fix on the old line and bumps nothing.
        assert (_file(document, "Makefile")["releases"], _file(document, "Makefile")["stamp"]) == (3, False)

    def test_the_counts_with_and_without_the_stamp(self, source):
        straight = read(str(source.root), "v0..v3", GLOBS, "v[123]")
        # 3 bumps, 4 header commits, the fix on the old line and the rename; `src/x.c` alone is no interface.
        assert straight["commits"] == {"read": 10, "touching": 9, "touching_besides_stamps": 6}
        releases = straight["releases"]
        assert (releases["compared"], releases["touching"], releases["touching_besides_stamps"]) == (3, 3, 2)
        assert [row["files_besides_stamps"] for row in releases["rows"]] == [0, 1, 2]

    def test_a_header_changed_and_changed_back_moved_in_no_release(self, document):
        nested = _file(document, "include/sub/b.h")
        assert (nested["commits"], nested["releases"]) == (3, 1)  # tried, taken back, and renamed away in v3

    def test_a_rename_is_one_file_gone_and_one_come(self, document):
        assert _file(document, "include/sub/b.h")["present"] is False
        assert _file(document, "include/sub/c.h")["present"] is True


class TestAReleaseIsComparedWithTheOneBefore:
    def test_a_tag_on_another_line_is_compared_with_its_own_past(self, document):
        since = {row["tags"][0]: row["since"] for row in document["releases"]["rows"]}
        assert since == {"v0.1": "v0", "v1": "v0", "v2": "v1", "v3": "v2"}

    def test_two_tags_of_one_commit_are_one_release(self, document):
        assert [row["tags"] for row in document["releases"]["rows"] if "v1" in row["tags"]] == [["v1", "v1-again"]]

    def test_a_tag_of_a_tag_is_a_release_of_its_commit(self, document):
        assert ["v2", "v2-signed"] in [row["tags"] for row in document["releases"]["rows"]]

    def test_a_tag_that_left_before_the_start_is_named_and_not_compared(self, source):
        later = read(str(source.root), "v1..v3", GLOBS, "v*")
        assert later["releases"]["without_a_release_before"] == ["v0.1"]
        assert [row["tags"][0] for row in later["releases"]["rows"]] == ["v2", "v3"]
        assert "Not compared: 1 tag with no release before it" in render(later)

    def test_every_tag_is_a_release_unless_told_which(self, source):
        every = read(str(source.root), "v0..v3", GLOBS)
        assert ["nightly"] in [row["tags"] for row in every["releases"]["rows"]]

    def test_one_release_says_that_it_cannot_tell(self, source):
        one = read(str(source.root), "v1..v2", GLOBS)
        assert {row["path"] for row in one["files"] if row["stamp"]} == {"Makefile", "include/a.h"}
        assert "any file it changed reads as a stamp" in render(one)

    def test_no_release_leaves_the_share_unsaid(self, source):
        none = read(str(source.root), "v3..main", ["src/**"])
        assert none["releases"]["compared"] == 0
        assert [(row["release_share"], row["stamp"]) for row in none["files"]] == [(None, False)]
        assert "No tag in the range has a release before it" in render(none)


class TestTheGlobs:
    def test_one_star_stays_in_its_directory(self, source):
        shallow = read(str(source.root), "v0..v3", ["include/*"], "v[123]")
        assert {row["path"] for row in shallow["files"]} == {"include/a.h"}

    def test_a_header_no_tree_holds_is_named(self, source):
        some = read(str(source.root), "v0..v3", ["include/**", "generated/unistd.h"])
        assert [row["files"] for row in some["globs"]] == [2, 0]
        assert "generated/unistd.h matches no file at v3: the range removed it, the glob is off, or" in render(some)

    def test_they_count_from_the_top_wherever_it_is_asked(self, source):
        assert read(str(source.root / "src"), "v0..v3", GLOBS)["commits"]["touching"] == 9

    def test_a_range_that_changes_nothing_of_it(self, source):
        still = read(str(source.root), "v3..main", GLOBS)
        assert still["commits"] == {"read": 1, "touching": 0, "touching_besides_stamps": 0}
        assert still["files"] == []


class TestTheClone:
    def test_one_without_file_content_answers_the_same(self, source, document, tmp_path):
        source.git("config", "uploadpack.allowFilter", "true")
        clone = tmp_path / "blobless.git"
        subprocess.run(
            ["git", "clone", "-q", "--bare", "--filter=blob:none", source.root.as_uri(), str(clone)],
            check=True,
            capture_output=True,
        )
        # With the original out of reach a blob it asked for would be an error.
        subprocess.run(["git", "-C", str(clone), "remote", "set-url", "origin", "file:///nowhere"], check=True)
        assert read(str(clone), "v0..v3", GLOBS, "v*") == document

    def test_a_shallow_one_says_so_and_drops_its_boundary(self, source, tmp_path):
        clone = tmp_path / "shallow"
        subprocess.run(
            ["git", "clone", "-q", "--depth=2", source.root.as_uri(), str(clone)], check=True, capture_output=True
        )
        subprocess.run(["git", "-C", str(clone), "fetch", "-q", "--depth=1", "origin", "tag", "v0"], check=True)
        cut = read(str(clone), "v0..HEAD", GLOBS)
        assert cut["truncated"] is True
        assert cut["commits"] == {"read": 1, "touching": 0, "touching_besides_stamps": 0}
        assert "Truncated" in render(cut)

    @pytest.mark.parametrize(
        "asked, said",
        [
            ("v0", "is not a range"),
            ("..v3", "is not a range"),
            ("v0...v3", "is not a range"),
            ("nope..v3", "'nope' is no commit"),
            ("--all..v3", "'--all' is no commit"),
        ],
    )
    def test_a_range_that_cannot_be_read_is_refused(self, source, asked, said):
        with pytest.raises(ProjectError, match=said):
            read(str(source.root), asked, GLOBS)

    def test_the_end_is_head_when_left_out(self, source):
        assert read(str(source.root), "v0..", GLOBS)["range"]["end"] == "HEAD"


class TestTheCommand:
    def test_it_prints_the_document_and_the_rate_the_split_takes(self, source, capsys):
        asked = ["interface-churn", str(source.root), "v0..v3", *GLOBS, "--release-tags", "v[123]"]
        assert main([*asked, "-f", "json"]) == 0
        assert json.loads(capsys.readouterr().out)["schema"] == INTERFACE_CHURN
        assert main(asked) == 0
        text = capsys.readouterr().out
        assert "9 of 10 commits in v0..v3 changed an interface file (90.0%), and 3 of 3 releases did (100.0%)." in text
        assert "Version stamp: Makefile changed at every release (3 of 3)." in text
        assert "`bga moves`: 0.9 (0.6 without the stamps) for an element that follows its commits, 1 (0.667" in text

    def test_no_repository_is_an_error_and_not_a_traceback(self, tmp_path, capsys):
        assert main(["interface-churn", str(tmp_path), "a..b", "x"]) == 2
        assert "is not a git repository" in capsys.readouterr().err
