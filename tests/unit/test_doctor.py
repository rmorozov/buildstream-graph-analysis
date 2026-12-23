"""UX-125: the environment checked before a build proves it broken.

Every capture-capable environment this project has stood up was
assembled by failure - and each of those failures already had its answer
written down, in a CI comment, a staging script's header, or the
ingestion guide. What did not exist was the *sequence*.

These cover the properties that make `doctor` worth running rather than
its exact prose: that it never mutates anything, that a check which
cannot run says so instead of passing, that two problems wearing the
same error message get different remedies, and that the exit code means
what a script would assume.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile as tempfile_mod

import pytest

from tools import bst_native_build_tracer as tracer
from tools.bga_doctor import (
    FAIL,
    OK,
    SKIP,
    WARN,
    check_compiler,
    check_plane3,
    check_project_loads,
    check_scratch,
    check_staged_sources,
    format_text,
    main,
    run_checks,
)


def _by_id(checks, check_id):
    """The one check with this id, or a failure naming what was there."""
    found = [c for c in checks if c["id"] == check_id]
    assert len(found) == 1, f"expected one {check_id!r}, got {[c['id'] for c in checks]}"
    return found[0]


REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def bare_project(tmp_path):
    """A loadable project that stages nothing executable - the
    `stage_*.sh` trap, which fails a real build with a cryptic exec
    error deep inside it."""
    root = tmp_path / "bare"
    (root / "elements").mkdir(parents=True)
    (root / "files" / "src").mkdir(parents=True)
    (root / "project.conf").write_text("name: bare-project\nmin-version: 2.0\nelement-path: elements\n")
    (root / "elements" / "all.bst").write_text("kind: import\nsources:\n- kind: local\n  path: files/src\n")
    (root / "files" / "src" / "README").write_text("nothing executable here\n")
    return root


class TestItNeverChangesAnything:
    def test_a_project_directory_is_untouched(self, bare_project):
        """Read-only by contract: it recommends `stage_runtimes.sh`, it
        does not run it. A diagnostic that mutates what it diagnoses
        cannot be run twice with the same meaning."""
        before = {
            path: os.stat(os.path.join(root, path)).st_mtime
            for root, _dirs, files in os.walk(bare_project)
            for path in files
        }

        run_checks(str(bare_project))

        after = {
            path: os.stat(os.path.join(root, path)).st_mtime
            for root, _dirs, files in os.walk(bare_project)
            for path in files
        }
        assert before == after

    def test_no_new_files_appear(self, bare_project):
        listing = sorted(os.path.join(r, f) for r, _d, fs in os.walk(bare_project) for f in fs)

        run_checks(str(bare_project))

        assert sorted(os.path.join(r, f) for r, _d, fs in os.walk(bare_project) for f in fs) == listing


class TestAnUnrunnableCheckSaysSoRatherThanPassing:
    def test_a_project_with_no_elements_directory_skips_the_census(self, tmp_path):
        """`skip` and `ok` are different claims. A census that could not
        run must not read as "nothing static here"."""
        root = tmp_path / "empty"
        root.mkdir()
        (root / "project.conf").write_text("name: x\n")

        [finding] = check_staged_sources(str(root))

        assert finding["status"] == SKIP

    def test_a_directory_that_is_not_a_project_fails_rather_than_skips(self, tmp_path):
        """Being handed the wrong path is a user error worth reporting,
        not a check to wave through."""
        [finding] = check_project_loads(str(tmp_path))

        assert finding["status"] == FAIL
        assert "no project.conf" in finding["summary"]

    def test_a_missing_log_tree_warns_rather_than_fails(self, tmp_path, monkeypatch):
        """Plane 3 having nothing to read is a fact about the machine,
        not a broken environment - Planes 1 and 2 are unaffected."""
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "nothing"))

        assert check_plane3()["status"] == WARN


class TestTheRemedyPointsTheWayTheReportPrints:
    def test_a_load_failure_says_the_error_is_above_its_remedy(self, tmp_path, monkeypatch):
        import tools.bga_doctor as doctor

        root = tmp_path / "p"
        (root / "elements").mkdir(parents=True)
        (root / "project.conf").write_text("name: p\nmin-version: 2.0\nelement-path: elements\n")
        (root / "elements" / "a.bst").write_text("kind: manual\n")
        monkeypatch.setattr(doctor.shutil, "which", lambda name: "/usr/bin/bst")
        failed = subprocess.CompletedProcess([], 1, "", "Failed to load source plugin 'x'")
        monkeypatch.setattr(doctor.subprocess, "run", lambda *a, **k: failed)

        [finding] = doctor.check_project_loads(str(root))
        text = doctor.format_text([finding], str(root))

        assert "read the error above" in finding["remedy"]
        assert text.index("Failed to load source plugin") < text.index("read the error above")


class TestTheCensusChecksAreTwoDifferentThings:
    def test_a_project_staging_nothing_executable_is_warned_about(self, bare_project):
        findings = {f["id"]: f for f in check_staged_sources(str(bare_project))}

        assert findings["staged-sources"]["status"] == WARN
        assert "stage_runtimes.sh" not in findings["staged-sources"]["remedy"], (
            "bga's scripts are not the user's remedy"
        )

    def test_inside_a_bga_example_the_stage_script_is_the_remedy(self, tmp_path, bare_project):
        examples = tmp_path / "examples"
        examples.mkdir()
        (examples / "stage_runtimes.sh").write_text("#!/bin/sh\n")
        moved = examples / "01-bare"
        bare_project.rename(moved)

        findings = {f["id"]: f for f in check_staged_sources(str(moved))}

        assert findings["staged-sources"]["status"] == WARN
        assert "stage_runtimes.sh" in findings["staged-sources"]["remedy"]

    def test_a_junction_declared_means_the_toolchain_may_arrive_unseen(self, bare_project):
        (bare_project / "elements" / "junctions").mkdir()
        (bare_project / "elements" / "junctions" / "base.bst").write_text("kind: junction\n")

        findings = {f["id"]: f for f in check_staged_sources(str(bare_project))}

        assert findings["staged-sources"]["status"] == OK
        assert "junctions/base.bst" in findings["staged-sources"]["summary"]
        assert "not checked" in findings["staged-sources"]["summary"]

    def test_a_remote_source_means_the_toolchain_may_arrive_unseen(self, bare_project):
        (bare_project / "elements" / "tc.bst").write_text("kind: import\nsources:\n- kind: tar\n  url: x:y\n")

        findings = {f["id"]: f for f in check_staged_sources(str(bare_project))}

        assert findings["staged-sources"]["status"] == OK
        assert "not local" in findings["staged-sources"]["summary"]

    @pytest.mark.bst_job
    def test_a_busybox_project_is_reported_as_a_blind_spot_not_a_failure(self):
        """`examples/01` builds perfectly and produces an empty Plane 2
        capture. That is a coverage fact with a remedy (`--trace-spine`),
        not a broken environment."""
        project = os.path.join(REPO, "examples", "01-resource-contention")
        if not os.path.isfile(os.path.join(project, "files", "runtime", "bin", "sh")):
            pytest.skip("examples/01 is not staged - run examples/stage_runtimes.sh")

        findings = {f["id"]: f for f in check_staged_sources(project)}

        assert findings["static-blind-spot"]["status"] == WARN
        assert "--trace-spine=auto" in findings["static-blind-spot"]["remedy"]
        assert findings["staged-sources"]["status"] == OK

    @pytest.mark.bst_job
    def test_an_all_dynamic_project_is_not_flagged_blind(self):
        project = os.path.join(REPO, "examples", "06-macro-micro-optimization")
        if not os.path.isfile(os.path.join(project, "files", "toolchain", "usr", "bin", "gcc")):
            pytest.skip("examples/06 is not staged - run examples/stage_cpp_toolchain.sh")

        findings = {f["id"]: f for f in check_staged_sources(project)}

        assert findings["static-blind-spot"]["status"] == OK


class TestTwoProblemsWearingOneErrorGetDifferentRemedies:
    """ "No element plugin registered for kind 'cmake'" is produced both
    by a missing `buildstream-plugins` **and** by a project that has not
    declared it. The remedies are opposites, and telling a user to
    install what they already have is how a diagnostic loses its
    reader."""

    @pytest.fixture
    def undeclared_cmake(self, tmp_path):
        root = tmp_path / "nocmake"
        (root / "elements").mkdir(parents=True)
        (root / "files" / "src").mkdir(parents=True)
        (root / "project.conf").write_text("name: no-plugins-project\nmin-version: 2.0\nelement-path: elements\n")
        (root / "elements" / "all.bst").write_text("kind: cmake\nsources:\n- kind: local\n  path: files/src\n")
        (root / "files" / "src" / "CMakeLists.txt").write_text("")
        return root

    def _remedy(self, project, installed, monkeypatch):
        import tools.bga_doctor as doctor
        from tests.unit._bst_env import bst_env  # UX-801: `bst show` writes the CAS

        monkeypatch.setattr(doctor, "_plugins_package_installed", lambda: installed)
        with bst_env(project.parent / "home"):
            [finding] = doctor.check_project_loads(str(project))
        assert finding["status"] == FAIL, finding
        return finding["remedy"]

    @pytest.mark.bst
    @pytest.mark.skipif(not os.environ.get("PATH"), reason="no PATH")
    def test_the_package_missing_says_install_it(self, undeclared_cmake, monkeypatch):
        import shutil

        if not shutil.which("bst"):
            pytest.skip("bst not found on PATH")

        remedy = self._remedy(undeclared_cmake, False, monkeypatch)

        assert "pip install buildstream-plugins" in remedy

    @pytest.mark.bst
    def test_the_package_present_says_declare_it(self, undeclared_cmake, monkeypatch):
        import shutil

        if not shutil.which("bst"):
            pytest.skip("bst not found on PATH")

        remedy = self._remedy(undeclared_cmake, True, monkeypatch)

        assert "has not declared it" in remedy
        assert "pip install" not in remedy


class TestTheContractAScriptWouldAssume:
    def test_only_a_failure_makes_the_exit_code_nonzero(self, capsys):
        """A warning is a thing to read, not a thing to block on - a
        static-binary blind spot and a missing log tree are both normal."""
        assert main([]) in (0, 1)
        out = capsys.readouterr().out
        assert "bga doctor" in out

    def test_the_json_form_carries_an_id_per_check(self, capsys):
        main(["--format", "json"])

        payload = json.loads(capsys.readouterr().out)
        assert payload["checks"]
        assert all({"id", "status", "summary"} <= set(c) for c in payload["checks"])

    def test_every_status_renders(self):
        """`format_text` indexes a table by status; a status with no entry
        would be a KeyError in the one command a broken environment
        runs."""
        checks = [
            {"id": "a", "status": OK, "summary": "s", "remedy": None, "detail": []},
            {"id": "b", "status": FAIL, "summary": "s", "remedy": "r", "detail": ["d"]},
            {"id": "c", "status": WARN, "summary": "s", "remedy": "r", "detail": []},
            {"id": "d", "status": SKIP, "summary": "s", "remedy": None, "detail": []},
        ]

        rendered = format_text(checks, "/some/project")

        assert "[FAIL]" in rendered and "[warn]" in rendered and "[skip]" in rendered
        assert "-> r" in rendered

    def test_a_remedy_is_printed_for_everything_that_is_not_ok(self):
        checks = [{"id": "x", "status": WARN, "summary": "s", "remedy": "do the thing", "detail": []}]

        assert "do the thing" in format_text(checks, None)

    def test_an_ok_check_does_not_print_a_remedy(self):
        checks = [{"id": "x", "status": OK, "summary": "fine", "remedy": "unused", "detail": []}]

        assert "unused" not in format_text(checks, None)


def test_the_compiler_check_is_the_one_the_capture_performs():
    """`compile_hook` raises on a missing cc/gcc after the build has
    already started. This is the same check, moved earlier - so it must
    stay the same check.

    UX-143: this used to restate the implementation (`shutil.which("cc")
    or shutil.which("gcc")`), which is not a comparison - the two could
    diverge and both this test and the doctor would agree with each other
    while disagreeing with the capture. Now it reads the predicate the
    tracer itself uses.
    """
    import inspect

    from tools import bst_native_build_tracer as tracer

    # UX-1374: the candidates live in `prebuilt.compiler`, which `c_compiler` calls.
    assert "native_prebuilt.compiler()" in inspect.getsource(tracer.c_compiler)
    compilers = tracer.native_prebuilt.CANDIDATES
    assert compilers, "c_compiler no longer resolves a compiler by name"

    import shutil

    if not any(shutil.which(name) for name in compilers) and not os.environ.get("CC"):
        assert check_compiler()["status"] == FAIL
        return
    # UX-153: present is not the same as capable, so OK is no longer the
    # only pass - a compiler that cannot link `-static` warns, naming
    # which capability is missing, rather than reporting a spine that
    # will not build as a healthy environment.
    assert check_compiler()["status"] in (OK, WARN), f"doctor and compile_hook disagree about {sorted(compilers)}"


def test_doctor_is_reachable_through_the_cli():
    """It is only useful if it is the thing a confused user can find."""
    result = subprocess.run(
        [sys.executable, "-m", "bga.cli", "doctor", "--format", "json"],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=300,
    )

    assert result.returncode in (0, 1), result.stderr
    assert json.loads(result.stdout)["checks"]


class TestTheLoadProbeUsesTheProjectsOwnElements:
    """UX-142: it ran `bst show ... all.bst`, hardcoded. Every project
    here ships an `all.bst`, so nine fixtures agreed and every real
    project - freedesktop-sdk included - got `[FAIL] project-loads` and
    exit 1 while being perfectly healthy. A fixture convention read back
    as a world fact, by the command the walkthrough teaches first."""

    def test_elements_are_discovered_shallowest_first(self, tmp_path):
        from tools.bga_doctor import discover_elements

        root = tmp_path / "p" / "elements"
        (root / "components" / "deep").mkdir(parents=True)
        (tmp_path / "p" / "project.conf").write_text("name: p\nelement-path: elements\n")
        for relative in ("z.bst", "components/b.bst", "components/deep/c.bst"):
            (root / relative).write_text("kind: manual\n")

        assert discover_elements(str(tmp_path / "p")) == [
            "z.bst",
            os.path.join("components", "b.bst"),
            os.path.join("components", "deep", "c.bst"),
        ]

    def test_a_declared_element_path_is_honoured(self, tmp_path):
        from tools.bga_doctor import discover_elements, element_path

        project = tmp_path / "p"
        (project / "parts").mkdir(parents=True)
        (project / "project.conf").write_text("name: p\nmin-version: 2.0\nelement-path: parts\n")
        (project / "parts" / "only.bst").write_text("kind: manual\n")

        assert element_path(str(project)) == "parts"
        assert discover_elements(str(project)) == ["only.bst"]

    def test_the_default_element_path_is_buildstreams(self, tmp_path):
        from tools.bga_doctor import element_path

        (tmp_path / "project.conf").write_text("name: p\n")

        assert element_path(str(tmp_path)) == "."

    def test_a_project_with_no_elements_warns_rather_than_failing(self, tmp_path):
        """ "Nothing to probe" is not "does not load" - the second sends a
        user hunting a plugin problem that is not there."""
        from tools.bga_doctor import check_project_loads

        (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\n")

        [finding] = check_project_loads(str(tmp_path))

        assert finding["status"] in (WARN, SKIP)
        if finding["status"] == WARN:
            assert "no element found to probe" in finding["summary"]

    @pytest.mark.bst
    def test_a_project_whose_only_element_is_not_all_bst_passes(self, tmp_path):
        """The acceptance: `examples/06` with `all.bst` renamed."""
        import shutil

        if not shutil.which("bst"):
            pytest.skip("bst not found on PATH")
        source = os.path.join(REPO, "examples", "06-macro-micro-optimization")
        if not os.path.isfile(os.path.join(source, "files", "toolchain", "usr", "bin", "gcc")):
            pytest.skip("examples/06 is not staged - run examples/stage_cpp_toolchain.sh")

        project = tmp_path / "renamed"
        shutil.copytree(source, project, symlinks=True)
        shutil.rmtree(project / "optimized", ignore_errors=True)
        os.rename(project / "elements" / "all.bst", project / "elements" / "everything.bst")

        from tests.unit._bst_env import bst_env  # UX-801: `bst show` writes the CAS

        with bst_env(tmp_path / "home"):
            [finding] = check_project_loads(str(project))

        assert finding["status"] == OK, finding
        assert "all.bst" not in finding["summary"]

    @pytest.mark.bst
    def test_one_broken_element_does_not_condemn_the_project(self, tmp_path):
        """A single element failing on its own is a fact about that
        element. The probe falls through to the next one."""
        import shutil

        if not shutil.which("bst"):
            pytest.skip("bst not found on PATH")

        project = tmp_path / "mixed"
        (project / "elements").mkdir(parents=True)
        (project / "files").mkdir()
        (project / "project.conf").write_text("name: mixed\nmin-version: 2.0\nelement-path: elements\n")
        # Sorts first, and names a kind no plugin provides.
        (project / "elements" / "aaa-broken.bst").write_text("kind: cmake\nsources:\n- kind: local\n  path: files\n")
        (project / "elements" / "zzz-fine.bst").write_text("kind: import\nsources:\n- kind: local\n  path: files\n")

        from tests.unit._bst_env import bst_env  # UX-801: `bst show` writes the CAS

        with bst_env(tmp_path / "home"):
            [finding] = check_project_loads(str(project))

        assert finding["status"] == OK, finding
        assert "zzz-fine.bst" in finding["summary"]


class TestTheCompilerCheckProbesRatherThanChecks:
    """UX-153: `bga doctor`'s own principle, applied to itself. A
    compiler on PATH is not the question - the capture needs `-shared
    -fPIC` for the hook and `-static` for the spine, and they fail
    separately. A static libc is a separate package on some
    distributions, so the spine is the half that goes missing on a
    machine where the hook compiles fine."""

    def test_both_capabilities_are_probed(self):
        """UX-1287: the hook half is the capture's own `compile_hook`, not a restatement of its flags."""
        import inspect

        import tools.bga_doctor as doctor

        source = inspect.getsource(doctor.check_compiler)
        assert "compile_hook(" in source
        assert "-static" in source

    def test_a_compiler_that_cannot_link_static_warns_and_says_which(self, monkeypatch):
        """Not FAIL: Plane 1, Plane 3 and the hook all still work. Not
        OK either, because `--trace-spine` will not."""
        import tools.bga_doctor as doctor

        monkeypatch.setattr(doctor, "_compiles", lambda argv: "-static" not in argv)
        monkeypatch.setattr(tracer, "compile_hook", lambda build_dir: os.path.join(build_dir, "hook.so"))
        monkeypatch.setattr(tracer, "c_compiler", lambda purpose: ["/usr/bin/cc"])

        finding = doctor.check_compiler()

        assert finding["status"] == WARN, finding
        assert "-static" in finding["summary"]
        assert "ptrace spine" in finding["summary"]
        assert "-shared" not in finding["summary"], "the hook half is fine"

    def test_a_working_compiler_is_ok(self, monkeypatch):
        import tools.bga_doctor as doctor

        monkeypatch.setattr(doctor, "_compiles", lambda argv: True)
        monkeypatch.setattr(tracer, "compile_hook", lambda build_dir: os.path.join(build_dir, "hook.so"))
        monkeypatch.setattr(tracer, "c_compiler", lambda purpose: ["/usr/bin/cc"])

        assert doctor.check_compiler()["status"] == OK

    def test_it_writes_nothing(self, monkeypatch, tmp_path):
        """A diagnostic that leaves files behind cannot be run twice with
        the same meaning. The probe feeds source on stdin and links to
        /dev/null."""
        import inspect

        import tools.bga_doctor as doctor

        source = inspect.getsource(doctor._compiles)
        assert "/dev/null" in source
        assert "input=" in source

        before = sorted(os.listdir(tmp_path))
        monkeypatch.chdir(tmp_path)
        doctor.check_compiler()
        assert sorted(os.listdir(tmp_path)) == before


