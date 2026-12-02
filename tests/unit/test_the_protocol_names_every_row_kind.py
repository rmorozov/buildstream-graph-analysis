"""`UX-1518`: every ledger row kind and controller action a writer emits is in the protocol page, and the reverse."""

import ast
import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
PROTOCOL = REPO / "docs" / "design" / "jobserver-protocol.md"

#: Every file that writes a ledger row, by suffix: `.py` for dict literals with "event", `.sh` for `bga_ledger <kind>`.
WRITERS = (
    "tools/jobserver/*.py",
    "tools/native_trace/bwrap_shim.py",
    "tools/native_trace/wrappers/_common.sh",
)
CONTROLLER = ("tools/jobserver/pool.py", "PoolController")


def _writer_files():
    files = []
    for pattern in WRITERS:
        matched = sorted(REPO.glob(pattern))
        assert matched, f"writer pattern {pattern} matches no file"
        files += matched
    return files


def _py_kinds(path):
    kinds = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Dict):
            continue
        for key, value in zip(node.keys, node.values):
            if isinstance(key, ast.Constant) and key.value == "event" and isinstance(value, ast.Constant):
                kinds.add(value.value)
    return kinds


def _sh_kinds(path):
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#")]
    return set(re.findall(r"\bbga_ledger\s+([a-z_]+)", "\n".join(lines)))


def written_kinds(files=None):
    kinds = set()
    for path in files or _writer_files():
        if path.suffix == ".py":
            kinds |= _py_kinds(path)
        elif path.suffix == ".sh":
            kinds |= _sh_kinds(path)
        else:
            raise AssertionError(f"{path}: no scanner for this writer's suffix")
    return kinds


def written_actions():
    """The string a `tick` step names its move by: `action = "x"`, `action, reason = "x", ...`, `return "x", ...`."""
    path, name = CONTROLLER
    tree = ast.parse((REPO / path).read_text(encoding="utf-8"))
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == name)
    actions = set()
    for node in ast.walk(cls):
        value = None
        if isinstance(node, ast.Assign):
            target = node.targets[0]
            if isinstance(target, ast.Name) and target.id == "action":
                value = node.value
            elif isinstance(target, ast.Tuple) and ast.unparse(target.elts[0]) == "action":
                value = node.value.elts[0] if isinstance(node.value, ast.Tuple) else None
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple):
            value = node.value.elts[0]
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            actions.add(value.value)
    return actions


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
    assert {"acquire", "admission_wait", "final"} <= kinds, kinds  # the shell, the shim, the pool
    assert {"hold", "add", "withdraw", "withdraw_held"} <= written_actions()


def test_the_protocol_is_versioned():
    assert re.search(r"^\*\*Version:\*\* \d+$", PROTOCOL.read_text(encoding="utf-8"), re.M)
