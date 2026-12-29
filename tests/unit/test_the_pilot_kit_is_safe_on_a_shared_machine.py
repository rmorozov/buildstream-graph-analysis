"""UX-4120: jobs that share a machine, a temporary directory and the kept bundles do not meet in the pilot kit.

The kit is real and so are `bga compare` and `bga bundle`; the capture, `bst` and the installer are stubs. A job
is its project directory, as in the kit.
"""

import fcntl
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import textwrap
import time

import pytest

from tests.unit.test_a_pilot_kit_runs_report_only import SCRIPT, _env, _run_dir

#: Stands for `bga capture run`, by $FAKE: how far it got, and its exit code. A `bst` leaves the log bga's would.
CAPTURE = """
import os, shutil, signal, subprocess, sys, time
argv, how = sys.argv[1:], os.environ.get("FAKE", "good")
arg = lambda name: argv[argv.index(name) + 1]
command = argv[argv.index("--") + 1:]
meet = os.environ.get("FAKE_MEET")
if meet:
    open(f"{meet}.{os.getpid()}", "w").close()
    until = time.time() + 30
    while len([n for n in os.listdir(os.path.dirname(meet)) if n.startswith(os.path.basename(meet))]) < 2:
        assert time.time() < until, "the other capture never came"
        time.sleep(0.02)
if how == "refused":
    sys.exit(1)
if how == "hold":
    signal.signal(signal.SIGTERM, lambda *_: (open(os.environ["FAKE_HELD"] + ".stopped", "w").close(), sys.exit(143)))
    open(os.environ["FAKE_HELD"], "w").close()
    time.sleep(60)
log = open(arg("--wrapped-log"), "w") if command[0] == "bst" else None
if log:
    print("[wrapper][t] INFO: Executing command: bst\\n[wrapper][t] INFO: bga-clocks start wall=1 monotonic=1", file=log, flush=True)
code = subprocess.run(command).returncode
if log and how != "cut":
    print(f"[wrapper][t] INFO: Return code: {code}", file=log, flush=True)
if "FAKE_CAPTURE_SOURCE" in os.environ:
    shutil.copytree(os.environ["FAKE_CAPTURE_SOURCE"], arg("--run-dir"))
sys.exit(code or (1 if how in ("cut", "lost a record") else 0))
"""
BST = """#!/bin/bash
echo "bst $*" >>"$FAKE_RAN"
if [ -n "${FAKE_BUILD_HOLDS:-}" ]; then
    trap 'echo "bst INT" >>"$FAKE_RAN"; exit 255' INT
    trap 'echo "bst TERM" >>"$FAKE_RAN"; exit 255' TERM
    : >"$FAKE_HELD"
    for ((n = 0; n < 600; n++)); do sleep 0.1; done
fi
exit "${FAKE_BST:-0}"
"""
#: The machine's python3: its `venv` makes an environment whose pip writes the `bga` that was asked for.
PYTHON3 = """#!/bin/bash
if [ "$1" = -c ]; then echo /machine/pip; exit; fi
mkdir -p "$4/bin"
printf '#!/bin/bash\\necho "$@" >"%s/asked"\\nprintf "#!/bin/bash\\\\necho \\\\"\\\\$@\\\\" >>%s/doctor\\\\n" >"%s/bin/bga"\\nchmod +x "%s/bin/bga"\\n' \
    "$4" "$4" "$4" "$4" >"$4/bin/python"
chmod +x "$4/bin/python"
"""


