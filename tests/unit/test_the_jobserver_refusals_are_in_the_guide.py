"""`UX-1499`: the width and open-file refusals' own words, read from the source, are in `cli.md`."""

import ast
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
CLI = REPO / "docs" / "guides" / "cli.md"
JOBSERVER = REPO / "docs" / "guides" / "jobserver.md"

#: The file and function raising each refusal.
REFUSALS = (
    ("tools/bga_snapshot.py", "_jobserver_value", "ArgumentTypeError"),
    ("tools/bst_native_build_tracer.py", "_jobserver_width", "ArgumentTypeError"),
    ("tools/jobserver/fdlimit.py", "fit_proxies_under_fd_limit", "ValueError"),
)


def _fragments(path, function, exception):
    """The literal text of each `exception(...)` the function raises, f-string holes dropped."""
    tree = ast.parse((REPO / path).read_text())
    [node] = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == function]
    texts = []
    for raise_ in (n for n in ast.walk(node) if isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call)):
        if getattr(raise_.exc.func, "attr", getattr(raise_.exc.func, "id", None)) != exception:
            continue
        texts += [
            c.value.strip(" :;")
            for arg in raise_.exc.args
            for c in ast.walk(arg)
            if isinstance(c, ast.Constant) and isinstance(c.value, str)
        ]
    return [text for text in texts if len(text.split()) >= 2]  # a one-word hole-joiner says nothing


@pytest.mark.parametrize("path,function,exception", REFUSALS)
def test_the_refusal_s_words_are_in_cli_md(path, function, exception):
    fragments = _fragments(path, function, exception)
    assert fragments, f"{path}:{function} raises no {exception} the guard can read"
    if exception == "ArgumentTypeError":
        fragments = [text for text in fragments if "honour" in text]  # the other raise is the non-integer one
        assert fragments, f"{function}: the width refusal no longer says what the pool can honour"
    text = " ".join(CLI.read_text().split())
    missing = [fragment for fragment in fragments if fragment not in text]
    assert not missing, f"cli.md does not carry {path}:{function}'s words {missing}"


def test_jobserver_md_names_both_for_an_operator():
    text = JOBSERVER.read_text()
    assert "`--jobserver 0`" in text and "UX-1465" in text
    assert "`ulimit -n`" in text and "UX-1464" in text
