"""`UX-1518`: every ledger row kind and controller action a writer emits is in the protocol page, and the reverse.

A writer form the scanner cannot read as a string literal fails the test naming file:line; it is never skipped."""

import ast
import pathlib
import re

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
PROTOCOL = REPO / "docs" / "design" / "jobserver-protocol.md"

#: Every file that writes a ledger row: `.py` for an `"event"` key, `.sh` for `bga_ledger <kind>`.
WRITERS = (
    "tools/jobserver/*.py",
    "tools/native_trace/bwrap_shim.py",
)
#: `UX-1512`: every C writer, read for `ledger_row("<kind>", ...)`.
C_WRITERS = ("tools/jobserver/client/token.c", "tools/jobserver/client/jsgate.c")
#: Every file under these directories is a shell writer, whatever its name.
SHELL_WRITER_DIRS = ("tools/jobserver/client/wrappers",)
CONTROLLER = ("tools/jobserver/controller.py", "PoolController")
#: The `PoolController` methods that decide a control row's action; `tick` delegates to the other two.
ACTION_METHODS = ("tick", "_handle_overload", "_handle_underload", "_handle_in_band", "_own_demand")


def _writer_files():
    files = []
    for pattern in WRITERS:
        matched = sorted(REPO.glob(pattern))
        assert matched, f"writer pattern {pattern} matches no file"
        files += matched
    for directory in SHELL_WRITER_DIRS:
        matched = sorted(path for path in (REPO / directory).rglob("*") if path.is_file())
        assert matched, f"shell writer directory {directory} holds no file"
        files += matched
    for name in C_WRITERS:
        assert (REPO / name).is_file(), f"C writer {name} is not in the tree"
        files.append(REPO / name)
    return files


def _string_kind(value, where):
    assert isinstance(value, ast.Constant) and isinstance(value.value, str), (
        f"{where}: an `event` kind or action the guard cannot read as a string literal: {ast.unparse(value)}"
    )
    return value.value


def _py_kinds_in(source, name):
    """The `event` kind of each dict literal, `dict(event=...)` call and `x["event"] = ...` assignment."""
    kinds = set()
    for node in ast.walk(ast.parse(source)):
        where = f"{name}:{getattr(node, 'lineno', 0)}"
        if isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "event":
                    kinds.add(_string_kind(value, where))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "dict":
            for keyword in node.keywords:
                if keyword.arg == "event":
                    kinds.add(_string_kind(keyword.value, where))
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                is_event = isinstance(target, ast.Subscript) and ast.unparse(target.slice) == "'event'"
                if is_event and node.value is not None:
                    kinds.add(_string_kind(node.value, where))
    return kinds


def _sh_kinds_in(source, name):
    """The kind of each `bga_ledger <kind>` call: bare, `"kind"` or `'kind'`; anything else fails loudly."""
    kinds = set()
    for number, line in enumerate(source.splitlines(), 1):
        if line.lstrip().startswith("#") or re.match(r"\s*bga_ledger\s*\(\)", line):
            continue  # a comment, and the function definition itself
        for call in re.finditer(r"(?<![\w$])bga_ledger(?![\w(])(?P<rest>.*)", line):
            arg = re.match(r"\s+(?:\"([a-z_]+)\"|'([a-z_]+)'|([a-z_]+)(?![\w$\"']))", call["rest"])
            assert arg, (
                f"{name}:{number}: a `bga_ledger` call whose kind the guard cannot read as a literal: {line.strip()}"
            )
            kinds.add(next(group for group in arg.groups() if group))
    return kinds


def _c_kinds_in(source, name):
    """The kind of each `ledger_row(` call: a string literal first argument; anything else fails loudly."""
    source = re.sub(r"/\*.*?\*/|//[^\n]*", lambda m: "\n" * m.group().count("\n"), source, flags=re.S)
    kinds = set()
    for number, line in enumerate(source.splitlines(), 1):
        if re.match(r"\s*(?:static\s+)?(?:int|void)\s+ledger_row\s*\(", line):
            continue  # the function definition itself
        for call in re.finditer(r"(?<!\w)ledger_row\s*\((?P<rest>.*)", line):
            arg = re.match(r'\s*"([a-z_]+)"\s*,', call["rest"])
            assert arg, (
                f"{name}:{number}: a `ledger_row` call whose kind the guard cannot read as a literal: {line.strip()}"
            )
            kinds.add(arg.group(1))
    return kinds


def _kinds_in(path, text, name):
    if path.suffix == ".py":
        return _py_kinds_in(text, name)
    return _c_kinds_in(text, name) if path.suffix == ".c" else _sh_kinds_in(text, name)


def written_kinds(files=None):
    kinds = set()
    for path in files or _writer_files():
        text, name = path.read_text(encoding="utf-8", errors="replace"), path.relative_to(REPO)
        kinds |= _kinds_in(path, text, name)
    return kinds


def _action_values(value, where, in_return):
    """The string literals an action expression can be: a literal, or either branch of a conditional.
    A bare `action` is read in a return (its assignments are scanned in the same method)."""
    if isinstance(value, ast.IfExp):
        return _action_values(value.body, where, in_return) | _action_values(value.orelse, where, in_return)
    if in_return and isinstance(value, ast.Name) and value.id == "action":
        return set()
    return {_string_kind(value, where)}