class TestTheHookIsCompiledOnce:
    """UX-1287: doctor compiles the real hook with the capture's own compiler, so a missing or broken
    `cc` fails before the first capture, in the words `compile_hook` would raise."""

    def _doctor_on(self, monkeypatch, path_dir):
        monkeypatch.setenv("PATH", str(path_dir))
        return check_compiler()

    def test_no_compiler_fails_with_the_capture_s_message(self, monkeypatch, tmp_path):
        finding = self._doctor_on(monkeypatch, tmp_path)
        with pytest.raises(tracer.TraceError) as raised:
            tracer.compile_hook(str(tmp_path))
        assert finding["status"] == FAIL, finding
        assert finding["summary"] == str(raised.value)
        assert "cc" in finding["summary"]
        assert "build-essential" in finding["remedy"]

    def test_a_cc_that_cannot_compile_fails_naming_the_failure(self, monkeypatch, tmp_path):
        stub = tmp_path / "cc"
        stub.write_text("#!/bin/sh\necho 'cc: fatal error: stdio.h: No such file' >&2\nexit 1\n")
        stub.chmod(0o755)
        finding = self._doctor_on(monkeypatch, tmp_path)
        assert finding["status"] == FAIL, finding
        assert finding["summary"].startswith("failed to compile ") and "hook.c" in finding["summary"]
        assert any("stdio.h" in line for line in finding["detail"]), finding
        assert "build-essential" in finding["remedy"]

    def test_the_scratch_directory_is_removed(self, monkeypatch, tmp_path):
        monkeypatch.setenv("TMPDIR", str(tmp_path))
        tempfile_mod.tempdir = None
        try:
            check_compiler()
        finally:
            tempfile_mod.tempdir = None
        assert os.listdir(tmp_path) == []


