"""UX-3730, UX-3732: `bga --help` lists first each role's question, and a command's help ends with the settings no switch names."""

import contextlib
import io
import pathlib
import re

import pytest

from bga import needs
from bga.build_rate import CONFIG_KEY
from bga.cli import main
from bga.report import rate
from tools import _run_context_common as common

REPO = pathlib.Path(__file__).resolve().parents[2]


def _help(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), pytest.raises(SystemExit):
        main([*argv, "--help"])
    return out.getvalue()


def _roles():
    """`{role id: its question}` from `roles.md`'s table."""
    lines = (REPO / "docs/design/roles.md").read_text(encoding="utf-8").splitlines()
    [header] = [line for line in lines if line.startswith("| # | role |")]
    at = [cell.strip() for cell in header.strip("|").split("|")].index("the question they bring")
    return {m[1]: line.strip("|").split("|")[at].strip() for line in lines if (m := re.match(r"\| (R\d) \|", line))}


def test_the_help_asks_what_the_role_model_says_each_role_asks():
    assert {role: question for role, (question, _commands) in needs.ASKS.items()} == _roles()


def test_the_help_opens_with_every_question_before_any_command():
    said = _help()
    block = said.split(needs.ASKS_HEADING + "\n", 1)[1].splitlines()[: len(needs.ASKS)]
    for row, (question, commands) in zip(block, needs.ASKS.values()):
        assert row.startswith(f"  {question} ") and row.endswith(f"  {commands}"), row
    assert said.index(needs.ASKS_HEADING) < said.index(needs.GROUPS[needs.READ])


def test_the_cli_guide_holds_the_same_questions():
    assert needs.asks_table() in (REPO / "docs/guides/cli.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("role", needs.ASKS)
def test_each_command_and_switch_it_names_exists(role):
    parts = [part.split() for part in needs.ASKS[role][1].split("; ")]
    commands = [words[0] for words in parts if not words[0].startswith("BGA_") and words[0] != "add"]
    assert commands and set(commands) <= set(needs.NEEDS), (role, commands)
    command = None
    for words in parts:
        command = words[0] if words[0] in needs.NEEDS else command
        for word in " ".join(words).replace(",", "").split():
            if word.startswith("--"):
                assert re.search(rf"{word}\b", _help(command)), (role, command, word)


def _set_lines(*named):
    said = _help(*named)
    assert said.rstrip().endswith(needs.settings(*named)), "the settings do not end the help"
    assert said.count("\nSet: ") == 1
    return needs.settings(*named)


@pytest.mark.parametrize("command", ["analyze", "whatif", "view"])
def test_a_command_that_prices_a_saving_names_both_rates(command):
    said = _set_lines(command)
    example = re.search(rf"{rate.ENV_VAR}='([^']+)'", said)
    assert example and "error" not in rate.parse(example[1]), said
    assert f'"{CONFIG_KEY}"' in said


@pytest.mark.parametrize("named", [("snapshot",), ("capture", "run")])
def test_a_command_that_captures_names_the_request_instant(named):
    example = re.search(r"BGA_REQUESTED_AT=(\S+?),", _set_lines(*named))
    assert example and common.requested_at({"BGA_REQUESTED_AT": example[1]})[0], _set_lines(*named)


def test_the_settings_name_commands_that_exist():
    assert set(needs.SETTINGS) <= {*needs.NEEDS, "capture run"}
    assert needs.settings("blast") is None
