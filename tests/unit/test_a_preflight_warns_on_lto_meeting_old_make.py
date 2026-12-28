"""UX-883: UX-878's compiler-safe scrub is silent - the operator only
learns an element was narrowed by hitting the ICE or reading round
docs. This guards `lto_preflight_warnings` directly (the four input
classes) and once through `run_traced_build` itself (Popen faked, the
shim's own artifacts written the way a real sandbox would), so the
warning is proven on the actual emit path, not a re-derivation of it.
"""

import json
import os

from tools import bst_native_build_tracer as tracer
from tools.native_trace.bwrap_shim import _make_words


def _decision(element, policy, kind="cmake", make=None):
    row = {"element": element, "max_jobs": 4, "decision": "joined", "kind": kind, "policy": policy}
    return row | _make_words({"version": make})


class TestLtoPreflightWarnings:
    def test_a_scrubbed_policy_on_make_4_3_warns(self):
        """`cargo` rather than `cmake_meson`: UX-913 left the scrub in
        place only for the policies with no shim between an unwrapped
        client and MAKEFLAGS, and this is the line that names it."""
        lines = tracer.lto_preflight_warnings([_decision("core.bst", "cargo", make="GNU Make 4.3")])

        assert len(lines) == 1
        assert "core.bst" in lines[0]
        assert "make >=4.4" in lines[0]

    def test_a_shim_defused_policy_on_make_4_3_says_the_auth_was_kept(self):
        """UX-913's other side. Silence here would be the defect this row
        was filed for: a reader could not tell an engaged mode from a
        warning that stopped firing, which is how eight CI pairs carried
        `peak 2` with nobody reading them."""
        lines = tracer.lto_preflight_warnings([_decision("core.bst", "cmake_meson", make="GNU Make 4.3")])

        assert len(lines) == 1
        assert "core.bst" in lines[0]
        assert "keeps its jobserver auth" in lines[0]
        assert "scrubbed" not in lines[0]

    def test_make_4_4_gets_no_warning(self):
        lines = tracer.lto_preflight_warnings([_decision("core.bst", "cmake_meson", make="GNU Make 4.4")])

        assert lines == []

    def test_a_non_compiler_kind_on_make_4_3_gets_no_warning(self):
        lines = tracer.lto_preflight_warnings([_decision("core.bst", "make", kind="make", make="GNU Make 4.3")])

        assert lines == []

    def test_boundary_exactly_4_4_is_no_warning(self):
        """The cutoff `style_for_make_version` shares with UX-874/878:
        4.4 parses `fifo:` fine, so there is nothing to scrub."""
        lines = tracer.lto_preflight_warnings([_decision("core.bst", "jobs_env", make="GNU Make 4.4.0")])

        assert lines == []

    def test_two_elements_same_kind_and_version_each_get_one_line(self):
        lines = tracer.lto_preflight_warnings(
            [_decision("a.bst", "cargo", make="GNU Make 4.3"), _decision("b.bst", "cargo", make="GNU Make 4.3")]
        )

        assert len(lines) == 2
        assert any("a.bst" in line for line in lines)
        assert any("b.bst" in line for line in lines)

    def test_a_repeated_decision_row_for_one_element_dedupes(self):
        lines = tracer.lto_preflight_warnings(
            [
                _decision("core.bst", "cmake_meson", make="GNU Make 4.3"),
                _decision("core.bst", "cmake_meson", make="GNU Make 4.3"),
            ]
        )

        assert len(lines) == 1

    def test_a_row_that_names_no_make_is_silent_not_a_re_probe(self):
        """No FIFO, or a sandbox whose make was never asked - this reads, it never shells out."""
        lines = tracer.lto_preflight_warnings([_decision("core.bst", "cmake_meson")])

        assert lines == []

    def test_a_forced_auth_was_not_scrubbed(self):
        row = _decision("core.bst", "cargo", make="GNU Make 4.3")
        assert tracer.lto_preflight_warnings([row | {"forced_style": "fd", "forced_by": "command_line"}]) == []

    def test_one_shared_name_hides_no_line_of_the_other_kind(self):
        """UX-3360: under a shared build root every element has one name."""
        rows = [_decision("root", "cmake_meson", make="GNU Make 4.3"), _decision("root", "cargo", make="GNU Make 4.3")]
        kept, scrubbed = tracer.lto_preflight_warnings(rows)
        assert "keeps its jobserver auth" in kept and "scrubbed" in scrubbed