class TestTheWholeChainProbe:
    """UX-149: doctor proved the *parts* - bst runs, bwrap builds a
    sandbox with bga's own arguments, a compiler exists - and
    `--diagnose` instruments the user's real build, which costs a real
    build and yields evidence only after the failure. Nothing ran the
    actual chain: bst → buildbox-run → the PATH shim → the rewritten
    argv → the hook inside the sandbox."""

    def test_it_is_off_unless_asked_for(self, capsys):
        """It builds something. A default `bga doctor` must stay the
        seconds-long read-only check it is documented as."""
        main([])

        out = capsys.readouterr().out
        assert "chain-" not in out

    def test_without_bst_it_skips_rather_than_failing(self, monkeypatch):
        import tools.bga_doctor as doctor

        monkeypatch.setattr(doctor.shutil, "which", lambda name: None)

        [finding] = doctor.check_capture_chain()

        assert finding["status"] == SKIP

    def test_without_a_staged_runtime_it_skips_and_names_the_script(self, monkeypatch):
        """It will not build a sysroot: a diagnostic that builds a
        sysroot is not a diagnostic.

        `bst` is faked present as well as the runtime faked absent - on a
        machine with no bst the earlier skip fires first, and asserting
        on `remedy` then reads None. That is how this passed locally and
        failed on every matrix job.
        """
        import tools.bga_doctor as doctor

        monkeypatch.setattr(doctor.shutil, "which", lambda name: "/usr/bin/bst" if name == "bst" else None)
        monkeypatch.setattr(doctor, "_find_stageable_runtime", lambda: None)

        [finding] = doctor.check_capture_chain()

        assert finding["status"] == SKIP
        assert "stage_runtimes.sh" in (finding["remedy"] or "")

    def test_the_isolated_home_keeps_the_user_site_packages(self, tmp_path):
        """UX-84, hit again in production code the first time this ran:
        `HOME` is how Python finds the per-user site-packages, so
        replacing it unimports a `pip install --user` BuildStream and
        `bst` dies with `ModuleNotFoundError: No module named 'jinja2'`
        before reading the project."""
        import site
        import sys

        import tools.bga_doctor as doctor

        env = doctor._isolated_home(str(tmp_path))

        assert env["HOME"] == str(tmp_path)
        try:
            user_site = site.getusersitepackages() if site.ENABLE_USER_SITE else None
        except Exception:
            user_site = None
        if user_site and user_site in sys.path and os.path.isdir(user_site):
            assert user_site in env["PYTHONPATH"]

    def test_the_users_config_is_copied_into_the_throwaway_home(self, tmp_path, monkeypatch):
        """UX-805: without it `bst` reads no `buildstream.conf` in the
        throwaway `HOME` and falls back to a 5%-of-total reserve that a
        near-full disk can meet before any build runs. Both config file
        names are carried, whichever exist."""
        import tools.bga_doctor as doctor

        fake_home = tmp_path / "fake-home"
        (fake_home / ".config").mkdir(parents=True)
        (fake_home / ".config" / "buildstream.conf").write_text("cache:\n  quota: 3G\n")
        (fake_home / ".config" / "buildstream2.conf").write_text("cache:\n  quota: 2G\n")
        monkeypatch.setenv("HOME", str(fake_home))
        monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
        isolated = tmp_path / "isolated-home"
        isolated.mkdir()

        doctor._isolated_home(str(isolated))

        assert (isolated / ".config" / "buildstream.conf").read_text() == "cache:\n  quota: 3G\n"
        assert (isolated / ".config" / "buildstream2.conf").read_text() == "cache:\n  quota: 2G\n"

    def test_xdg_config_home_is_left_alone(self, tmp_path, monkeypatch):
        """`bst` reads `XDG_CONFIG_HOME` whatever `HOME` is, so a caller
        that already set one is trusted rather than overridden or
        copied from."""
        import tools.bga_doctor as doctor

        real_xdg = tmp_path / "real-xdg-config"
        real_xdg.mkdir()
        monkeypatch.setenv("XDG_CONFIG_HOME", str(real_xdg))
        isolated = tmp_path / "isolated-home"
        isolated.mkdir()

        env = doctor._isolated_home(str(isolated))

        assert "XDG_CONFIG_HOME" not in env
        assert os.environ["XDG_CONFIG_HOME"] == str(real_xdg)
        assert not (isolated / ".config").exists()

    def test_the_hint_names_the_reserve_and_its_absolute_fix(self):
        """`chain-build`'s remedy stays the sandbox-first hint until the
        failure output actually carries `Cache too full` - the finding
        that would fire on this box before UX-805, 0.2 GB from green."""
        import tools.bga_doctor as doctor

        ordinary = doctor._chain_build_remedy(["some other bst error"])
        assert "reserved-disk-space" not in ordinary

        hinted = doctor._chain_build_remedy(["[main:base.bst] FAILURE Staging local files into CAS", "Cache too full"])
        assert "reserved-disk-space" in hinted
        assert "5%" in hinted

    @pytest.mark.bst
    def test_the_chain_reports_every_link_in_order(self):
        """The acceptance: each link named, in chain order, with its own
        verdict."""
        import shutil

        import tools.bga_doctor as doctor

        for tool in ("bst", "bwrap"):
            if not shutil.which(tool):
                pytest.skip(f"{tool} not on PATH")
        if doctor._find_stageable_runtime() is None:
            pytest.skip("examples/01 is not staged - run examples/stage_runtimes.sh")

        findings = doctor.check_capture_chain()

        ids = [f["id"] for f in findings]
        assert ids[:3] == ["chain-shim-exec", "chain-build", "chain-shim-reached"], ids
        assert ids[-1] == "chain-records", ids
        assert all(f["status"] in (OK, WARN) for f in findings), findings

    @pytest.mark.bst
    def test_a_static_runtime_warns_rather_than_failing(self):
        """The probe's runtime is busybox, which the LD_PRELOAD hook
        structurally cannot see - so the spine answers instead. That is
        the blind spot being covered, working; reporting it as a broken
        chain would fail every machine where everything is fine."""
        import shutil

        import tools.bga_doctor as doctor

        if not shutil.which("bst") or doctor._find_stageable_runtime() is None:
            pytest.skip("bst or a staged runtime is missing")

        records = [f for f in doctor.check_capture_chain() if f["id"] == "chain-records"]

        assert records and records[0]["status"] in (OK, WARN)
        if records[0]["status"] == WARN:
            assert "spine" in records[0]["remedy"]


