"""UX-2550: every program bga ships, run on a stranger's host: it writes in its own directory alone, runs nothing from
the temp dir, leaves nothing there, and asks the host for no path it did not declare (`tests/host_watch.py`)."""

import dataclasses
import os
import pathlib
import re
import shutil
import subprocess
import sys

import host_watch
import installed_command_sweep as sweep
import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True, scope="module")
def _strace():
    if shutil.which("strace") is None:
        assert not os.environ.get("BGA_EXPECT_DEV"), "CI's test jobs install strace"
        pytest.skip("no strace: what a program did to the host cannot be read")


#: BuildStream as a script meets it: the version, and a write into whichever cache and data it was handed.
BST = """#!/bin/sh
case "$*" in *--version*) echo 2.8.2; exit 0 ;; esac
for dir in "${XDG_CACHE_HOME:-$HOME/.cache}" "${XDG_DATA_HOME:-$HOME/.local/share}"; do
    mkdir -p "$dir/buildstream" && echo built >> "$dir/buildstream/built"
done
echo built >> "$SEEN"
"""
#: `bga` as an experiment calls it: the build it wraps, then the report where the experiment reads it.
BGA = """#!/bin/sh
REPORT='{"process_count": 1, "process_outcomes": [1], "jobserver": true, "jobserver_pool": {"mode": "static"},
"jobserver_decisions": [{"decision": "joined"}]}'
last=
for arg in "$@"; do
    [ "$arg" != -- ] || { case "$last" in *.json) echo "$REPORT" > "$last" ;; esac; break; }
    last=$arg
done
case "$1" in
doctor) echo '{"checks": []}'; exit 0 ;;
snapshot) mkdir -p .bga/runs/20260101T000000Z; echo "$REPORT" > .bga/runs/20260101T000000Z/plane2.json ;;
esac
exec bst build
"""
CACHES = (".cache/buildstream", ".local/share/buildstream")


@dataclasses.dataclass(frozen=True)
class Run:
    """One argv, `{clone}`, `{out}` and `{run}` (its cwd) filled in; what it may do beyond the rules."""

    argv: tuple
    exits: tuple = (0,)
    builds: bool = False  # it starts builds: one at least must have been started
    writes: tuple = ()  # under the home, each the caller's own by its own word
    declared: tuple = ()
    runs: str = ""  # a pattern of what it may run from the temp dir
    env: tuple = ()


PY = sys.executable
FIXTURES = ROOT / "tests/fixtures"
RUN, PLANE2 = str(FIXTURES / "macro_micro/run"), str(FIXTURES / "macro_micro/plane2.json")
LOG = str(FIXTURES / "with_timeline/build.log")
ARMS = "examples/11-serial-giant/graviton_arms.sh"
#: Each mode the script's own usage line names, so a mode added there is run here.
MODES = re.search(r"usage: \$0 ([\w|]+)", (ROOT / ARMS).read_text())[1].split("|")  # type: ignore[index]
#: `owner_reading` with its verdicts on this host ignored and nothing staged; every check still runs, as do the legs.
OWNER = """
import dataclasses, sys
sys.path.insert(0, '{clone}')
from tools import owner_reading as o
checks, stage = o.prerequisites, o.stage
o.prerequisites = lambda: [dict(c, ok=True) for c in checks()]
o.stage = lambda log, staged: dict(ok=True, detail='not staged')
FEW = "import sys; sys.path[:0] = ['tests', '.']; import subpool_measure; subpool_measure.tokens(5)"
o.LEGS[:] = [dataclasses.replace(l, argv=[sys.executable, '-c', FEW]) if l.name == 'tokencost' else l for l in o.LEGS]
sys.exit(o.main(['--out', '{out}/reading.json', '--only', *sys.argv[1:]]))
"""


def _tool(name, *args, **kw):
    return Run((PY, f"{{clone}}/{name}", *args), **kw)


def _module(name, *args, **kw):
    return Run((PY, "-m", name, *args), **kw)


