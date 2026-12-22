"""`UX-1800`: a commit's re-keyed set is read from the project's `.bst` files and git log, with no `bst`.

Expected sets are written by hand over `tests/churn_project.py`'s project.
"""

import io
import json
import random
import shutil

import pytest

from bga.churn import diff, history
from bga.cli import main
from bga.graph.edg import compute_rekeyed
from bga.ingest.models import DependencyEdge, Element, Graph
from bga.project_graph import ProjectGraph, resolve_options
from tests import churn_project
from tests.churn_project import ELEMENTS, SHARED_SET
from tools.bst_rebuild_set import rebuild_set


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return churn_project.build(tmp_path_factory.mktemp("churn") / "repo")


@pytest.fixture
def repo(base, tmp_path):
    shutil.copytree(base.root, tmp_path / "repo", symlinks=True)
    copy = churn_project.Repo(tmp_path / "repo")
    copy._day = base._day
    return copy


def rekeyed(repo, spec="HEAD^!", **kwargs):
    return diff(str(repo.project), spec, **kwargs).document["diff"]["elements"]


def replayed(repo, **kwargs):
    return history(str(repo.project), **kwargs).document


def run(capsys, *argv):
    code = main(["churn", *argv])
    out, err = capsys.readouterr()
    return code, out, err


class TestTheThreeCommitProject:
    def test_the_last_diff_is_the_two_sharing_elements_and_their_trigger_set(self, base, capsys):
        code, out, err = run(capsys, str(base.project), "--diff", "HEAD^!")
        assert code == 0, err
        assert out.splitlines() == SHARED_SET
        assert err.startswith(f"5 of {len(ELEMENTS)} elements re-keyed by 1 changed file. An upper bound"), err
        assert "today's graph, read from the .bst files" in err

    def test_the_history_counts_each_commit(self, base):
        document = replayed(base)
        commits = document["commits"]
        assert (commits["read"], commits["not_judged"], commits["replayed"], commits["keying"]) == (3, 1, 2, 2)
        assert commits["not_judged_reasons"] == [{"reason": "project.conf", "commits": 1}]
        assert [(row["keyed"], row["rekeyed"]) for row in document["landings"]] == [
            (["shared-a.bst", "shared-b.bst"], 5),
            (["extra.bst"], 2),
        ]
        assert commits["rekeyed_builds"] == 7
        assert (commits["half"], commits["rekeying_half"]) == (8, 0)

    def test_an_element_carries_how_often_its_key_changed(self, base):
        rows = {row["name"]: row for row in replayed(base)["elements"]}
        assert sorted(rows) == ELEMENTS
        counts = {name: (row["direct_commits"], row["rekeyed_commits"]) for name, row in rows.items()}
        assert {name: seen for name, seen in counts.items() if seen != (0, 0)} == {
            "extra.bst": (1, 1),
            "appended.bst": (0, 1),
            "shared-a.bst": (1, 1),
            "shared-b.bst": (1, 1),
            "top.bst": (0, 1),
            "waits.bst": (0, 1),
            "app.bst": (0, 1),
        }
        # shared-a, top, waits, appended and, through `self.bst:base.bst`, consumer.
        assert rows["base.bst"]["reach"] == 5

    def test_the_masks_are_kept_for_pricing(self, base):
        kept = history(str(base.project))
        assert [sorted(kept.closure.members(mask)) for mask in kept.masks] == [
            SHARED_SET,
            ["appended.bst", "extra.bst"],
        ]

    def test_the_first_line_of_the_text_is_the_answer(self, base, capsys):
        code, out, _ = run(capsys, str(base.project), "--since", "2026-01-01")
        assert code == 0
        assert out.splitlines()[0] == (
            "2 of 2 replayed commits since 2026-01-01T00:00:00Z re-keyed an element; "
            f"0 re-keyed at least 8 of {len(ELEMENTS)} elements."
        )
        assert "7 element builds re-keyed over" in out and "a comment-only edit counts" in out


class TestTheReaderComposesAsBuildStreamDoes:
    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            # `(>)` with nothing under it, in depends and in sources.
            ("files/other/x", ["bare.bst", "other.bst"]),
            ("files/bare/x", ["bare.bst"]),
            # `(>)` composed onto an include's list.
            ("files/extra/x", ["appended.bst", "extra.bst"]),
            ("files/grown/x", ["grown.bst"]),
            ("files/listed/x", ["grown.bst"]),
            # The `(?)` branch that is false.
            ("files/never/x", []),
            # An include inside an include.
            ("include/nested.yml", SHARED_SET),
            ("patches/pq/0001.patch", ["patched.bst"]),
            # `x.bst:y` follows x's file, and this project's y when x stages this project.
            ("elements/self.bst", ["consumer.bst"]),
            (
                "files/base/x",
                ["appended.bst", "base.bst", "consumer.bst", "shared-a.bst", "top.bst", "waits.bst"],
            ),
        ],
    )
    def test_a_changed_file_re_keys(self, repo, path, expected):
        repo.touch(path)
        assert rekeyed(repo) == expected

    def test_an_option_flips_the_branch(self, repo):
        repo.touch("files/never/x")
        assert rekeyed(repo, options={"extra": "True"}) == ["choosy.bst"]

    def test_junctions_and_links_are_not_in_the_population(self, repo):
        repo.write("elements/alias.bst", "kind: link\nconfig:\n  target: other.bst\n")
        repo.write("elements/uses-alias.bst", "kind: manual\nbuild-depends:\n- alias.bst\n")
        repo.commit("a link")
        document = replayed(repo)
        names = [row["name"] for row in document["elements"]]
        assert "self.bst" not in names and "alias.bst" not in names
        assert document["graph"]["element_count"] == len(ELEMENTS) + 1
        repo.touch("files/other/x")
        assert rekeyed(repo) == ["bare.bst", "other.bst", "uses-alias.bst"]

    def test_a_target_closes_the_population(self, repo):
        repo.touch("include/shared.yml")
        document = diff(str(repo.project), "HEAD^!", targets=["top.bst"]).document
        assert document["graph"]["element_count"] == 3  # top, shared-a, base
        assert document["diff"]["elements"] == ["shared-a.bst", "top.bst"]

    def test_the_rekeyed_set_is_the_rebuild_set(self, base):
        project = ProjectGraph(str(base.project))
        rng = random.Random(1800)
        names = [f"r{i}" for i in range(60)]
        random_edges = [
            (names[i], names[j], rng.choice(["build", "runtime"]))
            for j in range(60)
            for i in range(j)
            if rng.random() < 0.07
        ]
        for uids, edges in ((list(project.elements), project.edges), (names, random_edges)):
            graph = Graph(
                elements=[Element(uid=u) for u in uids],
                dependencies=[DependencyEdge(p, s, t) for p, s, t in edges],
            )
            closure = compute_rekeyed(graph)
            document = {
                "elements": [{"uid": u} for u in uids],
                "dependencies": [{"predecessor": p, "successor": s, "dependency_type": t} for p, s, t in edges],
            }
            for uid in uids:
                assert set(closure[uid]) | {uid} == set(rebuild_set(document, [uid])), uid


