"""`UX-1661`: each condition that restarts a shim-file reader at byte 0 is named in the protocol page's paragraph."""

import ast
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[2]
IO = REPO / "tools" / "jobserver" / "_io.py"
PROTOCOL = REPO / "docs" / "design" / "jobserver-protocol.md"

#: Each comparison `_same_rows` makes, and the words the paragraph must carry for it.
CONDITIONS = {
    "cursor.file != (stat.st_dev, stat.st_ino)": "another inode",
    "stat.st_size < cursor.offset": "shorter than the offset",
    "handle.read(len(cursor.last)) == cursor.last": "no longer where it read them",
}


def _function(tree, name):
    found = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1, f"_io.py defines {name} {len(found)} time(s)"
    return found[0]


def _comparisons(function):
    """Each comparison in the function but a None test, which only asks whether a field was set."""
    return [
        ast.unparse(node)
        for node in ast.walk(function)
        if isinstance(node, ast.Compare)
        and not any(isinstance(side, ast.Constant) and side.value is None for side in node.comparators)
    ]


def _paragraph():
    text = PROTOCOL.read_text()
    start = text.index("Beside the ledger, a shim writes three things the brokers read")
    return " ".join(text[start : text.index("\n\n", start)].split())


def test_every_restart_condition_is_named():
    comparisons = _comparisons(_function(ast.parse(IO.read_text()), "_same_rows"))
    assert comparisons, "no comparison read from _same_rows"
    unknown = [text for text in comparisons if text not in CONDITIONS]
    assert not unknown, f"_same_rows restarts a reader on {unknown}, which the protocol page does not name"
    paragraph = _paragraph()
    missing = [CONDITIONS[text] for text in comparisons if CONDITIONS[text] not in paragraph]
    assert not missing, f"the shim-files paragraph does not say {missing}"


def test_the_bytes_kept_and_the_digest_are_stated():
    tree = ast.parse(IO.read_text())
    kept = [
        node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_ROW_CHECK" for t in node.targets)
    ]
    assert kept, "_ROW_CHECK is not a module constant of _io.py"
    paragraph = _paragraph()
    assert f"last {kept[0]} bytes" in paragraph
    _function(tree, "fresh")
    assert "not applied again" in paragraph
