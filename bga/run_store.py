"""UX-126: a project-local store, so the loop stops being clerical.

The documented local loop is three commands and five user-invented
paths, with the project repeated in two of them — and then the loop's
whole point, *did my change help?*, needs the user to have parked the
previous run somewhere and to type both paths into `bga compare`.

Nothing there is hard. Everything there is clerical, and the clerical part is exactly what a
user gets wrong at 6pm: `/tmp/run` against `/tmp/run2`, yesterday's `plane2.json` joined to
today's run — mistakes the refusals catch *after* a thirty-minute build. Three audit rounds ran
this loop dozens of times and every path in every invocation was invented by the operator.

So: `.bga/runs/<UTC-stamp>-<short-id>/` under the project, holding the
same shape the published capture refs already use, and `@last` / `@prev`
/ `@<stamp-prefix>` as ways of *naming* one. The store is a resolution
convenience and nothing more — it introduces no new format, no new
identity, and no new comparability rule. An explicit path keeps working
everywhere it worked before, and a directory that happens to be a run
directory is still one.
"""

import contextlib
import functools
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Optional

from . import progress, scratch
from .plural import plural

# `UX-896`: `human_bytes` lives in `units` now; re-exported here so
# every existing `run_store.human_bytes` caller keeps working.
from .units import human_bytes as human_bytes

STORE_DIRNAME = ".bga"
RUNS_DIRNAME = "runs"
CONFIG_NAME = "config"

# `@last`, `@prev`, `@20260819T134500` - the whole alias grammar. A bare
# `@` is not one, so a path that starts with `@` and is not an alias
# still reaches the filesystem and fails with its own error rather than
# a store one.
_ALIAS = re.compile(r"^@(last|prev|[0-9TZ-]{4,})$")

# UX-3224: a full stamp as `--list` prints it, written without its `@`.
_BARE_STAMP = re.compile(r"^\d{8}T\d{6}Z(-\d\d)?$")

# The stamp is the sort key, so it has to sort lexicographically in time
# order and carry no separator that a shell would need quoting for.
_STAMP = "%Y%m%dT%H%M%SZ"


class StoreError(Exception):
    """Something the user asked for by name is not there.

    Distinct from a missing *path*, because the remedies differ: a bad
    path is a typo, and a missing `@prev` means "you have only ever taken
    one snapshot here".
    """


def project_root(start: Optional[str] = None) -> Optional[str]:
    """The nearest enclosing BuildStream project, or `None`.

    Walks up from `start` looking for `project.conf`, the same marker
    `bga cache-logs` uses (`UX-127`). Nothing here creates a directory:
    resolution must be safe to run anywhere, including outside a project,
    where the answer is simply "no".
    """
    current = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(current, "project.conf")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent


def store_dir(project: str) -> str:
    return os.path.join(project, STORE_DIRNAME)


def runs_dir(project: str) -> str:
    return os.path.join(store_dir(project), RUNS_DIRNAME)


RUN_SUBDIR = "run"
PLANE2_NAME = "plane2.json"

# UX-296: the two capacity scalars, written beside the Plane 2 report by
# the capture that already had them in hand. The store aggregate used to
# reach them by parsing every snapshot's whole `plane2.json` on every
# view of any run - measured 1.17 GB of RSS to view a 2 MB neighbour.
# Nothing on a read path may open the big file for them again.
RESOURCE_NAME = "plane2-resource.json"

# UX-296: the analysis this snapshot published, written by the capture
# that already ran it. `bga view` renders this rather than re-deriving
# it - re-deriving means parsing the Plane 2 monolith again, which on
# the field capture is 4.3 GB and thirty seconds before the socket even
# exists.
ANALYSIS_NAME = "analyze.json"

# `UX-378`: the host's own memory while the build ran, sampled by the
# capture. Beside the Plane 2 report rather than inside it, because it
# is a series in its own clock rather than a per-element reduction - and
# because an interrupted capture keeps the samples it took, which a key
# inside a report written at the end would not.
HOST_SAMPLES_NAME = "host-samples.jsonl"

# UX-1078: what bga itself cost after the build, one row per tail phase.
TAIL_NAME = "tail.json"

# UX-1385: the snapshot's wrapped log, and the two run-directory files a tool takes alone.
BUILD_LOG_NAME = "build.log"
GRAPH_MEMBER = os.path.join(RUN_SUBDIR, "graph.json")
CHROME_TRACE_MEMBER = os.path.join(RUN_SUBDIR, "chrome_trace.json")

# UX-155: bga's own scratch — the shim it puts on `$PATH`, the compiled
# hook and spine, and the unnamed intermediate logs. Project-local for
# the same reason the runs are: `TMPDIR` is inherited by every service
# `bst` starts, so using it to solve a problem that belongs to one
# directory bga owns reconfigures `buildbox-casd` and the sandbox too.
SCRATCH_DIRNAME = "tmp"


def scratch_dir(project: str) -> str:
    """Where bga puts files it will delete again. A path, not a mkdir —
    resolution stays safe to call anywhere, as everything else here is.
    """
    return os.path.join(store_dir(project), SCRATCH_DIRNAME)


