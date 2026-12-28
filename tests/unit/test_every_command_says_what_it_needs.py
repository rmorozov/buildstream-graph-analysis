"""UX-3311, UX-3312, UX-3313: one table says what each command needs, and the help and the guides print it."""

import argparse
import contextlib
import io
import pathlib
import re
import shutil

import pytest

from bga import needs, tools_dispatch
from bga.cli import create_parser, main
from tools import bga_timeline
from tools.bga_snapshot import create_parser as snapshot_parser

REPO = pathlib.Path(__file__).resolve().parents[2]

#: `UX-3312`: the switches each `snapshot` group holds; `--project`, `--no-compare` and `--no-progress` stand outside.
SNAPSHOT_GROUPS = {
    "record": {"trace_opens", "trace_spine", "recc_metrics", "no_keep_raw", "diagnose", "no_inject"},
    "change": {
        "inhibit", "jobserver", "jobserver_auth", "plan", "jobserver_auth_override",
        "lto_cap", "wrapper_dir", "wrapper_dir_mode", "bst_patch", "fresh_cache", "jobserver_fit",
    },
    "read or prune": {
        "list", "aggregate", "blend", "capacity", "format", "bundles",
        "prune", "keep", "older_than", "max_store", "dry_run",
    },
}  # fmt: skip


def _help(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), pytest.raises(SystemExit):
        main([*argv, "--help"])
    return out.getvalue()


def _native():
    [commands] = [a for a in create_parser()._actions if isinstance(a, argparse._SubParsersAction)]
    return set(commands.choices)


def _grouped(text):
    """`{heading: [command, ...]}` as `bga --help` prints it."""
    found, heading = {}, None
    for row in text.splitlines():
        if row in needs.GROUPS.values():
            heading = row
        elif heading and (named := re.match(r"  ([a-z][a-z-]+)  ", row)):
            found.setdefault(heading, []).append(named[1])
        else:
            heading = None
    return found


class TestTheTableIsTheCommands:
    def test_it_holds_every_command_and_no_other(self):
        assert set(needs.NEEDS) | set(needs.RENAMED) == _native() | set(tools_dispatch.TOOL_ALIASES)
        assert not set(needs.NEEDS) & set(needs.RENAMED)

    def test_the_help_prints_each_under_its_own_group(self):
        expected = {
            heading: [name for name, (group, _need) in needs.NEEDS.items() if group == key]
            for key, heading in needs.GROUPS.items()
        }
        assert _grouped(_help()) == expected

    def test_a_need_fits_its_line(self):
        assert [name for name in needs.NEEDS if len(needs.line(name)) > 96] == []


def _capacity(project, name, capsys):
    capsys.readouterr()
    command, flag, *value = name.replace("N,RATE", "4,300").split()
    assert main([command, "--project", str(project), flag, *value]) == 0
    return capsys.readouterr().out


class TestASwitchThatAnswersAnotherQuestion:
    """UX-3700: `snapshot` takes a capture; `--capacity` reads the store, and stands with the commands that do."""

    @pytest.mark.parametrize("name", needs.SWITCHES)
    def test_it_stands_under_the_group_of_what_it_needs(self, name):
        group, said, _need = needs.SWITCHES[name]
        block = _help().split(needs.GROUPS[group] + "\n", 1)[1]
        assert f"  {name}  {said}" in block.split(":\n", 1)[0].splitlines()

    @pytest.mark.parametrize("name", needs.SWITCHES)
    def test_it_answers_from_finished_captures_alone(self, tmp_path, monkeypatch, capsys, name):
        monkeypatch.setenv("PATH", str(tmp_path))  # no `bst`
        project = tmp_path / "project"
        assert main(["gen-synthetic", "--store", str(project)]) == 0
        short = _capacity(project, name, capsys)
        assert "3 are needed" in short, "two captures already answer: the need says three"
        runs = sorted((project / ".bga" / "runs").iterdir())
        shutil.copytree(runs[-1], runs[-1].with_name("20991231T000000Z"))
        assert "are needed" not in _capacity(project, name, capsys)


class TestEachHelpOpensWithItsNeed:
    @pytest.mark.parametrize("command", [*needs.NEEDS, *needs.RENAMED])
    def test_a_command(self, command):
        said = _help(command)
        assert said.startswith(needs.line(command) + "\nusage: ")
        assert said.count("Needs: ") == 1

    @pytest.mark.parametrize("named", [*needs.SUBCOMMANDS, "capture run", "jobserver doctor"])
    def test_a_subcommand(self, named):
        assert _help(*named.split()).startswith(needs.line(*named.split()) + "\nusage: ")

    def test_help_asked_of_the_wrapped_build_is_the_builds(self):
        """`bga snapshot -- bst --help` and `bga wrap . log -- bst build --help` belong to the command after `--`."""
        for argv in (["snapshot", "--", "--help"], ["wrap", ".", "log", "--", "bst", "--help"], ["snapshot", "--"]):
            assert tools_dispatch._help_asked(argv) is None


def test_timeline_names_the_file_each_format_writes():
    """`UX-3314`."""
    said = " ".join(_help("timeline").split())
    names = bga_timeline.DEFAULT_OUTPUT
    assert f"Default: `{names['trackevent']}` in the snapshot (`{names['chrome']}` with `--format chrome`)" in said
    assert "for a bundle, in the current directory" in said


class TestSnapshotGroupsItsSwitches:
    def test_every_switch_is_in_the_group_that_says_what_it_does(self):
        parser = snapshot_parser()
        held = {group.title: {a.dest for a in group._group_actions} for group in parser._action_groups}
        for start, expected in SNAPSHOT_GROUPS.items():
            [title] = [t for t in held if t.startswith(start)]
            assert held.pop(title) == expected
        assert set().union(*held.values()) == {"cmd", "help", "project", "no_compare", "no_progress"}


class TestTheDocumentsPrintTheTable:
    def test_the_cli_guide_holds_it_whole(self):
        assert needs.table() in (REPO / "docs/guides/cli.md").read_text(encoding="utf-8")

    def test_the_readme_lists_each_command_for_what_it_needs(self):
        section = (REPO / "README.md").read_text(encoding="utf-8").split("### What you can do with what you have", 1)[1]
        rows = dict(re.findall(r"^\| (.+?) \| (.+) \|$", section.split("```", 1)[0], re.M))
        groups = {
            "one capture": needs.READ,
            "two or more captures": needs.COMPARE,
            "a project in git, no `bst`": needs.BEFORE,
            "a project built here before": needs.BEFORE,
            "`bga` alone": needs.BEFORE,
        }
        for have, group in groups.items():
            named = [w for w in re.findall(r"`(?:bga )?([a-z][a-z-]+)", rows.pop(have)) if w in needs.NEEDS]
            assert named and {needs.NEEDS[name][0] for name in named} == {group}, (have, named)
        assert set(rows) == {"you have", "a project, `bst` and `bubblewrap`"}
        assert "bga doctor" in rows["a project, `bst` and `bubblewrap`"]
