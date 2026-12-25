"""UX-1466: `tools/jobserver/` imports the stdlib and itself, nothing else.
`pool.py` took `JOBSERVER_PINNED` from `tools.native_trace.bwrap_shim`, so
the package could not be lifted out alone.

UX-1519: the boundary is an import one. The package's actors import in a
process that refuses `bga`, the tracer and `tools.native_trace`, and walk
the harness there; its client (`token.c`, the wrappers) lives under
`client/` and nowhere else; `pool.py` is gone, and the harness patches
every module `Pool` takes a worker from. The shim's jobserver policy is
`shim_policy.py` alone, spliced whole into the shim the capture writes.
"""

import ast
import os
import pathlib
import re
import subprocess
import sys
import textwrap

REPO = pathlib.Path(__file__).resolve().parents[2]
PKG = REPO / "tools" / "jobserver"
CLIENT = PKG / "client"
#: what a process running the package alone may not import
REFUSED = ("bga", "tools.bst_native_build_tracer", "tools.native_trace")
#: 0-6: seeds 0 and 6 reach the broker's leaked-refund branch to the global pipe
SEEDS = 7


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


def test_the_area_page_says_what_the_package_imports():
    """UX-1495: the page's sentence is the clause above, in words."""
    page = (REPO / "docs/design/areas/tools-native_trace.md").read_text(encoding="utf-8")
    assert re.findall(r"The package\s+imports ([^-]+?)\s+\(", page) == ["the stdlib and itself only"]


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
    path.write_text("import os\nfrom . import broker\nfrom .x import y\nfrom tools.jobserver.broker import Z\n")
    assert not _foreign_imports(path)


SHIM = REPO / "tools" / "native_trace" / "bwrap_shim.py"
POLICY = PKG / "shim_policy.py"


def _defined(path: pathlib.Path) -> set:
    """The names a module's own top-level statements define - an import is not a definition."""
    names = set()
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            names |= {target.id for target in node.targets if isinstance(target, ast.Name)}
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return names


def _policy_imported_by_the_shim() -> set:
    tree = ast.parse(SHIM.read_text(encoding="utf-8"))
    return {
        alias.name
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and (node.module or "").endswith("shim_policy")
        for alias in node.names
    }


def test_the_shim_defines_no_policy_name_and_imports_the_ones_it_uses():
    """UX-1519: `shim_policy.py` is the one source; in the tree the shim imports what it uses, the splice defines all."""
    assert _defined(POLICY) & _defined(SHIM) == set()
    assert "jobserver_decision" in _policy_imported_by_the_shim() <= _defined(POLICY)


def _written(tmp_path) -> pathlib.Path:
    from tools.bst_native_build_tracer import write_bwrap_shim

    return pathlib.Path(write_bwrap_shim(str(tmp_path)))


def test_the_spliced_text_is_the_policy_source(tmp_path):
    from tools.bst_native_build_tracer import SHIM_POLICY_BEGIN, SHIM_POLICY_END

    written = _written(tmp_path).read_text(encoding="utf-8")
    spliced = written.split(SHIM_POLICY_BEGIN, 1)[1].split("\n", 1)[1].split(SHIM_POLICY_END, 1)[0]
    assert spliced == POLICY.read_text(encoding="utf-8")


def test_a_policy_without_a_trailing_newline_still_ends_its_line():
    from tools.bst_native_build_tracer import SHIM_POLICY_BEGIN, SHIM_POLICY_END, splice_shim_policy

    shim = f"a\n{SHIM_POLICY_BEGIN}: x\nold\n{SHIM_POLICY_END}b\n"
    assert splice_shim_policy(shim, "P=1") == f"a\n{SHIM_POLICY_BEGIN}: x\nP=1\n{SHIM_POLICY_END}b\n"


def test_the_written_shim_runs_alone_and_reaches_its_policy(tmp_path):
    shim, empty = _written(tmp_path), tmp_path / "empty"
    empty.mkdir()
    probe = (
        "import runpy, sys\n"
        f"ns = runpy.run_path({str(shim)!r}, run_name='bga_shim')\n"
        "assert not [m for m in sys.modules if m.split('.')[0] in ('tools', 'bga')], 'the shim imported the tree'\n"
        "print(ns['jobserver_decision'](1, 4), ns['jobserver_decision'](4, 4))\n"
    )
    run = subprocess.run([sys.executable, "-I", "-c", probe], cwd=empty, capture_output=True, text=True)
    assert (run.returncode, run.stdout) == (0, "pinned joined\n"), run.stderr[-2000:]
    run = subprocess.run([sys.executable, "-I", str(shim), "--bga-shim-self-test"], cwd=empty, capture_output=True)
    assert (run.returncode, run.stdout) == (0, b"bga-shim-ok\n"), run.stderr[-2000:]