def ensure_store_ignored(project: str) -> None:
    """Make sure a `.bga/` that exists ignores itself.

    A capture that never takes a snapshot still creates `.bga/tmp`, and
    without this it would leave the first untracked `.bga/` in the
    user's project with no `.gitignore` beside it — which is the thing
    `_write_gitignore` exists to prevent.
    """
    _write_gitignore(project)


LOADING, LOADING_S = ".loading-", 3600  # no bundle takes an hour to unpack


def list_snapshots(project: str) -> list[str]:
    """Every snapshot directory, oldest first.

    Sorted by name, which is the stamp, which is time order — no
    filesystem mtime is consulted, so a copied or restored store keeps
    its meaning.
    """
    root = runs_dir(project)
    if not os.path.isdir(root):
        return []
    names = [name for name in sorted(os.listdir(root)) if not name.startswith(LOADING)]
    return [os.path.join(root, name) for name in names if os.path.isdir(os.path.join(root, name))]


def sweep_loads(project: str) -> None:
    """Remove what a bundle's load left when it was killed."""
    root = runs_dir(project)
    for name in os.listdir(root) if os.path.isdir(root) else ():
        path = os.path.join(root, name)
        with contextlib.suppress(OSError):  # another load's end
            if name.startswith(LOADING) and time.time() - os.stat(path).st_mtime > LOADING_S:
                shutil.rmtree(path, ignore_errors=True)


def has_run(snapshot: str) -> bool:
    return os.path.isdir(os.path.join(snapshot, RUN_SUBDIR))


def list_runs(project: str) -> list[str]:
    """The snapshots that hold an analyzable run directory, oldest first.

    Not the same list as `list_snapshots`, and the difference is the
    point: a capture whose build died before any element completed
    leaves a directory with the Plane 2 report in it and no `run/`, and
    treating that as `@prev` turns the next comparison into "baseline
    directory does not exist" — an error about a path the user never
    typed. Found exactly that way, by a snapshot that crashed mid-run.

    The incomplete directory is kept, because the half that survived is
    the expensive half. It simply is not what `@prev` means.
    """
    return [s for s in list_snapshots(project) if has_run(s)]


def is_alias(token: str) -> bool:
    return bool(_ALIAS.match(token or ""))


def as_alias(token: str, start: Optional[str] = None) -> str:
    """`@token` where it is a stored run's full stamp and no path of that name exists; else `token`."""
    if not _BARE_STAMP.match(token or "") or os.path.exists(token):
        return token
    project = project_root(start)
    stored = [os.path.basename(s) for s in list_runs(project)] if project else []
    return "@" + token if token in stored else token


#: `UX-3310`: each bundle opened by this process, and what the user typed for each unpacked snapshot.
_OPENED: dict[str, str] = {}
_TYPED: dict[str, str] = {}

#: Any of these beside a `run/` means the directory is a run itself, whatever else it holds.
_RUN_FILES = ("graph.json", "trace.json", "run-context.json", "run_context.json")


def _is_snapshot_dir(path: str) -> bool:
    return has_run(path) and not any(os.path.isfile(os.path.join(path, name)) for name in _RUN_FILES)


def _open_bundle(path: str) -> str:
    """The bundle unpacked in a directory deleted at exit; one directory per file, however often it is named."""
    from . import bundle

    real = os.path.realpath(path)
    if real not in _OPENED:
        copy = os.path.realpath(scratch.make("bga-bundle-"))
        try:
            snapshot = bundle.unpack(path, copy)
        except bundle.BundleError as error:
            raise StoreError(str(error)) from error
        except OSError as error:
            raise StoreError(f"{path} could not be unpacked under {tempfile.gettempdir()}: {error}") from error
        if not has_run(snapshot):
            raise StoreError(f"{path} holds no {RUN_SUBDIR}/: its build produced no run directory to read.")
        _OPENED[real] = snapshot
        _TYPED[snapshot] = path
    return _OPENED[real]


def captured_at(token: str) -> Optional[str]:
    """`UX-3310`: the snapshot directory a path names - the directory itself, or a bundle file unpacked - else `None`."""
    from . import bundle

    if not token:
        return None
    if os.path.isdir(token):
        return token if _is_snapshot_dir(token) else None
    return _open_bundle(token) if bundle.is_bundle(token) else None


def _capture_of(token: str, start: Optional[str] = None) -> Optional[str]:
    """The snapshot an alias, a snapshot directory, its `run/` or a bundle names; `None` for any other path."""
    token = as_alias(token, start)
    if is_alias(token):
        return resolve_snapshot(token, start)
    if found := captured_at(token):
        return found
    here = os.path.abspath(token)
    inside = os.path.basename(here) == RUN_SUBDIR and os.path.isdir(here) and _is_snapshot_dir(os.path.dirname(here))
    return os.path.dirname(here) if inside else None


def snapshot_at(token: str, start: Optional[str] = None) -> str:
    """The snapshot directory, for a command that reads the whole capture; a path that names none is returned untouched."""
    return _capture_of(token, start) or token


def is_unpacked(snapshot: str) -> bool:
    """Is this the copy of a bundle that this process deletes at exit?"""
    return snapshot in _TYPED