class Machine:
    def __init__(self, tmp):
        self.tmp, self.kept, self.ran, self.held = tmp, tmp / "kept", tmp / "ran", tmp / "held"
        self.root = tmp / f"t/bga-pilot-{os.getuid()}"
        self.bin = tmp / "bin"
        self.bin.mkdir()
        self.root.mkdir(parents=True, mode=0o700)
        self.ran.touch()
        (tmp / "capture.py").write_text(CAPTURE)
        self.tool("bst", BST)
        self.tool(
            "bga",
            f"""#!/bin/bash
            echo "$*" >>"{tmp}/calls"
            if [ "$1" = "${{FAKE_SLOW:-}}" ]; then : >"$FAKE_HELD"; exec sleep 60; fi
            if [ "$1" = compare ]; then flock -n -x "{self.kept}/review/default/.lock" true && echo unlocked >>"{tmp}/calls"; fi
            if [ "$1" = capture ]; then shift 2; exec {sys.executable} {tmp}/capture.py "$@"; fi
            exec {sys.executable} -m bga.cli "$@"
            """,
        )

    def tool(self, name, text):
        (self.bin / name).write_text(textwrap.dedent(text))
        (self.bin / name).chmod(0o755)

    def project(self, name):
        (self.tmp / name).mkdir(exist_ok=True)
        return self.tmp / name

    def work(self, name, ready=True):
        """The folder that the kit gives the job of this project, as `setup` leaves it."""
        where = self.project(name).resolve()
        key = f"{where}\n{where.stat().st_dev}:{where.stat().st_ino}"
        work = self.root / hashlib.sha256(key.encode()).hexdigest()[:16]
        work.mkdir(exist_ok=True)
        if ready:
            (work / "ready").write_text(f"{self.bin}/bga\n")
        return work

    def start(self, job, sub, *command, seconds=None, **more):
        if job is not None and "PILOT_PROJECT" not in more:
            more["PILOT_PROJECT"] = str(self.project(job))
        if seconds is not None:
            source = self.tmp / f"source-{seconds}"
            more["FAKE_CAPTURE_SOURCE"] = str(source if source.exists() else _run_dir(source, seconds))
        env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "TMPDIR": str(self.tmp / "t"),
            "PILOT_KEEP_DIR": str(self.kept),
            "PILOT_TARGET": "all.bst",
            "PILOT_REVIEW_SAMPLE": "100",
            "FAKE_RAN": str(self.ran),
            "FAKE_HELD": str(self.held),
            **more,
        }
        return subprocess.Popen(
            ["bash", str(SCRIPT), sub, *(["--", *command] if command else [])],
            cwd=self.tmp,
            env=_env(**env),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
            preexec_fn=lambda: [signal.signal(s, signal.SIG_DFL) for s in (signal.SIGINT, signal.SIGHUP)],
        )

    def run(self, *args, **more):
        proc = self.start(*args, **more)
        out, err = proc.communicate(timeout=60)
        return subprocess.CompletedProcess(proc.args, proc.returncode, out, err)

    def wait_held(self):
        until = time.time() + 30
        while not self.held.exists():
            assert time.time() < until, "the build never started"
            time.sleep(0.02)

    def builds(self):
        return [line.split("\t") for line in (self.kept / "builds.tsv").read_text().splitlines()]

    def bundles(self):
        return sorted(p.name.split(".")[0] for p in (self.kept / "review/default").glob("*.bga-bundle.tar.gz"))


@pytest.fixture
def machine(tmp_path):
    return Machine(tmp_path)


def test_a_review_reads_its_own_numbers_when_another_ends_before_its_report(machine):
    for job in "ab":
        machine.work(job)
    for day in range(28, 32):  # four, so that the class's own band judges both
        machine.tool("date", f"#!/bin/bash\necho 202608{day}T000000Z\n")
        assert machine.run("a", "capture", seconds=100).returncode == 0
    machine.tool("date", "#!/bin/bash\necho 20260902T000000Z\n")
    assert machine.run("a", "capture", seconds=100).returncode == 0
    machine.tool("date", "#!/bin/bash\necho 20260902T000001Z\n")
    assert machine.run("b", "capture", seconds=200).returncode == 0

    mine, other = machine.run("a", "report"), machine.run("b", "report")

    assert "verdict exit 0" in mine.stderr and "REGRESSED" not in mine.stdout, mine.stdout
    assert "verdict exit 4" in other.stderr and "REGRESSED" in other.stdout, other.stderr
    verdicts = [line.split("\t")[0] for line in (machine.kept / "verdicts.tsv").read_text().splitlines()]
    assert verdicts == ["20260902T000000Z", "20260902T000001Z"]
    assert "unlocked" not in (machine.tmp / "calls").read_text(), "a bundle could be deleted under the comparison"


