"""UX-1519: the bwrap shim's jobserver policy - which elements join, the environment each kind of build
system is handed, which auth a sandbox make can read. Stdlib only and no package-relative import:
`write_bwrap_shim` splices this file's source into the written shim whole, which ships alone.
"""

import fnmatch
import json
import os
import re
import select
from typing import Optional

# make/autotools compose `MAKEFLAGS: -j%{max-jobs}`; cmake composes
# `JOBS: -j%{max-jobs}` too, but meson composes `JOBS` as a bare
# integer (verified: `bst show --format '%{env}'` on a `notparallel`
# meson element prints `JOBS: 1`, not `JOBS: -j1`) - so `JOBS` alone
# also accepts a bare int, `MAKEFLAGS` never does.
_JOB_SETENV_VARS = ("MAKEFLAGS", "JOBS", "MAXJOBS", "MAX_JOBS")


# UX-1007: `JOBS` and these carry a bare integer; `MAKEFLAGS` never does.
_BARE_INT_VARS = ("JOBS", "MAXJOBS", "MAX_JOBS")


_MAXJOBS_VARS = ("MAXJOBS", "MAX_JOBS")


_JOB_FLAG_RE = re.compile(r"-j\s*(\d+)|--jobs=(\d+)")


_BARE_INT_RE = re.compile(r"^(\d+)$")


JOBSERVER_PINNED = "pinned"


JOBSERVER_JOINED = "joined"


JOBSERVER_CAPPED_PENDING = "capped_pending"


def parse_element_max_jobs(opts: list[str], kind: Optional[str] = None) -> Optional[int]:
    """UX-842/UX-843: the element's own `-jK`, read from BuildStream's own composed `--setenv MAKEFLAGS`/`JOBS` - the
    argv-level fact that a `notparallel` pin (`-j1`, or meson's bare `1`) really is. `None` when neither shape matches
    (no `-j` at all). UX-3362: `CARGO_BUILD_JOBS=1` is a `cargo` kind's own pin, where nothing gives its make a width."""
    for i, opt in enumerate(opts):
        if opt == "--setenv" and i + 2 < len(opts) and opts[i + 1] in _JOB_SETENV_VARS:
            value = opts[i + 2]
            match = _JOB_FLAG_RE.search(value) if opts[i + 1] not in _MAXJOBS_VARS else None
            if match:
                return int(match.group(1) or match.group(2))
            if opts[i + 1] in _BARE_INT_VARS:
                bare = _BARE_INT_RE.match(value.strip())
                if bare:
                    return int(bare.group(1))
    for name, prefix in _declared_prefixes(os.environ.get("BST_TRACE_JOBSERVER_ENV")):
        own = _setenv_value(opts, name)
        if own is not None and _declared_width(own, prefix) is not None:
            return _declared_width(own, prefix)
    return 1 if kind == "cargo" and cargo_told_one(opts) else None


def cargo_told_one(opts: list[str]) -> bool:
    """UX-3362: `CARGO_BUILD_JOBS=1`, the one width that keeps cargo serial, and one it drops once it reads an auth."""
    return re.fullmatch(r"\+?0*1", (_setenv_value(opts, "CARGO_BUILD_JOBS") or "").strip()) is not None


def keep_cargo_at_one(policy: str, pairs: list, unsets: list, opts: list[str]) -> tuple[list, list]:
    """UX-3362: a `cargo` element told 1 whose make has a width keeps the 1: `CARGO_MAKEFLAGS` goes empty beside the
    auth, which cargo reads first and no make does. The `cargo` kind alone: rustc reads it too, and one that a make
    starts would leave the pool. A `CARGO_MAKEFLAGS` the project composed already stands there."""
    if policy != "cargo" or not cargo_told_one(opts):
        return pairs, unsets
    given = any(var == "MAKEFLAGS" for var, _ in pairs) and _setenv_value(opts, "CARGO_MAKEFLAGS") is None
    return [*pairs, ("CARGO_MAKEFLAGS", "")] if given else pairs, []


