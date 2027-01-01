#!/usr/bin/env python3
"""Coordinate a real BuildStream project + a real BuildStream log into
one complete `bga`-ready run directory (run-context.json + graph.json +
trace.json) in a single step (P4-10). See docs/spec/ingestion-pipeline.md for
the full design record.

This does not invoke `bst build` itself - it only coordinates *extraction*
from a build that already happened (or is happening and has produced a
log so far). The three producer pieces it coordinates
(tools/bst_log_to_chrome_trace.py + tools/chrome_trace_to_bga_trace.py
for trace, tools/bst_show_to_graph.py for graph, tools/bst_run_context.py
for run-context) each stay independent, single-purpose scripts by design
- this is only the convenience wiring.

Target derivation: the target element list is read directly from the
log's own "Targets:" summary-header line (BuildStream prints this
unconditionally, in both wrapped and raw logs) - never a hardcoded
umbrella-target convention like "all.bst". This was flagged as the top
scenario risk when this design was discussed: a mismatch between what
graph.json declares as requested and what the trace shows was actually
built would silently corrupt leaf/deferrability analysis (Part 24) and
terminal-task selection (Part 6.2) with no error raised - deriving both
from the exact same log removes that whole class of mismatch.
"""

import argparse
import contextlib
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Optional

from bga.run_store import BUILD_LOG_NAME, refuse_unresolved

from ._run_context_common import (
    add_artifact_outputs,
    add_artifact_weights,
    add_build_class,
    add_build_class_arguments,
    add_cache_capacity,
    add_cpu_capacity_fields,
    add_host_manifest,
    add_memory_capacity_fields,
    add_producer,
    add_queue_seam,
    add_release,
    add_reused_commands,
    add_start_clock_source,
    build_class_from_args,
    typical_resolved_max_jobs,
)
from .bst_log_to_chrome_trace import (
    ANSI_RE,
    BST_LOG_RE,
    PREFIX_RE,
    WrapperTraceConverter,
    _resolve_start_time_source,
    _resolve_start_time_us,
)
from .bst_show_to_graph import extract_graph
from .chrome_trace_to_bga_trace import (
    chrome_events_to_bga_spans,
    cut_elements,
    failed_elements,
    invocation_wall_clock,
)

# UX-1385: the positionals `@last`/`@prev` name, and which file of that snapshot each takes.
SNAPSHOT_ARGUMENTS = {"log_path": BUILD_LOG_NAME}

# S607: resolved once against PATH, not trusted to whatever order the
# shell would have used.
GIT = shutil.which("git") or "git"


def _parse_targets(targets_str: str):
    return [t.strip() for t in targets_str.split(",") if t.strip()]


def qualify_targets(header_targets: Sequence[str], command_targets: Sequence[str] = ()) -> list:
    """UX-1356: the header's `Targets:` prints each target's short name
    (`Element.name`), so `j.bst:x.bst` reads `x.bst` there and `bst show
    x.bst` misses. Each header name takes the first unused typed target
    whose part after the last `:` is it; the rest stand as printed."""
    unused = [t for t in command_targets if ":" in t]
    qualified = []
    for name in header_targets:
        match = next((t for t in unused if t.rsplit(":", 1)[1] == name), None)
        if match is None:
            qualified.append(name)
        else:
            unused.remove(match)
            qualified.append(match)
    return qualified


# UX-2186: one Pipeline block entry, `<status words> <cache key> <element name>`.
_PIPELINE_ENTRY_RE = re.compile(r"^\s*[a-z]+(?: [a-z]+)*\s+\S+\s+(\S+)\s*$")


