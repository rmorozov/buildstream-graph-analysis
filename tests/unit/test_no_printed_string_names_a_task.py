"""UX-3733: what `bga` prints names no task number, and each Direction names the commands it is met in."""

import pathlib
import re

import pytest

from bga import needs
from bga.cli import main
from tests.unit.test_the_directions_are_in_order import _sections
from tests.unit.test_the_help_names_no_file_the_package_lacks import _printable_strings

REPO = pathlib.Path(__file__).resolve().parents[2]
TASK = re.compile(r"\bUX-\d+")
#: What an installed `bga` runs: the package, and the tools its commands dispatch to with the modules those print through.
MODULES = [
    path
    for folder, names in (("bga", ("",)), ("tools", ("bga_", "bst_", "native_trace", "_run_context", "gen_synthetic")))
    for path in sorted((REPO / folder).rglob("*.py"))
    if path.relative_to(REPO / folder).parts[0].startswith(names) and path.name != "bga_release_notes.py"
] + sorted((REPO / "tools/reuse").rglob("*.py"))


def test_the_scan_reads_the_modules_that_print():
    names = {path.name for path in MODULES}
    assert {"cli.py", "text.py", "bga_snapshot.py", "bga_doctor.py", "bst_native_build_tracer.py"} <= names
    assert TASK.search(" ".join(_printable_strings(REPO / "tools/jobserver_preflight.py"))), (
        "the reading finds none at all"
    )


@pytest.mark.parametrize("path", MODULES, ids=lambda path: str(path.relative_to(REPO)))
def test_no_printed_string_names_a_task(path):
    if not TASK.search(path.read_text(encoding="utf-8")):
        return
    assert [said[:120] for said in _printable_strings(path) if TASK.search(said)] == []


@pytest.mark.parametrize("command", [None, *needs.NEEDS])
def test_no_help_names_a_part_of_the_specification(command, capsys):
    with pytest.raises(SystemExit):
        main([*([command] if command else []), "--help"])
    said = capsys.readouterr().out
    assert said and not re.search(r"\bParts? \d", said)


def test_every_direction_names_its_commands():
    for number, body in _sections().items():
        [said] = re.findall(r"^\*\*Commands:\*\* (.+)\.$", body, re.M)
        named = re.findall(r"`bga ([a-z][a-z-]+)", said)
        assert named or said.startswith("none; "), (number, said)
        assert set(named) <= set(needs.NEEDS), (number, named)