@pytest.mark.parametrize("at_once", [True, False])
def test_two_builds_that_start_in_one_second_are_both_built_and_kept(machine, at_once):
    machine.tool("date", "#!/bin/bash\necho 20260901T000000Z\n")
    for job in "ab":
        machine.work(job)
    meet = {"FAKE_MEET": str(machine.tmp / "meet")} if at_once else {}
    if at_once:
        both = [machine.start(job, "capture", seconds=100, **meet) for job in "ab"]
        said = [proc.communicate(timeout=60)[1] for proc in both]
        assert [proc.returncode for proc in both] == [0, 0], said
    else:
        assert [machine.run(job, "capture", seconds=100).returncode for job in "ab"] == [0, 0]

    names = ["20260901T000000Z", "20260901T000000Z-01"]
    assert machine.ran.read_text().count("bst build") == 2
    assert machine.bundles() == names and sorted(row[0] for row in machine.builds()) == names
    exports = [line for line in (machine.tmp / "calls").read_text().splitlines() if line.startswith("bundle --export")]
    assert len(exports) == 2 and all("/.building-" in line for line in exports), "a report could read half a bundle"
    assert not list((machine.kept / "review/default").glob(".building-*"))


@pytest.mark.parametrize("between", ["another claims it", "another is done with it"])
def test_a_name_that_goes_as_it_is_taken_is_not_shared(machine, between):
    """Between the look for a free name and the claim: `mkdir` waits for the other build there, or finds its bundle."""
    machine.tool("date", "#!/bin/bash\necho 20260901T000000Z\n")
    wait = """touch "$FAKE_RAN.claim.$PPID"; while [ "$(ls "$FAKE_RAN".claim.* | wc -l)" -lt 2 ]; do sleep 0.02; done"""
    done = """kept="${1%/.building-*}"; [ -e "$FAKE_RAN.once" ] || : >"$kept/20260901T000000Z.bga-bundle.tar.gz"; : >"$FAKE_RAN.once\""""
    act = wait if between == "another claims it" else done
    machine.tool("mkdir", f'#!/bin/bash\ncase "$*" in *.building-*) {act} ;; esac\nexec {shutil.which("mkdir")} "$@"\n')
    jobs = "ab" if act == wait else "a"
    for job in jobs:
        machine.work(job)
    builds = [machine.start(job, "capture", seconds=100) for job in jobs]
    said = [build.communicate(timeout=60)[1] for build in builds]
    assert [build.returncode for build in builds] == [0] * len(jobs), said
    assert machine.bundles() == ["20260901T000000Z", "20260901T000000Z-01"], said


def test_nothing_of_a_build_is_left_after_its_report(machine):
    work = machine.work("a")
    for _ in range(3):
        assert machine.run("a", "capture", seconds=100).returncode == 0
        assert len(list((work / "build-review-default").iterdir())) == 2, "the snapshot, and its name"
        assert machine.run("a", "report").returncode == 0
        assert not (work / "build-review-default").exists()
    assert sorted(p.name for p in work.iterdir()) == ["build-review-default.lock", "ready", "used"]


def test_a_build_that_is_not_captured_does_not_leave_an_earlier_one_to_report(machine):
    machine.work("a")
    assert machine.run("a", "capture", seconds=100).returncode == 0
    assert machine.run("a", "capture", PILOT_REVIEW_SAMPLE="0").returncode == 0

    assert "no capture this build" in machine.run("a", "report").stderr