class TestTheHistoryCountsWhatItDoesNotReplay:
    def test_an_include_of_project_conf_is_not_judged(self, repo, capsys):
        repo.touch("include/conf.yml")
        commits = replayed(repo)["commits"]
        assert commits["not_judged_reasons"] == [
            {"reason": "an include of project.conf", "commits": 1},
            {"reason": "project.conf", "commits": 1},
        ]
        code, out, err = run(capsys, str(repo.project), "--diff", "HEAD^!")
        assert code == 0
        assert out.splitlines() == ELEMENTS, "not judged lists every element, never an empty set"
        assert "Not judged (an include of project.conf changed)" in err
        assert (
            json.loads(run(capsys, str(repo.project), "--diff", "HEAD^!", "-f", "json")[1])["diff"]["judged"] is False
        )

    def test_an_empty_answer_prints_nothing(self, repo, capsys):
        repo.touch("files/never/x")
        code, out, _ = run(capsys, str(repo.project), "--diff", "HEAD^!")
        assert (code, out) == (0, "")

    def test_a_merge_is_counted_and_not_read(self, repo):
        repo.git("checkout", "-q", "-b", "side")
        repo.touch("files/other/x")
        repo.git("checkout", "-q", "main")
        repo.touch("files/grown/x")
        repo.git("merge", "-q", "--no-ff", "-m", "merge", "side")
        commits = replayed(repo)["commits"]
        assert (commits["merges_skipped"], commits["read"]) == (1, 5)

    def test_a_commit_outside_the_project_is_counted_and_paths_are_the_projects(self, repo):
        (repo.root / "notes.txt").write_text("again\n", encoding="utf-8")
        repo.git("commit", "-q", "-a", "-m", "outside")
        commits = replayed(repo)["commits"]
        assert commits["outside_project"] == 1
        assert (commits["keying"], commits["keying_nothing"]) == (2, 0)
        assert commits["replayed"] == commits["keying"] + commits["keying_nothing"] + commits["outside_project"]

    def test_a_path_gone_today_still_keys_its_directory(self, repo):
        repo.write("files/base/y", "gone\n")
        repo.commit("add")
        (repo.project / "files/base/y").unlink()
        repo.commit("remove")
        document = replayed(repo)
        assert document["commits"]["touching_gone_paths"] == 2
        assert "base.bst" in document["landings"][0]["keyed"]

    def test_since_a_revision_and_the_default_window(self, repo):
        first = repo.git("rev-list", "--max-parents=0", "HEAD").strip()
        document = replayed(repo, since=first)
        assert (document["window"]["from"], document["window"]["since_commit"]) == ("revision", first)
        assert document["commits"]["read"] == 2
        assert replayed(repo)["window"]["from"] == "default"

    def test_a_shallow_clone_drops_its_boundary(self, repo, tmp_path):
        churn_project.Repo(tmp_path).git("clone", "-q", "--depth", "2", f"file://{repo.root}", str(tmp_path / "cut"))
        cut = churn_project.Repo(tmp_path / "cut")
        assert cut.git("rev-parse", "--is-shallow-repository").strip() == "true"
        document = history(str(cut.project)).document
        assert document["window"]["truncated"] is True
        assert (document["commits"]["read"], document["commits"]["not_judged"]) == (1, 0)

    def test_paths_from_stdin(self, repo, capsys, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.StringIO("./files/other/x\nfiles/grown/x\n"))
        code, out, _ = run(capsys, str(repo.project), "--diff", "-")
        assert (code, out.splitlines()) == (0, ["bare.bst", "grown.bst", "other.bst"])

    def test_a_path_on_stdin_need_not_be_utf_8(self, repo, capsys, monkeypatch):
        monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(b"caf\xe9\nfiles/grown/x\n"), encoding="utf-8"))
        code, out, err = run(capsys, str(repo.project), "--diff", "-")
        assert (code, out.splitlines()) == (0, ["grown.bst"]), err

    def test_a_range_not_ending_at_head_is_named(self, repo, capsys):
        code, out, err = run(capsys, str(repo.project), "--diff", "HEAD~1^!")
        assert (code, out.splitlines()) == (0, ["appended.bst", "extra.bst"])
        assert "not at HEAD" in err


