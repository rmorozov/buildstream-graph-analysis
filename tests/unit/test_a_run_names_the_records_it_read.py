"""`UX-997`: a run names the records it read, at the sha it read them.

`tools/dev_records.py` against a real, local, bare `origin`: `fetch`
prints the tip sha it reached, honours `--at` a past one, and falls
back to the last cached copy - printed `(cached)` - when the remote is
unreachable. `publish` seeds the branch the first time, builds a new
commit on its tip the second, and refuses (pushing nothing) a record
`dev_adopt_check` rejects - the flake ledger's own guard, for real.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys

import pytest
import yaml

REPO = pathlib.Path(__file__).resolve().parents[2]

#: What `dev_records.py publish` needs to run for real, including one
#: guard chain (`tests/flake_ledger.json`'s) to prove a rejection.
TREE = (
    "tools/dev_records.py",
    "tools/dev_adopt_check.py",
    "tools/__init__.py",
    "tools/dev_flake_census.py",
    "tests/unit/__init__.py",
    "tests/unit/test_a_file_with_three_excursions_has_a_filed_task.py",
)


def _git(cwd, *args, check=True, env=None):
    run_env = {**os.environ, **(env or {})}
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
        cwd=cwd,
        check=check,
        capture_output=True,
        text=True,
        env=run_env,
    )


def _ledger(*files):
    return json.dumps(
        {
            "entries": [
                {"file": name, "run_id": str(i), "shift": 1.7, "confirmed": False} for i, name in enumerate(files)
            ],
            "declared": {},
        }
    )


def _seed(tmp_path_work):
    for rel in TREE:
        dest = tmp_path_work / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, dest)
    (tmp_path_work / "docs/backlog/scenarios").mkdir(parents=True)
    (tmp_path_work / "docs/backlog/scenarios/.keep").write_text("", encoding="utf-8")
    (tmp_path_work / "docs/audits").mkdir(parents=True)
    (tmp_path_work / "docs/audits/mutation.md").write_text("# mutation\n", encoding="utf-8")
    (tmp_path_work / "tests/ci_reference.json").write_text("{}", encoding="utf-8")
    (tmp_path_work / "tests/touch_map.json").write_text("{}", encoding="utf-8")
    (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger(), encoding="utf-8")


def _repo(tmp_path):
    """A checkout with a bare `origin`, the tree `dev_records.py`
    needs, and one commit on `main`."""
    tmp_path_work, remote = tmp_path / "tmp_path_work", tmp_path / "remote.git"
    _seed(tmp_path_work)
    _git(tmp_path_work, "init", "-q", "-b", "main")
    _git(tmp_path_work, "add", ".")
    _git(tmp_path_work, "commit", "-q", "-m", "base")
    _git(tmp_path, "clone", "-q", "--bare", str(tmp_path_work), str(remote))
    _git(tmp_path_work, "remote", "add", "origin", str(remote))
    return tmp_path_work, remote


def _repo_migrated(tmp_path):
    """`UX-997` T2's own shape: the four paths `git rm --cached` and
    gitignored, none written yet - `_dirty` has no index entry to diff,
    only the baseline `fetch` hashes."""
    tmp_path_work, remote = tmp_path / "tmp_path_work", tmp_path / "remote.git"
    for rel in TREE:
        dest = tmp_path_work / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / rel, dest)
    (tmp_path_work / "docs/backlog/scenarios").mkdir(parents=True)
    (tmp_path_work / "docs/backlog/scenarios/.keep").write_text("", encoding="utf-8")
    (tmp_path_work / "docs/audits").mkdir(parents=True)
    (tmp_path_work / ".gitignore").write_text(
        "tests/ci_reference.json\ntests/touch_map.json\n"
        "tests/flake_ledger.json\ndocs/audits/mutation.md\n"
        "tests/.records-sha\ntests/.records-baseline.json\n",
        encoding="utf-8",
    )
    _git(tmp_path_work, "init", "-q", "-b", "main")
    _git(tmp_path_work, "add", ".")
    _git(tmp_path_work, "commit", "-q", "-m", "base")
    _git(tmp_path, "clone", "-q", "--bare", str(tmp_path_work), str(remote))
    _git(tmp_path_work, "remote", "add", "origin", str(remote))
    return tmp_path_work, remote


def _parents(cwd, ref):
    """The commit object's own `parent` header lines - `cat-file`, not
    `log`: a direct object read, not a history walk (`UX-637`)."""
    body = _git(cwd, "cat-file", "-p", ref).stdout.splitlines()
    return [line.split()[1] for line in body if line.startswith("parent ")]


def _clone_job(tmp_path, remote, name):
    """A second checkout of `main` off `remote` - a different CI job,
    which never saw whatever another job has since published."""
    job = tmp_path / name
    _git(tmp_path, "clone", "-q", str(remote), str(job))
    return job


def _recorded_base(cwd):
    got = _git(cwd, "config", "--get", "bga.records-base", check=False)
    return got.stdout.strip() if got.returncode == 0 else None


def _dev_records(tmp_path_work, *args):
    run_env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    run_env["PATH"] = f"{pathlib.Path(sys.executable).parent}{os.pathsep}{run_env['PATH']}"
    return subprocess.run(
        [sys.executable, "tools/dev_records.py", *args], cwd=tmp_path_work, env=run_env, capture_output=True, text=True
    )


class TestPublishSeedsThenBuilds:
    def test_the_first_publish_seeds_an_orphan_root(self, tmp_path):
        tmp_path_work, remote = _repo(tmp_path)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py", "t.py"), encoding="utf-8")
        done = _dev_records(tmp_path_work, "publish")
        assert done.returncode == 0, done.stdout + done.stderr
        assert "records @ " in done.stdout, done.stdout
        assert _parents(remote, "refs/heads/records") == [], "the seeding commit has a parent"
        shown = _git(remote, "show", "refs/heads/records:tests/ci_reference.json").stdout
        assert shown == "{}"

    def test_a_second_publish_builds_on_the_tip(self, tmp_path):
        tmp_path_work, remote = _repo(tmp_path)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py", "t.py"), encoding="utf-8")
        first = _dev_records(tmp_path_work, "publish")
        assert first.returncode == 0, first.stdout + first.stderr
        first_sha = first.stdout.strip().rsplit(" ", 1)[-1]

        refetch = _dev_records(tmp_path_work, "fetch")
        assert refetch.returncode == 0, refetch.stdout + refetch.stderr
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py", "t.py", "other.py"), encoding="utf-8")
        second = _dev_records(tmp_path_work, "publish")
        assert second.returncode == 0, second.stdout + second.stderr
        assert _parents(remote, "refs/heads/records") == [first_sha]


class TestFetch:
    def test_the_tip_sha_is_printed_and_files_written(self, tmp_path):
        tmp_path_work, remote = _repo(tmp_path)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py"), encoding="utf-8")
        published = _dev_records(tmp_path_work, "publish")
        assert published.returncode == 0, published.stdout + published.stderr
        tip = published.stdout.strip().rsplit(" ", 1)[-1]

        tmp_path_reader = tmp_path / "tmp_path_reader"
        shutil.copytree(tmp_path_work, tmp_path_reader)
        (tmp_path_reader / "tests/ci_reference.json").write_text("garbage", encoding="utf-8")
        done = _dev_records(tmp_path_reader, "fetch")
        assert done.returncode == 0, done.stdout + done.stderr
        assert done.stdout.strip() == f"records @ {tip}"
        assert (tmp_path_reader / "tests/ci_reference.json").read_text() == "{}"
        assert (tmp_path_reader / "tests/.records-sha").read_text().strip() == tip

    def test_at_a_past_sha_is_honoured(self, tmp_path):
        tmp_path_work, remote = _repo(tmp_path)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py"), encoding="utf-8")
        first = _dev_records(tmp_path_work, "publish")
        assert first.returncode == 0, first.stdout + first.stderr
        first_sha = first.stdout.strip().rsplit(" ", 1)[-1]

        refetch = _dev_records(tmp_path_work, "fetch")
        assert refetch.returncode == 0, refetch.stdout + refetch.stderr
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py", "t.py"), encoding="utf-8")
        second = _dev_records(tmp_path_work, "publish")
        assert second.returncode == 0, second.stdout + second.stderr

        tmp_path_reader = tmp_path / "tmp_path_reader"
        shutil.copytree(tmp_path_work, tmp_path_reader)
        done = _dev_records(tmp_path_reader, "fetch", "--at", first_sha)
        assert done.returncode == 0, done.stdout + done.stderr
        assert done.stdout.strip() == f"records @ {first_sha}"
        assert (tmp_path_reader / "tests/flake_ledger.json").read_text() == _ledger("t.py")

    def test_offline_with_a_cached_copy_says_so(self, tmp_path):
        tmp_path_work, remote = _repo(tmp_path)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py"), encoding="utf-8")
        published = _dev_records(tmp_path_work, "publish")
        assert published.returncode == 0, published.stdout + published.stderr
        tip = published.stdout.strip().rsplit(" ", 1)[-1]
        first = _dev_records(tmp_path_work, "fetch")
        assert first.stdout.strip() == f"records @ {tip}"

        _git(tmp_path_work, "remote", "set-url", "origin", str(tmp_path / "no-such-remote.git"), check=True)
        offline = _dev_records(tmp_path_work, "fetch")
        assert offline.returncode == 0, offline.stdout + offline.stderr
        assert offline.stdout.strip() == f"{tip} (cached)"

    def test_offline_with_no_cache_is_refused(self, tmp_path):
        tmp_path_work, remote = _repo(tmp_path)
        _git(tmp_path_work, "remote", "set-url", "origin", str(tmp_path / "no-such-remote.git"), check=True)
        done = _dev_records(tmp_path_work, "fetch")
        assert done.returncode != 0
        assert "::error::" in done.stdout + done.stderr


#: A git that fails, or never answers, the first `$BAD` fetches; its sleep is a child that holds the pipes, as git's helper does.
FLAKY = """#!/bin/sh
case "$1" in fetch)
    echo x >> "$TRIED"
    if [ "$(wc -l < "$TRIED")" -le "$BAD" ]; then
        [ "$HOW" = hangs ] && { sleep 300; exit 1; }
        echo "fatal: unable to access" >&2; exit 128
    fi;;