def test_setup_installs_for_this_job_alone_and_sweeps_what_nobody_used_for_a_day(machine):
    machine.tool("python3", PYTHON3)
    work = machine.work("a", ready=False)
    (work / "build-review-default").mkdir()
    old, held, young = (machine.root / name for name in ("old", "held", "young"))
    for folder in (old, held, young):
        folder.mkdir()
        (folder / "used").touch()
    for folder in (old, held):
        os.utime(folder / "used", (time.time() - 90_000,) * 2)
    commit = "0123456789" * 4

    with subprocess.Popen(["flock", str(held / "used"), "sleep", "60"], start_new_session=True) as holder:
        while subprocess.run(["flock", "-n", str(held / "used"), "true"]).returncode == 0:
            time.sleep(0.02)
        done = machine.run("a", "setup", PILOT_BGA_COMMIT=commit)
        os.killpg(holder.pid, signal.SIGKILL)

    assert done.returncode == 0, done.stderr
    assert (work / "ready").read_text() == f"{work}/venv/bin/bga\n"
    asked = (work / "venv/asked").read_text()
    assert asked.startswith("/machine/pip install ") and "--ignore-installed" in asked and commit in asked
    assert (work / "venv/doctor").read_text().startswith("doctor ")
    assert not old.exists() and held.exists() and young.exists() and not (work / "build-review-default").exists()


@pytest.mark.parametrize("comes_back", [False, True])
def test_the_sweep_asks_and_deletes_under_the_folders_lock(machine, comes_back):
    """A job may come back to its folder after a day, at any moment of the sweep."""
    machine.tool("python3", PYTHON3)
    old = machine.root / "old"
    old.mkdir()
    (old / "used").touch()
    os.utime(old / "used", (time.time() - 90_000,) * 2)
    flock, rm = shutil.which("flock"), shutil.which("rm")
    free = f'{flock} -n -s "{old}/used" true && : >"{machine.tmp}/unlocked"'
    machine.tool("rm", f'#!/bin/bash\ncase "$*" in *{old}*) {free} ;; esac\nexec {rm} "$@"\n')
    if comes_back:
        machine.tool("flock", f'#!/bin/bash\n[ "$2" = "{old}/used" ] && touch "$2"\nexec {flock} "$@"\n')

    done = machine.run("a", "setup", PILOT_BGA_COMMIT="0123456789" * 4)

    assert done.returncode == 0 and old.exists() is comes_back, done.stderr
    assert not (machine.tmp / "unlocked").exists()


def test_setup_does_not_touch_a_folder_that_a_capture_uses(machine):
    machine.tool("python3", PYTHON3)
    work = machine.work("a")
    build = machine.start("a", "capture", FAKE="hold")
    machine.wait_held()

    done = machine.run("a", "setup", PILOT_BGA_COMMIT="0123456789" * 4)

    assert done.returncode == 1 and "set PILOT_JOB" in done.stderr
    assert not (work / "venv").exists() and (work / "ready").exists()
    build.send_signal(signal.SIGTERM)
    build.communicate(timeout=60)


def test_two_jobs_in_one_directory_do_not_mix_and_pilot_job_parts_them(machine):
    work = machine.work("a")
    first = machine.start("a", "capture", FAKE="hold")
    machine.wait_held()

    second = machine.run("a", "capture")
    named = machine.root / hashlib.sha256(b"job 2").hexdigest()[:16]
    named.mkdir()
    (named / "ready").write_text(f"{machine.bin}/bga\n")
    third = machine.run("a", "capture", seconds=100, PILOT_JOB="job 2")

    assert second.returncode == 0 and "set PILOT_JOB" in second.stderr
    assert third.returncode == 0 and (named / "build-review-default/candidate").exists(), third.stderr
    assert [row[3] for row in machine.builds()] == ["unready", "captured"]
    assert list((work / "build-review-default").iterdir()), "the first job's snapshot is there"
    first.send_signal(signal.SIGTERM)
    first.communicate(timeout=60)


def test_neither_of_two_jobs_in_one_directory_gets_the_others_numbers(machine):
    machine.work("a")
    meet = machine.tmp / "meet"
    first = machine.start("a", "capture", seconds=200, FAKE_MEET=str(meet))
    while not list(machine.tmp.glob("meet.*")):
        assert first.poll() is None, first.communicate()
        time.sleep(0.02)
    assert machine.run("a", "capture").returncode == 0
    (machine.tmp / "meet.2").touch()
    assert first.wait(timeout=60) == 0
    first.communicate()

    for _ in range(2):
        done = machine.run("a", "report")
        assert done.returncode == 0 and done.stdout == "" and "set PILOT_JOB" in done.stderr
    assert machine.run("a", "capture", seconds=100).returncode == 0
    assert "verdict exit" in machine.run("a", "report").stderr, "the next build has its own again"