#: A reader: whatever it says of the fixture, it only reads.
READS = {"exits": (0, 1, 2)}
#: Tracked programs run here, one entry or more each.
PROGRAMS: dict = {
    ARMS: {mode: Run(("sh", f"{{clone}}/{ARMS}", mode), builds=True) for mode in MODES},
    "examples/20-forced-width/arms.sh": {"": Run(("sh", "{clone}/examples/20-forced-width/arms.sh"), builds=True)},
    "examples/11-serial-giant/calibrate_width.py": {
        "": _tool(
            "examples/11-serial-giant/calibrate_width.py", "{clone}/examples/11-serial-giant", "1", "2", builds=True
        )
    },
    "tools/host_preflight.py": {"": _module("tools.host_preflight", "{clone}/examples/11-serial-giant")},
    "tools/owner_reading.py": {
        "plan": _tool("tools/owner_reading.py", "--plan", "--out", "{out}/reading.json"),
        "tokencost": Run((PY, "-c", OWNER, "tokencost")),
        "calibrate": Run((PY, "-c", OWNER, "calibrate"), builds=True),
    },
    "examples/ci/bga-pilot.sh": {
        "capture": Run(
            ("bash", "{clone}/examples/ci/bga-pilot.sh", "capture", "--", "bst", "build", "x"),
            builds=True,
            writes=CACHES,  # the person's own build
            env=(("TMPDIR", "{out}"),),  # its three CI steps meet in $TMPDIR/bga-pilot, by its guide's word
        )
    },
    "examples/stage_runtimes.sh": {"": Run(("bash", "{clone}/examples/stage_runtimes.sh"))},
    "examples/stage_project3_remote.sh": {"": Run(("bash", "{clone}/examples/stage_project3_remote.sh", "--update"))},
    "examples/18-jobserver-leak/stage_applets.sh": {
        "": Run(("bash", "{clone}/examples/18-jobserver-leak/stage_applets.sh"))
    },
    **{
        f"examples/{name}": {"": _tool(f"examples/{name}")}
        for name in (
            "05-cmake-cpp-toolchain/generate_sources.py",
            "06-macro-micro-optimization/generate_sources.py",
            "09-fine-grained-siblings/generate_bulk.py",
        )
    },
    "examples/10-jobserver/check_pool_escapes.py": {
        "": _tool("examples/10-jobserver/check_pool_escapes.py", *[PLANE2] * 5, **READS)
    },
    "examples/11-serial-giant/check_jobserver_width.py": {
        "": _tool("examples/11-serial-giant/check_jobserver_width.py", *[PLANE2] * 4, **READS)
    },
    "examples/12-junctioned/check_jobserver_decision.py": {
        "": _tool("examples/12-junctioned/check_jobserver_decision.py", PLANE2, "x", **READS)
    },
    "examples/18-jobserver-leak/check_leak.py": {
        "": _tool("examples/18-jobserver-leak/check_leak.py", *["{out}/empty"] * 2, **READS)
    },
    "examples/19-recc-cache-only/check_recc.py": {
        "": _tool("examples/19-recc-cache-only/check_recc.py", "cold", LOG, **READS)
    },
    "examples/20-forced-width/census.py": {"": _tool("examples/20-forced-width/census.py", PLANE2, PLANE2, **READS)},
    "examples/20-forced-width/check_gate.py": {"": _tool("examples/20-forced-width/check_gate.py", "{out}", **READS)},
    "examples/check_shape_property.py": {"": _tool("examples/check_shape_property.py", **READS)},
    "tools/bga_cross_check.py": {"": _module("tools.bga_cross_check", RUN, PLANE2, **READS)},
    "tools/bga_gen_project.py": {
        "": _module("tools.bga_gen_project", "--from-topology", "chain", "--out", "{out}/p", **READS)
    },
    "tools/bga_release_notes.py": {"": _module("tools.bga_release_notes", "--from", "0", **READS)},
    "tools/bst_checkout_cost.py": {"": _module("tools.bst_checkout_cost", "summarize", LOG, **READS)},
    "tools/bst_log_to_chrome_trace.py": {"": _module("tools.bst_log_to_chrome_trace", LOG, "{out}/chrome.json")},
    "tools/bst_rebuild_set.py": {"": _module("tools.bst_rebuild_set", "--cut", "core.bst", f"{RUN}/graph.json")},
    "tools/bst_run_context.py": {"": _module("tools.bst_run_context", LOG, "{out}/context.json")},
    "tools/bst_show_to_graph.py": {
        "": _module("tools.bst_show_to_graph", "{run}", "x.bst", "{out}/graph.json", writes=CACHES)
    },
    "tools/chrome_trace_to_bga_trace.py": {
        "": _module("tools.chrome_trace_to_bga_trace", "{out}/empty", "{out}/t.json", **READS)
    },
    "tools/gen_synthetic_scale_run.py": {
        "": _module("tools.gen_synthetic_scale_run", "--layers", "2", "--width", "2", "{out}/s")
    },
    "tools/jobserver_arms.py": {"": _module("tools.jobserver_arms", PLANE2, PLANE2, **READS)},
    "tools/native_trace_to_chrome_trace.py": {
        "": _module("tools.native_trace_to_chrome_trace", "standalone", "{out}/empty", "{out}/n.json", **READS)
    },
    "tools/patched_arms.py": {"": _module("tools.patched_arms", "{out}", **READS)},
    "tools/patched_cpu.py": {"": _module("tools.patched_cpu", "read", "{out}", **READS)},
    "tools/recc_arms.py": {"": _module("tools.recc_arms", "{out}", **READS)},
    "tools/sysroot_manifest.py": {"": _module("tools.sysroot_manifest", "--check", "{out}", **READS)},
    "tools/toolchain_params.py": {"": _module("tools.toolchain_params", "--check", "{out}", **READS)},
    "tools/vcpu/topology.py": {
        "": _module("tools.vcpu.topology", "--seed", "1", "--out", "{out}/t", "--toolchain-sha", "0" * 64, **READS)
    },
    "tools/vcpu/stage.py": {"": _module("tools.vcpu.stage", "{out}/tc", **READS)},
}
_FETCHES = "downloads from cache.nixos.org"
_SANDBOX = "runs inside a sandbox, whose paths are not the host's"
_LAB = "the scenario lab: bga's developers' instrument, in its own cgroup"
_INNER = "started by a capture, never by a person; `capture` and `snapshot` run it here"
#: Tracked programs not run here, and why.
UNRUN = {
    "examples/stage_cpp_toolchain.sh": _FETCHES,
    "tools/nix_buildbox.py": _FETCHES,
    "tools/nix_closure.py": _FETCHES,
    "tools/nix_store_fetch.py": _FETCHES,
    "tools/nix_toolchain.py": _FETCHES,
    "tools/compat_clients.py": _FETCHES,
    "examples/10-jobserver/files/gen/autotools/generate.sh": _SANDBOX,
    "examples/10-jobserver/files/gen/cmake/generate.sh": _SANDBOX,
    "examples/18-jobserver-leak/files/leak/run.sh": _SANDBOX,
    "tools/jobserver/client/wrappers/_common.sh": _SANDBOX,
    "examples/own_cache.sh": "sourced by both arms scripts, run here",
    "tools/ci_lab_cgroup.sh": _LAB,
    **{f"tools/vcpu/{name}.py": _LAB for name in ("accountant", "costs", "lab", "runcg", "smoke")},
    "tools/jobserver/bst_patch.py": _INNER,
    "tools/jobserver/keeper.py": _INNER,
    "tools/native_trace/bwrap_shim.py": _INNER,
    "tools/hang_witness.py": "never returns: it watches /proc until killed",
}