esac
exec REAL "$@"
"""


class TestFetchMeetsABadNetwork:
    """`UX-4185`: a runner that could not reach GitHub waited 270 s, and then ran the suite without the records."""

    def _published(self, tmp_path):
        tmp_path_work, remote = _repo(tmp_path)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py"), encoding="utf-8")
        done = _dev_records(tmp_path_work, "publish")
        assert done.returncode == 0, done.stdout + done.stderr
        return remote, done.stdout.strip().rsplit(" ", 1)[-1]

    def _fetch(self, tmp_path_job, tmp_path, bad, how, *args):
        """(result, tries) of a fetch with short limits, the first `bad` of its tries failing `how`."""
        stub = tmp_path / "bin"
        stub.mkdir(exist_ok=True)
        (stub / "git").write_text(FLAKY.replace("REAL", shutil.which("git")), encoding="utf-8")
        (stub / "git").chmod(0o755)
        tried = tmp_path / "tried"
        tried.unlink(missing_ok=True)
        code = (
            "import sys; sys.path.insert(0, 'tools'); import dev_records as d; d.TRY_S, d.PAUSE_S = 2, 0; "
            f"sys.exit(d.main(['fetch', *{list(args)!r}]))"
        )
        env = {**os.environ, "PATH": f"{stub}{os.pathsep}{os.environ['PATH']}"}
        env.update(TRIED=str(tried), BAD=str(bad), HOW=how)
        done = subprocess.run(
            [sys.executable, "-c", code], cwd=tmp_path_job, env=env, capture_output=True, text=True, timeout=60
        )
        return done, len(tried.read_text().splitlines())

    @pytest.mark.parametrize("how", ["fails", "hangs"])
    def test_it_is_tried_again(self, tmp_path, how):
        remote, tip = self._published(tmp_path)
        tmp_path_job = _clone_job(tmp_path, remote, "job")
        _git(tmp_path_job, "update-ref", "-d", "refs/remotes/origin/records")
        done, tries = self._fetch(tmp_path_job, tmp_path, 2, how)
        assert (done.returncode, done.stdout.strip(), tries) == (0, f"records @ {tip}", 3), done.stderr
        assert ("no answer in 2 s" if how == "hangs" else "unable to access") in done.stderr, done.stderr

    def test_the_checkouts_own_copy_is_read_when_nothing_answers(self, tmp_path):
        remote, tip = self._published(tmp_path)
        tmp_path_job = _clone_job(tmp_path, remote, "job")
        assert _dev_records(tmp_path_job, "fetch").returncode == 0
        (tmp_path_job / "tests/flake_ledger.json").write_text(_ledger("later.py"), encoding="utf-8")
        later = _dev_records(tmp_path_job, "publish").stdout.strip().rsplit(" ", 1)[-1]
        _git(tmp_path_job, "fetch", "-q", "origin")
        for asked, sha, held in (([], later, "later.py"), (["--at", tip], tip, "t.py")):
            (tmp_path_job / "tests/.records-sha").unlink()
            done, tries = self._fetch(tmp_path_job, tmp_path, 9, "fails", *asked)
            assert (done.returncode, done.stdout.strip(), tries) == (0, f"records @ {sha} (cloned)", 3), done.stderr
            assert (tmp_path_job / "tests/flake_ledger.json").read_text() == _ledger(held)
            assert _recorded_base(tmp_path_job) == sha

    def test_a_copy_already_fetched_is_not_waited_for(self, tmp_path):
        remote, tip = self._published(tmp_path)
        tmp_path_job = _clone_job(tmp_path, remote, "job")
        assert _dev_records(tmp_path_job, "fetch").returncode == 0
        done, tries = self._fetch(tmp_path_job, tmp_path, 9, "fails")
        assert (done.stdout.strip(), tries) == (f"{tip} (cached)", 1)

    def test_a_job_that_tests_stops_where_the_records_are_missing(self):
        """A job that publishes may go on: `publish` refuses a base it never read. One that tests may not."""
        swallowed, strict = [], 0
        for path in sorted((REPO / ".github/workflows").glob("*.yml")):
            for name, job in yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"].items():
                runs = [str(step.get("run", "")) for step in job.get("steps", [])]
                publishes = any("dev_records.py publish" in run for run in runs)
                for run in runs:
                    if "dev_records.py fetch" in run and not publishes:
                        swallowed += [f"{path.name}: {name}"] if "||" in run else []
                        strict += "||" not in run
        assert swallowed == [] and strict >= 7, (swallowed, strict)


class TestPublishRefusesARejectedRecord:
    def test_a_ledger_its_guard_accepts_is_published(self, tmp_path):
        """The control: without it, the refusal below could be a broken fixture."""
        tmp_path_work, remote = _repo(tmp_path)
        before = _git(remote, "rev-parse", "--verify", "refs/heads/records", check=False)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py", "t.py"), encoding="utf-8")
        done = _dev_records(tmp_path_work, "publish")
        assert done.returncode == 0, done.stdout + done.stderr
        after = _git(remote, "rev-parse", "--verify", "refs/heads/records")
        assert before.returncode != 0 and after.returncode == 0

    def test_a_ledger_its_guard_rejects_is_refused_and_nothing_is_pushed(self, tmp_path):
        tmp_path_work, remote = _repo(tmp_path)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py", "t.py", "t.py"), encoding="utf-8")
        done = _dev_records(tmp_path_work, "publish")
        assert done.returncode != 0, done.stdout + done.stderr
        assert "test_the_real_ledger_has_no_unfiled_repeat_excursion" in done.stdout, done.stdout
        refused = _git(remote, "rev-parse", "--verify", "refs/heads/records", check=False)
        assert refused.returncode != 0, "the rejected record was pushed anyway"


class TestPublishRefusesAStaleBase:
    """The verifier's own repro: `fetch`'s failure is swallowed by the
    workflow's `|| true`, `publish`'s own second fetch (`_records_tip`)
    then succeeds, and a naive overlay would drop whatever the branch
    gained in between. Two checkouts of the same `remote`, one for each
    job."""

    def test_a_swallowed_fetch_failure_refuses_rather_than_drops_a_row(self, tmp_path):
        _, remote = _repo(tmp_path)

        # A second job fetches (the branch does not exist yet: a known,
        # empty base), then publishes "b" - the row a naive overlay
        # would later lose.
        tmp_path_other = _clone_job(tmp_path, remote, "tmp_path_other")
        refetch = _dev_records(tmp_path_other, "fetch")
        assert refetch.returncode == 0, refetch.stdout + refetch.stderr
        assert _recorded_base(tmp_path_other) == "none"
        (tmp_path_other / "tests/flake_ledger.json").write_text(_ledger("b"), encoding="utf-8")
        published_b = _dev_records(tmp_path_other, "publish")
        assert published_b.returncode == 0, published_b.stdout + published_b.stderr
        tip_b = published_b.stdout.strip().rsplit(" ", 1)[-1]
        assert _git(remote, "show", f"{tip_b}:tests/flake_ledger.json").stdout == _ledger("b")

        # The victim job: a fresh checkout - `main`'s own tracked copy,
        # never touched by either publish above - whose fetch fails, and
        # whose clone brought no records branch (`UX-4185`).
        tmp_path_victim = _clone_job(tmp_path, remote, "tmp_path_victim")
        _git(tmp_path_victim, "update-ref", "-d", "refs/remotes/origin/records")
        _git(tmp_path_victim, "remote", "set-url", "origin", str(tmp_path / "no-such-remote.git"), check=True)
        failed = _dev_records(tmp_path_victim, "fetch")
        assert failed.returncode != 0, failed.stdout + failed.stderr
        assert _recorded_base(tmp_path_victim) is None, "a failed fetch recorded a base"

        # Its own adopt tool appends "e" on top of the stale tree it has.
        (tmp_path_victim / "tests/flake_ledger.json").write_text(_ledger("e"), encoding="utf-8")

        # The remote answers again by the time `publish` runs.
        _git(tmp_path_victim, "remote", "set-url", "origin", str(remote), check=True)
        refused = _dev_records(tmp_path_victim, "publish")
        assert refused.returncode != 0, refused.stdout + refused.stderr
        assert "::error::" in refused.stdout, refused.stdout
        assert "none" in refused.stdout and tip_b in refused.stdout, refused.stdout

        # Nothing moved, and "b" is exactly where the other job left it.
        after = _git(remote, "rev-parse", "refs/heads/records").stdout.strip()
        assert after == tip_b
        assert _git(remote, "show", f"{tip_b}:tests/flake_ledger.json").stdout == _ledger("b")

    def test_a_cloned_copy_that_is_behind_refuses_too(self, tmp_path):
        """`UX-4185`: the checkout's own copy is a base that `publish` compares, as it does a fetched one."""
        tmp_path_work, remote = _repo(tmp_path)
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("a"), encoding="utf-8")
        assert _dev_records(tmp_path_work, "publish").returncode == 0
        tmp_path_victim = _clone_job(tmp_path, remote, "victim")
        assert _dev_records(tmp_path_work, "fetch").returncode == 0
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("a", "b"), encoding="utf-8")
        assert _dev_records(tmp_path_work, "publish").returncode == 0
        tip = _git(remote, "rev-parse", "refs/heads/records").stdout

        _git(tmp_path_victim, "remote", "set-url", "origin", str(tmp_path / "no-such-remote.git"))
        assert "(cloned)" in _dev_records(tmp_path_victim, "fetch").stdout
        (tmp_path_victim / "tests/flake_ledger.json").write_text(_ledger("a", "e"), encoding="utf-8")
        _git(tmp_path_victim, "remote", "set-url", "origin", str(remote))
        refused = _dev_records(tmp_path_victim, "publish")
        assert refused.returncode != 0 and "moved since" in refused.stdout, refused.stdout
        assert _git(remote, "rev-parse", "refs/heads/records").stdout == tip


