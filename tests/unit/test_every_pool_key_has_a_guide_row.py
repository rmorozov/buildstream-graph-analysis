"""`UX-1593`: every `jobserver*` key a capture writes has a row in the jobserver guide's key table, and no other."""

import ast
import pathlib
import re

from bga import plane2

REPO = pathlib.Path(__file__).resolve().parents[2]
LEDGER = REPO / "tools" / "jobserver" / "ledger.py"
TRACER = REPO / "tools" / "bst_native_build_tracer.py"
GUIDE = REPO / "docs" / "guides" / "jobserver.md"
CLI = REPO / "docs" / "guides" / "cli.md"
SECTION = "## Where the pool's own numbers are"


def _function(tree, name):
    [node] = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name]
    return node


def _keys_written(function):
    """`jobserver*` keys of each dict literal and each `x["..."] =` in the function."""
    keys = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Dict):
            keys |= {k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
        targets = node.targets if isinstance(node, ast.Assign) else []
        for target in targets:
            if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
                keys.add(target.slice.value)
    return {key for key in keys if isinstance(key, str) and key.startswith("jobserver")}


def _report_writes(tree):
    """Keys the tracer puts on `report`: `report["k"] = ...`, `report.update(k=...)`, `report.update({"k": ...})`
    and `report.setdefault("k", ...)`."""
    keys = set()
    for node in ast.walk(tree):
        stored = isinstance(node, ast.Subscript) and isinstance(getattr(node, "ctx", None), ast.Store)
        if stored and getattr(node.value, "id", None) == "report" and isinstance(node.slice, ast.Constant):
            keys.add(node.slice.value)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if getattr(node.func.value, "id", None) != "report" or node.func.attr not in ("update", "setdefault"):
                continue
            keys |= {keyword.arg for keyword in node.keywords if keyword.arg}
            for arg in node.args[:1]:
                if isinstance(arg, ast.Constant):
                    keys.add(arg.value)
                elif isinstance(arg, ast.Dict):
                    keys |= {k.value for k in arg.keys if isinstance(k, ast.Constant)}
    return {key for key in keys if isinstance(key, str)}


def _published():
    tree = ast.parse(LEDGER.read_text())
    keys = _keys_written(_function(tree, "report_block")) | _keys_written(_function(tree, "ledger_reductions"))
    keys |= {key for key in _report_writes(ast.parse(TRACER.read_text())) if key.startswith("jobserver")}
    return keys | set(plane2.JOBSERVER_REDUCTIONS)


def _table_keys():
    text = GUIDE.read_text()
    section = text[text.index(SECTION) :]
    section = section[: section.index("\n## ", len(SECTION))]
    return set(re.findall(r"^\| `(jobserver\w*)` \|", section, re.M))


def test_every_published_key_has_a_row():
    published = _published()
    assert {"jobserver_holds", "jobserver_waits", "jobserver_escapes"} <= published, sorted(published)
    rows = _table_keys()
    assert published == rows, (
        f"keys with no row {sorted(published - rows)}, rows no writer has {sorted(rows - published)}"
    )


def test_cli_md_points_at_the_table():
    anchor = "jobserver.md#" + re.sub(r"[^\w\- ]", "", SECTION.lstrip("# ").lower()).replace(" ", "-")
    assert anchor in CLI.read_text(), f"cli.md does not link {anchor}"


def test_the_reductions_empty_values_are_the_table_s():
    """`ledger_reductions` over no row: each reduction's empty value, as its row's last cell states it."""
    from tools.jobserver.ledger import ledger_reductions

    empty = ledger_reductions([], None)
    text = GUIDE.read_text()
    cells = {m.group(1): m.group(2) for m in re.finditer(r"^\| `(jobserver\w*)` \|.*\| ([^|]+) \|$", text, re.M)}
    shown = {
        "jobserver_shares": f"`{empty['jobserver_shares']['tokens_idle_share']}`",
        "jobserver_admission_wait_by_element": f"`{empty['jobserver_admission_wait_by_element']}`",
        "jobserver_pool_series": f"`{empty['jobserver_pool_series']}`",
        "jobserver_rows_rejected": "both 0" if set(empty["jobserver_rows_rejected"].values()) == {0} else "?",
    }
    wrong = {key: (cells.get(key), want) for key, want in shown.items() if not (cells.get(key) or "").startswith(want)}
    assert not wrong, f"the table's empty values disagree with ledger_reductions([]): {wrong}"