@pytest.fixture(scope="module")
def pristine(tmp_path_factory):
    """The tracked sources a person's clone holds, without this checkout's staged trees."""
    clone = tmp_path_factory.mktemp("pristine") / "clone"
    host_watch.copy_tracked(ROOT, clone, "bga", "tools", "examples", "tests/*.py", "pyproject.toml")
    arms = clone / ARMS  # a second and third repeat start nothing the first did not
    arms.write_text(arms.read_text().replace("for i in 1 2 3; do", "for i in 1; do"))
    (clone / "examples/20-forced-width/files/toolchain").mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-q", str(clone)], check=True)
    return clone


@pytest.fixture
def stranger(tmp_path):
    """A home holding a BuildStream cache, and a PATH with the stand-ins first."""
    home, bin_dir = tmp_path / "home", tmp_path / "bin"
    bin_dir.mkdir()
    for name, text in (("bst", BST), ("bga", BGA), ("bwrap", "#!/bin/sh\n"), ("busybox", "a static shell")):
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    for kept in CACHES:
        (home / kept).mkdir(parents=True)
        (home / kept / "theirs").write_text("theirs")
    env = {"HOME": str(home), "SEEN": str(tmp_path / "out/seen"), "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"}
    env["PATH"] = os.pathsep.join([str(bin_dir), os.path.dirname(sys.executable), "/usr/bin", "/bin"])
    (tmp_path / "out").mkdir()
    return home, env