def _name_bundle(text: str, snapshot: str, typed: str) -> str:
    run = re.escape(os.path.join(snapshot, RUN_SUBDIR))
    text = re.sub(run + r"(?![/\w])", lambda _: typed, text)
    text = re.sub(re.escape(snapshot) + r"/([\w./-]*\w)", lambda member: f"{typed} ({member[1]})", text)
    return text.replace(snapshot, typed)


def as_typed(text: str) -> str:
    """`text` with each path in an unpacked copy named by its bundle, since the copy is gone when a reader looks."""
    for snapshot, typed in _TYPED.items():
        text = _name_bundle(text, snapshot, typed)
    return text


def resolve(token: str, start: Optional[str] = None) -> str:
    """Turn an alias, a snapshot directory or a bundle file into a run directory.

    Anything else is returned untouched, so every command can route its
    positional through this without changing what an explicit path means.
    """
    token = as_alias(token, start)
    if is_alias(token):
        return os.path.join(resolve_snapshot(token, start), RUN_SUBDIR)
    snapshot = captured_at(token)
    return os.path.join(snapshot, RUN_SUBDIR) if snapshot else token


def resolve_plane2(token: str, start: Optional[str] = None) -> str:
    """The same alias, naming that snapshot's Plane 2 report (`UX-134`).

    Deliberately the *same* lookup as `resolve`: `@last` is one snapshot,
    and `bga correlate @last @last` must not pair one snapshot's run
    directory with another's report. The two functions differ only in
    which file inside the answer they name.
    """
    snapshot = _capture_of(token, start)
    if snapshot is None:
        return token
    plane2 = os.path.join(snapshot, PLANE2_NAME)
    if not os.path.isfile(plane2):
        raise StoreError(
            f"{token} resolves to {os.path.basename(snapshot)}, which has no "
            f"{PLANE2_NAME} - that capture recorded Plane 1 and not Plane 2. "
            f"Name a different snapshot, or pass the report's path."
        )
    return plane2


def resolve_member(token: str, member: str, start: Optional[str] = None) -> str:
    """`UX-1385`: the same alias, naming `member` inside that snapshot.

    `RUN_SUBDIR` and `PLANE2_NAME` keep their own resolvers' answers and
    sentences; any other member is checked for, so a capture that never
    kept it fails by name rather than as a missing path.
    """
    if member == RUN_SUBDIR:
        return resolve(token, start)
    if member == PLANE2_NAME:
        return resolve_plane2(token, start)
    snapshot = _capture_of(token, start)
    if snapshot is None:
        return token
    path = os.path.join(snapshot, member)
    if not os.path.exists(path):
        raise StoreError(
            f"{token} resolves to {os.path.basename(snapshot)}, which has no "
            f"{member}. Name a different snapshot, or pass the file's path."
        )
    return path


def resolve_arguments(args, members: dict, start: Optional[str] = None) -> Optional[str]:
    """Resolve every alias, snapshot directory and bundle in `args` named by `members` (attribute -> member), in place.

    Returns the refusal's sentence, or `None`; a list attribute resolves each entry.
    """
    try:
        for name, member in members.items():
            value = getattr(args, name, None)
            if isinstance(value, str):
                setattr(args, name, resolve_member(value, member, start))
            elif isinstance(value, list):
                setattr(args, name, [resolve_member(v, member, start) for v in value])
    except StoreError as error:
        return str(error)
    return None


def refuse_unresolved(args, members: dict) -> Optional[int]:
    """`resolve_arguments` for a tool's `main`: exit 2 after printing the refusal, else `None`."""
    refusal = resolve_arguments(args, members)
    if refusal is None:
        return None
    print(f"Error: {refusal}", file=sys.stderr)
    return 2


def declared_class(run_dir: str) -> Optional[dict]:
    """The `build_class` this run declared, or `None`.

    Read straight from `run-context.json` rather than through the
    analyzer, for `_band_sample`'s reason (`UX-296`): selecting a band
    out of a store must not parse one trace per candidate row.
    """
    return run_context(run_dir).get("build_class")


def declared_host(run_dir: str) -> Optional[dict]:
    """`UX-1285`: the host manifest this run recorded, or `None` before UX-186."""
    return run_context(run_dir).get("host_manifest")


def run_context(run_dir: str) -> dict:
    for name in ("run-context.json", "run_context.json"):
        path = os.path.join(run_dir, name)
        if os.path.isfile(path):
            return _json_dict(path)
    return {}


