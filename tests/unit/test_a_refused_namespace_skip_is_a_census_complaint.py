"""`UX-1953`: a namespace guard skips in its body when `unshare` is refused, where the setup census never reads.
Under `BGA_EXPECT_DEV` a whole run fails on it; off CI a host may refuse namespaces and stays green."""

import os
import pathlib
import re
import subprocess
import sys

import conftest
import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
ONE_FILE = "test_an_end_closes_only_the_process_it_names.py"  # the timens and r7 cases
REFUSED = ("this host cannot make a time namespace (CAP_SYS_ADMIN)", "unshare cannot make a pid namespace on this host")
# A reason that names a namespace and is not a refusal of one, with why.
NOT_A_REFUSAL = {
    "a forced pid and a foreign /proc need root, unshare and nsenter": "asks for root; a setup skip on CI's runner",
    "needs root, unshare -m, setpriv, nsenter and a hidepid proc mount": "asks for root; a setup skip on CI's runner",
}


@pytest.mark.parametrize(
    "expect_dev, workers",
    [("1", ["-p", "no:xdist"]), ("1", ["-n", "2"]), ("", ["-p", "no:xdist"])],
    ids=["under BGA_EXPECT_DEV", "under it with xdist, as CI runs", "off CI"],
)
def test_a_whole_run_whose_unshare_is_refused(tmp_path, expect_dev, workers):
    """A real `pytest tests` run narrowed by `python_files`, so the census reads it as whole."""
    unshare = tmp_path / "unshare"
    unshare.write_text("#!/bin/sh\necho 'unshare: unshare failed: Operation not permitted' >&2\nexit 1\n")
    unshare.chmod(0o755)
    env = {**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ['PATH']}", "BGA_EXPECT_DEV": expect_dev}
    argv = [sys.executable, "-m", "pytest", "tests", "-o", f"python_files={ONE_FILE}", "-m", "not lab_root"]
    argv += [*workers, "-p", "no:cacheprovider", "-q", "-rs", "--basetemp", str(tmp_path / "base")]
    done = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, text=True, timeout=280)
    assert " skipped" in done.stdout and all(r in done.stdout for r in REFUSED), done.stdout[-1500:]
    if expect_dev:
        assert done.returncode == 1 and "skip census" in done.stdout, done.stdout[-1500:]
        assert all(f"skipped in their body for {r!r}" in done.stdout for r in REFUSED), done.stdout[-1500:]
    else:
        assert done.returncode == 0 and "skip census" not in done.stdout, done.stdout[-1500:]


@pytest.mark.parametrize("reason", sorted(conftest.NAMESPACE_SKIP_REASONS))
def test_one_body_skip_for_a_named_reason_complains(monkeypatch, reason):
    monkeypatch.setenv("BGA_EXPECT_DEV", "1")
    assert conftest.namespace_complaints({reason: 1, "no real capture in this tree": 9}) != []
    assert len(conftest.namespace_complaints({reason: 1})) == 1


def test_every_declared_namespace_reason_is_named_or_excused():
    """A new refusal reason is declared in `KNOWN_SKIP_REASONS` first; this asks for it here too."""
    names = re.compile(r"\bunshare\b|\bnamespace\b")
    declared = {reason for reason in conftest.KNOWN_SKIP_REASONS if names.search(reason)}
    assert declared == conftest.NAMESPACE_SKIP_REASONS | set(NOT_A_REFUSAL), declared ^ (
        conftest.NAMESPACE_SKIP_REASONS | set(NOT_A_REFUSAL)
    )
