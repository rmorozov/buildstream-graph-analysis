"""`UX-1801`: `bga churn --run` prices each commit's union of re-keyed elements once, under its widest.

Prices are written by hand from the fixture's commits and the run's seconds.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys

import pytest

from bga.cli import main
from bga.project_graph import ProjectError
from bga.rebuild_cost import classify
from tests import churn_project

REPO = __file__.rsplit("/tests/", 1)[0]
#: `zstd` reaches further than `glibc` and sorts after it, so only reach can pick it.
CONSUMERS = {"left": ["join"], "right": ["join"], "zstd": ["two", "three"], "glibc": ["one"]}
SOURCES = [*CONSUMERS, "gcc-headers"]
CONF = "name: cost\nmin-version: 2.0\nelement-path: elements\n"
#: Built seconds. `one` is absent from the run, `three` only fetched, `sub.bst:one.bst` is another project's.
BUILT = {
    "left.bst": 1,
    "right.bst": 2,
    "join.bst": 4,
    "zstd.bst": 10,
    "two.bst": 20,
    "glibc.bst": 0,
    "sub.bst:one.bst": 1000,
}
PULLED = {"three.bst": 100}


def _files() -> dict:
    files = {"project.conf": CONF}
    for name in SOURCES:
        files[f"files/{name}/x"] = "1\n"
        files[f"elements/{name}.bst"] = f"kind: import\nsources:\n- kind: local\n  path: files/{name}\n"
    for consumer in ["join", "one", "two", "three"]:
        needs = "".join(f"- {name}.bst\n" for name, used_by in CONSUMERS.items() if consumer in used_by)
        files[f"elements/{consumer}.bst"] = f"kind: manual\nbuild-depends:\n{needs}"
    files["elements/idle.bst"] = "kind: stack\n"  # no judged commit re-keys it
    return files


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    root = tmp_path_factory.mktemp("cost")
    repo = churn_project.Repo(root / "repo")
    repo.root.mkdir()
    repo.git("init", "-q", "-b", "main")
    repo.commit("the project", **_files())  # not judged: it adds project.conf
    for names in (["left", "right"], ["left"], ["zstd", "glibc"], ["gcc-headers"]):
        repo.commit(f"touch {names}", **{f"files/{name}/x": f"{len(names)}{name}\n" for name in names})
    churn_project.write_run(root / "run", BUILT, PULLED)
    return root


@pytest.fixture
def repo(base, tmp_path):
    shutil.copytree(base / "repo", tmp_path / "repo")
    return churn_project.Repo(tmp_path / "repo")


def run(capsys, *argv):
    code = main(["churn", *map(str, argv)])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def cost(capsys, repo, run_dir=None):
    code, out, err = run(capsys, repo.project, "-f", "json", *(["--run", run_dir] if run_dir else []))
    assert code == 0, err
    return json.loads(out)["rebuild_cost"]


def by_name(rows):
    return {row["name"]: row for row in rows}


class TestAPriceIsAUnionPerCommit:
    def test_the_total_is_the_hand_sum(self, capsys, repo, base):
        block = cost(capsys, repo, base / "run")
        # left+right 7 s once (summed per element it is 11), left 5 s, zstd+glibc 30 s, gcc-headers none.
        assert (block["build_us"], block["priced_builds"], block["priced_elements"]) == (42_000_000, 8, 6)
        assert "not_priced" not in block

    def test_each_cause_in_time_order(self, capsys, repo, base):
        rows = cost(capsys, repo, base / "run")["causes"]
        told = [(r["name"], r["commits"], r["rekeyed_builds"], r["priced_builds"], r.get("build_us")) for r in rows]
        assert told == [
            ("zstd.bst", 1, 5, 3, 30_000_000),
            ("left.bst", 2, 5, 5, 12_000_000),
            ("gcc-headers.bst", 1, 1, 0, None),
        ]

    def test_classes_in_builds_and_time(self, capsys, repo, base):
        block = cost(capsys, repo, base / "run")
        assert block["classes_from"] == "default"
        told = [(c["name"], c["rekeyed_builds"], c.get("build_us")) for c in block["classes"]]
        assert told == [("build tools", 5, 30_000_000), ("libraries", 5, 12_000_000), ("interface", 1, None)]

    def test_unpriced_and_absent_are_named(self, capsys, repo, base):
        block = cost(capsys, repo, base / "run")
        assert block["unpriced"] == ["gcc-headers.bst", "one.bst", "three.bst", "idle.bst"]
        assert block["absent"] == ["sub.bst:one.bst"]

    def test_the_text_says_first_how_much_it_priced(self, capsys, repo, base):
        code, out, err = run(capsys, repo.project, "--run", base / "run")
        lines = out.splitlines()
        assert code == 0, err
        assert lines[0] == (
            "Priced 72.7% of re-keyed builds (8 of 11; 6 of 10 elements): 42.0 s over 365 days "
            "for those alone, not the project's cost."
        )
        assert "    30.0 s   60.0%         5        1  build tools  zstd.bst" in lines
        assert "         -    0.0%         1        1  interface    gcc-headers.bst" in lines
        assert "   45.5%   71.4%  build tools" in lines
        assert "    9.1%       -  interface" in lines
        assert "       1 commits  one.bst" in lines
        assert "Not in this checkout: 1 element the run has tasks for: sub.bst:one.bst." in lines

    def test_a_tie_goes_to_the_first_name_under_any_hash_seed(self, repo):
        told = set()
        for seed in "012345":
            done = subprocess.run(
                [sys.executable, "-m", "bga.cli", "churn", str(repo.project), "-f", "json"],
                capture_output=True,
                text=True,
                check=True,
                cwd=REPO,
                env={**os.environ, "PYTHONHASHSEED": seed, "PYTHONPATH": REPO},
            )
            both = [c for c in json.loads(done.stdout)["landings"] if len(c["keyed"]) == 2]
            told.add(tuple(c["widest"] for c in both))
        assert told == {("zstd.bst", "left.bst")}


class TestWithoutAMeasuredBuildThereIsNoTime:
    def test_no_run_gives_shares_of_builds(self, capsys, repo):
        block = cost(capsys, repo)
        assert block["not_priced"] == "no run given"
        assert not {"build_us", "causes", "priced_builds"} & set(block)
        _, out, _ = run(capsys, repo.project)
        assert out.splitlines()[-2:] == [
            "Re-keyed builds by cause class (default name rules): build tools 45.5%, libraries 45.5%, interface 9.1%.",
            "not priced: no run given (--run RUN prices them in measured build time).",
        ]

    @pytest.mark.parametrize(
        ("built", "why"),
        [
            ({}, "the run built no element"),
            ({"sub.bst:left.bst": 5}, "none of the 1 element the run built is counted in this checkout"),
            ({"idle.bst": 5}, None),
        ],
    )
    def test_the_time_column_is_refused_and_never_zero(self, capsys, repo, tmp_path, built, why):
        if why is None:  # built, in the checkout, and no commit re-keys it
            why = "no re-keyed element has a measured build"
        run_dir = churn_project.write_run(tmp_path / "run", built, {"left.bst": 3})
        block = cost(capsys, repo, run_dir)
        assert block["not_priced"] == why
        assert '"build_us"' not in json.dumps(block)
        _, out, _ = run(capsys, repo.project, "--run", run_dir)
        assert out.startswith(f"Not priced: {why}. 11 element builds"), out
        assert " 0.0 s" not in out and " 0.0 h" not in out
        # Ranked by re-keyed builds instead, a tie by name.
        assert [c["name"] for c in block["causes"]] == ["left.bst", "zstd.bst", "gcc-headers.bst"]


def declare(repo, value: str) -> None:
    repo.commit("classes", **{"project.conf": CONF + f"variables:\n  bga-cause-classes: {value}\n"})


class TestTheProjectDeclaresItsClasses:
    def test_the_first_rule_wins_and_the_rest_is_other(self, capsys, repo):
        declare(repo, "'mine=left|zstd;later=zstd'")
        block = cost(capsys, repo)
        assert block["classes_from"] == "project.conf"
        assert {name: row["rekeyed_builds"] for name, row in by_name(block["classes"]).items()} == {
            "mine": 10,
            "other": 1,
        }
        _, out, _ = run(capsys, repo.project)
        assert "(bga-cause-classes in project.conf): mine 90.9%, other 9.1%." in out

    def test_a_name_two_default_rules_match_takes_the_first(self, capsys, repo):
        # `gcc-headers.bst` is both an interface (headers.bst) and a toolchain (gcc) name.
        assert [c["name"] for c in cost(capsys, repo)["classes"]][-1] == "interface"

    @pytest.mark.parametrize(
        ("value", "named"),
        [
            ("'mine=('", "entry 'mine=(' in project.conf is not a pattern"),
            ("'mine'", "entry 'mine' in project.conf is not `name=regex`"),
            ("'=x'", "entry '=x' in project.conf is not `name=regex`"),
            ("[a]", "bga-cause-classes in project.conf is not a string"),
        ],
    )
    def test_a_bad_entry_fails_naming_itself(self, capsys, repo, value, named):
        declare(repo, value)
        code, out, err = run(capsys, repo.project)
        assert (code, out) == (2, "")
        assert len(err.splitlines()) == 1 and named in err, err

    def test_a_pattern_that_never_ends_is_refused_by_name(self):
        before, timer = signal.getsignal(signal.SIGALRM), signal.getitimer(signal.ITIMER_REAL)[0]
        with pytest.raises(ProjectError, match=r"entry 'slow=\(a\+\)\+\$' .* took over 0.2 s .*simplify"):
            classify(["a" * 60 + "!"], [("slow", re.compile(r"(a+)+$"))], "other", budget_s=0.2)
        assert signal.getsignal(signal.SIGALRM) == before
        left = signal.getitimer(signal.ITIMER_REAL)[0]
        assert left <= timer and bool(left) == bool(timer), "an outer alarm is put back"


class TestARefusalIsOneSentence:
    def refused(self, capsys, *argv):
        code, out, err = run(capsys, *argv)
        assert (code, out) == (2, ""), (out, err)
        assert len(err.splitlines()) == 1 and err.startswith("Error: "), err
        return err

    def test_a_change_set_is_not_priced(self, capsys, repo, base):
        err = self.refused(capsys, repo.project, "--diff", "HEAD^!", "--run", base / "run")
        assert "--run prices a window's commits" in err

    def test_a_path_that_is_no_directory(self, capsys, repo, tmp_path):
        assert "not a run directory" in self.refused(capsys, repo.project, "--run", tmp_path / "none")

    @pytest.mark.parametrize("name", ["trace.json", "graph.json", "run-context.json"])
    def test_a_broken_run_file(self, capsys, repo, base, tmp_path, name):
        shutil.copytree(base / "run", tmp_path / "run")
        (tmp_path / "run" / name).write_text("[]" if name == "graph.json" else "[1", encoding="utf-8")
        assert "is not a run directory" in self.refused(capsys, repo.project, "--run", tmp_path / "run")

    def test_an_alias_is_the_churned_projects_snapshot(self, capsys, repo, base):
        shutil.copytree(base / "run", repo.project / ".bga" / "runs" / "20260101T000000-aaaaaa" / "run")
        assert cost(capsys, repo, "@last")["build_us"] == 42_000_000
