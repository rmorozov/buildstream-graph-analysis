"""UX-235: a skip that stays quiet is a guard that stopped guarding.

Several verification logs claim a suite that "runs on a fresh clone".
Measured, that is one extras-flag wider than it sounds: with
`jsonschema` absent - exactly what a plain `pip install -e .` gives you
- `tests/unit/test_output_schemas.py` collapses to **26 skipped** and
the run stays green.

Round 21's seam 6 banned a module-*scope* `pytest.importorskip`, which
turned whole files into "1 skipped". The shape that remains is a
module-level `skipif` marker applied to every class: the tests are
collected, so seam 6 is satisfied, and every one of them skips, so the
file still says nothing. `BGA_EXPECT_DEV` (set in CI) turns that into a
red for the jsonschema case specifically - but it is opt-in, so a local
fresh clone is silent, and it knows about jsonschema only.

This is the general form, and it needs no opt-in. Every skip is tallied
by reason; at the end of the session two things are checked:

* **no reason may be new.** A skip this repository has not thought about
  is a skip nobody has decided is acceptable.
* **no reason may account for more than it was measured at, plus one
  file's worth.** One file going quiet is the signature being guarded -
  twenty-six tests skipping for one reason is a guard file that stopped
  guarding, whatever the reason says. The measured baseline is per
  reason because it is per *environment*: a runner without `bst` skips
  a dozen tests for one reason legitimately, and a single global cap
  cannot tell that from a silenced file.

Making `jsonschema` a hard dependency was the other option and is
declined: it is a dev tool and stays one. The claim gets honest instead.
"""

import collections
import contextlib
import fcntl
import functools
import json
import os
import pathlib
import signal
import stat
import subprocess
import sys
import time

import pytest
import token_fault
from _pytest.junitxml import xml_key
from tiers import LARGE, MEDIUM, PAGE, PLACED_FLOOR_S, WIDE