def jobserver_decision(element_max_jobs: Optional[int], project_max_jobs: Optional[int]) -> str:
    """UX-842: `pinned` (`-j1` - no injection at all), `joined` (`-jK`
    equal to the project's own `max-jobs`, no `-j` entry at all, or the
    project's `max-jobs` itself unknown - `project_max_jobs_unknown`),
    `capped_pending` (any other `K` - joins uncapped until `UX-849`'s
    proxy caps it)."""
    if element_max_jobs == 1:
        return JOBSERVER_PINNED
    if element_max_jobs is None or project_max_jobs is None:
        return JOBSERVER_JOINED
    if element_max_jobs == project_max_jobs:
        return JOBSERVER_JOINED
    return JOBSERVER_CAPPED_PENDING


JOBSERVER_UNKNOWN_KIND = "unknown_kind"


# UX-843: cmake and meson compose `JOBS: -j%{max-jobs}` as a literal
# flag on the generator's own command line - beside a jobserver auth
# that resets `make` (Motivation). make/autotools already join via
# MAKEFLAGS alone; cargo is a client and only needs its own env unset.
_MAKE_LIKE_KINDS = frozenset({"make", "autotools"})


_NINJA_CAPABLE_KINDS = frozenset({"cmake", "meson"})


# UX-3064: a wheel built by `python -m build`: its backend may run ninja or cargo, and the plugin composes no width.
PYPROJECT_KIND = "pyproject"


# The variables an auth travels in. cargo reads the second first, and no make reads it.
AUTH_VARS = ("MAKEFLAGS", "CARGO_MAKEFLAGS")


def compiler_safe_auth(auth_value: str, sandbox_fifo_path: Optional[str], make_below_44: bool) -> Optional[str]:
    """UX-878: the `MAKEFLAGS` auth an *unwrapped* native jobserver
    client (gcc's lto-wrapper, cargo) reads directly - unlike `ninja`/
    `ld.*`/`mold`, no shell wrapper stands between it and the string bga
    injected. A `fifo:` auth is already path-based and stands. A raw
    `fd` auth is only valid for a direct child - gcc's lto-wrapper is a
    deep grandchild, so the fd number is not open there (measured:
    GCC-13 ICE, `opts-common.cc:2123`) - rewritten to `fifo:
    <sandbox_fifo_path>` instead, which gcc-13 reopens by path. Unless a
    sub-4.4 make shares the recipe and would reject that `fifo:` outright
    (UX-874): then `None`, so the caller scrubs the auth for both rather
    than re-arm either defect."""
    if "fifo:" in auth_value:
        return auth_value
    if make_below_44:
        return None
    return f"--jobserver-auth=fifo:{sandbox_fifo_path}"


def make_fifo_auth(auth_value: str, sandbox_fifo_path: Optional[str], make_version: Optional[str]) -> str:
    """UX-1862: a make that reads `fifo:` (>= 4.4) gets the path instead of an fd pair - make 4.4 hands a recipe
    line without `+` `-2,-2` for a pair, so a wrapped link there held no pool. A make below 4.4 stops on `fifo:`,
    and no FIFO to name leaves nothing to rewrite to: `auth_value` stands."""
    if sandbox_fifo_path is None or "fifo:" in auth_value or style_for_make_version(make_version) != "fifo":
        return auth_value
    return f"--jobserver-auth=fifo:{sandbox_fifo_path}"


def _ninja_aware_env(ninja_probe, wrappers_dir, auth_value, base_policy):
    """UX-843/UX-859: `JOBS` emptied, `MAKEFLAGS` injected, gated on
    what the sandbox's own `ninja --version`/`--help` probe found -
    shared by the cmake/meson table row and a table-less kind that
    spends `JOBS` itself (`base_policy` names the no-ninja-info case)."""
    if ninja_probe and ninja_probe.get("available"):
        if ninja_probe.get("jobserver_client"):
            return [("JOBS", ""), ("MAKEFLAGS", auth_value)], [], "ninja_client"
        if wrappers_dir:
            # UX-846's ninja wrapper reads the auth from MAKEFLAGS.
            return [("JOBS", ""), ("MAKEFLAGS", auth_value)], [], "ninja_wrapper"
        return [], [], "ninja_static"
    return [("JOBS", ""), ("MAKEFLAGS", auth_value)], [], base_policy


def _wheel_env(ninja_probe, wrappers_dir, auth_value):
    """UX-3064: with a ninja in the sandbox the ninja row; with none the auth goes to cargo alone, so a make that
    `setup.py` starts stays serial."""
    if ninja_probe and ninja_probe.get("available"):
        return _ninja_aware_env(ninja_probe, wrappers_dir, auth_value, PYPROJECT_KIND)
    return [("CARGO_MAKEFLAGS", auth_value)], [], PYPROJECT_KIND