class TestBstBesideTheConsoleScriptButNotOnPath:
    """Found by `installed-capture`'s first run: invoking `bga` by its
    full path — `/venv/bin/bga` — does *not* put that venv's `bin` on
    PATH, so a `bst` installed right beside it is invisible to
    `shutil.which` and to every subprocess the capture launches.

    "Not installed" and "installed next to me and not on PATH" are
    different problems, and only one is fixed by installing something."""

    def test_a_sibling_bst_is_named_rather_than_missed(self, tmp_path, monkeypatch):
        import tools.bga_doctor as doctor

        venv_bin = tmp_path / "bin"
        venv_bin.mkdir()
        (venv_bin / "bst").write_text("#!/bin/sh\nexit 0\n")
        (venv_bin / "bst").chmod(0o755)
        monkeypatch.setattr(doctor.sys, "executable", str(venv_bin / "python3"))
        monkeypatch.setattr(doctor.shutil, "which", lambda name: None)

        finding = doctor.check_bst()

        assert finding["status"] == FAIL
        assert str(venv_bin / "bst") in finding["summary"]
        assert "activate" in finding["remedy"]
        assert "pip install" not in finding["remedy"], (
            "telling a user to install what is already beside the binary "
            "they just ran is how a diagnostic loses its reader"
        )

    def test_with_no_bst_anywhere_the_install_remedy_stands(self, tmp_path, monkeypatch):
        import tools.bga_doctor as doctor

        monkeypatch.setattr(doctor.sys, "executable", str(tmp_path / "python3"))
        monkeypatch.setattr(doctor.shutil, "which", lambda name: None)

        finding = doctor.check_bst()

        assert finding["status"] == FAIL
        assert "pip install" in finding["remedy"]