class TestAnUntrustedProject:
    def test_a_condition_is_never_evaluated_as_code(self, repo, tmp_path):
        marker = tmp_path / "ran"
        repo.write(
            "elements/evil.bst",
            f"kind: manual\n(?):\n- __import__('os').mkdir('{marker}'):\n    build-depends:\n    - base.bst\n",
        )
        repo.commit("evil")
        document = replayed(repo)
        assert not marker.exists()
        named = [e for e in document["unreadable"] if e["kind"] == "condition"]
        assert named and named[0]["name"].startswith("__import__"), document["unreadable"]
        repo.touch("files/base/x")
        assert "evil.bst" in rekeyed(repo), "a condition that cannot be evaluated takes its branch"

    @pytest.mark.parametrize(
        ("include", "text", "reason"),
        [
            ("include/loop.yml", "(@): include/loop.yml\n", "includes itself"),
            ("include/bomb.yml", "a: &a [x, x]\nb: [*a, *a]\n", "anchor"),
            ("include/deep.yml", "a: " + "[" * 500 + "]" * 500 + "\n", "nested more than"),
            ("include/broken.yml", "a: [\n", "not readable YAML"),
            ("../notes.txt", None, "outside the project"),
            ("include/gone.yml", None, "not a file here"),
        ],
        ids=["cycle", "anchor", "deep", "broken", "outside", "gone"],
    )
    def test_an_include_that_cannot_be_read_is_named(self, repo, include, text, reason):
        if text is not None:
            repo.write(include, text)
        repo.write("elements/odd.bst", f"kind: manual\n(@): {include}\n")
        repo.commit("odd")
        unreadable = replayed(repo)["unreadable"]
        assert [e for e in unreadable if reason in e["reason"]], unreadable

    def test_includes_that_name_each_other_end(self, repo):
        for i in range(12):
            others = "".join(f"- include/k{j}.yml\n" for j in range(12) if j != i)
            repo.write(f"include/k{i}.yml", f"(@):\n{others}")
        repo.write("elements/knot.bst", "kind: manual\n(@): include/k0.yml\n")
        repo.commit("knot")
        assert any("includes itself" in e["reason"] for e in replayed(repo)["unreadable"])


class TestARefusalIsOneSentence:
    def refused(self, capsys, *argv):
        code, out, err = run(capsys, *argv)
        assert (code, out) == (2, ""), (code, out, err)
        assert len(err.splitlines()) == 1 and err.startswith("Error: ") and "Traceback" not in err, err
        return err

    def test_no_project_conf(self, capsys, tmp_path):
        assert "no project.conf" in self.refused(capsys, str(tmp_path))

    def test_no_git_checkout(self, base, capsys, tmp_path, monkeypatch):
        shutil.copytree(base.project, tmp_path / "bare")
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
        assert "not inside a git checkout" in self.refused(capsys, str(tmp_path / "bare"))

    @pytest.mark.parametrize("since", ["last-week", "2025-13-40", "-x"])
    def test_a_bad_since(self, base, capsys, since):
        assert "--since" in self.refused(capsys, str(base.project), f"--since={since}")

    @pytest.mark.parametrize(
        ("spec", "said"),
        [
            ("nope..HEAD", "is not a range git can read"),
            # Refused before git sees it, not by git.
            ("--output=/tmp/x", "is not a git range"),
            ("", "is not a git range"),
        ],
    )
    def test_a_bad_range(self, base, capsys, spec, said):
        assert said in self.refused(capsys, str(base.project), f"--diff={spec}")

    def test_a_bad_option_and_target(self, base, capsys):
        assert "--option" in self.refused(capsys, str(base.project), "--option", "nope", "1")
        assert "junction" in self.refused(capsys, str(base.project), "--target", "self.bst")

    def test_a_dependency_cycle(self, repo, capsys):
        repo.write("elements/c1.bst", "kind: manual\nbuild-depends:\n- c2.bst\n")
        repo.commit("cycle", **{"elements/c2.bst": "kind: manual\nbuild-depends:\n- c1.bst\n"})
        assert "cycle" in self.refused(capsys, str(repo.project))

    def test_an_empty_window_is_an_answer(self, base, capsys):
        code, out, _ = run(capsys, str(base.project), "--since", "2999-01-01")
        assert code == 0
        assert out.startswith("No non-merge commit since 2999-01-01T00:00:00Z: nothing to replay.")


class TestWhatElseKeysAnElement:
    def test_a_local_junction_to_a_subproject_keys_its_consumers(self, repo):
        repo.write("elements/sub.bst", "kind: junction\nsources:\n- kind: local\n  path: subproject\n")
        repo.write("elements/takes.bst", "kind: manual\nbuild-depends:\n- sub.bst:lib.bst\n")
        repo.commit("junction", **{"subproject/elements/lib.bst": "kind: manual\n"})
        repo.touch("subproject/elements/lib.bst")
        assert rekeyed(repo) == ["takes.bst"]

    def test_an_override_keys_the_junctions_consumers(self, repo):
        repo.write(
            "elements/sub.bst",
            "kind: junction\nconfig:\n  overrides:\n    lib.bst: other.bst\n",
        )
        repo.commit("junction", **{"elements/takes.bst": "kind: manual\nbuild-depends:\n- sub.bst:app.bst\n"})
        repo.touch("files/other/x")
        assert rekeyed(repo) == ["bare.bst", "other.bst", "takes.bst"]

    def test_an_include_through_a_junction(self, repo):
        repo.write("elements/far.bst", "kind: junction\n")
        repo.write("elements/near-user.bst", "kind: manual\n(@): self.bst:include/shared.yml\n")
        repo.commit("includes", **{"elements/far-user.bst": "kind: manual\n(@): far.bst:include/shared.yml\n"})
        unreadable = [e for e in replayed(repo)["unreadable"] if "behind a junction" in e["reason"]]
        assert [e["name"] for e in unreadable] == ["far.bst:include/shared.yml"]
        repo.touch("include/nested.yml")
        assert rekeyed(repo) == sorted(SHARED_SET + ["near-user.bst"])
        repo.touch("elements/far.bst")
        assert rekeyed(repo) == ["far-user.bst"]

    def test_a_symlinked_source_is_keyed_by_what_it_points_at(self, repo):
        (repo.project / "files/alias").symlink_to("other")
        repo.commit("link", **{"elements/via.bst": "kind: import\nsources:\n- kind: local\n  path: files/alias\n"})
        repo.touch("files/other/x")
        assert "via.bst" in rekeyed(repo)

    def test_the_declared_default_targets_are_the_population(self, repo):
        conf = churn_project.FILES["project.conf"] + "defaults:\n  targets:\n  - top.bst\n"
        repo.commit("defaults", **{"project.conf": conf})
        graph = replayed(repo)["graph"]
        assert (graph["targets"], graph["element_count"]) == (["top.bst"], 3)