def _json_dict(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def runs_of_class(
    project: str,
    candidate: str,
    window: Optional[int] = None,
    exclude: tuple = (),
    any_host: bool = False,
    open_run: Optional[Callable[[str], object]] = None,
) -> tuple[list[str], dict[str, list[str]]]:
    """The `window` newest runs of this store that `candidate` may be judged by, and those passed over, by reason.

    `UX-899`, `UX-4000`: newest first, by `counted.Like`'s rule; the walk goes past a build that does not count
    until the window is full. A run of another class is not one of the population, so it is not named.
    Only builds begun before `candidate`: a later one cannot change an answer already given.
    `open_run` puts a run in place before it is read (`bundle.Tree`).
    """
    from . import counted

    like = counted.Like.of(candidate, any_host=any_host)
    skip = {os.path.realpath(path) for path in exclude if path}
    snapshots = list_runs(project)
    own = os.path.dirname(os.path.abspath(candidate))
    before = os.path.basename(own) if own in snapshots else begun(candidate)
    selected: list[str] = []
    passed: dict[str, list[str]] = {}
    for snapshot in reversed(snapshots):
        run_dir = os.path.join(snapshot, RUN_SUBDIR)
        if os.path.realpath(run_dir) in skip or (before and os.path.basename(snapshot) >= before):
            continue
        if open_run is not None:
            open_run(snapshot)
        reason = like.why_not(run_dir)
        if reason == counted.OTHER_CLASS:
            continue
        if reason:
            passed.setdefault(reason, []).append(run_dir)
            continue
        selected.append(run_dir)
        if window and len(selected) >= window:
            break
    return selected, passed


def stamp_of(run_dir: str) -> Optional[str]:
    """The stamp of the snapshot that `run_dir` is the `run/` of, or `None` where it has none."""
    name = os.path.basename(os.path.dirname(os.path.abspath(run_dir)))
    return name if _BARE_STAMP.match(name) else None


def begun(run_dir: str) -> Optional[str]:
    """When this build began, as a stamp: its snapshot's name, else its own clock; `None` where neither says."""
    if name := stamp_of(run_dir):
        return name
    clock = run_context(run_dir).get("wall_clock")
    start = clock.get("start_us") if isinstance(clock, dict) else None
    if not isinstance(start, (int, float)) or not 1e15 < start < 1e17:  # a fixture's clock begins at 0
        return None
    return datetime.fromtimestamp(start / 1e6, timezone.utc).strftime(_STAMP)


def read_resource_profile(snapshot: str) -> dict:
    """The capacity scalars a capture recorded beside its report.

    `UX-296`. One small read, the shape `read_element_slice` already
    uses: the store is built on every `bga view`, for every snapshot, so
    anything a row needs has to be a file the size of the answer.

    `{}` for a capture written before this existed - which is a
    different claim from "this run had no Plane 2", and the aggregate
    says which by naming the command that would produce it.
    """
    import json

    try:
        with open(os.path.join(snapshot, RESOURCE_NAME), encoding="utf-8") as handle:
            profile = json.load(handle)
    except (OSError, ValueError):
        return {}
    if not isinstance(profile, dict):
        return {}
    return {key: value for key, value in profile.items() if key not in JOB_SIZE_KEYS}


#: UX-3042: what `read_job_sizes` alone reads: a row is listed on every view, and these grow with the project.
JOB_SIZE_KEYS = ("element_job_sizes", "unsized_binaries", "job_sizes_whole")


def read_job_sizes(snapshot: str) -> Optional[tuple[dict, list, bool]]:
    """UX-3042: each element's `[size_kb, jobs]` rows, the binaries of unknown size, and whether the trace was read whole
    with its elements told apart. None: this capture never looked, or its file is not one bga wrote."""
    profile = _json_dict(os.path.join(snapshot, RESOURCE_NAME))
    sizes, unsized, whole = (profile.get(key) for key in JOB_SIZE_KEYS)
    if not isinstance(unsized, list) or not all(isinstance(name, str) for name in unsized):
        return None
    if not isinstance(sizes, dict) or not all(map(_sizes_and_counts, sizes.values())):
        return None
    return sizes, unsized, whole is True


def _sizes_and_counts(rows) -> bool:
    """Largest first, as the fold writes them."""
    pairs = isinstance(rows, list) and all(
        isinstance(row, list) and len(row) == 2 and all(type(n) is int and 0 < n < 1 << 53 for n in row) for row in rows
    )
    return pairs and rows == sorted(rows, reverse=True)


def read_tail(snapshot: str) -> Optional[dict]:
    """`tail/v1` beside the capture, or None before UX-1078 wrote one."""
    try:
        with open(os.path.join(snapshot, TAIL_NAME), encoding="utf-8") as handle:
            tail = json.load(handle)
    except (OSError, ValueError):
        return None
    return tail if isinstance(tail, dict) else None


def write_resource_profile(destination: str, native_report: dict) -> dict:
    """Record those scalars beside a Plane 2 report just written.

    Takes the report **in memory** - the caller has it because it just
    built it - so this costs one small write and no parse at all.
    """
    import json

    from .correlate import resource_profile

    profile = resource_profile(native_report or {})
    if not profile:
        return {}
    try:
        with open(destination, "w", encoding="utf-8") as handle:
            json.dump(profile, handle, indent=2, sort_keys=True)
    except OSError:
        # A sidecar is a convenience on top of a capture that already
        # succeeded, the same rule `write_element_slice` follows.
        return {}
    return profile


_BUILT_ELEMENT = re.compile(rb'"task_key"\s*:\s*"([^"|]*)\|BUILD\|')
_BUILD_TASK = re.compile(rb'"task_key"\s*:\s*"[^"]*\|BUILD\|')


def _names_a_build_task(path: str, chunk: int = 1 << 16) -> bool:
    """Whether a build task is seen before the trace is decoded: the first one ends the read of a long trace."""
    tail = b""
    with open(path, "rb") as handle:
        while block := handle.read(chunk):
            if _BUILD_TASK.search(tail + block):
                return True
            tail = (tail + block)[-4096:]
    return False


def built_nothing(run_dir: str) -> bool:
    """`UX-2851`: the run's trace reads and holds no BUILD task - everything was cached. An unreadable one is no claim."""
    path = os.path.join(run_dir, "trace.json")
    try:
        if _names_a_build_task(path):
            return False
        with open(path, encoding="utf-8") as handle:
            spans = json.load(handle)["spans"]
        return not any("|BUILD|" in span["task_key"] for span in spans)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def built_elements(run_dir: str) -> Optional[frozenset[str]]:
    """The elements with a BUILD task in the run's trace, `None` where it cannot be read or was cut short."""
    path = os.path.join(run_dir, "trace.json")
    try:
        stat = os.stat(path)
        return _built_in(path, stat.st_mtime_ns, stat.st_size)
    except (OSError, ValueError):
        return None


@functools.lru_cache(maxsize=128)
def _built_in(path: str, _written_ns: int, _size: int, chunk: int = 1 << 20) -> Optional[frozenset[str]]:
    """Read in blocks and once for each run: a long trace decoded whole costs twice its size in memory (`UX-4160`)."""
    names: set[bytes] = set()
    tail = b""
    with open(path, "rb") as handle:
        while block := handle.read(chunk):
            names.update(_BUILT_ELEMENT.findall(tail + block))
            tail = (tail + block)[-4096:]
    if not tail.rstrip().endswith(b"}") or not tail.strip(b"{} \n"):
        return None
    return frozenset(json.loads(b'"' + name + b'"') for name in names)


def sibling_plane2(run_dir: str) -> Optional[str]:
    """The Plane 2 report beside a run directory, if there is one.

    Read off the filesystem rather than off how the argument was spelled,
    so `@last` and the full path it resolves to behave identically -
    which is what makes this a fact about the capture rather than a
    reward for using the store.
    """
    if os.path.basename(os.path.normpath(run_dir)) != RUN_SUBDIR:
        return None
    plane2 = os.path.join(os.path.dirname(os.path.normpath(run_dir)), PLANE2_NAME)
    return plane2 if os.path.isfile(plane2) else None


NATIVE_REPORT_NAME = "native-report.json"


def nearby_native_report(run_dir: str) -> Optional[str]:
    """A `native-report.json` in the run dir, beside it, or one level up.

    The published capture is `run/` next to `native-report.json`;
    `sibling_plane2` only knows the store's `plane2.json`.
    """
    here = os.path.abspath(run_dir)
    for folder in (here, os.path.dirname(here), os.path.dirname(os.path.dirname(here))):
        path = os.path.join(folder, NATIVE_REPORT_NAME)
        if os.path.isfile(path):
            return path
    return None


# UX-329: the raw trace log the timeline is rendered from, named here
# beside the report it belongs with. `tools/bga_snapshot.py` writes it;
# the absence grammar in `bga/plane2.py` has to be able to ask whether
# it is there without importing the capture.
RAW_LOG_NAME = "plane2.log.gz"


def sibling_raw_log(run_dir: str) -> Optional[str]:
    """The raw Plane 2 log beside a run directory, if there is one.

    The same filesystem question `sibling_plane2` asks, about the other
    half: the *report* is what the analysis reads and the *log* is what
    `bga timeline` renders, and a capture can have either without the
    other - which is the distinction `UX-329` exists to state.
    """
    if os.path.basename(os.path.normpath(run_dir)) != RUN_SUBDIR:
        return None
    snapshot = os.path.dirname(os.path.normpath(run_dir))
    for name in (RAW_LOG_NAME, RAW_LOG_NAME[:-3]):
        path = os.path.join(snapshot, name)
        if os.path.isfile(path):
            return path
    return None


def resolve_snapshot(token: str, start: Optional[str] = None) -> str:
    """The snapshot directory an alias names.

    Candidates are `list_runs`, not `list_snapshots`, for every artifact:
    an alias has to mean one snapshot whichever file is being asked for,
    and a capture with no run directory is not one `@last` ever meant
    (`UX-126`).
    """
    project = project_root(start)
    if project is None:
        raise StoreError(
            f"{token} is a snapshot alias, and there is no BuildStream project "
            f"here to resolve it against (no project.conf in this directory or "
            f"any parent). Run it from inside a project, or pass a path."
        )
    snapshots = list_runs(project)
    if not snapshots:
        # UX-324: name them. `bga snapshot --list` shows these rows, and
        # a refusal that only counts them reads as a disagreement about
        # what is on disk.
        incomplete = [os.path.basename(s) for s in list_snapshots(project)]
        raise StoreError(
            f"{token} names a snapshot and {project} has "
            + (
                f"{len(incomplete)} whose build produced no run directory "
                f"({', '.join(incomplete[-4:])}) - `bga snapshot --list` "
                f"shows them."
                if incomplete
                else "none yet."
            )
            + " `bga snapshot -- bst build TARGET` takes one."
        )

    name = token[1:]
    if name == "last":
        return snapshots[-1]
    if name == "prev":
        if len(snapshots) < 2:
            raise StoreError(
                f"@prev needs two snapshots and {project} has one. Take another "
                f"after your change and the comparison becomes automatic."
            )
        return snapshots[-2]

    # UX-177 item 1: an exact name wins before prefix matching. The
    # store's own same-second disambiguation (`<stamp>`, `<stamp>-01`)
    # makes a full stamp a strict prefix of its sibling, so the walk-back
    # hint could print `@20260820T153932Z` and pasting it back raised
    # "matches 2 snapshots" - a hint the tool produced and then refused.
    exact = [s for s in snapshots if os.path.basename(s) == name]
    if exact:
        return exact[0]

    matches = [s for s in snapshots if os.path.basename(s).startswith(name)]
    if not matches:
        # UX-324: a prefix that names a directory `--list` shows must not
        # be told it does not exist. The candidate list here is
        # `list_runs` - deliberately, because an alias resolves only to a
        # capture that produced one - and the difference between the two
        # lists is exactly what the reader is looking at.
        debris = [os.path.basename(s) for s in list_snapshots(project) if os.path.basename(s).startswith(name)]
        if debris:
            raise StoreError(
                f"{name!r} names {plural(len(debris), 'snapshot')} in {project} with "
                f"no run directory ({', '.join(debris[-4:])}). "
                f"`bga snapshot --list` shows them and says why; an alias "
                f"resolves only to a capture that produced a run. "
                f"Resolvable: {', '.join(os.path.basename(s) for s in snapshots[-4:])}"
            )
        raise StoreError(
            f"no snapshot in {project} starts with {name!r}. "
            f"Have: {', '.join(os.path.basename(s) for s in snapshots[-4:])}"
        )
    if len(matches) > 1:
        raise StoreError(
            f"{name!r} matches {len(matches)} snapshots: {', '.join(os.path.basename(s) for s in matches)}"
        )
    return matches[0]


def stamp_time(name: str) -> Optional[float]:
    """The instant a snapshot's name gives, `<stamp>-01` included; `None` for a name that is no stamp."""
    if not _BARE_STAMP.match(name):
        return None
    try:
        return datetime.strptime(name[:16], _STAMP).replace(tzinfo=timezone.utc).timestamp()
    except ValueError:
        return None


def new_snapshot_dir(project: str, now: Optional[datetime] = None) -> str:
    """Create and return the next snapshot directory.

    The name is the UTC stamp plus a short disambiguator, so two
    snapshots inside one second do not collide and the listing still
    sorts in time order.
    """
    stamp = (now or datetime.now(timezone.utc)).strftime(_STAMP)
    root = runs_dir(project)
    os.makedirs(root, exist_ok=True)
    _write_gitignore(project)
    for suffix in range(100):
        name = stamp if suffix == 0 else f"{stamp}-{suffix:02d}"
        path = os.path.join(root, name)
        with contextlib.suppress(FileExistsError):  # made without asking: another capture may start in this instant
            os.mkdir(path)
            return path
    raise StoreError(f"could not find an unused snapshot name under {root}")


def _write_gitignore(project: str) -> None:
    """`.bga/` ignores itself.

    Dropped rather than asked for: a store the user has to remember to
    gitignore is a store that ends up committed, and the run directories
    inside it are build artifacts by any definition.
    """
    path = os.path.join(store_dir(project), ".gitignore")
    if os.path.exists(path):
        return
    os.makedirs(store_dir(project), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(
            "# Written by `bga snapshot`. Captures are build\n"
            "# artifacts: they are reproducible from the build and are\n"
            "# large. Delete entries under runs/ whenever you like.\n"
            "*\n"
        )


def read_config(project: str) -> dict:
    """The project's sticky capture flags, or `{}`.

    `UX-126` item 4: deciding `--trace-spine=auto --trace-opens` once per
    project rather than remembering it per invocation. Safe because every
    report already records what actually ran (`UX-95`/`UX-113`), so
    stickiness cannot make a capture *claim* something it did not do.
    """
    return _json_dict(os.path.join(store_dir(project), CONFIG_NAME))


def public_junctions(project: str) -> dict:
    """`.bga/config`'s `public_junctions` key: `{"<junction>.bst": {"checkout", "tag"}}`.

    UX-1065: hand-edited, not written by any command here, so `read_config`
    and `write_config`'s "unknown keys survive" already carries it.
    """
    declared = read_config(project).get("public_junctions")
    return declared if isinstance(declared, dict) else {}


def write_config(project: str, config: dict) -> None:
    os.makedirs(store_dir(project), exist_ok=True)
    _write_gitignore(project)
    path = os.path.join(store_dir(project), CONFIG_NAME)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(config, handle, indent=2, sort_keys=True)
        handle.write("\n")


SIZE_CACHE_NAME = ".size"


def _tree_signature(snapshot: str) -> tuple:
    """A cheap fingerprint of a snapshot's shape: (directory count, newest
    directory mtime).

    Every file added, removed or renamed anywhere in the tree bumps its
    parent directory's mtime, so this catches the changes that can move
    a *finished* snapshot's size without stat-ing one file. It costs one
    stat per directory instead of one per file - measured on a 50k-file,
    10-snapshot store: 0.025s against 0.19s for the sizing walk.
    """
    count = 0
    latest = 0
    for root, _dirs, _files in os.walk(snapshot):
        count += 1
        try:
            mtime = os.stat(root).st_mtime_ns
        except OSError:
            continue
        if mtime > latest:
            latest = mtime
    return count, latest


def snapshot_size_bytes(snapshot: str, use_cache: bool = True) -> int:
    """Bytes on disk under one snapshot directory.

    `UX-159`. Split out of `store_size_bytes` so `--list` can show which
    snapshot is the 1.8 GB one - the size warning could say the store
    was large, and the listing could not say where the weight sat, so
    the user was told to delete something by hand without being told
    which.

    `UX-168`: the answer is memoised in `<snapshot>/.size`, because
    nothing in bga writes into a snapshot after its capture finishes and
    both `--list` and the end-of-run size warning walk the whole store
    every time. Measured on a 50k-file store: 0.89s cold, 0.19s warm,
    per invocation. The memo is keyed on `_tree_signature`, so it is
    dropped if anything in the tree moved; a store on read-only media
    simply never writes one and pays the walk.
    """
    signature = _tree_signature(snapshot) if use_cache else None
    if use_cache:
        cached = _read_size_cache(snapshot, signature)
        if cached is not None:
            return cached
    total = 0
    # UX-183: the cold walk is 0.89s on a 50k-file store and grows with
    # the store; on the machine that just finished a three-hour build it
    # is the last thing between the user and their report.
    tick = progress.ticker("measuring the store")
    for root, _dirs, files in os.walk(snapshot):
        tick.step()
        for name in files:
            if root == snapshot and name == SIZE_CACHE_NAME:
                # The memo is bga's own bookkeeping, not capture output;
                # counting it would make the number depend on whether it
                # had been asked for before.
                continue
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                continue
    tick.done()
    if use_cache:
        _write_size_cache(snapshot, total)
    return total


def _read_size_cache(snapshot: str, signature: tuple) -> Optional[int]:
    try:
        with open(os.path.join(snapshot, SIZE_CACHE_NAME), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("dirs") != signature[0] or data.get("mtime_ns") != signature[1]:
        return None
    size = data.get("bytes")
    return size if isinstance(size, int) else None


def _write_size_cache(snapshot: str, total: int) -> None:
    path = os.path.join(snapshot, SIZE_CACHE_NAME)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"bytes": total}, handle)
        # The signature is taken *after* the file exists, so the write
        # that creates it does not immediately invalidate what it says.
        count, latest = _tree_signature(snapshot)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"bytes": total, "dirs": count, "mtime_ns": latest}, handle)
    except OSError:
        # A read-only or full store still reports sizes; it just pays
        # the walk every time.
        return