def test_a_daemon_that_a_build_left_does_not_hold_the_folder(machine):
    machine.work("a")
    leave = ("bash", "-c", 'setsid sleep 60 >/dev/null 2>&1 & echo $! >"$FAKE_HELD"')
    assert machine.run("a", "capture", *leave, PILOT_REVIEW_SAMPLE="0").returncode == 0
    try:
        assert machine.run("a", "capture", seconds=100).returncode == 0
    finally:
        os.kill(int(machine.held.read_text()), signal.SIGKILL)
    assert [row[3] for row in machine.builds()] == ["plain", "captured"]


def _a_link(root):
    (root.parent / "ours").mkdir()
    root.symlink_to(root.parent / "ours")


def _somebody_elses(root):
    root.mkdir()
    try:
        os.chown(root, 65534, 65534)
    except PermissionError:  # not root here: then a name that cannot be a folder
        root.rmdir()
        root.write_text("")


@pytest.mark.parametrize("make", [_a_link, _somebody_elses])
def test_a_work_folder_that_is_not_ours_is_not_used_and_the_build_runs(machine, make):
    machine.root.rmdir()
    make(machine.root)

    done = machine.run("a", "capture", FAKE_BST="7")

    assert done.returncode == 7 and "no working folder" in done.stderr
    assert machine.ran.read_text() == "bst build all.bst\n"


def test_a_report_runs_nothing_from_a_folder_that_is_not_ours(machine):
    work = machine.work("a")
    assert machine.run("a", "capture", seconds=100).returncode == 0
    assert machine.run("a", "report").returncode == 0
    assert machine.run("a", "capture", seconds=100).returncode == 0
    (work / "ready").write_text(f"{machine.bin}/planted\n")
    machine.tool("planted", f"#!/bin/bash\n: >{machine.tmp}/planted-ran\n")
    machine.root.rename(machine.tmp / "theirs")
    machine.root.symlink_to(machine.tmp / "theirs")

    done = machine.run("a", "report")

    assert done.returncode == 0 and "is not this user's" in done.stderr
    assert not (machine.tmp / "planted-ran").exists()


def _living(group):
    """The processes of `group` that run: one that nobody has reaped yet is dead."""
    found = []
    for name in filter(str.isdigit, os.listdir("/proc")):
        try:
            state, _parent, own = open(f"/proc/{name}/stat").read().rpartition(")")[2].split()[:3]
        except OSError:
            continue
        if own == str(group) and state != "Z":
            found.append(name)
    return found


SCRIPTED = ("bash", "-c", 'bst build all.bst; code=$?; echo after >>"$FAKE_RAN"; exit "$code"')


@pytest.mark.parametrize("code", ["0", "7"])
@pytest.mark.parametrize("command", [(), SCRIPTED], ids=["bst", "script"])
class TestTheBuildRunsOnceWhateverBecomesOfTheRecording:
    def _check(self, machine, how, code, command):
        machine.work("a")
        done = machine.run("a", "capture", *command, FAKE=how, FAKE_BST=code)
        assert machine.ran.read_text().count("bst build") == 1, done.stderr
        return done

    def test_refused_before_the_build(self, machine, code, command):
        done = self._check(machine, "refused", code, command)
        assert done.returncode == int(code) and "the recording did not begin" in done.stderr
        assert [row[3:] for row in machine.builds()] == [["unready", machine.builds()[0][4], code]]

    def test_a_record_lost_after_it(self, machine, code, command):
        assert self._check(machine, "lost a record", code, command).returncode == int(code)

    def test_a_log_cut_short(self, machine, code, command):
        """Nothing says how a `bst` ended there but bga; a script says it itself."""
        done = self._check(machine, "cut", code, command)
        assert done.returncode == int(code) or not command and code == "0" and done.returncode == 1