def _actions_in(source, name, class_name, methods):
    """The string a `tick` step names its move by: `action = x`, `action, reason = x, ...`, `return x, ...`."""
    cls = next(node for node in ast.parse(source).body if isinstance(node, ast.ClassDef) and node.name == class_name)
    actions = set()
    for method in (node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name in methods):
        for node in ast.walk(method):
            where = f"{name}:{getattr(node, 'lineno', 0)}"
            if isinstance(node, ast.Assign):
                target = node.targets[0]
                if isinstance(target, ast.Name) and target.id == "action":
                    actions |= _action_values(node.value, where, False)
                elif isinstance(target, ast.Tuple) and ast.unparse(target.elts[0]) == "action":
                    call = node.value
                    if (
                        isinstance(call, ast.Call)
                        and isinstance(call.func, ast.Attribute)
                        and call.func.attr in methods
                    ):
                        continue  # the decision is made, and scanned, in the method it delegates to
                    first = node.value.elts[0] if isinstance(node.value, ast.Tuple) else node.value
                    actions |= _action_values(first, where, False)
            elif isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple):
                actions |= _action_values(node.value.elts[0], where, True)
    return actions


def written_actions():
    path, name = CONTROLLER
    return _actions_in((REPO / path).read_text(encoding="utf-8"), path, name, ACTION_METHODS)


def _table_names(heading):
    """The backticked first cell of each row of the table under `### <heading>`."""
    text = PROTOCOL.read_text(encoding="utf-8")
    section = re.search(rf"^### {re.escape(heading)}\n(.*?)(?=^#{{2,3}} |\Z)", text, re.S | re.M)
    assert section, f"{PROTOCOL.name} has no '### {heading}' section"
    return set(re.findall(r"^\| `([a-z_]+)` \|", section.group(1), re.M))


def _both_ways(written, documented, what):
    undocumented, unwritten = sorted(written - documented), sorted(documented - written)
    assert not undocumented and not unwritten, (
        f"{what}: written by a writer but not in {PROTOCOL.name}: {undocumented}; "
        f"in {PROTOCOL.name} but written by no writer: {unwritten}"
    )


def test_every_written_row_kind_is_in_the_protocol_and_the_reverse():
    _both_ways(written_kinds(), _table_names("Event rows"), "event kinds")


def test_every_controller_action_is_in_the_protocol_and_the_reverse():
    _both_ways(written_actions(), _table_names("Controller actions"), "controller actions")


def test_the_derivation_reads_each_kind_of_writer():
    kinds = written_kinds()
    assert {"acquire", "grant", "final"} <= kinds, kinds  # the helper, the broker, the pool
    assert {"acquire", "release", "unavailable"} <= written_kinds([REPO / C_WRITERS[0]])
    assert "unavailable" in written_kinds([REPO / SHELL_WRITER_DIRS[0] / "_common.sh"])
    assert {"hold", "add", "withdraw", "withdraw_held"} <= written_actions()


def test_the_protocol_is_versioned():
    assert re.search(r"^\*\*Version:\*\* \d+$", PROTOCOL.read_text(encoding="utf-8"), re.M)


@pytest.mark.parametrize(
    "source",
    [
        'def f(kind):\n    return {"event": kind}\n',
        "x = dict(event=kind)\n",
        'row["event"] = kind\n',
        'x = dict(event="a" if y else "b")\n',
    ],
)
def test_a_python_event_the_scanner_cannot_read_fails_loudly(source):
    with pytest.raises(AssertionError, match=r"w\.py:\d+: an `event` kind or action"):
        _py_kinds_in(source, "w.py")


def test_the_python_forms_that_name_a_kind_are_read():
    source = 'a = {"event": "x"}\nb = dict(event="y")\nc["event"] = "z"\nd = row["event"]\n'
    assert _py_kinds_in(source, "w.py") == {"x", "y", "z"}


@pytest.mark.parametrize("line", ['bga_ledger "$k"', "bga_ledger $k", "bga_ledger", 'bga_ledger "a$b"'])
def test_a_shell_kind_the_scanner_cannot_read_fails_loudly(line):
    with pytest.raises(AssertionError, match=r"w\.sh:2: a `bga_ledger` call"):
        _sh_kinds_in(f"# header\n{line}\n", "w.sh")


def test_the_shell_forms_that_name_a_kind_are_read():
    source = "bga_ledger() {\n    :\n}\n# bga_ledger no\nbga_ledger a || :\nbga_ledger \"b\"\nif bga_ledger 'c'; then :; fi\n"
    assert _sh_kinds_in(source, "w.sh") == {"a", "b", "c"}


def test_a_controller_action_the_scanner_cannot_read_fails_loudly():
    source = "class C:\n    def tick(self):\n        action = pick()\n"
    with pytest.raises(AssertionError, match=r"w\.py:3: an `event` kind or action"):
        _actions_in(source, "w.py", "C", ("tick",))


def test_a_conditional_action_names_both_branches_and_other_methods_are_not_read():
    source = (
        'class C:\n    def tick(self):\n        return ("a" if self else "b"), 1\n'
        '    def other(self):\n        return "c", 1\n'
    )
    assert _actions_in(source, "w.py", "C", ("tick",)) == {"a", "b"}


@pytest.mark.parametrize(
    "line", ["ledger_row(kind, 0);", 'ledger_row("a" "b", 0);', 'ledger_row(x ? "a" : "b", 0);', "ledger_row("]
)
def test_a_c_kind_the_scanner_cannot_read_fails_loudly(line):
    with pytest.raises(AssertionError, match=r"w\.c:2: a `ledger_row` call"):
        _c_kinds_in(f"/* header */\n    {line}\n", "w.c")


def test_the_c_forms_that_name_a_kind_are_read():
    source = (
        "static int ledger_row(const char *kind, long tokens)\n{\n}\n/* ledger_row(no, 0) */\n"
        '// ledger_row(nor, 0)\nif (ledger_row("a", 0) == 0)\n    x = ledger_row( "b", held);\n'
    )
    assert _c_kinds_in(source, "w.c") == {"a", "b"}