def kind_job_env(kind, auth_value, ninja_probe=None, wrappers_dir=None, jobs_present=None):
    """The `(setenv_pairs, unsetenv_vars, policy)` this element's kind
    gets, applied only for a `joined`/`capped_pending` decision.
    `ninja_probe` is `{"available", "jobserver_client"}` or `None` (not
    run, or no ninja in the sandbox - the make path, same injection as
    a plain make generator). `jobs_present` (UX-859, default `None` so
    every prior caller stands) is whether BuildStream's own composed
    argv set `JOBS` for this sandbox - a kind outside the table gets
    the cmake treatment under it (policy `jobs_env`) rather than
    `unknown_kind` when it carries one, since `JOBS` is the recipe's
    own promise to spend it, whatever its kind; UX-1003: `"MAKEFLAGS"`
    (`recipe_promise`) reads as a make recipe. UX-1304: with none of
    them, a `bga-jobserver-env` declaration sets each `NAME` (`declared_env`). `pyproject` comes last."""
    if kind in _MAKE_LIKE_KINDS:
        return [("MAKEFLAGS", auth_value)], [], "make"
    if kind == "cargo":
        return [("MAKEFLAGS", auth_value)], ["CARGO_BUILD_JOBS"], "cargo"
    if kind in _NINJA_CAPABLE_KINDS:
        return _ninja_aware_env(ninja_probe, wrappers_dir, auth_value, "cmake_meson")
    if jobs_present == "MAKEFLAGS":
        return [("MAKEFLAGS", auth_value)], [], "make"
    if jobs_present == "MAXJOBS":
        return [("MAKEFLAGS", auth_value)], [], "maxjobs_env"
    if jobs_present == "DECLARED":
        return [], [], JOBSERVER_UNKNOWN_KIND
    if jobs_present and jobs_present != "CARGO_PIN":
        return _ninja_aware_env(ninja_probe, wrappers_dir, auth_value, "jobs_env")
    declared = declared_job_env(os.environ.get("BST_TRACE_JOBSERVER_ENV"), _project_max_jobs_env())
    if declared:
        return [*declared, ("MAKEFLAGS", auth_value)], [], "declared_env"
    if kind == PYPROJECT_KIND and jobs_present != "CARGO_PIN":
        return _wheel_env(ninja_probe, wrappers_dir, auth_value)
    return [], [], JOBSERVER_UNKNOWN_KIND


def _declared_prefixes(declared: Optional[str]) -> list:
    """UX-1304: `BST_TRACE_JOBSERVER_ENV`'s `NAME=PREFIX,...` as `(NAME, PREFIX)` pairs."""
    pairs = []
    for entry in (declared or "").split(","):
        name, sep, prefix = entry.strip().partition("=")
        if sep and name.strip() and prefix.strip():
            pairs.append((name.strip(), prefix.strip()))
    return pairs


def declared_job_env(declared: Optional[str], width: Optional[int]) -> list:
    """UX-1304: `project.conf`'s `bga-jobserver-env` (`NAME=PREFIX,...`, the
    tracer's `BST_TRACE_JOBSERVER_ENV`) as `(NAME, PREFIX + width)` pairs, the
    way BuildStream composes `JOBS: -j%{max-jobs}`; `[]` with either unknown, or
    a width of 1 - the build target's `%{max-jobs}`, which a `notparallel` target reports."""
    if width is None or width <= 1:
        return []
    return [(name, f"{prefix}{width}") for name, prefix in _declared_prefixes(declared)]


def _declared_width(value: str, prefix: str) -> Optional[int]:
    """UX-1304: a composed declared `NAME`'s width - its value with `PREFIX` stripped, an integer."""
    rest = value.strip()
    if rest.startswith(prefix):
        rest = rest[len(prefix) :].strip()
    bare = _BARE_INT_RE.match(rest)
    return int(bare.group(1)) if bare else None