class TestAHostileShapeIsNoTraceback:
    @pytest.mark.parametrize(
        ("path", "text"),
        [
            ("project.conf", churn_project.FILES["project.conf"] + "defaults: everything\nvariables: [1]\n"),
            (
                "project.conf",
                "name: p\nelement-path: elements\noptions:\n  d:\n    type: enum\n    default: 2026-01-01\n",
            ),
            ("elements/odd.bst", 'kind: import\nsources:\n- kind: local\n  path: "files\\0x"\n'),
            ("elements/odd.bst", 'kind: import\n(@): "include\\0x.yml"\n'),
            ("elements/odd.bst", 'kind: import\n(@): "a\\0.bst:x.yml"\n'),
            ("elements/odd.bst", "kind: [a]\nsources: {kind: local}\ndepends:\n- [1]\n- {filename: {a: 1}}\n"),
            ("elements/odd.bst", "kind: import\nwhen: 2026-13-45\n"),
            ("elements/odd.bst", "? [a]\n: b\n"),
            # `element-path` was read after these were composed.
            ("project.conf", "name: p\nelement-path: elements\n(@): j.bst:inc.yml\n"),
            ("project.conf", "name: p\nelement-path: elements\n(@): {a: b}\n"),
        ],
        ids=[
            *("shapes", "date-default", "nul-source", "nul-include", "nul-junction", "types", "bad-date", "list-key"),
            *("conf-junction-include", "conf-mapping-include"),
        ],
    )
    def test_the_document_is_still_written(self, repo, capsys, path, text):
        repo.commit("odd", **{path: text})
        code, out, err = run(capsys, str(repo.project), "-f", "json")
        assert code == 0, err
        assert json.loads(out)["schema"] == "churn/v1"

    def test_a_name_a_terminal_would_act_on_is_escaped(self, repo, capsys):
        repo.commit("odd", **{"elements/e\x1b[31m.bst": "kind: manual\nbuild-depends:\n- base.bst\n"})
        repo.touch("files/base/x")
        code, out, _ = run(capsys, str(repo.project), "--diff", "HEAD^!")
        assert code == 0
        assert "\x1b" not in out and "e\\x1b[31m.bst" in out.splitlines()


def small(tmp_path, conf: str, **files) -> churn_project.Repo:
    """A repository of just these files, the project at its `proj/`."""
    repo = churn_project.Repo(tmp_path / "small")
    repo.root.mkdir()
    repo.git("init", "-q", "-b", "main")
    repo.commit("small", **{"project.conf": conf, **files})
    return repo


class TestAChangeThatCanMoveAnyKey:
    def test_a_plugin_junction_behind_a_link(self, repo, capsys):
        conf = churn_project.FILES["project.conf"] + "plugins:\n- origin: junction\n  junction: pj.bst\n"
        repo.commit(
            "linked plugins",
            **{
                "project.conf": conf,
                "elements/pj.bst": "kind: link\nconfig:\n  target: outer.bst:inner.bst\n",
                "elements/outer.bst": "kind: junction\nsources:\n- kind: local\n  path: outer\n",
                "outer/plugin.yaml": "x\n",
            },
        )
        for path in ("outer/plugin.yaml", "elements/outer.bst", "elements/pj.bst"):
            repo.touch(path)
            _, out, err = run(capsys, str(repo.project), "--diff", "HEAD^!")
            assert out.splitlines() == ELEMENTS and "Not judged (a plugin junction changed)" in err, path

    PLUGINS = (
        "plugins:\n- origin: local\n  path: plugins\n  elements:\n  - mine\n"
        "- origin: junction\n  junction: pj.bst\n  elements:\n  - theirs\n"
    )

    @pytest.mark.parametrize(
        ("path", "why"),
        [
            ("plugins/mine.yaml", "a local plugin"),
            ("elements/pj.bst", "a plugin junction"),
            ("vendor/plugins/theirs.py", "a plugin junction"),
            ("project.refs", "project.refs"),
            ("junction.refs", "junction.refs"),
        ],
    )
    def test_it_is_not_judged_and_named(self, repo, capsys, path, why):
        junction = "kind: junction\nsources:\n- kind: local\n  path: vendor\n"
        conf = churn_project.FILES["project.conf"] + self.PLUGINS
        first = dict.fromkeys(("plugins/mine.yaml", "vendor/plugins/theirs.py", "project.refs", "junction.refs"), "x\n")
        repo.commit("plugins", **{"project.conf": conf, "elements/pj.bst": junction, **first})
        repo.touch(path)
        code, out, err = run(capsys, str(repo.project), "--diff", "HEAD^!")
        assert code == 0 and out.splitlines() == ELEMENTS, err
        assert f"Not judged ({why} changed)" in err
        assert {"reason": why, "commits": 1} in replayed(repo)["commits"]["not_judged_reasons"]


