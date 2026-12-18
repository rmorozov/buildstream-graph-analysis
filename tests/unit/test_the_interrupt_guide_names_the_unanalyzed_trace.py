"""`UX-1443`: the interrupt that analyzes nothing is in `real-project.md`, in the tracer's own words."""

import ast
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[2]
TRACER = REPO / "tools" / "bst_native_build_tracer.py"
GUIDE = REPO / "docs" / "guides" / "real-project.md"


def _strings(node):
    """The literal text of an f-string or a string, its holes dropped."""
    return [c.value for c in ast.walk(node) if isinstance(c, ast.Constant) and isinstance(c.value, str)]


def _function(tree, name):
    [node] = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name]
    return node


def _notice_words():
    tree = ast.parse(TRACER.read_text())
    printed = [
        text
        for call in ast.walk(_function(tree, "main"))
        if isinstance(call, ast.Call) and getattr(call.func, "id", None) == "print"
        for arg in call.args
        for text in _strings(arg)
        if "trace can be analyzed" in text
    ]
    raised = [
        text
        for node in ast.walk(_function(tree, "publish_raw_log"))
        if isinstance(node, ast.Raise)
        and getattr(node.exc, "func", None) is not None
        and getattr(node.exc.func, "id", None) == "PublishInterrupted"
        for text in _strings(node.exc)
    ]
    kept = [text for text in _strings(_function(tree, "publish_raw_log")) if "trace is kept at" in text]
    return printed, raised, kept


def _guide_block():
    text = GUIDE.read_text()
    start = text.index("### If you interrupt it")
    return text[start : text.index("\n## ", start) if "\n## " in text[start:] else len(text)]


def test_the_notice_is_in_the_guide_in_its_own_words():
    printed, raised, kept = _notice_words()
    assert printed and raised and kept, (printed, raised, kept)
    block = _guide_block()
    missing = [text.strip(" ():;\n") for text in printed + raised + kept if text.strip(" ():;\n") not in block]
    assert not missing, f"real-project.md's interrupt section does not carry {missing}"


def test_the_next_step_is_named():
    block = _guide_block()
    assert "bga capture report <kept>" in block and "0600" in block
