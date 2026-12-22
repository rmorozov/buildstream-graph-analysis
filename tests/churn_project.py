"""`UX-1800`'s fixture: a three-commit BuildStream project in a subdirectory of its own git repository.

Commit 1 adds it, commit 2 edits a source only a `(>)` dependency reaches, commit 3 edits an include two
elements share. Built, not committed here, so each test can add commits of its own.
"""

import json
import os
import pathlib
import subprocess


def _element(kind: str, body: str = "") -> str:
    return f"kind: {kind}\n{body}"


def _local(path: str) -> str:
    return f"sources:\n- kind: local\n  path: {path}\n"


#: Project files, relative to `proj/`. `self.bst` stages this project; `choosy.bst`'s branch is false.
FILES = {
    "project.conf": (
        "name: churnfix\nmin-version: 2.0\nelement-path: elements\n"
        "(@):\n- include/conf.yml\n"
        "options:\n  extra:\n    type: bool\n    description: off\n    default: False\n"
    ),
    "include/conf.yml": "variables:\n  q: '1'\n",
    "include/shared.yml": "(@): include/nested.yml\nvariables:\n  shared: 'yes'\n",
    "include/nested.yml": "environment:\n  NESTED: '1'\n",
    "include/deps.yml": "build-depends:\n- base.bst\n",
    "include/sources.yml": "sources:\n- kind: local\n  path: files/listed\n",
    "elements/base.bst": _element("import", _local("files/base")),
    "elements/extra.bst": _element("import", _local("files/extra")),
    "elements/other.bst": _element("import", _local("files/other")),
    "elements/shared-a.bst": _element("manual", "(@): include/shared.yml\nbuild-depends:\n- base.bst\n"),
    "elements/shared-b.bst": _element("manual", "(@): include/shared.yml\n"),
    "elements/top.bst": _element("manual", "build-depends:\n- shared-a.bst\n"),
    "elements/holds.bst": _element("stack", "runtime-depends:\n- shared-a.bst\n"),
    "elements/waits.bst": _element("manual", "build-depends:\n- holds.bst\n"),
    "elements/app.bst": _element("manual", "depends:\n- shared-b.bst\n"),
    "elements/appended.bst": _element("manual", "(@): include/deps.yml\nbuild-depends:\n  (>):\n  - extra.bst\n"),
    "elements/grown.bst": _element(
        "manual", "(@): include/sources.yml\nsources:\n  (>):\n  - kind: local\n    path: files/grown\n"
    ),
    "elements/bare.bst": _element(
        "manual", "build-depends:\n  (>):\n  - other.bst\nsources:\n  (>):\n  - kind: local\n    path: files/bare\n"
    ),
    "elements/choosy.bst": _element(
        "manual", "(?):\n- extra == True:\n    sources:\n      (>):\n      - kind: local\n        path: files/never\n"
    ),
    "elements/patched.bst": _element("manual", "sources:\n- kind: patch_queue\n  path: patches/pq\n"),
    "elements/self.bst": _element(
        "junction",
        "sources:\n- kind: local\n  path: project.conf\n- kind: local\n  path: elements\n  directory: elements\n"
        "- kind: local\n  path: files\n  directory: files\n",
    ),
    "elements/consumer.bst": _element("manual", "build-depends:\n- self.bst:base.bst\n"),
    **{f"files/{name}/x": "1\n" for name in ("base", "extra", "other", "listed", "grown", "bare", "never")},
    "patches/pq/0001.patch": "1\n",
}

#: Every element but the junction, which never builds.
ELEMENTS = sorted(
    path.removeprefix("elements/") for path in FILES if path.startswith("elements/") and path != "elements/self.bst"
)
#: What the shared include re-keys: the two sharing elements, and what builds on them.
SHARED_SET = ["app.bst", "shared-a.bst", "shared-b.bst", "top.bst", "waits.bst"]


class Repo:
    def __init__(self, root: pathlib.Path):
        self.root = pathlib.Path(root)
        self.project = self.root / "proj"
        self._day = 0

    def git(self, *args: str, when: str | None = None) -> str:
        self._day += 1
        when = when or f"2026-01-{self._day % 27 + 1:02d}T12:00:00Z"
        env = {
            **os.environ,
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_AUTHOR_NAME": "f",
            "GIT_AUTHOR_EMAIL": "f@example.invalid",
            "GIT_COMMITTER_NAME": "f",
            "GIT_COMMITTER_EMAIL": "f@example.invalid",
            "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_DATE": when,
        }
        # A commit's detached maintenance races a copy of the repository.
        quiet = ("-c", "maintenance.auto=false", "-c", "gc.auto=0")
        return subprocess.run(
            ["git", *quiet, "-C", str(self.root), *args], check=True, capture_output=True, text=True, env=env
        ).stdout

    def write(self, path: str, text: str) -> None:
        target = self.project / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")

    def commit(self, message: str, when: str | None = None, **files) -> None:
        """Stage everything changed (in this throwaway repository) and commit."""
        for path, text in files.items():
            self.write(path, text)
        self.git("add", "--all", ".")
        self.git("commit", "-q", "--allow-empty", "-m", message, when=when)

    def touch(self, path: str, when: str | None = None) -> None:
        """One commit changing one project file."""
        text = (self.project / path).read_text(encoding="utf-8") + "# again\n"
        self.commit(f"touch {path}", when, **{path: text})


def write_run(directory: pathlib.Path, built: dict, pulled: dict | None = None) -> pathlib.Path:
    """A run directory in which `built` elements built, and `pulled` ones only fetched, for these seconds."""
    tasks = [(uid, "BUILD", seconds) for uid, seconds in built.items()]
    tasks += [(uid, "FETCH", seconds) for uid, seconds in (pulled or {}).items()]
    spans, at = [], 0
    for uid, kind, seconds in tasks:
        duration = int(seconds * 1_000_000)
        resource = "PROCESS" if kind == "BUILD" else "DOWNLOAD"
        spans.append(
            {
                "task_key": f"{uid}|{kind}|{kind}|0",
                "ts_us": at,
                "dur_us": duration,
                "resources": [resource],
                "primary_resource": resource,
            }
        )
        at += duration
    identity = {"run_identity_hash": "churn-fixture"}
    documents = {
        "graph.json": {
            "elements": [
                {"uid": uid, "cache_key": uid, "requested_target": True} for uid in {uid: 0 for uid, _, _ in tasks}
            ],
            "dependencies": [],
            **identity,
        },
        "trace.json": {"spans": spans, "phases": [], **identity},
        "run-context.json": {
            "trace_epsilon_us": 1000,
            "wall_clock": {"start_us": 0, "end_us": max(at, 1)},
            "resource_capacities": {"PROCESS": 2, "DOWNLOAD": 2},
            "max_jobs": 2,
            "run_identity": {"manifest_hash": "churn-fixture"},
        },
    }
    directory.mkdir(parents=True, exist_ok=True)
    for name, document in documents.items():
        (directory / name).write_text(json.dumps(document), encoding="utf-8")
    return directory


def build(root: pathlib.Path) -> Repo:
    """The three commits, in a new repository at `root`."""
    repo = Repo(root)
    repo.root.mkdir(parents=True, exist_ok=True)
    repo.git("init", "-q", "-b", "main")
    (repo.root / "notes.txt").write_text("outside the project\n", encoding="utf-8")
    repo.commit("the project", **FILES)
    repo.touch("files/extra/x")
    repo.touch("include/shared.yml")
    return repo