class TestAJunctionsFilesAreReadUnderItsOwnOptions:
    @pytest.mark.parametrize(
        ("given", "read"),
        [
            ("", True),  # the subproject's default is True, this project's False
            ("config:\n  options:\n    f: 'False'\n", False),
            ("config:\n  options:\n    f: '%{mine}'\n", False),  # this project's exported option
            ("config:\n  options:\n    f: '%{nobody}'\n", True),  # unresolved: taken, and named
        ],
        ids=["default", "config", "variable", "unresolved"],
    )
    def test_a_condition_in_an_included_file(self, repo, given, read):
        option = "options:\n  f:\n    type: bool\n    description: d\n    default: {}\n"
        conf = churn_project.FILES["project.conf"] + (
            "  f:\n    type: bool\n    description: d\n    default: False\n    variable: mine\n"
        )
        repo.commit(
            "junction",
            **{
                "project.conf": conf,
                "sub/project.conf": "name: sub\n" + option.format("True"),
                "sub/inc.yml": "(?):\n- f:\n    (@): deep.yml\n",
                "sub/deep.yml": "variables:\n  v: '1'\n",
                "elements/j.bst": "kind: junction\nsources:\n- kind: local\n  path: sub\n" + given,
                "elements/reads.bst": "kind: manual\n(@): j.bst:inc.yml\n",
            },
        )
        repo.touch("sub/deep.yml")
        assert ("reads.bst" in rekeyed(repo)) is read
        unnamed = [u["name"] for u in replayed(repo)["unreadable"] if u["kind"] == "condition"]
        assert unnamed == (["f"] if "nobody" in given else [])


class TestWhatAChangeSetIsReadFrom:
    def test_a_merge_is_compared_with_its_first_parent(self, repo, capsys):
        repo.git("checkout", "-q", "-b", "side")
        repo.touch("files/other/x")
        repo.git("checkout", "-q", "main")
        repo.touch("files/never/x")
        repo.git("merge", "-q", "--no-ff", "side", "-m", "merge")
        code, out, err = run(capsys, str(repo.project), "--diff", "HEAD^!")
        assert (code, out.splitlines()) == (0, ["bare.bst", "other.bst"]), err
        assert "HEAD^! is compared with a merge's first parent." in err

    def test_a_first_commit_is_compared_with_nothing(self, tmp_path, capsys):
        repo = churn_project.Repo(tmp_path / "repo")
        repo.root.mkdir()
        repo.git("init", "-q", "-b", "main")
        repo.commit("a file", **{"files/other/x": "1\n"})
        repo.commit("the project", **churn_project.FILES)
        root = repo.git("rev-list", "--max-parents=0", "HEAD").strip()
        code, out, err = run(capsys, str(repo.project), "--diff", f"{root}^!")
        assert (code, out.splitlines()) == (0, ["bare.bst", "other.bst"]), err
        assert "compared with nothing: the commit has no parent" in err

    def listed(self, capsys, monkeypatch, repo, text):
        monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(text.encode()), encoding="utf-8"))
        code, out, err = run(capsys, str(repo.project), "--diff", "-")
        assert code == 0, err
        return out.splitlines(), err

    def test_a_path_git_quoted(self, repo, capsys, monkeypatch):
        element = "kind: import\nsources:\n- kind: local\n  path: files/\u00e9\n"
        repo.commit("accent", **{"elements/accent.bst": element, "files/\u00e9/x": "1\n"})
        assert self.listed(capsys, monkeypatch, repo, '"files/\\303\\251/x"\n')[0] == ["accent.bst"]

    def test_a_path_from_the_git_root_and_an_absolute_one(self, repo, capsys, monkeypatch):
        out, err = self.listed(capsys, monkeypatch, repo, "proj/files/other/x\n")
        assert out == ["bare.bst", "other.bst"] and "match nothing" not in err
        assert self.listed(capsys, monkeypatch, repo, f"{repo.project}/files/bare/x\n")[0] == ["bare.bst"]

    def test_a_path_that_reads_both_ways_keys_both(self, repo, capsys, monkeypatch):
        element = "kind: import\nsources:\n- kind: local\n  path: proj/files/other\n"
        repo.commit("nested", **{"elements/nested.bst": element, "proj/files/other/x": "1\n"})
        out, err = self.listed(capsys, monkeypatch, repo, "proj/files/other/x\n")
        assert out == ["bare.bst", "nested.bst", "other.bst"]
        assert "by 1 changed file." in err and "match nothing" not in err

    def test_paths_that_match_nothing_are_counted(self, repo, capsys, monkeypatch):
        out, err = self.listed(capsys, monkeypatch, repo, "notes.txt\nnope/x\nfiles/bare/gone\n")
        assert out == ["bare.bst"]
        assert "2 of 3 listed paths match nothing in the project." in err


class TestTheDefaultElementPathIsTheRoot:
    @pytest.mark.parametrize("declared", ["", "element-path: .\n"], ids=["absent", "dot"])
    def test_names_are_root_relative(self, tmp_path, capsys, declared):
        repo = small(
            tmp_path,
            "name: p\nmin-version: 2.0\n" + declared,
            **{
                "files/x": "1\n",
                "elements/x.bst": "kind: import\nsources:\n- kind: local\n  path: files\n",
                "top.bst": "kind: stack\ndepends:\n- elements/x.bst\n",
                "nested/project.conf": "name: n\n",
                "nested/other.bst": "kind: stack\n",
            },
        )
        repo.touch("files/x")
        assert rekeyed(repo) == ["elements/x.bst", "top.bst"]
        assert replayed(repo)["graph"]["element_count"] == 2