def test_a_script_that_was_killed_is_not_run_again(machine):
    machine.work("a")
    done = machine.run("a", "capture", "bash", "-c", "bst build all.bst; kill -9 $PPID")
    assert machine.ran.read_text().count("bst build") == 1 and done.returncode != 0, done.stderr


class TestACancelledJobTakesItsBuildAlong:
    @pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT, signal.SIGHUP])
    @pytest.mark.parametrize("whole_group", [False, True])
    @pytest.mark.parametrize("command", [(), SCRIPTED], ids=["bst", "script"])
    def test_a_plain_build(self, machine, sig, whole_group, command):
        build = machine.start("a", "capture", *command, FAKE_BUILD_HOLDS="1")
        machine.wait_held()
        (os.killpg if whole_group else os.kill)(build.pid, sig)
        _, err = build.communicate(timeout=30)

        ran = machine.ran.read_text().splitlines()
        assert build.returncode == 128 + sig, err
        assert ran[0] == "bst build all.bst"
        # bash goes on by itself after a Ctrl-C that its command answered: the sender's choice, not the kit's
        assert "after" not in ran or whole_group and sig == signal.SIGINT
        assert whole_group or ran[1:] == ["bst INT"], "SIGTERM leaves the cache daemon of a `bst` running"
        assert not _living(build.pid)
        assert machine.builds()[0][5] == str(128 + sig)

    @pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
    def test_a_bst_under_a_timeout(self, machine, sig):
        """`timeout` gives its command a process group, and passes a SIGTERM of its own on."""
        build = machine.start("a", "capture", "timeout", "60", "bst", "build", "all.bst", FAKE_BUILD_HOLDS="1")
        machine.wait_held()
        began = time.time()
        build.send_signal(sig)
        _, err = build.communicate(timeout=30)
        assert build.returncode == 128 + sig and time.time() - began < 10, err
        assert machine.ran.read_text().splitlines()[1:] == ["bst INT"]
        assert not subprocess.run(["pgrep", "-f", str(machine.bin)], capture_output=True, text=True).stdout

    def test_a_second_signal_does_not_wait(self, machine):
        machine.tool(
            "bst",
            """#!/bin/bash
            trap '' INT TERM
            : >"$FAKE_HELD"
            for ((n = 0; n < 600; n++)); do sleep 0.1; done
            """,
        )
        build = machine.start("a", "capture")
        machine.wait_held()
        build.send_signal(signal.SIGINT)
        time.sleep(1)
        began = time.time()
        build.send_signal(signal.SIGTERM)
        build.communicate(timeout=60)
        assert build.returncode == 130 and time.time() - began < 15, "20 s for each of three signals without it"
        assert not _living(build.pid)

    @pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
    @pytest.mark.parametrize("step, slow", [("capture", "bundle"), ("report", "compare")])
    def test_what_bga_does_after_the_build(self, machine, sig, step, slow):
        work = machine.work("a")
        for _ in range(2 if step == "report" else 0):
            assert machine.run("a", "capture", seconds=100).returncode == 0
        kept = machine.kept / "review/default"
        before = machine.bundles() if kept.exists() else []
        proc = machine.start("a", step, seconds=100, FAKE_SLOW=slow)
        machine.wait_held()
        proc.send_signal(sig)
        _, err = proc.communicate(timeout=30)
        assert proc.returncode == 128 + sig, err
        assert not _living(proc.pid) and not (work / "build-review-default").exists()
        assert machine.bundles() == before and not list(kept.glob(".building-*"))

    def test_a_captured_build(self, machine):
        work = machine.work("a")
        build = machine.start("a", "capture", FAKE="hold")
        machine.wait_held()
        build.send_signal(signal.SIGTERM)
        _, err = build.communicate(timeout=30)

        assert build.returncode == 143 and "cancelled" in err
        assert (machine.tmp / "held.stopped").exists() and machine.ran.read_text() == ""
        assert not (work / "build-review-default").exists() and machine.bundles() == []
        assert not list((machine.kept / "review/default").glob(".building-*"))
        assert "no capture this build" in machine.run("a", "report").stderr