def _tree(home):
    return {str(p.relative_to(home)): p.is_file() and p.read_bytes() for p in sorted(home.rglob("*"))}


def _watched(argv, tmp_path, stranger, code, *, own, run, env=None):
    """`argv` under strace from `own[0]`: its result and its faults, the home's own reading among them."""
    home, base = stranger
    writes = tuple(home / path for path in run.writes)
    host = host_watch.Host(home, own, (tmp_path / "bin",), run.declared, writes, run.runs, tmp="/tmp")
    before = _tree(home)
    done, faults, _ = host_watch.watch(argv, host, env={**base, "PYTHONPATH": str(code), **(env or {})}, cwd=own[0])
    after = {name: text for name, text in _tree(home).items() if not (run.writes and name.endswith("/built"))}
    if after != before:  # the second reading: whatever the parse of strace missed
        faults.append("the caller's home changed")
    return done, faults


def _in_a_clone(tmp_path, stranger, pristine, run, defect=None):
    clone, out, cwd = tmp_path / "clone", tmp_path / "out", tmp_path / "cwd"
    subprocess.run(["cp", "-a", str(pristine), str(clone)], check=True)
    if defect:
        name, was, now = defect
        text = (clone / name).read_text()
        assert text.count(was) == 1, (name, was)
        (clone / name).write_text(text.replace(was, now))
    cwd.mkdir()
    (out / "empty").write_text("")

    def fill(word):
        return re.sub(r"\{(clone|out|run)\}", lambda m: str({"clone": clone, "out": out, "run": cwd}[m[1]]), word)

    env = {"OUT": str(out), "REPEATS": "1", **{name: fill(value) for name, value in run.env}}
    done, faults = _watched(
        [fill(w) for w in run.argv], tmp_path, stranger, clone, own=(cwd, clone, out), env=env, run=run
    )
    return done, faults, (done.stdout + done.stderr)[-3000:]


CASES = [(path, label, run) for path, runs in PROGRAMS.items() for label, run in runs.items()]


@pytest.mark.parametrize("path, label, run", CASES, ids=[f"{p}-{label}".rstrip("-") for p, label, _ in CASES])
def test_a_program_keeps_to_the_clone_and_its_output(tmp_path, stranger, pristine, path, label, run):
    done, faults, said = _in_a_clone(tmp_path, stranger, pristine, run)
    assert faults == [], said
    assert done.returncode in run.exits, said
    assert not run.builds or (tmp_path / "out/seen").exists(), said


