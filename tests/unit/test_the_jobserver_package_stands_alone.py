"""UX-1466: `tools/jobserver/` imports the stdlib and itself, nothing else.
`pool.py` took `JOBSERVER_PINNED` from `tools.native_trace.bwrap_shim`, so
the package could not be lifted out alone. The shim is copied into the
sandbox as a standalone script and cannot import the package, so the
literal lives in both and one test holds them equal.
"""

import ast
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
PKG = REPO / "tools" / "jobserver"


def _own(name: str) -> bool:
    return name == "tools.jobserver" or name.startswith("tools.jobserver.")


def _foreign_imports(path: pathlib.Path):
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [
                (node.lineno, a.name)
                for a in node.names
                if a.name.split(".")[0] not in sys.stdlib_module_names and not _own(a.name)
            ]
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level > 1:
                found.append((node.lineno, "." * node.level + module))
            elif node.level == 0 and module.split(".")[0] not in sys.stdlib_module_names and not _own(module):
                found.append((node.lineno, module))
    return found


def test_the_package_imports_only_the_stdlib_and_itself():
    modules = sorted(PKG.glob("*.py"))
    assert len(modules) >= 5, "the scan found no package"
    offenders = [f"{p.relative_to(REPO)}:{n} {name}" for p in modules for n, name in _foreign_imports(p)]
    assert not offenders, "tools/jobserver/ reaches outside itself:\n  " + "\n  ".join(offenders)


def test_the_scan_sees_a_foreign_import(tmp_path):
    """The scan has to be able to find one, or the clause above is vacuous."""
    for source in (
        "from ..native_trace.bwrap_shim import X\n",
        "import bga\n",
        "from tools.native_trace import x\n",
        "from tools.jobserver_arms import X\n",
        "import tools.jobserver_arms\n",
    ):
        path = tmp_path / "m.py"
        path.write_text(source)
        assert _foreign_imports(path), source
    path.write_text("import os\nfrom . import pool\nfrom .x import y\nfrom tools.jobserver.pool import Z\n")
    assert not _foreign_imports(path)


def test_the_shim_and_the_package_spell_pinned_alike():
    from tools.jobserver import decisions
    from tools.native_trace import bwrap_shim

    assert decisions.JOBSERVER_PINNED == bwrap_shim.JOBSERVER_PINNED