def test_the_workflow_hands_a_cancel_to_the_kit():
    text = (SCRIPT.parent / "bga-pilot.yml").read_text()
    assert "run: exec ci/bga-pilot.sh capture" in text


def test_the_oldest_bundles_go_only_between_comparisons(machine):
    """A comparison of another job holds the kept directory; the deletion waits for its end."""
    machine.work("a")
    kept = machine.kept / "review/default"
    kept.mkdir(parents=True)
    for day in range(1, 4):
        shutil.copy(__file__, kept / f"2026090{day}T000000Z.bga-bundle.tar.gz")
    go = machine.tmp / "go"
    held = f'exec 7>>"{kept}/.lock"; flock -s 7; : >"{go}"; while [ -e "{go}" ]; do sleep 0.02; done'
    with subprocess.Popen(["bash", "-c", held]):
        while not go.exists():
            time.sleep(0.02)
        try:
            build = machine.start("a", "capture", seconds=100, PILOT_KEEP_LAST="2")
            while len(machine.bundles()) < 4:
                assert build.poll() is None, build.communicate()
                time.sleep(0.02)
            time.sleep(0.5)
            assert len(machine.bundles()) == 4
        finally:
            go.unlink()
        build.communicate(timeout=60)
    assert len(machine.bundles()) == 2


@pytest.mark.parametrize("keep", ["1", "2"])
def test_the_newer_of_two_builds_of_one_second_is_kept(machine, keep):
    machine.work("a")
    for stamp in ("20260901T000000Z", "20260902T000000Z", "20260902T000000Z"):
        machine.tool("date", f"#!/bin/bash\necho {stamp}\n")
        assert machine.run("a", "capture", seconds=100, PILOT_KEEP_LAST=keep).returncode == 0
    assert machine.bundles() == ["20260902T000000Z", "20260902T000000Z-01"][-int(keep) :]
    assert machine.run("a", "capture", seconds=100, PILOT_KEEP_LAST=keep).returncode == 0
    assert machine.bundles() == ["20260902T000000Z-01", "20260902T000000Z-02"][-int(keep) :], (
        "a deleted name is not used again"
    )


def test_a_comparison_that_waited_a_minute_judges_nothing(machine):
    machine.work("a")
    for _ in range(2):
        assert machine.run("a", "capture", seconds=100).returncode == 0
    _short_wait(machine)
    with open(machine.kept / "review/default/.lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        done = machine.run("a", "report", PILOT_ENFORCE="on")
    assert done.returncode == 0 and "NOT JUDGED" in done.stdout and "deleting old builds" in done.stdout
    assert "compare" not in (machine.tmp / "calls").read_text()


def _short_wait(machine):
    """`flock` with the kit's minute cut to 0.3 s."""
    machine.tool("flock", f'#!/bin/bash\nexec {shutil.which("flock")} "${{@/#60/0.3}}"\n')


def test_a_deletion_that_waited_a_minute_is_left_to_the_next_build(machine):
    machine.work("a")
    _short_wait(machine)
    kept = machine.kept / "review/default"
    kept.mkdir(parents=True)
    shutil.copy(__file__, kept / "20260901T000000Z.bga-bundle.tar.gz")
    with open(kept / ".lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_SH)
        assert machine.run("a", "capture", seconds=100, PILOT_KEEP_LAST="1").returncode == 0
        assert len(machine.bundles()) == 2
    assert machine.run("a", "capture", seconds=100, PILOT_KEEP_LAST="1").returncode == 0
    assert len(machine.bundles()) == 1


def test_the_claim_of_a_build_that_was_killed_goes_after_a_week(machine):
    machine.work("a")
    kept = machine.kept / "review/default"
    old, young = kept / ".building-20260901T000000Z", kept / ".building-20260902T000000Z"
    for claim, days in ((old, 8), (young, 6)):
        claim.mkdir(parents=True)
        os.utime(claim, (time.time() - days * 86400,) * 2)
    assert machine.run("a", "capture", seconds=100).returncode == 0
    assert young.exists() and not old.exists()