class TestDirtyOnceTheFourPathsAreGitignored:
    """`UX-997` T2: `git diff --quiet` reads nothing for a path outside
    the index at all, so a checkout that `git rm --cached` and
    `.gitignore`s the four - `_repo_migrated` - needs `_dirty` to hash
    against `fetch`'s own baseline instead."""

    def test_only_the_path_an_adopt_tool_wrote_is_published(self, tmp_path):
        tmp_path_work, remote = _repo_migrated(tmp_path)
        first = _dev_records(tmp_path_work, "fetch")
        assert first.returncode == 0 and first.stdout.strip() == "records @ none"

        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py", "t.py"), encoding="utf-8")
        done = _dev_records(tmp_path_work, "publish")
        assert done.returncode == 0, done.stdout + done.stderr
        tmp_path_published = _git(remote, "ls-tree", "-r", "--name-only", "refs/heads/records").stdout.split()
        assert tmp_path_published == ["tests/flake_ledger.json"], "an untouched path was published too"

    def test_a_second_run_with_nothing_new_publishes_nothing(self, tmp_path):
        tmp_path_work, remote = _repo_migrated(tmp_path)
        _dev_records(tmp_path_work, "fetch")
        (tmp_path_work / "tests/flake_ledger.json").write_text(_ledger("t.py"), encoding="utf-8")
        first = _dev_records(tmp_path_work, "publish")
        assert first.returncode == 0, first.stdout + first.stderr

        refetch = _dev_records(tmp_path_work, "fetch")
        assert refetch.returncode == 0, refetch.stdout + refetch.stderr
        again = _dev_records(tmp_path_work, "publish")
        assert again.stdout.strip() == "nothing to publish - no record changed"