class TestScratchAndTmpdirChecks:
    """UX-155: the two conditions that produced a real field report."""

    def test_a_relative_tmpdir_fails_and_the_remedy_names_the_error(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("TMPDIR", "rel_tmp")
        found = _by_id(check_scratch(None), "tmpdir-absolute")
        assert found["status"] == FAIL
        assert "mkdtemp" in found["remedy"], (
            "the remedy should quote the error buildbox-casd prints, since that is the string the user will search for"
        )
        assert str(tmp_path) in found["remedy"]

    def test_an_absolute_tmpdir_passes(self, monkeypatch):
        monkeypatch.setenv("TMPDIR", "/var/tmp/mine")
        assert _by_id(check_scratch(None), "tmpdir-absolute")["status"] == OK

    def test_an_unset_tmpdir_is_reported_not_omitted(self, monkeypatch):
        """A check that silently vanishes reads as one that passed."""
        monkeypatch.delenv("TMPDIR", raising=False)
        assert _by_id(check_scratch(None), "tmpdir-absolute")["status"] == OK

    def test_it_reports_that_it_can_execute_from_the_projects_scratch(self, tmp_path):
        found = _by_id(check_scratch(str(tmp_path)), "scratch-executable")
        assert found["status"] == OK

    def test_probing_leaves_no_bga_directory_behind(self, tmp_path):
        """Doctor is read-only by contract. The first version of this probe
        reused the capture's own `capture_scratch`, which creates `.bga/`
        and the store's `.gitignore` inside it - `TestItNeverChangesAnything`
        caught it, and this pins the specific trap."""
        (tmp_path / "project.conf").write_text("name: x\n")
        assert _by_id(check_scratch(str(tmp_path)), "scratch-executable")["status"] == OK
        assert not (tmp_path / ".bga").exists()
        assert sorted(p.name for p in tmp_path.iterdir()) == ["project.conf"]

    def test_it_does_not_create_a_bga_directory_in_a_path_that_is_not_one(self, tmp_path):
        """Probing used to `makedirs` the whole chain, leaving `.bga` behind in
        a directory the user only mistyped."""
        missing = tmp_path / "not-a-project"
        found = _by_id(check_scratch(str(missing)), "scratch-executable")
        assert found["status"] == SKIP
        assert not missing.exists()


@pytest.mark.skipif(shutil.which("clang") is None, reason="no clang on PATH")
def test_doctor_names_the_compiler_cc_names(tmp_path, monkeypatch):
    """UX-1374: `CC=clang` is the compiler doctor builds the hook with and names."""
    from tools.native_trace import prebuilt as native_prebuilt

    monkeypatch.setattr(native_prebuilt, "PREBUILT_DIR", str(tmp_path / "absent"))
    monkeypatch.setenv("CC", "clang")
    check = check_compiler()
    assert check["status"] in (OK, WARN), check
    assert shutil.which("clang") in check["summary"]