#: `UX-2500`'s three defects, each put back in the clone: (program, label, (file, was, now), the fault it must raise).
WIPE = "rm -rf ~/.cache/buildstream ~/.local/share/buildstream"
DEFECTS = {
    "wipe": (ARMS, "pairs", ("examples/own_cache.sh", 'rm -rf "${OWN_CACHE:?}"', WIPE), r"touched \S+/\.cache/buildstream"),
    "wipe-gate": (
        "examples/20-forced-width/arms.sh", "",
        ("examples/own_cache.sh", 'rm -rf "${OWN_CACHE:?}"', WIPE), r"touched \S+/\.cache/buildstream",
    ),
    "their-cache": (
        ARMS, "pairs",
        ("examples/own_cache.sh", "export XDG_CACHE_HOME", "unset XDG_CACHE_HOME XDG_DATA_HOME; : #"),
        r"touched \S+/\.cache/buildstream/built \(\w+ by bst\)",
    ),
    "tmp-helper": (
        "tools/owner_reading.py", "tokencost",
        ("tools/owner_reading.py", 'env["TMPDIR"] = str(SCRATCH)', "pass"), r"ran from the temp dir /tmp/bga-token-",
    ),
    "nix": (
        "tools/owner_reading.py", "calibrate",
        ("tools/owner_reading.py", 'if platform.machine() == "aarch64":', "if True:"), r"asked for /nix ",
    ),
}  # fmt: skip


@pytest.mark.parametrize("name", DEFECTS)
def test_the_first_three_defects_are_faults_here(tmp_path, stranger, pristine, name):
    path, label, defect, fault = DEFECTS[name]
    _, faults, said = _in_a_clone(tmp_path, stranger, pristine, PROGRAMS[path][label], defect)
    assert any(re.match(fault, each) for each in faults), (faults, said)


# --- `bga` itself ----------------------------------------------------------------------------------------------------

BGA_CLI = (sys.executable, "-c", "import sys; sys.argv[0] = 'bga'; from bga.cli import main; sys.exit(main())")
#: What the sweep only parses, and `snapshot` with a build: the person's own bst fills the person's own cache.
BUILDS = {
    "capture": ["capture", "run", ".", "{out}/plane2.json", "--", "bst", "build", "all.bst"],
    "wrap": ["wrap", ".", "{out}/build.log", "--", "bst", "build", "all.bst"],
    "wrap-script": ["wrap", ".", "{out}/build.log", "--", "sh", "-c", "bst build all.bst"],
    "snapshot-build": ["snapshot", "--", "bst", "build", "all.bst"],
    "snapshot-script": ["snapshot", "--", "sh", "-c", "bst build all.bst"],
    "baseline": ["baseline", "--repo", "{out}", "--remote", "{out}"],
}
#: What a command may ask or do beyond the rules, each its own reason.
ALLOWED = {
    "doctor": {
        "declared": ("/.dockerenv", "/run/.containerenv"),  # is this a container?
        "runs": r"/tmp/bga-exec-\w+/probe",  # does the temp dir run a program?
    },
    "wrap-script": {"runs": r"/tmp/bga-bst-shim-\w+/bst-shim/bst"},  # no project of its own to hold the shim
    "jobserver": {"runs": r"/tmp/bga-doctor-\w+/bga-token"},  # its helper has nowhere else; a noexec one is a finding
}


@pytest.mark.parametrize("command", sorted(sweep.documented_commands() | set(BUILDS)))
def test_a_bga_command_keeps_to_the_directory_it_was_given(tmp_path, stranger, command):
    given = tmp_path / "given"
    given.mkdir()
    fx = sweep.Fixtures(given)
    subprocess.run(["git", "init", "-q", str(fx.out)], check=True)
    (fx.empty / "project.conf").write_text("name: theirs\nmin-version: 2.0\n")
    if command in BUILDS:
        argv = [word.format(out=fx.out) for word in BUILDS[command]]
        run = Run((), writes=CACHES, **ALLOWED.get(command, {}))
    else:
        verdict, argv = sweep.invocations(fx)[command]
        assert verdict != sweep.PARSE_ONLY, f"`bga {command}` has no run here: add one to BUILDS"
        run = Run((), **ALLOWED.get(command, {}))
    (tmp_path / "bin/bga").unlink()  # the real one
    env = {"SEEN": str(fx.out / "seen")}
    done, faults = _watched([*BGA_CLI, *argv], tmp_path, stranger, ROOT, own=(fx.empty, given), env=env, run=run)
    said = (done.stdout + done.stderr)[-3000:]
    assert faults == [], said
    assert "Traceback" not in said, said
    assert command not in BUILDS or command == "baseline" or (fx.out / "seen").exists(), said


