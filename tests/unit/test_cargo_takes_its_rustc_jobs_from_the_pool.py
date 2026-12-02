"""UX-1482: cargo under a real make, as a jobserver client - the rustc compiles
of an 8-crate offline workspace never pass `-jN` at any instant (the pinned make 4.4 on
`--jobserver-style=pipe` and `fifo`), and make finds every token home. Without `+` make
closes the fds and cargo builds outside the pool (make 4.3 also has it say it cannot join).
A RUSTC_WRAPPER logs each real crate compile (`--crate-name`, not cargo's
`___` target probe) in the shared meter's format.
"""

import os
import subprocess

import pytest

from tests import jobserver_peak

pytestmark = pytest.mark.timeout(120)

WRAPPER = """#!/bin/sh
case " $* " in *" --crate-name ___ "*) exec "$@" ;; *" --crate-name "*) ;; *) exec "$@" ;; esac
echo "$MAKEFLAGS" > "$WIDTHS_LOG.flags"
echo "$(date +%s.%N) +1" >> "$WIDTHS_LOG"
sleep 0.3
"$@"
rc=$?
echo "$(date +%s.%N) -1" >> "$WIDTHS_LOG"
exit $rc
"""
LEAVES = 7


def _workspace(root):
    members = [f"leaf{i}" for i in range(LEAVES)] + ["app"]
    (root / "Cargo.toml").write_text(f"[workspace]\nresolver = \"2\"\nmembers = {members!r}\n".replace("'", '"'))
    for name in members:
        crate = root / name
        (crate / "src").mkdir(parents=True)
        deps = "".join(f'leaf{i} = {{ path = "../leaf{i}" }}\n' for i in range(LEAVES)) if name == "app" else ""
        (crate / "Cargo.toml").write_text(
            f'[package]\nname = "{name}"\nversion = "0.1.0"\nedition = "2021"\n\n[dependencies]\n{deps}'
        )
        (crate / "src/lib.rs").write_text("pub fn f() -> u32 { 1 }\n")
    (root / "Makefile").write_text("")


def _build(tmp_path, style, jobs, plus, extra_env=None):
    ws = tmp_path / "ws"
    ws.mkdir()
    _workspace(ws)
    log = tmp_path / "widths.log"
    log.write_text("")
    wrapper = tmp_path / "rustc-wrapper"
    wrapper.write_text(WRAPPER)
    wrapper.chmod(0o755)
    (ws / "Makefile").write_text(f"all:\n\t{'+' if plus else ''}cargo build --offline --workspace\n.PHONY: all\n")
    env = jobserver_peak.clean_env([])
    env.pop("CARGO_BUILD_JOBS", None)
    env.update(
        RUSTC_WRAPPER=str(wrapper),
        WIDTHS_LOG=str(log),
        CARGO_TARGET_DIR=str(tmp_path / "target"),
        CARGO_HOME=str(tmp_path / "cargo-home"),
        RUSTUP_HOME=os.environ.get("RUSTUP_HOME", os.path.expanduser("~/.rustup")),
        **(extra_env or {}),
    )
    make = str(jobserver_peak.client("make"))  # the pinned 4.4: the style is the test's, not the host make's
    cmd = [make, f"-j{jobs}", f"--jobserver-style={style}", "-C", str(ws)]
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=110)
    assert proc.returncode == 0, proc.stderr
    top, widths, running = jobserver_peak.peak(log)
    assert running == 0
    assert len(widths) == LEAVES + 1, f"{len(widths)} crate compiles, not {LEAVES + 1}"
    return top, proc.stderr, (tmp_path / "widths.log.flags").read_text()


@pytest.mark.parametrize("flavour", ["pipe", "fifo"])
@pytest.mark.parametrize("jobs", [2, 3])
def test_a_plus_recipe_keeps_rustc_under_the_ceiling(tmp_path, flavour, jobs):
    top, stderr, flags = _build(tmp_path, flavour, jobs, plus=True)
    assert ("jobserver-auth=fifo:" in flags) == (flavour == "fifo"), f"make did not speak {flavour}: {flags}"
    assert 2 <= top <= jobs, f"{top} rustc at once under -j{jobs} ({flavour}): over the ceiling, or never pooled"
    assert "jobserver tokens" not in stderr, "make counted its tokens home and found a gap"
    assert "failed to connect to jobserver" not in stderr


def test_a_line_without_plus_builds_outside_the_pool(tmp_path):
    top, _, _ = _build(tmp_path, "pipe", 2, plus=False, extra_env={"CARGO_BUILD_JOBS": str(LEAVES + 1)})
    assert top > 2, f"{top} rustc at once: the pool did not bind it"