def pipeline_names(log_path: str) -> list:
    """UX-2186: the element names, qualified, of the log's opening `Pipeline` block, in order."""
    names, inside = [], False
    with open(log_path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            msg = PREFIX_RE.match(line)
            text = (msg.group(2) if msg else line).rstrip("\n")
            if not inside:
                inside = text.strip() == "Pipeline"
                continue
            entry = _PIPELINE_ENTRY_RE.match(text)
            if entry is None:
                break
            names.append(entry.group(1))
    return names


#: What a log holds beside bst's own words: the wrapper's lines.
_WRAPPERS_OWN_RE = re.compile(r"^(?:Executing command:|bga-clocks |Return code:)")
_BST_FAILED_RE = re.compile(r"\]\s+(?:FAILURE|FAIL)\s")
_BST_START_RE = re.compile(r"\]\s+START\s")
_BST_MAIN = "main:core activity"


def bst_refusal(log_path: str) -> Optional[str]:
    """UX-3771: the error of a `bst` that ended before its header: the plain lines at the log's end, three at most.

    `None` for a log that lacks its start or has an element's own line, and where none ended badly: by the wrapper's `Return code:` of a `bst` command, or by a failure bst itself logged."""
    from .bst_run_wrapped import is_bst_command

    if not os.path.isfile(log_path):
        return None  # a pipe was read once, and a second open waits for a writer
    said, bst_ran, failed, began = [], False, False, False
    with open(log_path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            msg = PREFIX_RE.match(line)
            text = ANSI_RE.sub("", msg.group(2) if msg else line).strip()
            if text.startswith("Executing command:"):
                words = text.split()[2:]
                began = True
                said, failed, bst_ran = [], False, is_bst_command(words)
            elif BST_LOG_RE.search(text):
                began = began or bool(_BST_START_RE.search(text))
                if not began or _BST_MAIN not in text:
                    return None
                said, failed = [], failed or bool(_BST_FAILED_RE.search(text))
            elif text.startswith("Return code:"):
                failed = failed or (bst_ran and text.split()[-1] != "0")
            elif text and not _WRAPPERS_OWN_RE.match(text):
                said.append(text)
    kept = said[-1:] if any(line.startswith("Traceback ") for line in said) else said[:3]
    return " / ".join(kept) if failed and kept else None


def qualify_from_pipeline(header_targets: Sequence[str], names: Sequence[str]) -> list:
    """UX-2186: each header name takes the Pipeline names it ends, as many as the header prints it;
    more of them than that is a guess, refused."""
    owners = {}
    for name in dict.fromkeys(names):
        owners.setdefault(name.rsplit(":", 1)[-1], []).append(name)
    wanted = {name: header_targets.count(name) for name in header_targets}
    for name, count in wanted.items():
        found = owners.get(name, [])
        if len(found) > count:
            raise RuntimeError(
                f"The log's Targets: header prints {name!r}, which names {len(found)} elements of this "
                f"build: {', '.join(found)} - pass the one built as --target, or capture with "
                "`bga snapshot`, which reads the typed command."
            )
    taken = {name: list(owners.get(name, [])) for name in wanted}
    return [taken[name].pop(0) if taken[name] else name for name in header_targets]


def _less_the_cut(queues: dict, cut: int) -> dict:
    """UX-4683: the queue counts with no stopped build among the `skipped`, where BuildStream puts it beside the cached."""
    build = queues.get("build") or {}
    if not cut or not isinstance(build.get("skipped"), int):
        return queues
    return {**queues, "build": {**build, "skipped": max(0, build["skipped"] - cut), "cut": cut}}


def _git_consistency_note(project_dir: str):
    """Best-effort time-of-extraction consistency signal (see
    docs/spec/ingestion-pipeline.md's "time-of-extraction consistency" note):
    graph.json's cache keys reflect the project state *at the moment bst
    show runs*, which may not be the same state the analyzed build
    actually ran against. There's no commit hash embedded in a BuildStream
    log to compare against directly, so the strongest available signal is
    whether the project's own git checkout is currently dirty - a dirty
    tree is grounds to distrust the extracted graph.json's cache keys
    matching what was really built. Returns a warning string, or None if
    project_dir isn't a git repo (nothing to check) or the tree is clean.
    """
    try:
        status = subprocess.run(
            [GIT, "-C", project_dir, "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if status.returncode != 0:
        return None  # not a git repo - nothing to check
    if status.stdout.strip():
        return (
            f"project directory {project_dir!r} has uncommitted changes - "
            "graph.json's cache keys reflect the CURRENT working tree, which may "
            "not match what the analyzed log actually built. Extract graph.json "
            "from the exact commit the build ran against for a reliable result."
        )
    return None


def _git_commit(project_dir: str):
    """The project directory's current git HEAD commit, or None if it
    isn't a git repository. Real, best-effort provenance input for
    run-identity (P1-37) - same subprocess pattern as
    _git_consistency_note, a separate call since that one only needs
    dirty/clean, not the actual commit."""
    try:
        result = subprocess.run(
            [GIT, "-C", project_dir, "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip()


def _project_identity(project_dir: str) -> str:
    """A stable identifier for *which project* a run-identity manifest is
    about (UX-07). `project_git_commit` alone conflates two different
    BuildStream projects that happen to live under the same git commit -
    a monorepo with multiple projects, or (the real case that surfaced
    this) a baseline project and an `optimized/` variant living side by
    side as sibling directories - since neither the commit nor (often)
    the target name differs between them.

    Prefers `project_dir`'s path relative to its git repository's own
    root (stable across different clones/checkouts of the same repo,
    unlike an absolute filesystem path); falls back to the resolved
    absolute path when `project_dir` isn't inside a git repository at
    all (matches `_git_commit`'s own None-for-non-repo behavior - still
    distinguishes different projects on this machine, just not
    clone-portable).
    """
    try:
        result = subprocess.run(
            [GIT, "-C", project_dir, "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        result = None
    if result is not None and result.returncode == 0:
        repo_root = Path(result.stdout.strip()).resolve()
        try:
            return str(Path(project_dir).resolve().relative_to(repo_root))
        except ValueError:
            pass  # project_dir isn't actually under its own reported toplevel - fall through
    return str(Path(project_dir).resolve())


def _compute_run_identity(project_dir: str, targets, scheduler: dict, project_refs_provenance, native_max_jobs=None):
    """Real run-identity manifest (P1-37 - I8's own invariant, "all
    analysis inputs must belong to the same run identity", names no
    concrete field or mechanism anywhere in the spec).

    A stable hash over the real inputs that determine graph.json's and
    trace.json's content at extraction time: which project was built
    (UX-07 - the project's path relative to its git repo root, or its
    resolved absolute path outside a repo), the target list (what was
    requested), the scheduler configuration (affects real observed
    concurrency/scheduling - native_max_jobs included here for the same
    reason as builders/fetchers/pushers, UX-12), the project's git commit
    (if available), and project.refs' own content hash (if the project
    uses ref-storage: project.refs - P4-13's existing, real provenance
    input, reused here rather than duplicated). Embedded identically
    into run-context.json, graph.json, and trace.json (as
    run_identity/run_identity_hash) so bga's own loader (P1-37) can
    cross-check that all three inputs of a given `bga analyze` actually
    came from the same extraction, not e.g. a trace.json accidentally
    copied in from an unrelated run.

    This proves inputs are mutually consistent *at extraction time* - it
    does not, and cannot, prove the analyzed build (which already
    happened, potentially much earlier) itself ran against this exact
    state; see this task's own docs/backlog/tasks/P1-37 file for that honestly-
    named limitation.
    """
    manifest = {
        "project_identity": _project_identity(project_dir),
        "targets": sorted(targets),
        "scheduler": {
            "builders": scheduler.get("builders"),
            "fetchers": scheduler.get("fetchers"),
            "pushers": scheduler.get("pushers"),
            "native_max_jobs": native_max_jobs,
        },
        "project_git_commit": _git_commit(project_dir),
        "project_refs_sha256": project_refs_provenance["sha256"] if project_refs_provenance else None,
    }
    manifest_hash = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode("utf-8")).hexdigest()
    return {"manifest_hash": manifest_hash, **manifest}


def _read_ref_storage(project_dir: str):
    """Reads `project.conf`'s top-level `ref-storage` key directly
    (`inline` when absent - BuildStream's own default). Deliberately a
    direct, minimal YAML read rather than asking `bst` - there's no `bst
    show`-style query for project-level config the way there is for
    element fields (P4-08's own reasoning for using `bst show` at all
    doesn't apply here, since `ref-storage` is a project.conf-level
    setting, not an element one). **Known limitation**: this reads the
    literal key in `project.conf` itself - an exotic project that sets
    `ref-storage` via a conditional/variable substitution rather than a
    plain scalar would not be read correctly. Not observed in practice
    (confirmed real BuildStream 2.7.0 projects set it as a plain
    top-level scalar - see docs/backlog/tasks/P4-13-strict-mode-project-refs-consistency.md),
    but worth naming plainly rather than silently assuming.
    """
    try:
        import yaml
    except ImportError as e:
        raise RuntimeError(
            "--strict requires PyYAML to read project.conf's ref-storage setting "
            "(pip install -e '.[bst]', which now includes pyyaml)"
        ) from e

    project_conf_path = Path(project_dir) / "project.conf"
    if not project_conf_path.exists():
        raise RuntimeError(f"no project.conf found at {project_conf_path}")
    try:
        data = yaml.safe_load(project_conf_path.read_text()) or {}
    except yaml.YAMLError as e:
        raise RuntimeError(f"could not parse {project_conf_path} as YAML: {e}") from e
    return data.get("ref-storage", "inline")


def _read_project_name(project_dir: str) -> Optional[str]:
    """`project.conf`'s `name:`, the same minimal-YAML read
    `_read_ref_storage` uses. `UX-907` needs it because BuildStream keys
    an artifact ref on it (`element.py:3456`); `None` rather than a
    guess, which would weigh an empty directory and call it an artifact.
    """
    try:
        import yaml
    except ImportError:
        return None
    project_conf_path = Path(project_dir) / "project.conf"
    if not project_conf_path.exists():
        return None
    try:
        data = yaml.safe_load(project_conf_path.read_text()) or {}
    except yaml.YAMLError:
        return None
    name = data.get("name")
    return str(name) if name else None


def _read_bga_foundation(project_dir: str) -> Optional[list]:
    """UX-683: `project.conf`'s own declared foundation tier, the same
    minimal-YAML read `_read_ref_storage` uses.

    `variables: {bga-foundation: "a.bst,b.bst"}`, not a top-level `bga:`
    key: BuildStream 2.8's project.conf loader validates top-level keys
    against a fixed allowlist (`bst show` on a real project: "Unexpected
    key: bga") and `variables:` itself only accepts scalar values (a
    YAML list there: "Value of 'bga-foundation' is not of the expected
    type 'scalar'") - both confirmed against real `bst`, not assumed.
    A comma-separated string is the one shape both checks accept.

    `None` (not `[]`) when `project.conf` is missing, unparsable, or
    carries no `variables`/`bga-foundation` key - `extract_run`'s own
    `foundation=` argument (a programmatic caller's list; no CLI flag -
    `--help`'s line cap on this command had no room,
    `tests/unit/test_help_is_short.py`) is the fallback only then,
    never on an explicit `[]`.
    """
    try:
        import yaml
    except ImportError:
        return None
    project_conf_path = Path(project_dir) / "project.conf"
    if not project_conf_path.exists():
        return None
    try:
        data = yaml.safe_load(project_conf_path.read_text()) or {}
    except yaml.YAMLError:
        return None
    declared = (data.get("variables") or {}).get("bga-foundation")
    if not declared:
        return None
    return [name.strip() for name in str(declared).split(",") if name.strip()]


def _graph_fingerprint(
    cache_key_set: Optional[dict],
    targets: Sequence[str],
    bst_global_options: Optional[Sequence[str]],
    resolved_max_jobs: Optional[int],
    declared_foundation: Optional[list],
) -> dict:
    """UX-1083: the whole-graph equivalence test. Cache keys cover each
    element's config, variables, sources and dependencies; these four
    terms cover what a key does not - which elements were asked for,
    the invocation's own global options, the resolved scheduler width
    (kept out of cache keys), and the project's foundation tier.
    """
    return {
        "cache_key_set": cache_key_set,
        "targets": sorted(targets),
        "bst_global_options": list(bst_global_options or []),
        "resolved_max_jobs": resolved_max_jobs,
        "bga_foundation": sorted(declared_foundation or []),
    }


# BuildStream 2.8's `cli` group options that change what `show` resolves;
# `--max-jobs` is replayed from the log instead, the rest leave the graph alone.
_GRAPH_OPTIONS_TWO_VALUES = frozenset({"-o", "--option"})
_GRAPH_OPTIONS_ONE_VALUE = frozenset({"-c", "--config", "-C", "--directory"})
_GRAPH_OPTIONS_FLAGS = frozenset({"--strict", "--no-strict"})


def _graph_affecting_options(bst_global_options: Optional[Sequence[str]]) -> list:
    """UX-1083: the build's own `-o`/`--config`/`--directory`/`--strict`
    tokens, in order, from the arity-parsed list the tracer hands over."""
    from .bst_run_wrapped import _BST_GLOBAL_OPTIONS_ONE_VALUE

    opts = list(bst_global_options or [])
    kept: list = []
    i = 0
    while i < len(opts):
        tok = opts[i]
        if tok in _GRAPH_OPTIONS_TWO_VALUES:
            kept.extend(opts[i : i + 3])
            i += 3
        elif tok in _GRAPH_OPTIONS_ONE_VALUE:
            kept.extend(opts[i : i + 2])
            i += 2
        elif tok in _GRAPH_OPTIONS_FLAGS or tok.split("=", 1)[0] in _GRAPH_OPTIONS_ONE_VALUE:
            kept.append(tok)
            i += 1
        elif tok in _BST_GLOBAL_OPTIONS_ONE_VALUE:
            i += 2
        else:
            i += 1
    return kept


def _reused_graph_from_baseline(baseline_run_dir: Optional[str], fingerprint: dict) -> Optional[dict]:
    """UX-1083: `None` unless `baseline_run_dir/graph.json` carries an
    exactly equal fingerprint - a `None` cache_key_set (UX-1082's
    "unread") never matches, so an unread build never reuses and never
    is reused from. Only `elements`/`dependencies` travel; the caller
    re-applies `requested_target`, `foundation` and
    `cache_fingerprint` for this invocation rather than copying them.
    """
    if not baseline_run_dir or fingerprint["cache_key_set"] is None:
        return None
    try:
        with open(os.path.join(baseline_run_dir, "graph.json"), encoding="utf-8") as handle:
            baseline = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return None
    if baseline.get("cache_fingerprint") != fingerprint:
        return None
    return {
        "elements": copy.deepcopy(baseline.get("elements") or []),
        "dependencies": copy.deepcopy(baseline.get("dependencies") or []),
    }


def _read_bga_source_kind_map(project_dir: str) -> Optional[dict]:
    """`UX-833`: `project.conf`'s declared custom-source-kind map, the
    same minimal-YAML read `_read_bga_foundation` uses.

    `variables: {bga-source-kinds: "gerrit=git,mirror=tar"}` - each
    entry maps one plugin kind `bga`'s heuristic has never heard of onto
    a kind `sources.KEYING_BY_KIND` already knows, whose keying it then
    inherits. Validated the moment it is read, the same class of error
    `bga-foundation`'s own docstring records `bst show` raising for a
    wrong-shaped declaration: an entry that is not `custom=known`, or
    whose right side names no known kind, raises `RuntimeError` naming
    the entry - never silently dropped or half-applied.

    `None` (not `{}`) when `project.conf` is missing, unparsable, or
    carries no `variables`/`bga-source-kinds` key.
    """
    try:
        import yaml
    except ImportError:
        return None
    project_conf_path = Path(project_dir) / "project.conf"
    if not project_conf_path.exists():
        return None
    try:
        data = yaml.safe_load(project_conf_path.read_text()) or {}
    except yaml.YAMLError:
        return None
    return parse_source_kind_map((data.get("variables") or {}).get("bga-source-kinds"), project_conf_path)


def parse_source_kind_map(declared, project_conf_path) -> Optional[dict]:
    """The `custom=known` entries of a declared `bga-source-kinds`, or a `RuntimeError` naming the bad one."""
    if not declared:
        return None
    from bga.sources import KEYING_BY_KIND

    mapping: dict = {}
    for entry in str(declared).split(","):
        entry = entry.strip()
        if not entry:
            continue
        custom, sep, target = entry.partition("=")
        custom, target = custom.strip(), target.strip()
        if not sep or not custom or not target:
            raise RuntimeError(
                f"bga-source-kinds entry {entry!r} in {project_conf_path} is not "
                f"`custom=known` - each entry maps one plugin kind onto one kind "
                f"already in sources.KEYING_BY_KIND"
            )
        if target not in KEYING_BY_KIND:
            raise RuntimeError(
                f"bga-source-kinds entry {entry!r} in {project_conf_path} maps "
                f"onto {target!r}, which is not a kind this tool keys - known "
                f"kinds are {', '.join(sorted(KEYING_BY_KIND))}"
            )
        mapping[custom] = target
    return mapping


def project_conf_variables(project_dir: str) -> tuple[dict, Optional[str]]:
    """`project.conf`'s `variables` mapping, and why it could not be read (UX-2014): `({}, None)` when absent."""
    try:
        import yaml
    except ImportError:
        return {}, None
    path = Path(project_dir) / "project.conf"
    if not path.exists():
        return {}, None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return {}, f"{path}: {type(exc).__name__}"
    data = {} if data is None else data  # an empty document declares nothing
    if not isinstance(data, dict):
        return {}, f"{path}: the root is not a mapping ({type(data).__name__})"
    variables = data.get("variables", {})  # a present `variables:` with no value is not a mapping
    if not isinstance(variables, dict):
        return {}, f"{path}: `variables` is not a mapping ({type(variables).__name__})"
    return variables, None


def _read_bga_jobserver_env(project_dir: str) -> list:
    """`UX-851`: `project.conf`'s declared jobserver env-var prefixes,
    the same minimal-YAML read `_read_bga_source_kind_map` uses.

    `variables: {bga-jobserver-env: "MYJOBS=-j"}` - each entry is one
    environment variable a custom build-system plugin reads its `-j`
    flag from, `NAME=PREFIX`, so `UX-843`'s unknown-kind handling can
    set it the way the shipped kinds' `MAKEFLAGS`/`JOBS` already are.
    Validated the moment it is read, the same class of error
    `_read_bga_source_kind_map` raises: an entry that is not
    `NAME=PREFIX`, or whose `NAME` is not a shell-safe identifier,
    raises `RuntimeError` naming the entry.

    `[]` (not `None`) when `project.conf` is missing, unparsable, or
    carries no `variables`/`bga-jobserver-env` key - this is stored
    straight into the extracted run's `jobserver_env`, which reads as
    "no custom variable" the same way an empty list always has here.
    """
    import re

    project_conf_path = Path(project_dir) / "project.conf"
    declared = project_conf_variables(project_dir)[0].get("bga-jobserver-env")
    if not declared:
        return []
    name_re = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
    entries = []
    for entry in str(declared).split(","):
        entry = entry.strip()
        if not entry:
            continue
        name, sep, prefix = entry.partition("=")
        name, prefix = name.strip(), prefix.strip()
        if not sep or not name or not prefix or not name_re.match(name):
            raise RuntimeError(
                f"bga-jobserver-env entry {entry!r} in {project_conf_path} is "
                f"not `NAME=PREFIX` with NAME a shell-safe identifier"
            )
        entries.append({"name": name, "prefix": prefix})
    return entries


def _check_project_refs_strict(project_dir: str):
    """`--strict` mode's real, opt-in guarantee (P4-13) - hardens
    `_git_consistency_note`'s best-effort whole-tree dirty warning into
    an actual failure, using BuildStream's own `project.refs` mechanism
    (a real, content-addressable fingerprint of every trackable
    element's resolved source ref, confirmed against BuildStream 2.7.0 -
    see this task's own research in
    docs/backlog/tasks/P4-13-strict-mode-project-refs-consistency.md).

    Fails loudly (raises RuntimeError, never silently degrades) unless
    all of the following hold:
    - the project sets `ref-storage: project.refs` in `project.conf`
      (not the default `inline` - a project using inline refs has no
      single file this mechanism can hash/compare, a real, confirmed
      limitation, not a bug to work around here - see this task's Out
      of Scope);
    - `project.refs` actually exists (a project with `ref-storage:
      project.refs` but zero trackable-ref sources never gets one
      created at all - also confirmed real);
    - the project directory is a git repository;
    - `project.refs` itself has no uncommitted changes relative to the
      project's own git history (a more precise, actionable check than
      the whole-tree dirty warning, since `project.refs` is specifically
      the file whose content matters for reproducibility here).

    Returns the real, real file's bytes on success (so the caller can
    embed a provenance hash) - never returns on failure, always raises.
    """
    ref_storage = _read_ref_storage(project_dir)
    if ref_storage != "project.refs":
        raise RuntimeError(
            f"--strict requires ref-storage: project.refs in {project_dir}/project.conf "
            f"(found: {ref_storage!r}) - a project using the default inline ref-storage "
            "has no single file this mechanism can hash/compare, so --strict cannot "
            "provide a real guarantee for it."
        )

    project_refs_path = Path(project_dir) / "project.refs"
    if not project_refs_path.exists():
        raise RuntimeError(
            f"--strict: {project_dir}/project.conf sets ref-storage: project.refs, but no "
            f"project.refs file exists - the project may have no trackable-ref sources yet, "
            "or none have been tracked (run `bst source track` first). --strict refuses to "
            "silently pass without a real project.refs to check."
        )

    # Check "is this a git repo at all" first, with the same command
    # _git_consistency_note already relies on (confirmed real exit code
    # 128 for a non-repo directory) - `git diff`'s own exit code for a
    # non-repo is a *different*, easy-to-misread 129 (usage error, not
    # "not a repository"), confirmed empirically while writing this.
    try:
        status_check = subprocess.run(
            [GIT, "-C", project_dir, "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"--strict: could not run git in {project_dir}: {e}") from e
    if status_check.returncode != 0:
        raise RuntimeError(
            f"--strict: {project_dir} is not a git repository - project.refs' consistency "
            "can't be verified against any history, so --strict refuses to pass."
        )

    try:
        git_check = subprocess.run(
            [GIT, "-C", project_dir, "diff", "--exit-code", "--", "project.refs"],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"--strict: could not run git to check project.refs: {e}") from e

    if git_check.returncode != 0:
        raise RuntimeError(
            f"--strict: {project_dir}/project.refs has uncommitted changes relative to git "
            "HEAD - the resolved source state this file records may not match what the "
            "analyzed build actually ran against. Commit project.refs (after confirming it "
            "reflects the build being analyzed) before extracting with --strict."
        )

    return project_refs_path.read_bytes()


#: UX-3020: every file `extract_run` writes in its directory.
RUN_FILES = ("graph.json", "trace.json", "run-context.json", "sources.json")


def extract_run(
    project_dir: str,
    log_path: str,
    output_dir: str,
    log_format: str = "auto",
    start_time: str = None,
    trace_epsilon_us: int = 50000,
    bst_bin: str = "bst",
    strict: bool = False,
    native_max_jobs: int = None,
    cpu_budget: int = None,
    memory_budget_mb: int = None,
    estimated_job_memory_mb: int = None,
    interrupted: bool = False,
    foundation: Optional[list] = None,
    jobserver: Optional[dict] = None,
    cache_usage: bool = False,
    artifact_weights: bool = False,
    build_type: Optional[str] = None,
    variant: Optional[dict] = None,
    release: Optional[str] = None,
    cache_key_set: Optional[dict] = None,
    bst_global_options: Optional[Sequence[str]] = None,
    baseline_run_dir: Optional[str] = None,
    command_targets: Optional[Sequence[str]] = None,
):
    """Run the full extraction pipeline. Returns a dict summary (targets,
    span/element/dependency counts, warnings) - the CLI entry point below
    prints it; callers embedding this can use it directly.

    `jobserver` (`UX-851`): the `{mode, ceiling, auth, project_max_jobs}`
    fact `tools/bst_native_build_tracer.py run` assembles from its own
    report and `BGA_JOBSERVER_MODE` - this function only writes what it
    is given, straight into `run_context`, the same pass-through
    `_read_bga_jobserver_env` below feeds for `jobserver_env`.

    `cache_key_set`/`bst_global_options`/`baseline_run_dir` (`UX-1083`):
    this build's own key set (`UX-1082`) and top-level `bst` options,
    and a previous run directory to compare against. `graph.json` is
    reused from `baseline_run_dir` only when the whole graph fingerprint
    matches (`_graph_fingerprint`); any difference, or no
    `baseline_run_dir`, runs `bst show` as before.
    """
    warnings = []

    start_time_us = _resolve_start_time_us(start_time, log_path)
    converter = WrapperTraceConverter(
        raw_start_time_us=start_time_us, raw_start_time_source=_resolve_start_time_source(start_time)
    )
    with open(log_path, encoding="utf-8", errors="ignore") as f:
        for line in f:
            if log_format == "wrapped":
                converter.process_line_wrapped(line)
            elif log_format == "raw":
                converter.process_line_raw(line)
            else:
                converter.process_line(line)
    converter.end_current_command(converter.last_known_ts)

    if not converter.targets:
        if said := bst_refusal(log_path):
            raise RuntimeError(f"bst ended before it built anything, so {log_path!r} holds no build. It said: {said}")
        raise RuntimeError(
            f"Could not find a 'Targets:' line in {log_path!r} - this log doesn't "
            "look like it came from a real `bst build`/`bst show` invocation "
            "(or the header was truncated before it was captured). Refusing to "
            "guess a target list from a hardcoded convention."
        )
    header = _parse_targets(converter.targets)
    if command_targets:
        targets = qualify_targets(header, command_targets)
    else:
        targets = qualify_from_pipeline(header, pipeline_names(log_path))

    # trace.json
    spans, dropped = chrome_events_to_bga_spans(converter.trace_events)
    trace = {"spans": spans, "phases": []}
    if dropped:
        warnings.append(f"{len(dropped)} log event(s) could not be converted to spans (see --verbose)")

    # graph.json
    # `UX-377`: replayed with the build's own top-level options, so the
    # per-element `max_jobs` this reads is the one that reached `make`.
    # Without it a `bst --max-jobs 2 build` capture published a graph
    # saying 4 while its own trace showed five sandboxes at `make -j2`.
    # The scheduler config is read here rather than beside
    # `run-context.json` below because it only inspects what the
    # converter already parsed, and this needs it before the graph.
    scheduler = converter.get_scheduler_config()
    parsed_jobs = scheduler.get("native_max_jobs")
    replayed = ["--max-jobs", str(parsed_jobs)] if parsed_jobs is not None else []

    # UX-683: `project.conf`'s `variables.bga-foundation` wins; the
    # `foundation=` argument (a programmatic caller's own list) is the
    # fallback, never both merged - one declaration, not a silent union
    # of two. Read before the graph itself (UX-1083 needs it for the
    # fingerprint) rather than after.
    declared_foundation = _read_bga_foundation(project_dir)
    if declared_foundation is None:
        declared_foundation = list(foundation or [])

    # UX-1083: an equal whole-graph fingerprint means an equal graph -
    # reuse the baseline's elements/dependencies instead of paying
    # another `bst show --deps all`. Any difference, or no baseline,
    # falls back to the real extraction exactly as before.
    fingerprint = _graph_fingerprint(cache_key_set, targets, bst_global_options, parsed_jobs, declared_foundation)
    reused = _reused_graph_from_baseline(baseline_run_dir, fingerprint)
    if reused is not None:
        graph = reused
    else:
        try:
            graph = extract_graph(
                project_dir,
                targets,
                bst_bin=bst_bin,
                bst_options=[*_graph_affecting_options(bst_global_options), *replayed],
            )
        except RuntimeError as e:
            raise RuntimeError(f"graph extraction failed: {e}") from e

    # `requested_target` is this invocation's own targets, whether the
    # graph above was freshly extracted or reused from a baseline whose
    # own targets could differ (the fingerprint's `targets` term is
    # exact-match, but a reused graph's flags are re-applied here
    # rather than trusted, per UX-1083's Required Fix).
    requested = set(targets)
    for element in graph["elements"]:
        element["requested_target"] = element["uid"] in requested

    # Validated against this graph's own uids: a name that is not one
    # is a diagnostic, never a crash (the owner may have mistyped or
    # the element may have been renamed since the declaration was
    # written).
    known_uids = {element["uid"] for element in graph["elements"]}
    for name in declared_foundation:
        if name not in known_uids:
            warnings.append(f"declared foundation element {name!r} is not in the graph")
    graph["foundation"] = sorted(name for name in declared_foundation if name in known_uids)
    graph["cache_fingerprint"] = fingerprint

    consistency_warning = _git_consistency_note(project_dir)
    if consistency_warning:
        warnings.append(consistency_warning)

    # --strict (P4-13): a real, opt-in, fail-loud guarantee via
    # project.refs - see _check_project_refs_strict's own docstring.
    # Raises on failure; never silently degrades to the warning above.
    if strict:
        _check_project_refs_strict(project_dir)

    # Provenance record (P4-13 Required Fix item 2): regardless of
    # --strict, embed a stable hash of project.refs whenever it exists,
    # so a *later*, independent re-check can detect drift if graph.json
    # is ever re-extracted separately from this run. Deliberately
    # unconditional on --strict - a non-strict run still benefits from
    # having this recorded for later.
    project_refs_provenance = None
    project_refs_path = Path(project_dir) / "project.refs"
    if project_refs_path.exists():
        project_refs_provenance = {
            "path": "project.refs",
            "sha256": hashlib.sha256(project_refs_path.read_bytes()).hexdigest(),
        }

    # run-context.json
    wall_start_us, wall_end_us = invocation_wall_clock(converter.trace_events)
    run_context = {
        "trace_epsilon_us": trace_epsilon_us,
        "resource_capacities": {
            "PROCESS": scheduler["builders"],
            "DOWNLOAD": scheduler["fetchers"],
            "UPLOAD": scheduler["pushers"],
        },
        "max_jobs": scheduler["builders"],
        # cpu_accounting deliberately omitted (P1-33): `builders` is
        # BuildStream's own job-slot scheduling parameter, not a measured
        # CPU core/thread count - populating cpu_accounting.effective_cpus
        # from it made bga's CPU reconciliation (I9) and Part 30.3's
        # oversubscription check run against synthetic data that was
        # tautologically derived from the same job-slot count on both
        # sides, not a genuine independent measurement. No real CPU-
        # measurement source (cgroup accounting, /proc sampling) exists in
        # this ingestion pipeline yet - omitting the field is the honest
        # "unavailable" rather than fabricating a number. See
        # docs/backlog/tasks/P1-33-cpu-accounting-conflates-capacity-with-measurement.md.
    }
    # native_max_jobs/host_cpu_count (UX-12), cpu_budget (UX-15) - see
    # tools/_run_context_common.py (UX-18: shared with
    # tools/bst_run_context.py, the other producer path, so the two
    # don't silently diverge again).
    add_cpu_capacity_fields(
        run_context,
        native_max_jobs=native_max_jobs,
        cpu_budget=cpu_budget,
        # UX-29: recovered from the wrapper's own recorded invocation
        # when this log has one - see get_scheduler_config. An explicit
        # --native-max-jobs still wins; `native_max_jobs_source` records
        # which of the two the published value came from.
        parsed_native_max_jobs=scheduler.get("native_max_jobs"),
        # `UX-377`: and where the invocation carried no `--max-jobs` -
        # the default capture, and a capture whose value came from
        # `$XDG_CONFIG_HOME/buildstream.conf` - the graph beside this
        # file already holds the resolved value for every element. The
        # whole capacity chain sat inert on both of those, saying
        # "missing: native_max_jobs" with the number in the next file.
        graph_native_max_jobs=typical_resolved_max_jobs(graph),
    )
    # memory_budget_mb/estimated_job_memory_mb (UX-21) - same shared-
    # helper pattern, purely operator-declared, no auto-detection tier.
    add_memory_capacity_fields(
        run_context,
        memory_budget_mb=memory_budget_mb,
        estimated_job_memory_mb=estimated_job_memory_mb,
    )
    # UX-186: which machine measured this. Every capture, so that two
    # runs can be told apart - or told to be the same - rather than
    # compared on the assumption that they are.
    add_host_manifest(run_context)
    # UX-896: what the cache was configured to hold. Beside the host
    # manifest because it is the same class of fact - a property of the
    # machine at capture time, not of the build - and because a cache
    # too small to hold the project is otherwise indistinguishable from
    # a cache whose keys move.
    add_cache_capacity(run_context, with_usage=cache_usage)
    # UX-907: and what each element's artifact weighs inside it. Under
    # the same cachedir, off by default for the same reason - it walks
    # the CAS - and separate from `--cache-usage` because they answer
    # different questions: one sizes the cache, one ranks the elements.
    if artifact_weights:
        add_artifact_weights(run_context, _read_project_name(project_dir), graph)
    add_artifact_outputs(run_context, _read_project_name(project_dir), graph)
    add_reused_commands(run_context, converter.trace_events, log_path)
    # UX-898/UX-903: and what build it was. Parity with
    # `tools/bst_run_context.py`, which UX-18 exists to keep.
    add_build_class(run_context, build_type=build_type, variant=variant)
    add_release(run_context, release)
    add_producer(run_context)
    if wall_start_us is not None and wall_end_us is not None:
        run_context["wall_clock"] = {"start_us": wall_start_us, "end_us": wall_end_us}
        # `UX-612`: which of the three clocks that start came from.
        add_start_clock_source(run_context, converter.invocation_start_source())
    else:
        warnings.append("no bst-invocation span found - wall_clock omitted from run-context.json")
    # `UX-594`: after `wall_clock`, whose `start_us` is the other instant.
    add_queue_seam(run_context)
    # BuildStream's own top-level pipeline overhead (Query cache,
    # Resolving elements, etc. - P4-14), if the log has any. A non-spec,
    # additive extension of run-context/v9 (Part 32.1), same precedent as
    # element_kind's addition to graph/v9 (P4-08).
    if converter.pipeline_overhead:
        run_context["pipeline_overhead"] = converter.pipeline_overhead
    # project.refs provenance (P4-13) - see the comment above computing
    # project_refs_provenance. Confirmed no collision with run-context/v9's
    # spec-mandated schema (Part 32.1).
    if project_refs_provenance:
        run_context["project_refs_provenance"] = project_refs_provenance

    # UX-54: whether the build succeeded. Always written, even when
    # nothing failed - an absent field has to keep meaning "this producer
    # did not record it", so that captures taken before this existed are
    # never mistaken for known-good runs.
    failed = failed_elements(converter.trace_events)
    cut = cut_elements(converter.trace_events)
    run_context["build_outcome"] = {
        "failed_elements": failed,
        "failed_count": len(failed),
        "cut_elements": cut,
        "replayed_failures": sorted(set(failed) & converter.cached_failures),
        # UX-157: an interrupted build is incomplete for exactly the same
        # reason a failed one is - elements that never ran contribute no
        # time, so its duration is not a measurement. Recorded as its own
        # flag rather than as a fake failed element, because nothing
        # *failed*; the user stopped it.
        # UX-2682: a log with no end is no finished build's. UX-4469: `--on-error terminate` cuts too, by a failure.
        "interrupted": bool(interrupted or converter.cut_builds or converter.stopped or (cut and not failed)),
    }
    # UX-185: whether the machine slept while this ran. Read from the
    # wrapper's own clock pair, so a log kept and extracted later still
    # carries the answer. Absent from every log written before UX-185,
    # and those extract exactly as they did - a capture too old to have
    # looked is not a capture that slept.
    from bga import suspend as _suspend

    from .bst_run_wrapped import read_clock_pairs

    pairs = read_clock_pairs(log_path) if log_format != "raw" else {}
    suspension = _suspend.slept(pairs.get("start"), pairs.get("end"))
    if suspension:
        run_context["build_outcome"]["suspended"] = suspension
    # UX-164 item 3: `scheduled = processed + skipped + failed` counted
    # cache hits as casualties - a run with 0 processed, 6 skipped and 1
    # failed read as "0 of 7 scheduled elements built", overstating the
    # damage seven-fold and sending a user hunting for six lost builds.
    # The three numbers mean different things, so carry all three.
    # UX-177 item 3: and carried in *one* place. These three were also
    # copied into `build_outcome`, where nothing read them - the
    # `build_failed` violation derives them from `queue_summary` below,
    # which is the recorded source. Two spellings of one number is how a
    # drift finding starts, so the copy is gone rather than wired up.
    # UX-55: BuildStream's own closing Pipeline Summary. This is what
    # separates the two CI scenarios `bga` has to serve - a nightly with
    # caches off, where every element runs and every signal is about the
    # whole project, from a pre-commit run where most elements are cached
    # and the analysis is only about the few that rebuilt. Nothing else
    # in the capture says which one happened.
    if converter.queue_summary:
        run_context["queue_summary"] = _less_the_cut(converter.queue_summary, len(cut))
    # UX-110: every task's duration, measured twice - the wrapper's own
    # timestamps against BuildStream's elapsed prefix. It is the
    # resolution of every duration this run reports, and a task the
    # wrapper timed as *shorter* than BuildStream did is provably short
    # rather than merely imprecise. Absent from a raw-format capture,
    # where the timestamps are reconstructed from that same elapsed and
    # the comparison would be a tautology.
    agreement = converter.get_timestamp_agreement()
    if agreement:
        run_context["timestamp_agreement"] = agreement
        if agreement["tasks_shorter_than_bst"]:
            worst = agreement["shorter_than_bst"][0]
            warnings.append(
                f"{agreement['tasks_shorter_than_bst']} of "
                f"{agreement['tasks_compared']} task(s) are reported shorter than "
                f"BuildStream's own timing of them - worst {worst['element']} at "
                f"{worst['span_s']:.3f}s against {worst['bst_elapsed_s']:.0f}s. A "
                f"wrapped log line is stamped when the wrapper read it, so both "
                f"ends of every span carry that lag"
            )
    if failed:
        warnings.append(
            f"{len(failed)} element(s) FAILED in this build "
            f"({', '.join(failed[:5])}{', ...' if len(failed) > 5 else ''}) - "
            "the analysis below describes a build that did not succeed"
        )
    if cut:
        warnings.append(
            f"{len(cut)} element(s) were cut short when the build stopped "
            f"({', '.join(cut[:5])}{', ...' if len(cut) > 5 else ''}); none of them failed by itself"
        )

    # Run identity (P1-37): embedded identically into all three files so
    # bga's own loader can cross-check they belong to the same extraction.
    # UX-29: run identity records the real resolved value (whichever
    # source won above), not just an operator-typed one - two runs that
    # genuinely differed in native parallelism must not hash identically.
    run_identity = _compute_run_identity(
        project_dir,
        targets,
        scheduler,
        project_refs_provenance,
        native_max_jobs=run_context.get("native_max_jobs"),
    )
    run_context["run_identity"] = run_identity
    graph["run_identity_hash"] = run_identity["manifest_hash"]
    trace["run_identity_hash"] = run_identity["manifest_hash"]
    # UX-851: `bga-jobserver-env`, read and validated the same moment as
    # `bga-source-kinds` above - `[]` for a project that declares none.
    run_context["jobserver_env"] = _read_bga_jobserver_env(project_dir)
    if jobserver is not None:
        run_context["jobserver"] = jobserver

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    # UX-177 item 4: an extraction into an existing snapshot overwrites
    # files in place, which moves no directory mtime - so `UX-168`'s size
    # memo, keyed on exactly that, would survive a re-extraction that
    # changed the snapshot's size. Dropped here rather than made
    # cleverer: the producer knows it just rewrote the run.
    _drop_size_memo(out_dir)
    (out_dir / "graph.json").write_text(json.dumps(graph, indent=2))
    (out_dir / "trace.json").write_text(json.dumps(trace, indent=2))
    (out_dir / "run-context.json").write_text(json.dumps(run_context, indent=2))
    # `UX-452`: **the intermediate Chrome Trace JSON is no longer kept.**
    #
    # It was written here for one named consumer - a person dragging it
    # into perfetto.dev, which is what this repository's own workflow
    # did before `bga` had a timeline of its own. `UX-437`'s census
    # wraps `open` and runs every reader over a complete capture; on its
    # first run this file was one of two nothing opened. The consumer
    # the comment named is now served twice over and better: `bga
    # timeline` writes the Perfetto-native form with both planes, the
    # flows and the counters in it, and `bga timeline --format chrome`
    # still renders this exact legacy shape **on demand, from
    # `trace.json`** - so nothing is lost, and the thing that is lost is
    # a copy.
    #
    # What it cost, measured on the two committed captures that have
    # one: 7,957 B against a 94,166 B snapshot (8.4% of it) and 2,369 B
    # against 111,772 B (2.1%), which is 296-331 B per event at 2.18-2.67
    # events per Plane 1 span. At `gen-synthetic --seed 1`'s 1,202 spans
    # that projects to 776 KB - 1.06 MB, against a whole snapshot of
    # 760,076 B: the convenience copy would outweigh the capture it sits
    # in. A projection, from two measured rates rather than a guess -
    # this environment has no `bst` to extract a real build of that size.
    # UX-171: which repository feeds which elements. Written here
    # because this is the one moment both the project and the run are in
    # hand - `bga analyze` reads a run directory and nothing else, and
    # keeping it that way is what makes a published capture analyzable
    # anywhere.
    # UX-833: `bga-source-kinds` is read and validated here too, the
    # same moment, and the resolved map travels baked into every
    # resource's own keying rather than needing project.conf again.
    inventory = build_source_inventory(
        project_dir, [element["uid"] for element in graph["elements"]], kind_map=_read_bga_source_kind_map(project_dir)
    )
    (out_dir / "sources.json").write_text(json.dumps(inventory, indent=2))

    return {
        "targets": targets,
        "elements": len(graph["elements"]),
        "dependencies": len(graph["dependencies"]),
        "spans": len(spans),
        "output_dir": str(out_dir),
        "warnings": warnings,
        # UX-1083: whether `graph.json` was reused from `baseline_run_dir`
        # (an equal fingerprint) or freshly extracted (`bst show`).
        "graph_reused": reused is not None,
    }


def _drop_size_memo(run_dir: Path) -> None:
    """Invalidate `UX-168`'s snapshot size memo, if this run is in one.

    The memo lives at `<snapshot>/.size` and the run directory is
    `<snapshot>/run`, so this looks one level up - and does nothing at
    all for a run directory that is not inside a store, which is most
    of them.
    """
    from bga.run_store import SIZE_CACHE_NAME

    with contextlib.suppress(OSError):
        (run_dir.parent / SIZE_CACHE_NAME).unlink()


def _junction_subproject(project_dir: str, junction_uid: str) -> Optional[str]:
    """Where a junction's subproject is checked out, if it is on disk.

    `UX-182`. Only a `local` source can be resolved without fetching -
    which is the common case for a project being actively built, since
    the subproject is right there in the tree. A junction sourced from
    git that has not been fetched genuinely is not readable, and is
    reported as such rather than guessed at.
    """
    from .bst_native_build_tracer import elements_dir_for, read_element_yaml

    data = read_element_yaml(os.path.join(elements_dir_for(project_dir), junction_uid))
    if not data or data.get("kind") != "junction":
        return None
    for source in data.get("sources") or []:
        if isinstance(source, dict) and source.get("kind") == "local":
            path = source.get("path")
            if path:
                candidate = os.path.join(project_dir, path)
                if os.path.isdir(candidate):
                    return candidate
    return None


def _resolve_junctioned(project_dir: str, uid: str) -> tuple[Optional[str], Optional[str], str]:
    """`(subproject_dir, element_name, junction_prefix)` for a uid.

    A uid may nest (`a.bst:b.bst:c.bst`), so this walks left to right,
    resolving each junction in the project the previous step landed in.
    Returns `(None, None, prefix)` for the first junction it cannot
    reach, so the caller can name it.
    """
    parts = uid.split(":")
    current = project_dir
    prefix_parts: list[str] = []
    for junction in parts[:-1]:
        subproject = _junction_subproject(current, junction)
        if subproject is None:
            return None, None, ":".join(prefix_parts + [junction])
        current = subproject
        prefix_parts.append(junction)
    return current, parts[-1], ":".join(prefix_parts)


def build_source_inventory(project_dir: str, element_uids, kind_map: Optional[dict] = None) -> dict:
    """`sources/v1` for the elements this run built (`UX-171`).

    Read from the `.bst` files, with the census's own memoised reader,
    for the reason the census reads them: this must work against a
    project directory without invoking BuildStream, and `bst show` has
    no symbol for a source's url.

    `UX-182`: a uid carrying a junction prefix
    (`junction.bst:element.bst`) is a *subproject's* element, and its
    file lives in that subproject - which is on disk whenever the
    junction is sourced locally, the common case for a project being
    actively built. Those are walked into and read. A junction that is
    genuinely not there (sourced from a git the tree has not fetched)
    stays `unreadable`, named, per `UX-171`'s own no-silent-skips rule.

    **Identities cross the boundary differently by keying.** A
    ref-keyed resource - a repository url - means the same repository
    whichever project names it, so it is left global and two
    subprojects sourcing one monorepo group together, which is the
    whole question this axis answers. A content-keyed resource is a
    path relative to *its own* project, so it is prefixed with the
    junction it came from; without that, `files/src` in two
    subprojects would report as one shared directory that does not
    exist.
    """
    from bga import sources as sources_module

    from .bst_native_build_tracer import elements_dir_for, read_element_yaml

    per_element = {}
    complaints = {}
    for uid in element_uids:
        subproject, name, prefix = _resolve_junctioned(project_dir, uid)
        if subproject is None:
            complaints[uid] = [
                f"junction {prefix} is not checked out here - its subproject's "
                f"sources cannot be read without fetching it"
            ]
            continue
        data = read_element_yaml(os.path.join(elements_dir_for(subproject), name))
        resources, notes = sources_module.resources_from_element(data, kind_map)
        resources, symlink_notes = _resolve_symlinked(subproject, resources)
        notes = list(notes) + symlink_notes
        if prefix:
            resources = [_qualify(resource, prefix) for resource in resources]
        if resources:
            per_element[uid] = resources
        if notes:
            complaints[uid] = notes
    return sources_module.build_inventory(per_element, complaints, kind_map)


def _resolve_symlinked(project_dir: str, resources):
    """UX-184 item 2: one directory, one identity, however it is spelled.

    A project that stages `vendor/lib` where `vendor/lib` is a symlink
    to `files/lib` is staging the same bytes as an element that names
    `files/lib` directly - and reported them as two resources, so the
    blast the table exists to show was halved for exactly the projects
    that use a checkout layout.

    Resolved at inventory time, because that is the one moment the
    project is on disk. `declared` keeps what the recipe wrote; the
    identity becomes the real directory. A link pointing *out* of the
    project has no project-relative identity at all, so it is a
    complaint rather than an identity outside the tree - the same
    reasoning as `UX-184`'s absolute-path case.
    """
    resolved = []
    notes = []
    root = os.path.realpath(project_dir)
    for resource in resources:
        if resource.get("keying") != "content":
            resolved.append(resource)
            continue
        identity = resource.get("identity") or ""
        real = os.path.realpath(os.path.join(project_dir, identity))
        if real == os.path.join(root, identity) or not os.path.exists(real):
            # Not a link, or not on disk to check - either way the
            # declared path is the best identity available.
            resolved.append(resource)
            continue
        try:
            relative = os.path.relpath(real, root)
        except ValueError:
            relative = ".."
        if relative.split(os.sep)[0] == "..":
            notes.append(
                f"`{resource.get('kind')}` source {identity!r} resolves to "
                f"{real!r}, outside the project - it has no project-relative "
                f"identity, so its blast cannot be grouped with anything"
            )
            continue
        linked = dict(resource)
        linked["identity"] = relative
        resolved.append(linked)
    return resolved, notes


def _qualify(resource: dict, prefix: str) -> dict:
    """Namespace a content-keyed identity to the junction it came from."""
    if resource.get("keying") != "content":
        return resource
    qualified = dict(resource)
    qualified["identity"] = f"{prefix}:{resource['identity']}"
    return qualified


def _CompactRawHelp(prog):
    """UX-158: one shared compact help layout, imported lazily so this
    module stays runnable on its own."""
    from bga.help_format import CompactRawHelp

    return CompactRawHelp(prog)


def main() -> int:
    parser = argparse.ArgumentParser(
        formatter_class=_CompactRawHelp,
        description="Produce a complete bga-ready run directory (run-context.json + "
        "graph.json + trace.json) from a real BuildStream project + log in one step.",
    )
    parser.add_argument("project_dir", help="Path to the BuildStream project directory.")
    parser.add_argument("log_path", help="Path to the build log (wrapped or raw).")
    parser.add_argument("output_dir", help="Where to write the run directory.")
    parser.add_argument(
        "--format",
        choices=("auto", "wrapped", "raw"),
        default="auto",
        help="Input log format - same semantics as bst_log_to_chrome_trace.py.",
    )
    parser.add_argument(
        "--start-time",
        default=None,
        help='ISO-8601 timestamp anchor for raw-format elapsed timestamps; defaults to the log file\'s mtime.',
    )
    parser.add_argument(
        "--trace-epsilon-us",
        type=int,
        default=50000,
        help="Quantization epsilon in microseconds (default: 50000).",
    )
    parser.add_argument(
        "--bst-bin",
        default="bst",
        help="Path to the bst executable.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help='Fail loudly (instead of the default best-effort warning) unless the project uses ref-storage: project.refs and project.refs itself has no uncommitted changes.',
    )
    parser.add_argument(
        "--native-max-jobs",
        type=int,
        default=None,
        help='Override the real --max-jobs the build ran with - `make -jN`\n'
        'inside each sandbox, which is a different thing from\n'
        '--builders. Usually recovered from a wrapped log.',
    )
    parser.add_argument(
        "--cpu-budget",
        type=int,
        default=None,
        help='The number of CPU cores this build is *intended* to use - the operator\'s declared envelope, as opposed to the environment\'s real detected core count (host_cpu_count).',
    )
    parser.add_argument(
        "--memory-budget-mb",
        type=int,
        default=None,
        help='The amount of memory (MB) this build is *intended* to use - the operator\'s declared envelope.',
    )
    parser.add_argument(
        "--estimated-job-memory-mb",
        type=int,
        default=None,
        help='A rough, operator-supplied estimate of one concurrent build job\'s memory footprint (MB) - a single configurable constant, not a real per-task measurement (no such measurement source exists in this pipeline).',
    )
    add_build_class_arguments(parser)
    parser.add_argument(
        "--interrupted",
        action="store_true",
        help="Record that this log's build was interrupted, so the run declares "
        "itself unfinished. Needed when re-running this command from the hint an "
        "interrupted capture printed; `bga snapshot` sets it for you.",
    )
    parser.add_argument(
        "--cache-usage",
        action="store_true",
        help="Walk the local CAS to record what the cache currently holds"
        ". Off by default: it is the only part of the capacity block "
        "that costs anything, and without it the block still carries the "
        "configured quota and the volume under it.",
    )
    parser.add_argument(
        "--target",
        action="append",
        default=[],
        metavar="NAME",
        help="A target as typed to bst (j.bst:x.bst), repeatable.",
    )
    parser.add_argument(
        "--artifact-weights",
        action="store_true",
        help="Walk each element's artifact in the local CAS to record what it "
        "weighs. Off by default: it reads one blob per directory in "
        "every artifact. BuildStream publishes no such number - the one key "
        "that looks like it renders the root proto's own length.",
    )
    args = parser.parse_args()

    if (refused := refuse_unresolved(args, SNAPSHOT_ARGUMENTS)) is not None:
        return refused

    declared = build_class_from_args(args)
    if declared is None:
        return 1
    build_type, variant = declared

    try:
        summary = extract_run(
            args.project_dir,
            args.log_path,
            args.output_dir,
            log_format=args.format,
            start_time=args.start_time,
            trace_epsilon_us=args.trace_epsilon_us,
            bst_bin=args.bst_bin,
            strict=args.strict,
            native_max_jobs=args.native_max_jobs,
            cpu_budget=args.cpu_budget,
            memory_budget_mb=args.memory_budget_mb,
            estimated_job_memory_mb=args.estimated_job_memory_mb,
            # UX-175: `extract_run` has taken this since UX-157 and no
            # command line could set it, so the recovery path UX-163
            # printed produced a run that had forgotten it was partial.
            interrupted=args.interrupted,
            cache_usage=args.cache_usage,
            artifact_weights=args.artifact_weights,
            build_type=build_type,
            variant=variant,
            release=args.release,
            command_targets=args.target,
        )
    except (RuntimeError, FileNotFoundError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1

    print(
        f"Wrote run directory to {summary['output_dir']} - "
        f"targets={summary['targets']}, {summary['elements']} elements, "
        f"{summary['dependencies']} dependencies, {summary['spans']} spans"
    )
    for warning in summary["warnings"]:
        print(f"Warning: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