# --- the reading itself ------------------------------------------------------------------------------------------------

READING = {
    "a relative delete after cd": (
        'cd "$HOME"; rm -f .cache/buildstream/theirs',
        "touched {home}/.cache/buildstream/theirs",
    ),
    "a delete by a grandchild": ("sh -c 'cd; (cd .cache; rm -rf buildstream)'; :", "touched {home}/.cache/buildstream"),
    "a delete of what is not there": ("rm -rf /opt/nobody/here; rmdir /opt/nobody || :", "touched /opt/nobody"),
    "a write through a symlink": ('ln -s "$HOME" own; echo x > own/new', "touched {home}/new"),
    "a delete through a symlink": (
        'ln -s "$HOME/.cache/buildstream" own; rm own/theirs',
        "touched {home}/.cache/buildstream/theirs",
    ),
    "a rename out": ('touch a; mv a "$HOME/a"', "touched {home}/a"),
    "a rename in": ('mv "$HOME/.cache/buildstream/theirs" .', "touched {home}/.cache/buildstream/theirs"),
    "a call with no directory of its own": (
        f"{PY} -c 'import os; os.chdir(os.environ[\"HOME\"]); os.mkdir(\"new\")'",
        "touched {home}/new (mkdir",
    ),
    "a fork's directory": (
        f"{PY} -c 'import os; os.chdir(os.environ[\"HOME\"]); os.fork() or os.mkdir(\"new\")'; sleep 0.2",
        "touched {home}/new (mkdir",
    ),
    "a chmod": (f"{PY} -c 'import os; os.chmod(os.environ[\"HOME\"], 0o700)'", "touched {home} (chmod"),
    "a mode change": ('chmod 700 "$HOME/.cache"', "touched {home}/.cache"),
    "an exec from the temp dir": ("d=$(mktemp -d); cp /bin/true $d/t; $d/t; rm -r $d", "ran from the temp dir /tmp/"),
    "a map from the temp dir": (
        "d=$(mktemp -d); echo 'int f;' | cc -shared -o $d/l.so -xc -; LD_PRELOAD=$d/l.so /bin/true; rm -r $d",
        "ran from the temp dir /tmp/",
    ),
    "a file left in the temp dir": ("mktemp", "left in the temp dir /tmp/"),
    "a host path looked at": ("test -d /nix/store", "asked for /nix/store"),
    "its own files": ('mkdir -p a/b; echo x > a/b/c; mv a d; rm -r d; : > "$OUT/x"; cd /; echo > /dev/null', None),
    "a temp file removed": ("t=$(mktemp); echo x > $t; rm $t", None),
    "their files read": ('cat "$HOME/.cache/buildstream/theirs"; ls "$HOME"', None),
}


def test_a_change_the_trace_missed_is_read_from_the_home(tmp_path, stranger, monkeypatch):
    monkeypatch.setattr(host_watch, "faults", lambda events, host: [])
    for script, want in (("rm $HOME/.cache/buildstream/theirs", ["the caller's home changed"]), (":", [])):
        assert _watched(["sh", "-c", script], tmp_path, stranger, ROOT, own=(tmp_path / "out",), run=Run(()))[1] == want


@pytest.mark.parametrize("name", READING)
def test_what_the_watch_reads(tmp_path, stranger, name):
    script, fault = READING[name]
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    env = {"OUT": str(tmp_path / "out")}
    done, faults = _watched(
        ["sh", "-c", script], tmp_path, stranger, ROOT, own=(cwd, tmp_path / "out"), env=env, run=Run(())
    )
    named = [each for each in faults if each != "the caller's home changed"]
    if fault is None:
        assert faults == [], done.stderr
    else:
        assert any(each.startswith(fault.format(home=stranger[0])) for each in named), (faults, done.stderr)
    for left in (each.split()[5] for each in faults if each.startswith("left in")):
        os.unlink(left)