def store_size_bytes(project: str) -> int:
    return sum(snapshot_size_bytes(s) for s in list_snapshots(project))


# `UX-381`: the capture directory as a stated contract.
#
# Every published `bga` command line names a path inside `.bga/`, and
# the tool prints them itself at the end of every capture. `@last` and
# `@prev` resolve by listing `runs/`; `bga view` reads `run/`; `bga
# correlate` finds `plane2.json` as a sibling; `bga timeline` reads
# `plane2.log.gz`; the aggregator walks the lot. The layout is
# load-bearing in a dozen places and, until this, was written down in
# none: Part 32's registry named one of fifteen paths, and the only
# file-layout table in the documentation described a *different*
# directory - the CI field-capture bundle, with different names for the
# same two files.
#
# This is `UX-328`'s rule one level up. Every document `bga` emits
# answers for its own schema; the directory those documents live in -
# which is the thing users paste into issues, tar up, and hand to CI -
# answered for nothing.
#
# The constants above are the values; this is the statement. Each row
# says what writes a path, what reads it, which contract it carries
# where it has one, and - the part a reader could previously only learn
# from an error - whether it is required and what its absence means.
SCHEMA = "capture-layout/v1"

# And the one contract inside this directory that no `bga` module
# stamps: `host-samples/v1` is written by
# `tools/bst_native_build_tracer.py`, and `bga.contracts` walks the
# `bga` package only - so without this the id is written to every
# sampled capture and inventoried nowhere, which is `UX-248`'s defect
# one directory over. The module that knows the directory names it.
OWNED = ("host-samples/v1",)

