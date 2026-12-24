"""UX-3225: `snapshot --help` states each trace flag's default, the one a new project captures with."""

import contextlib
import io

import pytest

from tools import bga_snapshot

SAYS = {
    "trace_opens": ("--trace-opens ", {True: "On by default", False: "Off by default"}.get),
    "trace_spine": ("--trace-spine ", "Default {};".format),
}


def _help_of(flag):
    """The one flag's help, joined, from the rendered screen."""
    screen = io.StringIO()
    with contextlib.redirect_stdout(screen), pytest.raises(SystemExit):
        bga_snapshot.create_parser().parse_args(["--help"])
    lines = screen.getvalue().split("\noptions:\n", 1)[1].splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("  " + flag))
    block = [lines[start]]
    for line in lines[start + 1 :]:
        if not line.startswith("      "):
            break
        block.append(line)
    return " ".join(" ".join(line.split()) for line in block)


@pytest.mark.parametrize("key", sorted(SAYS))
def test_the_help_states_the_default_a_new_project_gets(key, tmp_path):
    (tmp_path / "project.conf").write_text("name: new\n", encoding="utf-8")
    applied = bga_snapshot._sticky_config(str(tmp_path), bga_snapshot.create_parser().parse_args([]))
    flag, phrase = SAYS[key]
    said = _help_of(flag)
    assert phrase(applied[key]) in said, said
    assert "the last choice is remembered." in said, said


def test_one_constant_names_both_defaults():
    assert set(bga_snapshot.STICKY_DEFAULTS) == set(SAYS)
    recorded = bga_snapshot._capture_context("/p", ["bst", "build", "a.bst"], {}).splitlines()
    assert {"trace_opens=true", "trace_spine=auto"} <= set(recorded), recorded