class TestAFileBehindALinkOrAJunction:
    def test_an_include_through_a_junction_is_read(self, repo):
        junction = "kind: junction\nsources:\n- kind: local\n  path: sub\n  directory: in\n"
        repo.commit(
            "junction",
            **{
                "elements/j.bst": junction,
                "sub/inc.yml": "(@): nested.yml\n",
                "sub/nested.yml": "build-depends:\n- other.bst\n",
                "elements/through.bst": "kind: manual\n(@): j.bst:in/inc.yml\n",
            },
        )
        # `nested.yml` is the junction's own, so it resolves at the junction's root.
        repo.write("sub/inc.yml", "(@): in/nested.yml\n")
        repo.commit("rooted")
        repo.touch("sub/nested.yml")
        assert rekeyed(repo) == ["through.bst"]
        repo.touch("files/other/x")
        assert "through.bst" in rekeyed(repo)

    def test_a_symlink_on_the_way_to_a_local_path(self, repo):
        repo.write("v1/d/f", "1\n")
        repo.write("v2/d/f", "2\n")
        (repo.project / "files/cur").symlink_to("../v1")
        element = "kind: import\nsources:\n- kind: local\n  path: files/cur/d\n"
        repo.commit("linked", **{"elements/linked.bst": element})
        (repo.project / "files/cur").unlink()
        (repo.project / "files/cur").symlink_to("../v2")
        repo.commit("retarget")
        assert rekeyed(repo) == ["linked.bst"]

    def test_an_include_of_project_conf_behind_a_symlink(self, repo, capsys):
        repo.write("include/real.yml", "variables:\n  q: '1'\n")
        (repo.project / "include/conf.yml").unlink()
        (repo.project / "include/conf.yml").symlink_to("real.yml")
        repo.commit("linked")
        repo.touch("include/real.yml")
        assert (
            "Not judged (an include of project.conf changed)" in run(capsys, str(repo.project), "--diff", "HEAD^!")[2]
        )


class TestTheWindowAndItsBoundaries:
    def test_a_commit_dated_earlier_does_not_end_the_walk(self, repo, monkeypatch):
        repo.touch("files/other/x", when="2020-01-01T00:00:00Z")
        repo.touch("files/bare/x")
        for by_date in (None, lambda project, at: []):  # git's own filter, and the one for an older git
            if by_date:
                monkeypatch.setattr("bga.churn._by_date", by_date)
            commits = replayed(repo, since="2026-01-01")["commits"]
            assert commits["read"] == 4, commits

    def test_the_default_window_is_365_days(self, repo):
        repo.touch("files/other/x", when="2024-01-01T00:00:00Z")
        repo.touch("files/bare/x")
        assert replayed(repo)["commits"]["read"] == 4

    @pytest.mark.parametrize(("files", "reasons"), [(400, []), (401, [{"reason": "over 400 files", "commits": 1}])])
    def test_over_400_files_is_tree_wide(self, repo, files, reasons):
        repo.commit("bulk", **{f"files/bulk/{i}": "1\n" for i in range(files)})
        told = replayed(repo)["commits"]["not_judged_reasons"]
        assert [r for r in told if r["reason"] != "project.conf"] == reasons

    def test_exactly_half_counts(self, tmp_path):
        repo = small(
            tmp_path,
            "name: p\nelement-path: elements\n",
            **{
                "files/a": "1\n",
                "elements/a.bst": "kind: import\nsources:\n- kind: local\n  path: files/a\n",
                "elements/b.bst": "kind: stack\ndepends:\n- a.bst\n",
                "elements/c.bst": "kind: stack\n",
                "elements/d.bst": "kind: stack\n",
            },
        )
        repo.touch("files/a")
        commits = replayed(repo)["commits"]
        assert (commits["half"], commits["rekeying_half"]) == (2, 1)


class TestWhatTheReaderResolves:
    def test_a_later_include_overrides_an_earlier_one(self, repo):
        repo.commit(
            "order",
            **{
                "include/one.yml": "build-depends:\n- base.bst\n",
                "include/two.yml": "build-depends:\n- other.bst\n",
                "elements/ordered.bst": "kind: manual\n(@):\n- include/one.yml\n- include/two.yml\n",
            },
        )
        repo.touch("files/other/x")
        assert "ordered.bst" in rekeyed(repo)
        repo.touch("files/base/x")
        assert "ordered.bst" not in rekeyed(repo)

    def test_a_prepend_onto_a_prepend_keeps_both(self, repo):
        repo.commit(
            "prepend",
            **{
                "include/first.yml": "build-depends:\n  (<):\n  - other.bst\n",
                "elements/both.bst": "kind: manual\n(@): include/first.yml\nbuild-depends:\n  (<):\n  - extra.bst\n",
            },
        )
        for path in ("files/other/x", "files/extra/x"):
            repo.touch(path)
            assert "both.bst" in rekeyed(repo), path

    def test_the_arch_is_the_hosts_not_the_first_listed(self, monkeypatch):
        monkeypatch.setattr("platform.machine", lambda: "AMD64")
        declared = {"a": {"type": "arch", "values": ["aarch64", "x86_64"]}}
        assert resolve_options(declared, {}) == {"a": "x86_64"}

    def test_reach_counts_only_the_population(self, base):
        rows = {e["name"]: e["reach"] for e in replayed(base, targets=["top.bst"])["elements"]}
        assert rows["base.bst"] == 2  # shared-a and top, not the eight it reaches in the whole project

    def test_git_that_will_not_start_is_said_so(self, base, capsys, tmp_path, monkeypatch):
        monkeypatch.setenv("PATH", str(tmp_path))
        code, _, err = run(capsys, str(base.project))
        assert code == 2 and "git cannot be run" in err and "checkout" not in err, err

    def test_an_include_that_is_no_file_name_is_named_so(self, repo):
        repo.commit("odd", **{"elements/odd.bst": "kind: manual\n(@): {a: b}\n"})
        reasons = [u["reason"] for u in replayed(repo)["unreadable"]]
        assert reasons == ["is not a file name (included by elements/odd.bst)"]