def keep_bare_jobs(pairs: list, opts: list[str]) -> list:
    """UX-3060: a composed `JOBS` that is a bare integer keeps its value: the recipe writes the `-j` itself, and
    emptied leaves that flag no number. One that carries the flag (`-j4`) is emptied, and the flag goes with it;
    one BuildStream never composed is not invented (`${JOBS-4}`). A `JOBS` the project declared for the kind stands."""
    own = _setenv_value(opts, "JOBS")
    if own is None or _BARE_INT_RE.match(own.strip()):
        return [pair for pair in pairs if tuple(pair) != ("JOBS", "")]
    return pairs


def _respect_composed(pairs: list, opts: list[str]) -> list:
    """UX-1304: under `declared_env`, a composed `MAKEFLAGS` keeps its contents
    with the auth appended."""
    kept = []
    for var, value in pairs:
        own = _setenv_value(opts, var)
        if var == "MAKEFLAGS" and own:
            value = f"{own} {value}"
        kept.append((var, value))
    return kept


_MAKEFLAGS_JOBS_RE = re.compile(r"(?:^|\s)-j\s*\d")


def recipe_promise(opts: list[str]):
    """UX-1003: `"JOBS"`, `"MAKEFLAGS"` or `None` - which of BuildStream's own
    `--setenv`s promises this sandbox spends a width, for a kind the shim cannot
    name (a shared `build-root` hides it). `JOBS` wins; a `MAKEFLAGS` counts
    only with a `-jN`; UX-1007: a bare-integer `MAXJOBS`/`MAX_JOBS` reads `"MAXJOBS"`."""
    if _setenv_value(opts, "JOBS") is not None:
        return "JOBS"
    if _MAKEFLAGS_JOBS_RE.search(_setenv_value(opts, "MAKEFLAGS") or ""):
        return "MAKEFLAGS"
    for name in _MAXJOBS_VARS:
        if _BARE_INT_RE.match((_setenv_value(opts, name) or "").strip()):
            return "MAXJOBS"
    # UX-1304: a declared `NAME` BuildStream composed is the recipe's own width - inject nothing.
    for name, _prefix in _declared_prefixes(os.environ.get("BST_TRACE_JOBSERVER_ENV")):
        if _setenv_value(opts, name) is not None:
            return "DECLARED"
    # UX-3064: the one width a project composes that shows a wheel's `notparallel`; under an auth cargo reads no other.
    if cargo_told_one(opts):
        return "CARGO_PIN"
    return None


def parse_ninja_help(text: str) -> bool:
    """UX-843: does `ninja --help`'s text name a jobserver client? 1.11.1
    on this box does not (pasted in the task file's Outcome); a ninja
    that speaks the protocol names it in its own help text."""
    return "jobserver" in text.lower()


_NINJA_VERSION_RE = re.compile(r"^(\d+)\.(\d+)")


# UX-1001: 1.13's client never names itself in `--help` - read the version too.
_NINJA_CLIENT_MIN_VERSION = (1, 13)


def ninja_is_client(version: Optional[str], helptext: str) -> bool:
    """UX-843/UX-1001: a help text naming the jobserver, or a version at or
    past the first release that ships the client (1.13.0)."""
    match = _NINJA_VERSION_RE.match((version or "").strip())
    by_version = bool(match) and (int(match.group(1)), int(match.group(2))) >= _NINJA_CLIENT_MIN_VERSION
    return by_version or parse_ninja_help(helptext)


#: UX-3064: the `pyproject` plugin's two commands, which BuildStream puts in one script, whatever the interpreter's
#: path, version or one-word options.
_WHEEL_BUILD_RE = re.compile(
    r"(?:^|[\s;&|(`'\"/])python[\d.]*(?:\s+-[^\s;&|]+){0,4}?\s+-\w*m\s*build\s+--no-isolation\s+--wheel\s+--outdir\s"
)
_WHEEL_INSTALL_RE = re.compile(r"\s-\w*m\s*installer\s+\S+\.whl\s+--destdir\s")
_MAKE_WORD_RE = re.compile(r"(?:^|[\s;&|(`'\"/])g?make(?=$|[\s;&|)`'\"<>\\])")


def builds_a_wheel(command: list[str]) -> bool:
    """UX-3064: whether the sandbox's own script is the `pyproject` plugin's, for an element a shared build root leaves
    with no name to look its kind up by. A word missed leaves the element as it was, and so does a `make` beside it:
    that is a script's own, serial until its recipe says otherwise."""
    wheel = any(_WHEEL_BUILD_RE.search(word) and _WHEEL_INSTALL_RE.search(word) for word in command)
    return wheel and not any(map(_MAKE_WORD_RE.search, command))