ALONE = textwrap.dedent(
    """
    import importlib, pkgutil, sys

    refused = []

    class Refuse:
        def find_spec(self, name, path=None, target=None):
            if any(name == r or name.startswith(r + ".") for r in {refused!r}):
                refused.append(name)  # counted: a worker loop catches the ImportError into an `error` row
                raise ImportError("the jobserver package reached " + name)

    sys.meta_path.insert(0, Refuse())
    import tools.jobserver as package

    for info in pkgutil.iter_modules(package.__path__):
        importlib.import_module("tools.jobserver." + info.name)
    from tests import jobserver_harness

    red = jobserver_harness.sweep(0, {seeds})
    assert refused == [], f"refused {{len(refused)}} import(s): {{sorted(set(refused))}}"
    assert red == [], red
    print(sorted(name for name in sys.modules if name.startswith("tools.jobserver.")))
    """
)


def _alone(source: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run([sys.executable, "-c", source], cwd=REPO, env=env, capture_output=True, text=True)


def test_the_package_runs_its_harness_where_bga_and_the_tracer_cannot_import():
    run = _alone(ALONE.format(refused=REFUSED, seeds=SEEDS))
    assert run.returncode == 0, run.stderr[-2000:]
    loaded = ast.literal_eval(run.stdout.strip().splitlines()[-1])
    assert {f"tools.jobserver.{p.stem}" for p in PKG.glob("*.py") if p.stem != "__init__"} <= set(loaded)


def test_the_refusal_is_one_an_import_meets():
    """The finder has to refuse, or the walk above proves nothing."""
    run = _alone(ALONE.format(refused=REFUSED, seeds=0).replace("import tools.jobserver as package", "import bga"))
    assert run.returncode != 0 and "the jobserver package reached bga" in run.stderr, run.stderr[-2000:]


def test_the_pool_is_split_with_no_facade():
    """`pool.py` re-exporting the actors would take a patch of `pool.os` and reach no actor's `os`."""
    assert not (PKG / "pool.py").exists()


#: leaf helpers pre-dating the split: the harness patches the names an actor binds from them, never inside
HELPERS = frozenset({"_jsonl", "fdlimit", "memory", "shim_policy"})


def _siblings(module: str) -> set:
    """The sibling modules `module` imports from, anywhere in its body."""
    tree = ast.parse((PKG / f"{module}.py").read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level == 1:
            found |= {node.module} if node.module else {alias.name for alias in node.names}
    return found


def _worker_modules() -> set:
    """Every sibling module `lifecycle.py` reaches through its actors' imports, the leaf helpers aside."""
    seen, todo = set(), ["lifecycle"]
    while todo:
        for module in _siblings(todo.pop()) - HELPERS - seen:
            seen.add(module)
            todo.append(module)
    return {f"tools.jobserver.{module}" for module in seen}


def test_the_harness_patches_every_module_a_worker_runs_in():
    from tests import jobserver_harness

    patched = {module.__name__ for module in jobserver_harness.ACTORS}
    assert all(_siblings(helper) <= HELPERS for helper in HELPERS), {h: _siblings(h) for h in HELPERS}
    assert len(_worker_modules()) >= 5, _worker_modules()
    assert _worker_modules() <= patched, f"the harness never patches {sorted(_worker_modules() - patched)}"


def _client_names() -> set:
    return {p.name for p in CLIENT.rglob("*") if p.is_file()}


def _client_files_outside() -> list:
    """A file under `tools/` outside `client/` named as a client file is, or in a `wrappers` directory."""
    names = _client_names()
    return sorted(
        str(p.relative_to(REPO))
        for p in (REPO / "tools").rglob("*")
        if p.is_file()
        and "__pycache__" not in p.parts
        and not p.is_relative_to(CLIENT)
        and (p.name in names or "wrappers" in p.relative_to(REPO).parts)
    )


def test_no_client_file_lives_outside_the_package():
    assert {"token.c", "_common.sh", "ninja", "make", "ld.lld"} <= _client_names()
    assert _client_files_outside() == []


def test_the_tracer_and_the_build_read_the_client_where_it_lives():
    from tools import bst_native_build_tracer as tracer
    from tools.native_trace import prebuilt

    assert pathlib.Path(tracer.JOBSERVER_WRAPPERS_DIR) == CLIENT / "wrappers"
    assert pathlib.Path(prebuilt.source_path("token.c")).resolve() == CLIENT / "token.c"
    assert pathlib.Path(prebuilt.source_path("hook.c")).parent == REPO / "tools" / "native_trace"