# Presence, as three words rather than a boolean, because "not there"
# has three different meanings in this directory and a consumer that
# cannot tell them apart cannot tell a broken capture from a cheap one.
REQUIRED = "required"  # absent means the capture is unusable
CONDITIONAL = "conditional"  # absent means that option was off
DERIVED = "derived"  # absent means nothing; it is rebuilt on demand

CAPTURE_LAYOUT = (
    # (path relative to the project, presence, contract, what it is)
    (
        f"{STORE_DIRNAME}/",
        REQUIRED,
        None,
        "the project-local store. Everything below is relative to it; `bga` creates it on the first capture.",
    ),
    (
        f"{STORE_DIRNAME}/.gitignore",
        DERIVED,
        None,
        "written once so a clone does not ship the capture archive. "
        "Absent only in a store made before that was written; the "
        "next capture writes it.",
    ),
    (
        f"{STORE_DIRNAME}/{CONFIG_NAME}",
        CONDITIONAL,
        None,
        "the store's own settings, written when one is set. Absent means every setting is at its default.",
    ),
    (
        f"{STORE_DIRNAME}/{SCRATCH_DIRNAME}/",
        DERIVED,
        None,
        "`bga`'s scratch: the `$PATH` shim, the compiled hook and spine, "
        "and unnamed intermediates. Never read across "
        "captures; safe to delete.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/",
        REQUIRED,
        None,
        "one directory per capture, named by UTC stamp. `@last` and "
        "`@prev` resolve by listing it, so its ordering is part of the "
        "contract: the names sort chronologically as strings.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/",
        REQUIRED,
        None,
        "one capture: the snapshot `bga snapshot --list` enumerates and "
        "`@last` names. The stamp is UTC and sorts chronologically as a "
        "string, which is what makes the listing an ordering.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{RUN_SUBDIR}/",
        REQUIRED,
        None,
        "the run directory - the unit every published command line takes "
        "a path to. Absent on a build that failed before any element "
        "completed, which is a capture with nothing to "
        "analyse rather than a corrupt one.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{RUN_SUBDIR}/graph.json",
        REQUIRED,
        "graph/v9",
        "the declared element graph, from `bst show`.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{RUN_SUBDIR}/trace.json",
        REQUIRED,
        "trace/v9",
        "the scheduler's own spans and phases - Plane 1.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{RUN_SUBDIR}/run-context.json",
        REQUIRED,
        "run-context/v9",
        "what the run was: identity, host manifest (`host/v2` inside it), "
        "scheduler configuration, and the resolved `native_max_jobs`.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{RUN_SUBDIR}/chrome_trace.json",
        DERIVED,
        None,
        "the Plane 1 trace in the legacy Chrome JSON shape. Present only "
        "on a capture taken before extraction stopped writing it: it was "
        "written for a person to drag into perfetto.dev, a later census "
        "measured that no reader opens it, and `bga timeline --format chrome` "
        "renders the same shape on demand from `trace.json`. Safe to "
        "delete; nothing rewrites it.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{RUN_SUBDIR}/sources.json",
        CONDITIONAL,
        "sources/v1",
        "the source inventory, read by `bga blast`. Absent "
        "means the capture could not resolve the project's sources, and "
        "`blast` says so rather than reporting an empty inventory.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{PLANE2_NAME}",
        CONDITIONAL,
        "plane2/v4",
        "the Plane 2 report - what ran inside the sandboxes. Absent on a "
        "capture taken without Plane 2, and every Plane 2 section of "
        "every output is then absent rather than empty.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{RAW_LOG_NAME}",
        CONDITIONAL,
        None,
        "the raw per-process trace the report was folded from, gzipped. "
        "`bga timeline` renders from this; absent means no timeline, "
        "which is a different absence from no report.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{RESOURCE_NAME}",
        CONDITIONAL,
        None,
        "the two capacity scalars, beside the report so the aggregator "
        "never opens the big file for them, and the memory sizes of each "
        "element's large jobs for `bga snapshot --jobserver-fit`. Absent "
        "where the report is.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{HOST_SAMPLES_NAME}",
        CONDITIONAL,
        "host-samples/v1",
        "the host's memory, swap and CPU while the build ran, one JSON "
        "per line. Absent on a capture taken before that was recorded "
        "or with sampling unavailable.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{ANALYSIS_NAME}",
        CONDITIONAL,
        "analyze/v7",
        "the analysis this capture published, so `bga view` renders "
        "rather than re-deriving. Absent means the viewer "
        "parses the run itself, and the trace carries no graph structure.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{TAIL_NAME}",
        CONDITIONAL,
        "tail/v1",
        "wall and peak RSS of each phase bga ran after the build, and the "
        "build's own wall. `complete: false` is a tail that was interrupted; "
        "a phase that did not run has no row.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{BUILD_LOG_NAME}",
        CONDITIONAL,
        None,
        "the wrapped BuildStream log, kept because its first line records "
        "the real invocation. `bga timeline` needs it and "
        "refuses without it.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/element-slice.json",
        CONDITIONAL,
        None,
        "which elements the capture was asked for, where it was asked for a slice rather than the whole project.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/capture-context.txt",
        CONDITIONAL,
        None,
        "what the capture did and why, in prose - the capture diagnostics; its `command=` and `argv=` lines are read, for the next steps.",
    ),
    (
        f"{STORE_DIRNAME}/{RUNS_DIRNAME}/<stamp>/{SIZE_CACHE_NAME}",
        DERIVED,
        None,
        "a cached size for this snapshot, so `--list` does not walk every "
        "run. Rebuilt when the tree signature changes; safe to delete.",
    ),
)


def layout_paths() -> list[str]:
    """Every path the capture directory contract names."""
    return [path for path, _presence, _contract, _what in CAPTURE_LAYOUT]


def layout_presence(path: str) -> Optional[str]:
    """`REQUIRED`, `CONDITIONAL`, `DERIVED` - or `None` for a path the
    contract does not name, which is the answer a guard is looking for.
    """
    for named, presence, _contract, _what in CAPTURE_LAYOUT:
        if named == path:
            return presence
    return None