_MAKE_VERSION_RE = re.compile(r"GNU Make (\d+)\.(\d+)")


_MAKE_JOBSERVER_AUTH_MIN_VERSION = (4, 4)


def style_for_make_version(make_version_output: Optional[str]) -> str:
    """UX-841's cutoff, shared: `"fifo"` for GNU Make >= 4.4, `"fd"`
    otherwise (absent/unparseable included). `jobserver_auth_style`'s
    host pick and UX-874's sandbox probe below both apply this one
    function rather than each carrying its own regex and tuple."""
    match = _MAKE_VERSION_RE.search(make_version_output or "")
    if not match:
        return "fd"
    version = (int(match.group(1)), int(match.group(2)))
    return "fifo" if version >= _MAKE_JOBSERVER_AUTH_MIN_VERSION else "fd"


def _make_probe_cache_path(jobserver_path: Optional[str], element: Optional[str]) -> Optional[str]:
    """UX-874 (verifier): `ninja_probe.json`'s own cache is shared by
    the whole capture (one `dirname(BST_TRACE_JOBSERVER)`, set once in
    `run_traced_build`) - real for ninja (one generator per build) but
    wrong for make: two make-kind elements can genuinely tar-stage
    different makes (the junctioned/toolchain shape), and a shared key
    would hand the second element the first one's stale answer,
    reproducing the exact defect this item fixes. Keyed per element
    (`main`'s own `element`, already derived by `extract_element_name`)
    - `ninja_probe` is keyed the same way since UX-3064."""
    if not jobserver_path:
        return None
    tag = (element or "unknown").replace("/", "_")
    return os.path.join(os.path.dirname(jobserver_path), f"make_probe-{tag}.json")


# UX-877: `kind_job_env`'s own policy names whose MAKEFLAGS a *make*
# reads - ninja_client/ninja_wrapper/ninja_static hand MAKEFLAGS (or
# nothing) to ninja, not make, so fifo is never a problem for them.
_MAKE_CONSUMER_POLICIES = frozenset({"make", "cargo", "cmake_meson", "jobs_env", "declared_env", PYPROJECT_KIND})


# UX-878: of those, the policies whose MAKEFLAGS an *unwrapped* native
# jobserver client (gcc-lto, cargo) reads directly - "make" excluded,
# since its MAKEFLAGS consumer is make itself, a direct child, for which
# a raw fd is valid. UX-1001/UX-1006: both ninja policies too - ninja 1.13 reads only `fifo:`, gcc's lto1 deadlocks on a blocking fd pair.
_COMPILER_SAFE_POLICIES = frozenset(
    {"cmake_meson", "jobs_env", "declared_env", "cargo", PYPROJECT_KIND, "ninja_client", "ninja_wrapper"}
)


# UX-913: of those, the policies whose MAKEFLAGS consumer is `make`
# itself - a direct child, for which a raw fd is valid - so the scrub
# does not apply and the auth stands (it cost every make-4.3 cmake
# element its jobserver: `11-serial-giant` read `peak 2` against a
# ceiling of 4). The `flto/` shims are NOT mounted with it - they need
# `dirname`, which a staged-toolchain sandbox has not got; an element
# that also drives LTO takes the `flto` override.
_FD_DIRECT_POLICIES = frozenset({"cmake_meson"})


# UX-1862: under `--jobserver-auth auto`, the policies whose MAKEFLAGS consumer is a make on PATH - the make and
# autotools kinds - get `make_fifo_auth`; an explicit `fd` keeps the pair.
_AUTO_FIFO_POLICIES = frozenset({"make"})


# UX-879: the styles a per-element override may force. UX-880: `flto`
# added - keeps the raw auth like `fd` (falls through `_forced_auth`
# the same way), and is the glob a wrapper-directory GCC-driver shim
# (tools/jobserver/client/wrappers/gcc et al.) reads `-flto` for.
_AUTH_OVERRIDE_STYLES = frozenset({"fd", "fifo", "off", "flto"})