class TestACustomSourceKind:
    FILES = {
        "files/mirrored/f": "1\n",
        "elements/mirrored.bst": "kind: import\nsources:\n- kind: mirror\n  %s: files/mirrored\n",
    }

    def test_a_kind_mapped_in_an_include_of_project_conf_is_read(self, repo):
        repo.commit("bad", **{"include/kinds.yml": 'variables:\n  bga-source-kinds: "mirror=nothing"\n'})
        repo.commit("in", **{"project.conf": "name: p\nelement-path: elements\n(@): include/kinds.yml\n"})
        with pytest.raises(RuntimeError, match="mirror=nothing"):
            ProjectGraph(str(repo.project))
        repo.write("include/kinds.yml", 'variables:\n  bga-source-kinds: "mirror=git"\n')
        assert ProjectGraph(str(repo.project))._kind_map == {"mirror": "git"}

    def test_an_unmapped_kind_keys_a_path_the_project_holds(self, repo):
        repo.commit("custom", **{name: text.replace("%s", "path") for name, text in self.FILES.items()})
        repo.touch("files/mirrored/f")
        assert rekeyed(repo) == ["mirrored.bst"]


class TestProjectConfIsReadAsBuildStreamReadsIt:
    """BuildStream 2.8.2: `options` once includes are composed, `defaults` and `element-path` before any."""

    F = "options:\n  extra:\n    type: bool\n    description: d\n    default: False\n  f:\n    type: bool\n    description: d\n    default: {}\n"
    CHOICE = "kind: stack\n(?):\n- f:\n    depends:\n    - other.bst\n"

    @pytest.mark.parametrize("default", [True, False])
    def test_an_option_declared_in_an_include(self, repo, default):
        repo.commit(
            "options",
            **{
                "project.conf": "name: p\nelement-path: elements\n(@): include/options.yml\n",
                "include/options.yml": self.F.format(default) + "(?):\n- f:\n    variables:\n      v: '1'\n",
                "elements/choice.bst": self.CHOICE,
            },
        )
        project = ProjectGraph(str(repo.project))
        assert (project.options, project.unreadable) == ({"extra": False, "f": default}, [])
        assert project.variables.get("v") == ("1" if default else None)
        assert (("other.bst", "choice.bst", "build") in project.edges) is default
        assert ProjectGraph(str(repo.project), {"f": "True"}).options["f"] is True

    def test_a_junctions_option_declared_in_an_include(self, repo):
        repo.commit(
            "junction",
            **{
                "sub/project.conf": "name: sub\n(@): options.yml\n",
                "sub/options.yml": self.F.format("False"),
                "sub/inc.yml": "(?):\n- f:\n    (@): deep.yml\n",
                "sub/deep.yml": "variables:\n  v: '1'\n",
                "elements/j.bst": "kind: junction\nsources:\n- kind: local\n  path: sub\n",
                "elements/reads.bst": "kind: manual\n(@): j.bst:inc.yml\n",
            },
        )
        assert ProjectGraph(str(repo.project)).unreadable == []

    @pytest.mark.parametrize(("raw", "read"), [("", []), ("defaults:\n  targets:\n  - top.bst\n", ["top.bst"])])
    def test_defaults_and_element_path_in_an_include_are_not_read(self, repo, raw, read):
        repo.commit(
            "include",
            **{
                "project.conf": churn_project.FILES["project.conf"].replace("- include/conf.yml", "- include/late.yml")
                + raw,
                "include/late.yml": "element-path: files\ndefaults:\n  targets:\n  - base.bst\n",
            },
        )
        document = replayed(repo)
        assert (document["graph"]["targets"], document["unreadable"]) == (read, [])


