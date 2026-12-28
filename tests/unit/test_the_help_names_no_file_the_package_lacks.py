"""UX-3704: the installed package holds no document, so what `bga` prints names one by an address that opens."""

import ast
import pathlib
import re

import pytest

from bga import needs
from tools.reuse import cli as reuse_cli

REPO = pathlib.Path(__file__).resolve().parents[2]
#: The maintainer's own tools run in a checkout.
MODULES = [
    path
    for folder in ("bga", "tools")
    for path in sorted((REPO / folder).rglob("*.py"))
    if not path.name.startswith("dev_") and path.name != "bga_release_notes.py"
]
_NAMED = re.compile(r"(\S*)\bdocs/([\w./-]*\w)?")


def _printable_strings(path):
    """Every string of a module but its docstrings."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    kept = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            first = node.body[0] if node.body else None
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                kept.add(first.value)
    said = []
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            kept.update(node.values)
            said.append("".join(_part(value) for value in node.values))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node not in kept:
            said.append(node.value)
    return said


def _part(value):
    """One part of an f-string as it prints; `needs.DOCS` is the only value the reading knows."""
    if isinstance(value, ast.Constant):
        return value.value
    return needs.DOCS if ast.unparse(value.value) == "needs.DOCS" else "?"


def _dead(text):
    base = needs.DOCS.removesuffix("docs/")
    for before, name in _NAMED.findall(text):
        if not before.endswith(base) or (name and not (REPO / "docs" / name).is_file()):
            yield f"{before}docs/{name}"


def test_no_printed_string_names_a_document_by_its_path():
    dead = {
        str(path.relative_to(REPO)): found
        for path in MODULES
        if (found := [name for text in _printable_strings(path) for name in _dead(text)])
    }
    assert dead == {}


@pytest.mark.parametrize(
    "text, dead",
    [
        ("see docs/guides/cli.md", True),
        (f"see {needs.DOCS}guides/cli.md", False),
        (f"see {needs.DOCS}guides/no-such-page.md", True),
        ("https://example.invalid/docs/guides/cli.md", True),
    ],
)
def test_the_reading_tells_them_apart(text, dead):
    assert bool([*_dead(text)]) is dead


def test_the_address_is_the_projects_own():
    urls = (REPO / "pyproject.toml").read_text(encoding="utf-8")
    assert f'Documentation = "{needs.DOCS}guides/cli.md"' in urls


def test_reuse_prints_its_address_whole(monkeypatch):
    """`UX-3709`: argparse breaks a long line at a hyphen, and the project's name has two."""
    monkeypatch.setenv("COLUMNS", "80")
    assert needs.DOCS + "guides/reuse.md\n" in reuse_cli.parser().format_help()