def resolve_auth_override(auth_map_str: Optional[str], element: Optional[str]) -> Optional[str]:
    """`BST_TRACE_JOBSERVER_AUTH_MAP`'s own serialization -
    `style:glob[,glob];style:glob...` (`bga capture run
    --jobserver-auth-override`, UX-879) - resolved against one element
    name. First matching style wins across the `;`-separated groups.
    `None` for an empty/absent map, no element name, or no glob match -
    the caller's own auto/compiler_safe path then stands unchanged.
    Pure (no I/O), so this is unit-testable without a sandbox.
    """
    if not auth_map_str or not element:
        return None
    for group in auth_map_str.split(";"):
        style, sep, globs = group.partition(":")
        style = style.strip()
        if not sep or style not in _AUTH_OVERRIDE_STYLES:
            continue
        for glob in globs.split(","):
            if glob.strip() and fnmatch.fnmatch(element, glob.strip()):
                return style
    return None


def build_root_key(path: str) -> str:
    """The one normalizer for a build root: its non-empty segments joined by `/`, `..` and `.` kept as written."""
    return "/".join(part for part in str(path).split("/") if part)


def _setenv_value(opts: list[str], name: str) -> Optional[str]:
    """The value of BuildStream's own `--setenv <name> <value>`, if any.

    UX-846: bwrap's last `--setenv` for a variable wins outright rather
    than merging (measured with a real `bwrap --setenv PATH a --setenv
    PATH b` - `$PATH` inside came out `b`, not `a:b`) - so a wrapper
    `PATH` splice has to read BuildStream's own value and prepend to it,
    not just append a second `--setenv`.
    """
    for i, opt in enumerate(opts):
        if opt == "--setenv" and i + 1 < len(opts) and opts[i + 1] == name and i + 2 < len(opts):
            return opts[i + 2]
    return None


def _project_max_jobs_env() -> Optional[int]:
    """UX-842: `BST_TRACE_PROJECT_MAX_JOBS`, parsed defensively - unset
    or unparseable both mean "unknown", and every `-jK` then joins."""
    raw = os.environ.get("BST_TRACE_PROJECT_MAX_JOBS")
    try:
        return int(raw) if raw else None
    except ValueError:
        return None


_SHOW_ENV = (
    "BST_TRACE_PROJECT_MAX_JOBS",
    "BST_TRACE_ELEMENT_KINDS",
    "BST_TRACE_ELEMENT_AUTH_MAP",
    "BST_TRACE_ELEMENT_AUTH_BY_ROOT",
)


def await_show(environ) -> None:
    """UX-2354: with the show beside bst, the latch read to EOF first, then `ready.json` merged into `environ`;
    no ready.json or a max-jobs mismatch drops `BST_TRACE_JOBSERVER`, so this sandbox joins nothing."""
    latch = environ.get("BST_TRACE_SHOW_LATCH")
    if not latch:
        return
    ready = _ready_after_close(latch, environ.get("BST_TRACE_SHOW_READY", ""))
    shown = ready.get("env")
    if not isinstance(shown, dict):
        refused = "show_lost"
    else:
        refused = "max_jobs_mismatch" if ready.get("max_jobs_mismatch") else None
        for name in _SHOW_ENV:
            value = shown.get(name)
            if isinstance(value, str):
                environ[name] = value
            else:
                environ.pop(name, None)
    if refused:
        environ.pop("BST_TRACE_JOBSERVER", None)
        environ["BST_TRACE_JOBSERVER_REFUSED"] = refused


def _ready_after_close(latch: str, ready_path: str) -> dict:
    """`ready.json` once the latch reads EOF; `{}` when either is unreadable."""
    try:
        fd = os.open(latch, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            while True:
                try:
                    if os.read(fd, 64) == b"":
                        break  # no writer left: a reader that opens after the close never sees POLLHUP
                except BlockingIOError:
                    poller = select.poll()
                    poller.register(fd, select.POLLIN)
                    poller.poll(1000)
        finally:
            os.close(fd)
        with open(ready_path, encoding="utf-8", opener=_nofollow) as handle:
            ready = json.load(handle)
    except (OSError, ValueError):
        return {}
    return ready if isinstance(ready, dict) else {}


def refusal() -> dict:
    """UX-2354: the decision row's `refused`, when `await_show` dropped this sandbox's jobserver."""
    refused = os.environ.get("BST_TRACE_JOBSERVER_REFUSED")
    return {"refused": refused} if refused else {}


def _nofollow(path, flags):
    return os.open(path, flags | os.O_NOFOLLOW)