class TestLtoPreflightThroughRunTracedBuild:
    """The emit path itself: `Popen` faked to stand in for the real
    sandbox build, but writing the same `jobserver_decisions.jsonl` a real
    one leaves in `bind_dir` - `run_traced_build` reads it exactly the way a real capture would."""

    def _run(self, tmp_path, monkeypatch, decisions, **how):
        project = tmp_path / "proj"
        project.mkdir()
        raw_log = tmp_path / "trace.log"
        monkeypatch.setattr(tracer, "compile_hook", lambda d: None)
        monkeypatch.setattr(tracer, "compile_token", lambda d: None)
        monkeypatch.setattr(tracer, "compile_jsgate", lambda d: None)
        monkeypatch.setattr(tracer, "install_bwrap_shim", lambda d: "/usr/bin/bwrap")
        monkeypatch.setattr(tracer, "write_bwrap_shim", lambda d: os.path.join(d, "bwrap"))
        monkeypatch.setattr(tracer, "probe_bwrap_shim", lambda p: None)

        def fake_popen(cmd, cwd=None, env=None, **kwargs):
            jobserver_fifo = env["BST_TRACE_JOBSERVER"]
            bind_dir = os.path.dirname(jobserver_fifo)
            with open(os.path.join(bind_dir, "jobserver_decisions.jsonl"), "w", encoding="utf-8") as handle:
                for row in decisions:
                    handle.write(json.dumps(row) + "\n")

            class _Proc:
                def wait(self):
                    return 0

            return _Proc()

        monkeypatch.setattr(tracer.subprocess, "Popen", fake_popen)
        tracer.run_traced_build(str(project), ["bst", "build", "x.bst"], str(raw_log), jobserver=4, **how)

    def test_stderr_names_the_element_and_the_remedy(self, tmp_path, monkeypatch, capsys):
        self._run(
            tmp_path,
            monkeypatch,
            [
                _decision("core.bst", "cargo", make="GNU Make 4.3"),
            ],
        )

        err = capsys.readouterr().err
        assert "core.bst" in err
        assert "make >=4.4" in err

    def test_a_capture_that_injects_nothing_says_nothing_of_it(self, tmp_path, monkeypatch, capsys):
        self._run(tmp_path, monkeypatch, [_decision("core.bst", "cargo", make="GNU Make 4.3")], no_inject=True)
        assert "scrubbed" not in capsys.readouterr().err

    def test_stderr_carries_the_kept_auth_line_too(self, tmp_path, monkeypatch, capsys):
        """The capture's own warnings are the only place a reader sees
        this decision (UX-913), so the shim route has to reach stderr by
        the same path the scrub line does."""
        self._run(
            tmp_path,
            monkeypatch,
            [
                _decision("core.bst", "cmake_meson", make="GNU Make 4.3"),
            ],
        )

        err = capsys.readouterr().err
        assert "keeps its jobserver auth" in err

    def test_make_4_4_prints_nothing(self, tmp_path, monkeypatch, capsys):
        self._run(
            tmp_path,
            monkeypatch,
            [
                _decision("core.bst", "cmake_meson", make="GNU Make 4.4"),
            ],
        )

        err = capsys.readouterr().err
        assert "core.bst" not in err

    def test_a_non_compiler_kind_prints_nothing(self, tmp_path, monkeypatch, capsys):
        self._run(
            tmp_path,
            monkeypatch,
            [
                _decision("core.bst", "make", kind="make", make="GNU Make 4.3"),
            ],
        )

        err = capsys.readouterr().err
        assert "core.bst" not in err