sys.path.append(str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import dev_shard

# UX-2275 v4.6, v4.7: a run's cgroup. Under BGA_EXPECT_DEV a host with no delegation fails; `sudo -n` may join first.
LAB_NO_CGROUP = "no delegated cgroup2 with cgroup.kill here"
LAB_NOT_ROOT = "not root: acct cells"
_LAB_CG: dict = {}


def _lab_probe():
    from tools.vcpu import runcg

    try:
        runcg.probe(runcg.own(), runcg.identity())
        return None
    except (runcg.Refused, OSError) as why:
        return str(why)


def _lab_sudo_join() -> None:
    """bga-ci made, chowned and joined by this worker's pid with `sudo -n`; workers serialised on the mount's flock."""
    from tools.vcpu import runcg

    root = runcg.mount()
    ci = os.path.join(root, "bga-ci")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        for argv in (["mkdir", "-p", ci], ["chown", "-R", f"{os.getuid()}:{os.getgid()}", ci]):
            subprocess.run(["sudo", "-n", *argv], check=True, capture_output=True, timeout=30)
        procs = os.path.join(ci, "cgroup.procs")
        subprocess.run(["sudo", "-n", "tee", procs], input=str(os.getpid()), text=True, check=True, capture_output=True)
    finally:
        os.close(fd)


@pytest.fixture
def lab_cgroup():
    """This worker's cgroup v2 dir, where the lab makes its own; skipped, or failed under BGA_EXPECT_DEV, without one."""
    if "why" not in _LAB_CG:
        why = _lab_probe()
        if why and os.environ.get("BGA_EXPECT_DEV"):
            with contextlib.suppress(OSError, subprocess.SubprocessError):
                _lab_sudo_join()
            why = _lab_probe()
        _LAB_CG["why"] = why
    if _LAB_CG["why"]:
        if os.environ.get("BGA_EXPECT_DEV"):
            pytest.fail(f"{LAB_NO_CGROUP}, and BGA_EXPECT_DEV says the lab runs here: {_LAB_CG['why']}")
        pytest.skip(LAB_NO_CGROUP)
    from tools.vcpu import runcg

    return runcg.own()


@pytest.fixture(autouse=True, scope="module")
def make_tmpdir(tmp_path_factory):
    """`UX-2060`: a killed make leaves `GMfifo<pid>` behind, so each module's makes get a `MAKE_TMPDIR` of their own."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("MAKE_TMPDIR", str(tmp_path_factory.mktemp("make")))
        yield


@pytest.fixture(autouse=True)
def progress_switch():
    """`UX-2753`: `--no-progress` writes `os.environ`, so an in-process `main` would silence every later test here."""
    before = os.environ.get("BGA_NO_PROGRESS")
    yield
    if before is None:
        os.environ.pop("BGA_NO_PROGRESS", None)
    else:
        os.environ["BGA_NO_PROGRESS"] = before


@pytest.fixture(autouse=True)
def scratch_handlers():
    """`UX-3774`: an in-process command's handlers stand until its process ends; here that is the end of its test."""
    yield
    if made := sys.modules.get("bga.scratch"):
        for sig in made._ENDS:
            if signal.getsignal(sig) is made._end:
                signal.signal(sig, signal.SIG_DFL)


@pytest.fixture(autouse=True)
def pool_fifos(request):
    """`UX-3828`: a FIFO of the test's own that it leaves open is let go: a user's pipes share one quota, and past it
    Linux gives each new one 8 KB. `/dev/null` takes the number, so a thread parked on it can harm no later test."""
    yield
    if own := request.node.funcargs.get("tmp_path"):
        for fd in map(int, os.listdir("/proc/self/fd")):
            with contextlib.suppress(OSError):
                if os.readlink(f"/proc/self/fd/{fd}").startswith(f"{own}/") and stat.S_ISFIFO(os.fstat(fd).st_mode):
                    with open(os.devnull, "r+b", buffering=0) as null:
                        os.dup2(null.fileno(), fd, inheritable=False)


# UX-264: where the one DOM shim lives, as an absolute file URL.
#
# The viewer harnesses run `node -e` in a subprocess, and several of
# them do it from a `tmp_path` rather than the repository root - so a
# relative `import "./tests/dom_shim.mjs"` resolves against whatever
# directory that test happened to choose. Published here, inherited by
# every subprocess, and independent of cwd.
os.environ["BGA_DOM_SHIM"] = (pathlib.Path(__file__).resolve().parent / "dom_shim.mjs").as_uri()

# UX-1512: the wrappers exec `$BGA_TOKEN`; every test's environment carries this tree's build of it.
_TOKEN = token_fault.build_helper()
if _TOKEN:
    os.environ["BGA_TOKEN"] = _TOKEN

# UX-238: which tier each collected test is in.
#
# Applied here rather than as a marker in 220 files: the tier is a
# property of what a file *does*, the lists in `tiers.py` are the
# exceptions, and a new file inherits `small` without anyone editing
# anything. `bst` is left alone - it is the enormous tier under its own
# name and the files that need it already carry it.
_LARGE = frozenset(LARGE)
_MEDIUM = frozenset(MEDIUM)


def pytest_configure(config):
    """`UX-1349`: the controller fixes the run's uid, so it and its workers name one page cache."""
    if hasattr(config, "workerinput") or not hasattr(config.option, "testrunuid"):
        return
    import uuid

    config.option.testrunuid = config.option.testrunuid or uuid.uuid4().hex
    os.environ["PYTEST_XDIST_TESTRUNUID"] = config.option.testrunuid
    # a nested pytest inherits the outer owner's pid, so it never claims the cache
    config._bga_cache_owner = os.environ.setdefault("BGA_PAGE_CACHE_OWNER", str(os.getpid())) == str(os.getpid())


def pytest_addoption(parser):
    parser.addoption("--shard", metavar="K/N", help="UX-2690: collect only this runner's share of the test files")


@functools.lru_cache(maxsize=4)
def _shard_plan(count):
    return dev_shard.plan(count)


def pytest_ignore_collect(collection_path, config):
    """`UX-2690`: another shard's file is not even imported; an option, not a variable, so no nested pytest inherits it."""
    share = config.getoption("--shard", default=None)
    if not share or not (collection_path.name.startswith("test_") and collection_path.suffix == ".py"):
        return None
    mine, count = dev_shard.parse(share)
    name = collection_path.relative_to(dev_shard.REPO).as_posix()
    return True if _shard_plan(count)[name] != mine else None


def pytest_sessionstart(session):
    """The tree tested, and the shard and its plan's digest, in the junit `dev_red_ledger.py` and `dev_shard.py --merge` read."""
    share, xml = session.config.getoption("--shard", default=None), session.config.stash.get(xml_key, None)
    if xml is not None:
        asked = ["git", "-C", str(dev_shard.REPO), "rev-parse", "HEAD^{tree}"]
        xml.add_global_property(dev_shard.TREE, subprocess.run(asked, capture_output=True, text=True).stdout.strip())
    if share and xml is not None:
        xml.add_global_property(dev_shard.SHARD, share)
        xml.add_global_property(dev_shard.PLAN, dev_shard.digest(_shard_plan(dev_shard.parse(share)[1])))
        session.config.pluginmanager.register(_StampSkips(xml))


class _StampSkips:
    """This shard's skip census, in the junit: the cap is the suite's, so `dev_shard.py --merge` holds the sum to it."""

    def __init__(self, xml):
        self.xml = xml

    @pytest.hookimpl(tryfirst=True)  # before the junit plugin writes its file
    def pytest_sessionfinish(self):
        self.xml.add_global_property(dev_shard.SKIPS, json.dumps(skip_census()))


#: `UX-3820`: the (junit property, value) pairs of the test now running, for the tier gate.
_WIDE: list = []


@pytest.hookimpl(wrapper=True)
def pytest_fixture_setup(fixturedef, request):
    """A wider fixture's own seconds, a shared page's and an inner one's left out: xdist sets it up once a worker."""
    if fixturedef.scope == "function":
        return (yield)
    _drain_pages()
    began, inner = time.perf_counter(), len(_WIDE)
    try:
        return (yield)
    finally:
        _drain_pages()
        spent = time.perf_counter() - began - sum(float(value.split()[0]) for _, value in _WIDE[inner:])
        if spent >= PLACED_FLOOR_S:
            whose = f"{request.node.nodeid}::{fixturedef.argname}[{_params(fixturedef, request)}]"
            kind = PAGE if fixturedef.scope == "session" else WIDE
            _WIDE.append((kind, f"{spent:.3f} {whose}"))


def _params(fixturedef, request):
    """The parameters a fixture is set up for, its own and those of the fixtures it asks for: `0` with none."""
    names, asked = [], [fixturedef.argname]
    while asked:
        names.append(asked.pop())
        for wider in request._arg2fixturedefs.get(names[-1], ())[-1:]:
            asked += [name for name in wider.argnames if name not in names]
    indices = getattr(getattr(request._pyfuncitem, "callspec", None), "indices", {})
    return ",".join(str(indices[name]) for name in sorted(names) if name in indices) or "0"


def _drain_pages():
    for name in ("tests.pages", "pages"):  # a test imports it by either name, and each is a module of its own
        pages = sys.modules.get(name)
        if pages and getattr(pages, "BUILT", None):
            _WIDE.append((PAGE, f"{sum(pages.BUILT):.3f}"))
            pages.BUILT.clear()


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_teardown(item):
    """What this test paid for others, on its last report: the junit plugin writes it as its case's properties."""
    _drain_pages()
    item.user_properties.extend(_WIDE)
    _WIDE.clear()


def pytest_collection_modifyitems(config, items):
    root = pathlib.Path(config.rootpath)
    for item in items:
        try:
            relative = pathlib.Path(item.fspath).relative_to(root).as_posix()
        except ValueError:  # pragma: no cover
            continue
        if relative in _LARGE:
            item.add_marker(pytest.mark.large)
        elif relative in _MEDIUM:
            item.add_marker(pytest.mark.medium)
        else:
            item.add_marker(pytest.mark.small)
        if any(mark.kwargs.get("reason") in BST_JOB_REASONS for mark in item.iter_markers("skipif")):
            item.add_marker(pytest.mark.bst_job)


# Every skip reason this suite is known to produce: what each one means,
# and **the largest count it has been measured at**. A reason not in
# here fails the session - deliberately, because the point is that
# nobody adds a silent skip without saying so.
#
# The measured count is the repair `UX-233`'s CI run forced. The first
# version of this table was written from one machine's skip set - a dev
# container with `bst`, `bwrap` and a real capture in it - and CI's
# `test` job has none of those. It skipped **82 tests across nine
# reasons**, seven of them undeclared, and the census failed a run in
# which nothing was wrong. A census calibrated on one environment is
# exactly the hollow instrument this item was filed about, one level up.
#
# So the bound is per reason and comes from a measurement rather than
# from a single global guess: a reason may account for what it was
# measured at, plus `MAX_PER_REASON` of headroom. Ordinary growth in a
# family passes; a whole file adopting the reason does not. `0` means
# "never seen more than a handful", which is the original behaviour.
KNOWN_SKIP_REASONS = {
    # `UX-4463`: a shell's forks under the built hook; bash and dash are on every CI runner.
    "the shell this case needs is not on PATH": ("the real-shell arm of a shell's own forks", 1),
    "the shell this case needs is static here, so no hook is in it": ("the same arm, on a static busybox", 1),
    # `UX-3744`: an overlay or tmpfs work directory has no row in `/proc/diskstats`.
    "the temporary directory is on no disk of this host's own": ("the planted writer read back from a real disk", 1),
    # `UX-3620`: the real arm of the reuse guard; `bst-tests` runs it (`bst_job`).
    "needs bst, bubblewrap and busybox": ("one real build answered from its cache, against a full one", 1),
    # `UX-2212`: the table read against a real pip BuildStream; the `bst-patch` CI job runs the same check on 2.8.0 and the pin.
    "no pip BuildStream is installed here; the bst-patch CI job reads the table on 2.8.0 and the pin": (
        "the real-source arm of the bst-patch table guard",
        1,
    ),
    # `UX-1252`: two clauses of the all-clear guard each hold on one of its two pages.
    "`#cache` reads a zero hit share on macro_micro": (
        "the folded-answer clause reads a row only macro_micro's page answers",
        1,
    ),
    "only a served page draws the save-trace link": (
        "the rail-separator clause reads a link only the served two-plane page draws",
        1,
    ),
    # `UX-1256`: a fixture whose dominant wait is resource wait reads a Plane 2-conditioned
    # step, which its own guard holds; 0 on the committed fixtures.
    "resource wait is conditioned on Plane 2; test_plane2_conditioned_capacity_advice holds it": (
        "the plain hint is not the step when the advice is conditioned on Plane 2",
        0,
    ),
    "not a dev environment by its own account (BGA_EXPECT_DEV is unset)": (
        "the dev-extras canary, which only asserts where the environment "
        "claims to be a dev environment (CI sets BGA_EXPECT_DEV)",
        0,
    ),
    # Round 43 gave this reason a second file and twelve more skips.
    # `UX-312`'s first clause loads the emitted trace with Perfetto's
    # own reader instead of this repository's decoder, which is the
    # only way to check that `bga` and Perfetto agree about the wire
    # format - and the binary is deliberately neither vendored (11 MB,
    # in a repository that declines a protobuf dependency) nor fetched
    # by the suite (a guard that reaches the network fails for reasons
    # unrelated to the code). Measured on this container: 12 from
    # `test_the_real_reader_agrees.py`, 1 from the handoff guard.
    # Re-measured 2026-08-29: 14. 13 -> 14.
    # Round 70 added `UX-434`'s two real-reader clauses, which first
    # coined a second wording for this same absence and so skipped
    # undeclared - failing the census on all four interpreters in CI
    # while every test passed. They ask `tests/trace_processor.py` now.
    # Re-measured 2026-08-31 (the three files that use the gate,
    # `-rs`): 16. 14 -> 16.
    # `UX-930`: the toolchain-parameter guard clones its sysroot off
    # this host's own gcc, so in a clone with no compiler installed
    # there is nothing to read. 0 on this container and on
    # `ubuntu-latest`, both of which have one; the wording is a module
    # constant in that file so this census can read it without running.
    # `UX-3010`: a program whose own `memcpy` is an indirect function; musl has none.
    "this toolchain has no IFUNC": ("a libc without indirect functions cannot build a program that owns one", 0),
    # `UX-1116`: the sanitizer run needs libasan next to the C compiler.
    # 0 here and on `ubuntu-latest`, whose gcc ships it.
    "no sanitizer runtime (libasan) for the C compiler": (
        "a compiler without libasan cannot build the hook under ASan",
        0,
    ),
    # `UX-1434`: an existing destination's xattrs (ACLs among them) survive the move; a filesystem
    # with no `user.*` xattrs cannot hold the stand-in. 0 here and on `ubuntu-latest` (ext4).
    "no user xattrs on this filesystem": ("a filesystem without user xattrs cannot carry the stand-in ACL", 0),
    "no host toolchain to clone a sysroot off": ("a host with no gcc cannot answer where a file class came from", 0),
    # `UX-925`: the pin's own mutations need something of this host
    # to stage *over* the pin, and the closure to stage it into.
    # All three read 0 here and on `ubuntu-latest`, which have a
    # gcc and a staged tree; a runner with neither skips 3.
    "the toolchain closure isn't staged": ("the closure is fetched by the stager, not committed", 0),
    "no host gcc to stage over the pin": ("the shim mutation needs a second driver to put over it", 0),
    "this host resolves no cc1plus to stage over the pin": ("the helper mutation needs a host cc1plus to read back", 0),
    "trace_processor_shell is not installed": ("Perfetto's shell is an optional local tool, not a dependency", 16),
    # UX-1009: staging the pinned buildbox closure downloads ~70 MiB
    # from cache.nixos.org, which the suite does not do by default.
    # 1 here (opt-in via BGA_TEST_NIX_NETWORK=1) and on any runner that
    # does not set it.
    "downloads the pinned buildbox closure from cache.nixos.org - set BGA_TEST_NIX_NETWORK=1": (
        "a network fetch is not something this suite does by default",
        1,
    ),
    # `UX-637`: the reachability clause refuses to answer from a
    # history that stops at a boundary. Measured on this session's own
    # checkout, which was shallow until `git fetch --unshallow`: 1.
    # 0 on CI, which sets `fetch-depth: 0` - held by a clause of its
    # own, so this cannot go quiet there.
    "this checkout is shallow, so its history stops at a boundary and reachability here is not the tree's answer": (
        "a shallow clone's history is truncated, not wrong - so the clause declines rather than concluding",
        1,
    ),
    # `UX-597`'s four release-tag clauses read `git tag --list v*`. A
    # clone made without tags has none, so they gate rather than pass
    # vacuously. Measured on a `--no-tags` clone of this tree: 4 - the
    # four clauses that call `_require_tags`; the CI-asks-for-tags and
    # non-vacuity clauses still run there, which is what keeps a
    # tagless checkout from going quiet altogether. 0 wherever the tags
    # are present, which is CI (`fetch-tags: true`) and any full clone.
    "this checkout carries no release tag, so there is nothing to read; "
    "CI fetches them (the clause below holds that)": (
        "release tags are refs, not tree content - a clone can lack them",
        4,
    ),
    # UX-313 reads the committed dual-plane capture of `examples/06` to
    # show that every element leaves a record whose exit was never
    # observed - the fact that makes the reorder window the whole record
    # list. `UX-189` keeps that capture out of a clone, and CI runs
    # without it, so the three clauses that need it declare their
    # absence here rather than passing vacuously.
    # Round 50 (`UX-330`) added two, and the census is what found the
    # mistake behind them: the gzipped-raw-log clauses first called
    # that capture "committed" and invented their own skip reason, so
    # they skipped silently in CI and passed vacuously here, where the
    # capture happens to exist. 3 -> 5.
    "the example capture is not in this clone (UX-189)": (
        "the capture archive is deliberately not shipped; the clauses "
        "that read it say so rather than passing on an empty tree",
        5,
    ),
    "shellcheck is not installed (pip install shellcheck-py)": ("shellcheck is an optional local tool", 1),
    "node is not installed": ("the viewer guards need node; CI has it", 0),
    # UX-257's geometry guards. Declared so that "no browser here" is
    # a fact the census reports rather than a silence.
    "no chrome/chromium for the geometry guards (set BGA_CHROME)": (
        "UX-257 drives a real Chrome over CDP; where there is none, the "
        "geometric claims are unguarded and this says so",
        12,
    ),
    # UX-247's freshness guard reads `git log` for one document. A
    # shallow checkout has no commit that touched it, and "we could not
    # check" must not read as "checked and found nothing".
    "the clone has no history for this file (a shallow checkout)": (
        "UX-247 compares a document's own Verification Log date against "
        "when git last changed it; a depth-1 clone cannot answer that",
        0,
    ),
    # `UX-314` asks for port 8080 by name, because it is one of exactly
    # two plain-http origins ui.perfetto.dev's CSP will fetch from. A
    # developer machine often has something there already, and the
    # guard binds the port to find out rather than trusting an
    # exception `bga view` handles for itself.
    "port 8080 is in use on this machine": ("UX-314's friendly-port arm, where the port is already taken", 0),
    "jsonschema is not installed - `pip install -e '.[dev]'`": ("schema validation is a dev extra", 0),
    # UX-933: the same shape one round later. `zstandard` reads the
    # `zstd` NARs a store closure is made of (UX-927); it is in `dev`
    # and in `nix`, so this never fires where the extras are installed,
    # and the canary beside the clauses reds instead wherever
    # `BGA_EXPECT_DEV` says the extras are claimed.
    "zstandard is not installed - `pip install -e '.[dev]'`": ("reading a `zstd` NAR is a dev extra", 0),
    "buildstream is not installed": ("the bst-dependent guards run in the bst-* CI jobs", 0),
    "this host refuses an unprivileged user namespace (unshare -Urm)": (
        "UX-1926's two /proc-masked cells (4.3, 4.4.1) and UX-2551's four noexec-temp-dir cells mount in one",
        6,
    ),
    "no strace: what a program did to the host cannot be read": (
        "UX-2550's guard reads each shipped program's system calls; CI installs strace and fails without it",
        0,
    ),
    "unshare --time is refused on this host (no time namespace)": (
        "UX-2140's review t1: a real shared time namespace; a runner may refuse unshare --time",
        1,
    ),
    "a 16-page pipe: the user's pipe-user-pages-soft is spent": (
        "UX-2435's three proxy-refund cells and UX-2653's six wide-pool ones, counted, not measured on CI: the user's soft pages are spent",
        9,
    ),
    "placing a pid needs a writable ns_last_pid (root)": (
        "UX-2354's pid-reuse cell writes ns_last_pid; a lab_root cell, so make test deselects it (1 unfiltered)",
        1,
    ),
    "needs root": (
        "UX-2220's two pid-namespace keeper cases, UX-2233's setuid interpreter and UX-3774's pid 1; CI's runner is not root",
        4,
    ),
    "needs root, and a checkout another user can read": (
        "UX-3961's process limits count a user's own processes and hold back no root; CI's runner is not root",
        1,
    ),
    "no dash here": ("UX-3773's steps that lose a SIGINT need the shell that does; Ubuntu's /bin/sh is it", 0),
    "no setid exec changes an id here: no second group, a nosuid tmp, or no_new_privs": (
        "UX-2233's setuid and setgid interpreter cells; none on this container or where the user has a second group",
        0,
    ),
    "a second uid needs root and setpriv": (
        "UX-1826's three cases that write as uid 65534; CI's runner is not root",
        3,
    ),
    "chown to a second uid needs root": (
        "UX-1826's status-file ownership case chowns to uid 65534; CI's runner is not root",
        1,
    ),
    "only root may write a 0444 file; elsewhere the dump refuses it as the old write did": (
        "UX-1826's 0444 mode case; CI's runner is not root",
        1,
    ),
    "no private mount namespace here (neither unshare -m nor unshare -r -m, with a tmpfs over /proc)": (
        "brk402's no-/proc case of UX-1797; none where `unshare -r -m` works, as on CI's runner",
        0,
    ),
    "the preflight's live bst show needs bst, bwrap and buildstream-plugins": (
        "UX-1930's live arm; it runs where bst, bwrap and buildstream-plugins are all present",
        1,
    ),
    # UX-213's real-capture arm. These three were undeclared until the
    # census asked: they are legitimate - a guard that also runs against
    # a real capture skips that arm where the capture is absent, and its
    # committed-fixture arm still runs - but nothing had ever named
    # them, which is precisely what the census is for.
    "no real capture here": ("UX-213's second arm, where examples/06's capture is absent", 19),
    # Round 43's four trace guards adopted this string. Their
    # *properties* are checked on committed fixtures that a clone has;
    # what skips here is the arithmetic only `examples/06`'s gitignored
    # capture can produce. Measured with that directory moved aside:
    # 3 from the annotations guard, 3 from the counter guard, 1 each
    # from the flows and identity guards - plus `UX-213`'s own arm.
    #
    # **8 -> 15**, re-measured 2026-08-29. Seven files carry the string
    # as a `skipif` now rather than round 43's four - the pairing-pass,
    # arrows, why-page, counter, capture-layout, slice and
    # trace-identity guards - and the declaration stayed at what round
    # 43 measured. It was inside its bound the whole time on
    # `MAX_PER_REASON` of headroom rather than on its own count, which
    # is the census going quiet by degrees instead of at once. Round 61
    # found it the hard way: `UX-381`'s guard took the reason to 17
    # against a bound of 16 and reddened CI, and the number that was
    # actually stale was this one.
    #
    # Measured by running the suite in a worktree that has no `.bga`
    # (`git worktree add --detach`) rather than by moving the real
    # capture aside - a timeout during that move once left the
    # directory renamed. **The count is the hook's own tally, not a
    # `-rs` replay**: `pytest_runtest_logreport` counts `setup`-phase
    # skips only, so a `pytest.skip()` in a test body is invisible to
    # the census while `-rs` lists it, and two of these seven files
    # have one. Reading a census off `-rs` gives a different number in
    # both directions.
    "no real capture in this tree": ("UX-213's second arm, where examples/06's capture is absent", 15),
    "the examples/06 capture is not here": ("UX-213's second arm, where examples/06's capture is absent", 10),
    # `UX-572`: the same absence, with the path in it. "in this tree"
    # named no tree, and the tree it meant was a linked worktree, which
    # never has an ignored capture. Measured at 3 in a tree without it
    # (`-rs`, the file's three real-capture clauses).
    "no real capture at examples/06-macro-micro-optimization/"
    ".bga/runs/20260821T170127Z, in this tree or the checkout "
    "it was linked from": ("UX-213's second arm, saying which path was missing", 3),
    # The seven CI's `test` job produces and a dev container does not.
    # Every one of them is "the tool is not installed on this runner",
    # and every one of them has a job that *does* install it: the
    # `bst-smoke`, `bst-tests`, `bst-examples` and `installed-capture`
    # jobs exist so these arms run somewhere. Counts measured on the
    # `test (3.11)` job of PR #137.
    "bst not found on PATH": ("the bst-dependent arm; the bst-* CI jobs install it and run it", 2),
    # `UX-1356`'s real junctioned build: 12 -> 13; `UX-2186`'s real raw-log extract: 13 -> 14.
    "bst not found on PATH - see docs/spec/ingestion-pipeline.md": (
        "the bst-dependent arm; the bst-* CI jobs install it and run it",
        14,
    ),
    "bst and/or buildstream-plugins not available - see docs/spec/ingestion-pipeline.md": (
        "the bst-dependent arm; the bst-* CI jobs install it and run it",
        1,
    ),
    "bst/bwrap/bga not all found on PATH - see docs/spec/ingestion-pipeline.md": (
        "the full-capture arm; `installed-capture` is where it runs",
        2,
    ),
    "bst/bwrap/busybox not all found on PATH - see docs/spec/ingestion-pipeline.md": (
        "`UX-465`'s generated-project arm; busybox is the static shell the "
        "generated project stages, as examples/stage_runtimes.sh does",
        2,
    ),
    # `UX-1205`'s captured workload is the seventh; `bst-tests` runs it.
    "bst/bwrap/cc not all found on PATH - see docs/spec/ingestion-pipeline.md": (
        "the full-capture arm; `installed-capture` is where it runs",
        7,
    ),
    "bwrap not on PATH": ("the sandbox arm; the bst-* CI jobs provide bwrap and run it", 5),
    "this host has no bwrap that runs": (
        "UX-1721's FIFO reading inside a sandbox, and UX-3201's mount; a host with bwrap runs it",
        3,
    ),
    "bwrap/cc not both on PATH": ("the sandbox arm; the bst-* CI jobs provide bwrap and run it", 8),
    # `UX-405`'s shim guard reaches `install_bwrap_shim`, which writes a
    # shim that *falls back* to the real `bwrap` and refuses when there
    # is none, before it reaches anything it is about. It declared a C
    # compiler and not a sandbox, so it passed on a dev container and
    # failed on every `test (3.x)` runner - `UX-213`'s class, found by
    # CI rather than by this census, because the census only sees a
    # skip that happens. Measured on `test (3.11)` of PR #181: 1.
    "no bwrap for the capture's shim to fall back to": (
        "the sandbox arm; the bst-* CI jobs provide bwrap and run it",
        1,
    ),
    # `UX-402`'s journey walks the documented commands over a copy of
    # `examples/06`, so it needs all three: a `bst` to build with, a
    # `bwrap` to build in, and the staged toolchain
    # `generate_sources.py` writes and `UX-189` keeps out of a clone.
    # The `test` job has none of them and the whole file skips, so this
    # number is the file's clause count and moves when the file grows.
    # PR #181's `test (3.11)`: 14. Round 80: **23** - `UX-536` and
    # `UX-538` each added a clause and the 8 of headroom absorbed the
    # first fourteen, so the number that finally reddened CI was one
    # over the cap rather than one over the count.
    #
    # Invisible to any developer machine that has `bst` (this one does:
    # the file runs, 23 passed in 103s, and skips nothing), which is
    # fixing guide 7's class - a claim only CI can falsify.
    # `UX-524` put one CI job's `make test` under `--cov-context=test`,
    # and the workflow states its price: +20% wall clock. The 1500-
    # element bound then reads the tracer - 10.30s against 10.0 on CI
    # 3.12, ~8.6s uninstrumented. One clause, and only where a tracer
    # is attached, so it fires on no developer machine and on exactly
    # one of CI's five jobs.
    "the duration is a tracer's and not this pipeline's; UX-524's "
    "coverage job runs +20% and a bare bound would read the instrument": (
        "the 1500-element timing bound; it runs wherever no tracer is "
        "attached, which is every job but the coverage one",
        1,
    ),
    "the journey needs bst, bwrap and example 06's staged toolchain "
    "(files/toolchain, written by generate_sources.py)": (
        "UX-402's whole-journey arm; it runs where bst, bwrap and the staged toolchain are all present",
        24,
    ),
    # `UX-449`. Everything below was **found by the static scan in
    # `tests/skip_reasons.py`**, not by a run: eighteen reasons written
    # into the suite that this dictionary had never heard of, on a tree
    # where every session was green.
    #
    # They were invisible for two independent reasons, and the counts
    # here say which. Sixteen of the eighteen are raised by
    # `pytest.skip()` in a **test body**, and the hook above counts
    # `report.when == "setup"` - so the runtime census cannot see them
    # at all, on any machine, ever. Measured directly, on a two-test
    # probe where both tests skipped:
    #
    #     CENSUS SAW: {'a setup-phase reason': 1}
    #
    # The other two ride a `skipif` marker over a tool this machine
    # happens to have, which is the blind spot `UX-449` was filed for.
    #
    # All of them were filed at 0 because none fired in `make test`
    # here or in round 70's CI (144 skips, every one declared). A count
    # that turns out to be wrong is the census doing its job, and is a
    # measurement to correct rather than a reason not to declare - the
    # staged-toolchain row below is the first one corrected.
    "bst or a staged runtime is missing": ("the capture chain needs both, and reports which is absent", 0),
    "examples/01 is not staged - run examples/stage_runtimes.sh": (
        "example 01's runtime is generated, not committed (`UX-189`)",
        0,
    ),
    # `UX-925`: 20 with the closure unstaged - 14 from
    # `test_the_toolchain_axis_is_pinned.py`, 3 each from
    # `test_the_sysroot_declares_both_axes.py` and
    # `test_the_staged_make_is_the_pinned_one.py`. The baseline is per
    # environment and the author's tree is the one that reads 0, because
    # staging the closure is how the row gets worked at all. The runner
    # that witnesses them is `bst-tests`' last step (`ci.yml:1182`), the
    # whole suite after `stage_cpp_toolchain.sh` - skipped while that
    # job's earlier `bst` step is red, which `UX-939` clears.
    "examples/05-cmake-cpp-toolchain's toolchain isn't staged - run stage_cpp_toolchain.sh first": (
        "example 05's toolchain is generated, not committed",
        20,
    ),
    "examples/06 is not staged - run examples/stage_cpp_toolchain.sh": (
        "example 06's toolchain is generated, not committed",
        0,
    ),
    "golden has no Plane 2 sibling to lose": ("a fixture-shape gate: the clause needs a run with both planes", 0),
    # `UX-1450`: the signal guard runs the wrapper under dash and bash; both are on every CI image.
    "the pinned musl is x86_64's": ("UX-2045's programs linked against musl; CI is x86_64", 5),
    "needs root, and a pipe that takes RWF_NOWAIT (Linux 6.5)": ("UX-1933's line under another uid; CI is no root", 2),
    "the ptrace fault walk reads x86_64 registers": ("UX-1512's walk of the token helper; CI is x86_64", 171),
    "this shell is not installed on the host": ("dash and bash each run the wrapper; a host may lack one", 0),
    # `UX-1456`: the host's make is the jobserver the wrappers must honour; every CI image has it.
    "GNU make is not installed on the host": ("make is the reference jobserver, not a dependency", 0),
    # `UX-1487` review 4: real LLVMgold's backend threads, counted with strace over a ThinLTO link by host gold
    # (`UX-1480`: the pinned gold cannot load the host's plugin); of CI's images 24.04 alone has `ld.gold`.
    "no clang, strace, ld.gold or matching LLVMgold.so on the host": ("LLVMgold's jobs= needs a real link", 0),
    # `UX-1487` Codex 4: gold 2.42 reads a \ in an @file as 2.44 does not; of CI's images 24.04 alone has a host `ld.gold`.
    "no host ld.gold apart from the pinned one": ("the second gold grammar needs a second gold", 0),
    # `UX-1487` review 4: the host ninja is one of the two real ninjas the argv grammar is read against.
    "no ninja on the host PATH": ("ninja 1.11 from the host beside the pinned 1.13", 0),
    # `UX-2272`: the payload guard runs the host gcc and cmake through the payload; 0 here and on `ubuntu-latest`.
    "no host gcc to run the payload under": ("the payload's cases compile through the host gcc's -B", 0),
    "no host cmake to identify a compiler through the payload": ("cmake's identification needs a host cmake", 0),
    "this compiler cannot build and run an -fsanitize=address program": (
        "`UX-2272`: the payload's overflow guard needs ASan",
        0,
    ),
    # `UX-2271`: the held-t_cap case needs a real_cpus below t_cap, so two usable CPUs.
    "one usable CPU: no real_cpus below the held t_cap": ("a one-CPU runner has no real_cpus below the held t_cap", 0),
    # `UX-2283`: the run-queue cells pin a process beside four spinners to two CPUs.
    "fewer than two usable CPUs: no spinner has a second CPU to leave": ("a one-CPU runner cannot contend for two", 0),
    # `UX-2274`: the generated project is compiled and built by the host's gcc and make.
    "needs host gcc and make": ("`UX-2274`: the generated project is built by the host gcc and make", 0),
    # `UX-2275`: the lab guard builds the payload and planted tools with the host gcc; clang and ld.lld for the DTLTO arm.
    "no host gcc to build the payload and the planted tools": ("the lab's real runs compile the payload", 0),
    "no host gcc": ("the lab's planted affinity tools are compiled by the host gcc", 0),
    "the three affinity points c0, c0/2, 3c0/4 need four real CPUs to differ": ("C5a's points on real runs", 0),
    "no host clang and ld.lld": ("the lab's DTLTO arm links through the host clang and ld.lld", 0),
    # `UX-2275` v4.6: a run's cgroup needs a delegated cgroup2 with cgroup.kill; under BGA_EXPECT_DEV it fails, not skips.
    "no delegated cgroup2 with cgroup.kill here": ("the lab's cgroup cells, 65 as uid 65534 here; CI joins bga-ci", 65),
    # `UX-2275` v4.7: the root-only cells carry `lab_root`; `make test` deselects them, CI runs them in their own step.
    "not root: acct cells": (
        "the lab's root-only and acct cells (setpriv, unshare, the v1 freezer, acct), 22 as uid 65534 unfiltered",
        22,
    ),
    "the pinned make did not stage in time": ("the DTLTO arm's pinned make is fetched", 0),
    "the pinned make could not be staged here": ("the DTLTO arm's pinned make is fetched", 0),
    # `UX-2277`: a root host whose kernel lacks BSD process accounting (or refuses a tmpfs mount) skips the acct cells.
    "acct(2) unavailable here: the probe's reason is on stderr": ("the cost table's real-kernel cases", 0),
    # `UX-1512` review 3: strace holds bash between a row's two writes; a host without it skips dash and bash.
    "strace holds the shell between its row's writes": ("the glue needs a pause no shell builtin gives", 2),
    # `UX-1451`, `UX-1523`: real pid namespaces; GitHub's ubuntu runners refuse unshare -p (11 skips on #365, e441d37b4;
    # `UX-1613`'s namespace case is the 12th and `UX-1747`'s pid 1 the 13th, counted, not measured on CI).
    "unshare cannot make a pid namespace on this host": ("every sandbox is --unshare-pid; a host may forbid one", 19),
    # `UX-1560`: /proc unmounted in a mount namespace; the runners that refuse unshare -p refuse this too.
    "unshare cannot unmount /proc on this host": ("a make with no /dev/fd needs a host that can unmount it", 14),
    # `UX-1788`: 8 no-syscall cases, an exec beside a slowed install and a refused install (3 builds each), 2
    # kcmp-trapped installers, the seeded walk (2 builds); `UX-1740`: 2 builds of an inert preload's `_exit`.
    "seccomp cannot install a filter on this host": ("UX-1550: the errno guard needs a seccomp filter", 22),
    # `UX-1788` the breaker on f6b0dc76: an installer held in kcmp (2 builds), the seeded walk's pid-only build.
    "kcmp does not answer on this host": ("an installer is held in kcmp only where kcmp runs", 3),
    # `UX-1534` breaker 2: a real `unshare --time`; a non-root CI runner is refused it (2 params, not measured on CI).
    "this host cannot make a time namespace (CAP_SYS_ADMIN)": ("the wrapper's clock test needs a time namespace", 2),
    # `UX-1581`: a hidepid=2 proc mounted in a mount namespace; a non-root CI runner is refused it (4 params).
    "needs root, unshare -m, setpriv, nsenter and a hidepid proc mount": ("the hidepid kernel case mounts proc", 4),
    # `UX-1821`, `UX-1822`: ns_last_pid forces a pid and a mount namespace shows a foreign /proc; a non-root CI runner
    # is refused both, and a forced pid another process took first is the race's skip (0 measured here).
    "a forced pid and a foreign /proc need root, unshare and nsenter": (
        "a reused pid and a foreign /proc are real kernel states",
        0,
    ),
    "another process took the forced pid": ("the forced pid is a race with every other fork on the host", 0),
    # `UX-3081`: a real FUSE mount, whose server is killed; the stand-in cells beside it run everywhere.
    "no fusermount3, or no /dev/fuse this user may open": ("a killed server's mount is a real kernel state", 2),
    "jq not found on PATH": ("the docs' own examples pipe through jq; it is not a dependency", 0),
    # `UX-1521`: the guard builds with -z pack-relative-relocs; 0 where the linker lacks it or emits no DT_RELR need.
    "the toolchain cannot link -z pack-relative-relocs": ("the DT_RELR floor guard needs a linker with the flag", 0),
    "the linker emits no GLIBC_ABI_DT_RELR need": (
        "the DT_RELR floor guard needs glibc 2.36+ headers on the build host",
        0,
    ),
    "no libc.a to link a static program with": (
        "UX-4320: a program that loads no hook, with the C library's own archive",
        0,
    ),
    "no C compiler on PATH": ("the LD_PRELOAD hook and the spine's fixtures are compiled here", 0),
    # `UX-1856`: the gated escape cell's 4.3 is the host's: the 4.3 pin's glibc 2.34 refuses a hook built on 2.38.
    "the host's make is not 4.3": ("CI's runner carries make 4.4.1 as /usr/bin/make", 1),
    "no objdump on PATH": ("UX-1521: the independent reader of the hook's symbol versions is binutils", 0),
    "no clang on PATH": ("UX-1374: the hook and spine built with a compiler that is not gcc", 0),
    "no glibc on this host": ("UX-2018: the neutral preloads are built against glibc's headers", 0),
    "this architecture's glibc has one realpath": ("UX-2018: aarch64 has no realpath@GLIBC_2.2.5 to refuse", 0),
    "no PATH": (
        "the doctor's remedy text is about resolving a command, so an "
        "environment with no PATH at all has nothing to assert",
        0,
    ),
    "no block declares a join destination": ("a payload-shape gate over the committed fixtures", 0),
    "no bulk tree in this checkout - examples/README.md says how to make one": (
        "`UX-462`'s clause needs the generated tree the guide tells a "
        "reader to make; the root `.gitignore` keeps it out of a clone",
        0,
    ),
    "no busybox on PATH to exercise a static binary with": (
        "the static-binary blind spot needs a real static binary",
        0,
    ),
    "no snapshot store in this checkout": ("a store is written by a capture and `UX-189` keeps it out of a clone", 0),
    # `UX-514`'s two arms. Exactly one fires: the pair reads
    # `capture-ref-policy:` out of the workflow and each clause skips
    # when the *other* policy is declared. Both are `pytest.skip()` in
    # a test body, which the census hook cannot see (it counts
    # `setup`-phase skips), so both are measured at 0 - `-rs` shows one.
    "the workflow declares `advanced`": ("the pinned-policy arm, skipped where the workflow says `advanced`", 0),
    "the workflow declares `pinned`": ("the advanced-policy arm, skipped where the workflow says `pinned`", 0),
    "this fixture's evidence carries no structured value": ("a payload-shape gate over the committed fixtures", 0),
    "this fixture's findings name no elements": ("a payload-shape gate over the committed fixtures", 0),
    "this host exposes no /proc/meminfo": ("the host sampler reads Linux's own files", 0),
    "this host has no /proc/stat": ("the host sampler reads Linux's own files", 0),
    "this run published no joint-saving signal": ("a payload-shape gate over the committed fixtures", 0),
    "this run rendered no anchored section": ("a geometry gate: the page has to have drawn one first", 0),
    "this run rendered no rail": ("a geometry gate: the page has to have drawn one first", 0),
    "tomllib is 3.11+; CI's packaging job covers this everywhere": (
        "the one reason here that names its own coverage elsewhere",
        0,
    ),
    # `UX-1649`: the check-point walk reads `sys.monitoring`; counted as the 3.11 cell's cases.
    "sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk": (
        "the check-point walk on the 3.11 floor, which has no sys.monitoring",
        115,
    ),
    # `UX-588`: the PEP 604 clause retiring itself; taken since `UX-1348`'s
    # 3.12 floor, a body skip, so the census reads 0.
    "the floor has moved to 3.10; PEP 604 is allowed": ("the floor guard's own retirement, taken at >=3.10", 0),
    # `UX-764`: the commit-body cap's population is `origin/main..HEAD`,
    # the same one CI reads (`ci.yml:642`). A checkout without that
    # remote-tracking ref (CI's own `test` job among them - it never
    # fetches `origin/main`) cannot read the range, and "could not read
    # it" must not report as "read it and found nothing".
    "origin/main does not resolve in this checkout": (
        "the commit-body population reads `origin/main..HEAD`; a checkout without that ref cannot answer",
        0,
    ),
    # `UX-1151`, `UX-1144`: one parametrised page each; a page without the
    # section or concept is not the page the guard reads.
    "this page carries no Plane 2 report": ("the UX-1151 guard on a page with no Plane 2 report", 1),
    "this page draws fewer than two concurrencies": (
        "the UX-1151 concurrency-name guard on a one-concurrency page",
        1,
    ),
    "this page has no binary_cost section": ("the UX-1151 binary_cost guards on a page without the section", 2),
    "only the two-plane page carries every concept": (
        "the UX-1144 concept census, read on the two-plane page only",
        2,
    ),
    "the review page's #bottleneck carries a table past ten rows under its fold": (
        "the UX-1162 folded-strip clause, read on the two-plane page only",
        2,
    ),
    # `UX-1927`: the fork-count cells read `strace`; 6 on a machine with none.
    "no working strace: the fork count cannot be read": (
        "the fork-count cells of the blank-set guard, on a machine with no ptrace",
        6,
    ),
    # `UX-2012`: the no-/proc cells run under `unshare -m`, else `unshare -r -m`; 148 where neither works, 0 on CI's runner.
    "no private mount namespace for the descriptor guard's no-/proc cells (unshare -m, a tmpfs over /proc)": (
        "the no-/proc cells of the descriptor guard, where no mount namespace can be made",
        0,
    ),
}

# One file going quiet is what this exists to catch, and it is also the
# headroom each measured reason gets. The suite's own baseline is a
# handful per reason; a reason that suddenly accounts for a file more
# than it was measured at is a module-level marker that silenced one.
MAX_PER_REASON = 8

# `UX-1953`: a namespace the host refused. A body skip for one is read under BGA_EXPECT_DEV, where 0 are allowed
# (a non-root uid that can make a user namespace skipped none in a body).
NAMESPACE_SKIP_REASONS = frozenset(
    {
        "this host refuses an unprivileged user namespace (unshare -Urm)",
        "this host cannot make a time namespace (CAP_SYS_ADMIN)",
        "unshare --time is refused on this host (no time namespace)",
        "unshare cannot make a pid namespace on this host",
        "unshare cannot unmount /proc on this host",
        "no private mount namespace here (neither unshare -m nor unshare -r -m, with a tmpfs over /proc)",
        "no private mount namespace for the descriptor guard's no-/proc cells (unshare -m, a tmpfs over /proc)",
    }
)

# `UX-2412`: the census reasons `bst-tests` satisfies; a pull request runs what carries one (`bst_job`), a push the suite.
BST_JOB_REASONS = frozenset(
    {
        "buildstream is not installed",
        "no busybox on PATH to exercise a static binary with",
        "needs bst, bubblewrap and busybox",
        "bst not found on PATH",
        "bst not found on PATH - see docs/spec/ingestion-pipeline.md",
        "bst and/or buildstream-plugins not available - see docs/spec/ingestion-pipeline.md",
        "bst/bwrap/bga not all found on PATH - see docs/spec/ingestion-pipeline.md",
        "bst/bwrap/busybox not all found on PATH - see docs/spec/ingestion-pipeline.md",
        "bst/bwrap/cc not all found on PATH - see docs/spec/ingestion-pipeline.md",
        "bst or a staged runtime is missing",
        "bwrap not on PATH",
        "bwrap/cc not both on PATH",
        "this host has no bwrap that runs",
        "no bwrap for the capture's shim to fall back to",
        "the preflight's live bst show needs bst, bwrap and buildstream-plugins",
        "the journey needs bst, bwrap and example 06's staged toolchain (files/toolchain, written by generate_sources.py)",
        "examples/01 is not staged - run examples/stage_runtimes.sh",
        "examples/05-cmake-cpp-toolchain's toolchain isn't staged - run stage_cpp_toolchain.sh first",
        "examples/06 is not staged - run examples/stage_cpp_toolchain.sh",
        "the toolchain closure isn't staged",
        # No bst: `ubuntu-latest` has no gold, and `bst-tests` on 24.04 has.
        "no host ld.gold apart from the pinned one",
        "no clang, strace, ld.gold or matching LLVMgold.so on the host",
    }
)

# A census reason naming bst, bwrap, buildstream or a staged tree that `bst-tests` cannot satisfy, with why.
BST_JOB_EXCLUDED = {
    "no pip BuildStream is installed here; the bst-patch CI job reads the table on 2.8.0 and the pin": (
        "the `bst-patch` job reads the table on 2.8.0 and the pin; `bst-tests` installs one version"
    ),
    "the pinned make could not be staged here": "the lab's dtlto arms stage the pinned make themselves, in no `bst-tests` step",
}

# UX-2275 pass 10: a `-m lab_root` run is root by construction; it may skip only the two v1-freezer cells.
LAB_ROOT_SKIPS = {"not root: acct cells": 2}


def lab_root_complaints(census, allowed=None):
    """A `-m lab_root` run's skips past LAB_ROOT_SKIPS: a root step that skipped its cells measured nothing."""
    allowed = LAB_ROOT_SKIPS if allowed is None else allowed
    return [
        f"{count} lab_root cell(s) skipped for {reason!r}, {allowed.get(reason, 0)} allowed: the root step ran nothing"
        for reason, count in sorted(census.items())
        if count > allowed.get(reason, 0)
    ]


_SKIPS = collections.Counter()
_BODY_SKIPS = collections.Counter()  # a pytest.skip inside a test body: call phase, invisible to the setup census


def _skip_reason(report):
    """The reason a skipped setup or call report carries, or `None` when it is no skip (an xfail reports skipped)."""
    if (
        report.when not in ("setup", "call")
        or not report.skipped
        or (report.when == "call" and hasattr(report, "wasxfail"))
    ):
        return None
    reason = ""
    if isinstance(report.longrepr, tuple) and len(report.longrepr) == 3:
        reason = report.longrepr[2]
    return reason.replace("Skipped: ", "").strip()


def tally(report, setup=None, body=None) -> None:
    # Read at call time, so a swapped `_SKIPS` or `_BODY_SKIPS` is the one counted.
    setup, body = _SKIPS if setup is None else setup, _BODY_SKIPS if body is None else body
    counter = {"setup": setup, "call": body}.get(report.when)
    reason = _skip_reason(report)
    if counter is not None and reason is not None:
        counter[reason] += 1


_UNLANED = []  # `UX-2412`: (nodeid, reason) of a skip `bst-tests` would satisfy, from a test in neither of its lanes


def bst_job_reason(reason) -> bool:
    """A census reason `bst-tests` satisfies, `pytest.importorskip("buildstream...")`'s generated one included."""
    return reason in BST_JOB_REASONS or (reason or "").startswith("could not import 'buildstream")


def tally_lane(report, unlaned=None) -> None:
    unlaned = _UNLANED if unlaned is None else unlaned
    reason = _skip_reason(report)
    if bst_job_reason(reason) and not {"bst", "bst_job"} & set(report.keywords):
        unlaned.append((report.nodeid, reason))


def pytest_runtest_logreport(report):
    tally(report)
    tally_lane(report)


def lane_complaints(unlaned):
    """A skip `bst-tests` would satisfy, raised by a test its pull-request lane does not select."""
    return [
        f"{nodeid} skipped for {reason!r}, a BST_JOB reason, and carries neither `bst` nor `bst_job`: "
        f"the pull request runs it nowhere with bst. Add `pytestmark = pytest.mark.bst_job` to it."
        for nodeid, reason in sorted(set(unlaned))
    ]


def skip_census():
    """What this run skipped, by reason."""
    return dict(_SKIPS)


def lab_root_census():
    """A `-m lab_root` run's skips, setup and body: a root step that skipped its cells measured nothing, env or not."""
    return dict(_SKIPS + _BODY_SKIPS)


def census_complaints(census, known=None, cap=MAX_PER_REASON):
    """What is wrong with a skip census, as a list of sentences.

    Split out from the hook so it can be tested directly - a session
    hook that is only exercised by the session it guards is the same
    kind of untested instrument this item is repairing.
    """
    known = KNOWN_SKIP_REASONS if known is None else known
    complaints = []
    for reason, count in sorted(census.items()):
        if reason not in known:
            complaints.append(
                f"{count} test(s) skipped for a reason this suite has never "
                f"declared: {reason!r}. Add it to KNOWN_SKIP_REASONS in "
                f"tests/conftest.py with what it means and what it was "
                f"measured at, or stop skipping."
            )
            continue
        # A declared reason carries the count it was measured at; the
        # bound is that plus one file's worth of headroom, so growth in
        # a family passes and a file adopting the reason does not.
        declared = known[reason]
        measured = declared[1] if isinstance(declared, tuple) else 0
        allowed = measured + cap
        if count > allowed:
            complaints.append(
                f"{count} tests skipped for one reason ({reason!r}) - more "
                f"than the {allowed} this suite allows it "
                f"({measured} measured + {cap} headroom). That is a whole "
                f"guard file going quiet, which is exactly what a green run "
                f"must not be able to hide."
            )
    return complaints


def namespace_complaints(body):
    """`UX-1953`: the setup census never sees a body skip, so a refused namespace's guards ran nowhere unsaid."""
    if not os.environ.get("BGA_EXPECT_DEV"):
        return []
    return [
        f"{count} test(s) skipped in their body for {reason!r}: BGA_EXPECT_DEV says this runner makes that "
        f"namespace, so what they guard ran nowhere (ci.yml's `test` job sets the sysctl)."
        for reason, count in sorted(body.items())
        if reason in NAMESPACE_SKIP_REASONS
    ]


def pytest_sessionfinish(session, exitstatus):
    """Fail the session on a bad census, whatever the test order was.

    In `pytest_sessionfinish` rather than in a test, because a test
    would have to run last to see the whole tally and nothing
    guarantees that.
    """
    # A filtered run (`-k`, a single file) has no business asserting a
    # whole-suite census; only a full run does.
    #
    # `config.args`, not `config.option.file_or_dir` - the latter does
    # not exist on pytest 9, so the first draft of this gate raised
    # inside the hook and the census never ran at all. It was written,
    # it looked right, and it measured nothing: the same hollow-guard
    # shape this whole item is repairing, found the only way such
    # things are found - by running it against a real absence and
    # checking the complaint actually appeared.
    if getattr(session.config, "_bga_cache_owner", False):  # UX-1349: only the claiming controller removes it
        import shutil

        import pages

        shutil.rmtree(pages.cache_root(), ignore_errors=True)
    if getattr(session.config.option, "keyword", None):
        return
    # UX-238: and neither does a *tier* run. `make test-small` filters
    # with `-m`, which `config.args` cannot see - so without this the
    # census would report on a third of the suite while claiming to
    # have looked at all of it, which is the shape UX-235 exists to
    # prevent rather than to reproduce.
    markexpr = getattr(session.config.option, "markexpr", "")
    if markexpr == "lab_root":  # UX-2275: CI's `Lab root cells` step, whatever files it names
        complaints = lab_root_complaints(lab_root_census())
    else:
        whole = [str(a).rstrip("/") for a in getattr(session.config, "args", [])] == ["tests"]
        if markexpr not in ("", "not lab_root") or not whole:  # UX-2275: make test's own filter
            return
        complaints = census_complaints(skip_census()) + namespace_complaints(_BODY_SKIPS) + lane_complaints(_UNLANED)
    if not complaints:
        return
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    if reporter is not None:
        reporter.write_sep("=", "skip census", red=True)
        for complaint in complaints:
            reporter.write_line(complaint)
    session.exitstatus = 1