def test_the_fixture_starts_no_background_maintenance(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_TRACE", str(tmp_path / "trace"))
    repo.touch("files/other/x")
    trace = (tmp_path / "trace").read_text(encoding="utf-8")
    assert "commit" in trace and "maintenance run" not in trace


def _junction(sources: str, config: str = "") -> str:
    return "kind: junction\n" + (f"config:\n{config}" if config else "") + f"sources:\n{sources}"


def _staged(path: str, directory: str = ".") -> str:
    return f"- kind: local\n  path: {path}\n  directory: {directory}\n"


def _uses(*names: str) -> str:
    return "kind: manual\nbuild-depends:\n" + "".join(f"- {name}\n" for name in names)


def _link(target: str) -> str:
    return f"kind: link\nconfig:\n  target: {target}\n"


#: `self.bst`'s sources in the fixture, and its `extra` set the other way.
_ALL = _staged("project.conf") + _staged("elements", "elements") + _staged("files", "files")
_EXTRA = "  options:\n    extra: True\n"
_NEVER, _BASE = "files/never/x", "files/base/x"
#: `mid.bst` needs `choosy.bst` only where `mode` is b, and `choosy.bst` takes `files/never` only where it is c.
_MODES = "options:\n  mode:\n    type: enum\n    description: d\n    values: [a, b, c]\n    default: a\n"
_NESTED = {
    "project.conf": "name: p\nelement-path: elements\n" + _MODES,
    "elements/self.bst": _junction(_ALL)
    + "(?):\n- mode == 'a':\n    config:\n      options:\n        mode: b\n"
    + "- mode != 'a':\n    config:\n      options:\n        mode: c\n",
    "elements/choosy.bst": "kind: manual\n(?):\n- mode == 'c':\n    sources:\n    - kind: local\n      path: files/never\n",
    "elements/mid.bst": "kind: manual\n(?):\n- mode == 'b':\n    build-depends:\n    - self.bst:choosy.bst\n",
}
_OUTER = {
    "outer/project.conf": "name: outer\nelement-path: elements\n",
    "outer/elements/theirs.bst": "kind: junction\n",
    "outer/elements/top.bst": _uses("theirs.bst:base.bst"),
    "elements/outer.bst": _junction(_staged("outer"), "  overrides:\n    theirs.bst: self.bst\n"),
}


class TestAReferenceThroughThisProjectsOwnJunction:
    """Each shape's `user.bst` moves its key in BuildStream 2.8.2 when the edited file changes."""

    @pytest.mark.parametrize(
        ("needs", "edit", "files"),
        [
            ("self.bst:choosy.bst", _NEVER, {"elements/self.bst": _junction(_ALL, _EXTRA)}),
            ("self.bst:choosy.bst", _NEVER, {"elements/self.bst": _junction(_staged("."), _EXTRA)}),
            ("a.bst:choosy.bst", _NEVER, {"elements/self.bst": _junction(_ALL, _EXTRA)}),
            ("a.bst:base.bst", _BASE, {}),
            ("self.bst:self.bst:base.bst", _BASE, {}),
            ("self.bst:mid.bst", _NEVER, _NESTED),
            ("self.bst:base.bst", "alt/x", {"elements/self.bst": _junction(_ALL + _staged("alt", "files/base"))}),
            (
                "self.bst:base.bst",
                "fix.patch",
                {"elements/self.bst": _junction(_ALL + "- kind: patch\n  path: fix.patch\n")},
            ),
            ("self.bst:base.bst", "in/x", {"elements/self.bst": _junction(_ALL + _staged("in", "in"), "  path: in\n")}),
            (
                "self.bst:choosy.bst",
                _NEVER,
                {"elements/self.bst": _junction(_ALL.replace("project.conf", "alt/project.conf"))},
            ),
            ("outer.bst:top.bst", _BASE, _OUTER),
        ],
        ids=[
            *("options", "options-whole-tree", "links-then-options", "two-links", "twice", "options-again"),
            *("remapped", "patched", "subpath", "other-conf", "override"),
        ],
    )
    def test_the_consumer_is_rekeyed(self, repo, needs, edit, files):
        links = {"elements/a.bst": _link("b.bst"), "elements/b.bst": _link("self.bst")}
        first = {
            "alt/x": "1\n",
            "alt/project.conf": "name: alt\nelement-path: elements\n",
            "fix.patch": "1\n",
            "in/x": "1\n",
        }
        repo.commit("shape", **{**first, **links, **files, "elements/user.bst": _uses(needs)})
        repo.touch(edit)
        assert "user.bst" in rekeyed(repo)

    def test_other_options_do_not_key_the_whole_project(self, repo):
        junction = _junction(_ALL, _EXTRA)
        repo.commit("shape", **{"elements/self.bst": junction, "elements/user.bst": _uses("self.bst:choosy.bst")})
        repo.touch("files/listed/x")
        assert rekeyed(repo) == ["grown.bst"]
        repo.touch(_NEVER)
        assert rekeyed(repo) == ["user.bst"], "nor another element behind the junction its other consumers"

    def test_what_a_shared_element_reaches_counts_its_consumers(self, repo):
        junction = _junction(_ALL, _EXTRA)
        repo.commit("shape", **{"elements/self.bst": junction, "elements/user.bst": _uses("self.bst:shared-a.bst")})
        assert ("shared-a.bst", "user.bst", "build") in ProjectGraph(str(repo.project)).edges

    def test_a_loop_only_the_other_options_lack_is_no_cycle(self, repo):
        leaf = "kind: manual\n(?):\n- not extra:\n    build-depends:\n    - user.bst\n"
        repo.commit(
            "shape",
            **{
                "elements/self.bst": _junction(_ALL, _EXTRA),
                "elements/leaf.bst": leaf,
                "elements/user.bst": _uses("self.bst:leaf.bst"),
            },
        )
        repo.commit("leaf", **{"elements/leaf.bst": leaf + "variables:\n  z: '1'\n"})
        assert rekeyed(repo) == ["leaf.bst", "user.bst"]

    @pytest.mark.parametrize("back", ["a.bst", "a.bst:b.bst"])
    def test_links_with_no_end_are_named(self, repo, back):
        links = {"elements/a.bst": _link("b.bst"), "elements/b.bst": _link(back)}
        repo.commit("loop", **{**links, "elements/user.bst": _uses("a.bst:base.bst")})
        assert any("lead to no end" in e["reason"] for e in ProjectGraph(str(repo.project)).unreadable)

    def test_an_include_below_a_junctions_path(self, repo):
        files = {"in/project.conf": "name: q\n", "in/v.yml": "variables:\n  v: '1'\n"}
        junction = _junction(_staged("."), "  path: in\n")
        repo.commit(
            "shape", **{**files, "elements/j.bst": junction, "elements/user.bst": "kind: manual\n(@): j.bst:v.yml\n"}
        )
        repo.touch("in/v.yml")
        assert "user.bst" in rekeyed(repo)

    def test_a_plugin_junction_that_is_this_project(self, repo, capsys):
        conf = churn_project.FILES["project.conf"] + "plugins:\n- origin: junction\n  junction: a.bst\n"
        repo.commit("plugins", **{"project.conf": conf, "elements/a.bst": _link("self.bst")})
        repo.touch(_BASE)
        assert "Not judged (a plugin junction changed)" in run(capsys, "--diff", "HEAD^!", str(repo.project))[2]
