"""UX-901: the jobserver is a subtool behind an import boundary.

An AST walk, the same shape as `test_no_absolute_tools_import_survives`:
only `tools/bst_native_build_tracer.py` may import `tools.jobserver`,
only a name in its `__all__` (never a submodule reached directly), and
`bga/**` and the package itself may never import it or reach back into
the tracer/`bga`.
"""

import ast
import pathlib
import re

REPO = pathlib.Path(__file__).resolve().parents[2]
JOBSERVER_PKG = REPO / "tools" / "jobserver"
TRACER = REPO / "tools" / "bst_native_build_tracer.py"
#: UX-1519: the shim reaches its own jobserver policy, and nothing else of the package - spliced in when written.
SHIM = REPO / "tools" / "native_trace" / "bwrap_shim.py"
SHIM_REACHES = {(SHIM, "submodule", "tools.jobserver.shim_policy")}
#: This guard itself reads `__all__` to check the tracer's own import -
#: the one other legitimate import, named so the sweep does not flag it.
THIS_FILE = pathlib.Path(__file__).resolve()

#: `tools/jobserver/` imports no shim name (UX-1466): it spells its own.
SHIM_ALLOWED_NAMES: set = set()


def _all_names() -> set:
    import tools.jobserver as jobserver

    return set(jobserver.__all__)


def _module_paths() -> list:
    """The product code the Decision bounds: `bga/` and `tools/`, never a
    stale agent worktree under `.claude/worktrees/`."""
    return sorted(p for root in ("bga", "tools") for p in (REPO / root).rglob("*.py"))


def _dotted(node: ast.AST) -> str:
    """`a.b.c` for a chain of attributes on a name, else empty."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else ""


def _sites_in(source: str, package: list, all_names: set) -> list:
    """`(lineno, kind, detail)` for every way `source` reaches `tools.jobserver`: a package import
    (`from X import name` read as `X.name`, so `from tools import jobserver` and `from . import
    jobserver` count), a submodule, a name outside `__all__`, or an attribute of a package alias
    that is not in `__all__` (`_js._io.opening_seed`)."""
    tree = ast.parse(source)
    found, aliases = [], {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "tools.jobserver":
                    found.append((node.lineno, "package", alias.name))
                    if alias.asname:
                        aliases[alias.asname] = alias.name
                elif alias.name.startswith("tools.jobserver."):
                    found.append((node.lineno, "submodule", alias.name))
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - (node.level - 1)] if node.level else []
            module = ".".join([*base, *([node.module] if node.module else [])])
            if module.startswith("tools.jobserver."):
                found.append((node.lineno, "submodule", module))
            for alias in node.names:
                full = f"{module}.{alias.name}"
                if full == "tools.jobserver":
                    found.append((node.lineno, "package", full))
                    aliases[alias.asname or alias.name] = full
                elif module == "tools.jobserver" and alias.name not in all_names:
                    found.append((node.lineno, "undeclared", full))
    reached = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            head, _, rest = _dotted(node).partition(".")
            chain = f"{aliases[head]}.{rest}" if head in aliases else _dotted(node)
            if chain.startswith("tools.jobserver."):
                name = chain.split(".")[2]
                if name not in all_names:
                    reached.add((node.lineno, "attribute", f"tools.jobserver.{name}"))
    return found + sorted(reached)


def _jobserver_import_sites(path: pathlib.Path):
    """`_sites_in` for the file `path`."""
    package = list(path.relative_to(REPO).parent.parts)
    return _sites_in(path.read_text(encoding="utf-8"), package, _all_names())


class TestOnlyTheTracerImportsTheJobserver:
    def test_no_module_but_the_tracer_imports_it(self):
        offenders = []
        for path in _module_paths():
            if path in (TRACER, THIS_FILE) or path.is_relative_to(JOBSERVER_PKG):
                continue
            for lineno, kind, detail in _jobserver_import_sites(path):
                if (path, kind, detail) not in SHIM_REACHES:
                    offenders.append(f"{path.relative_to(REPO)}:{lineno} {kind} {detail}")
        assert not offenders, (
            "only tools/bst_native_build_tracer.py may import "
            "tools.jobserver (UX-901's import boundary):\n  " + "\n  ".join(offenders)
        )

    def test_the_tracer_reaches_no_submodule_and_no_undeclared_name(self):
        offenders = [
            f"{TRACER.relative_to(REPO)}:{lineno} {kind} {detail}"
            for lineno, kind, detail in _jobserver_import_sites(TRACER)
            if kind != "package"  # the tracer is the one importer; what it reaches through it is checked
        ]
        assert not offenders, (
            "the tracer must reach tools.jobserver only through its "
            "declared __all__, never a submodule directly:\n  " + "\n  ".join(offenders)
        )

    def test_bga_never_imports_the_jobserver(self):
        offenders = []
        for path in sorted((REPO / "bga").rglob("*.py")):
            for lineno, kind, detail in _jobserver_import_sites(path):
                offenders.append(f"{path.relative_to(REPO)}:{lineno} {kind} {detail}")
        assert not offenders, "bga/** must never import tools.jobserver:\n  " + "\n  ".join(offenders)


def _package_import_sites(path: pathlib.Path):
    """Every `import`/`from` in one `tools/jobserver/*.py` module naming
    the tracer or `bga` - the boundary's other direction."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "bga" or alias.name.startswith("bga."):
                    found.append((node.lineno, f"import {alias.name}"))
                if "bst_native_build_tracer" in alias.name:
                    found.append((node.lineno, f"import {alias.name}"))
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level == 0 and (module == "bga" or module.startswith("bga.")):
                found.append((node.lineno, f"from {module} import ..."))
            if "bst_native_build_tracer" in module:
                found.append((node.lineno, f"from {module} import ..."))
    return found


BYPASSES = {
    "from . import jobserver as _js": "package",
    "from tools import jobserver as _js": "package",
    "import tools.jobserver as _js": "package",
    "from .jobserver import broker": "undeclared",
    "from .jobserver._io import opening_seed": "submodule",
}


class TestTheBoundaryHasNoBypass:
    def test_every_way_round_the_all_list_is_seen(self):
        for line, kind in BYPASSES.items():
            sites = _sites_in(line + "\n", ["tools"], _all_names())
            assert {k for _, k, _ in sites} == {kind}, (line, sites)

    def test_a_submodule_reached_through_a_package_alias_is_seen(self):
        for line in (
            "from . import jobserver as _js",
            "from tools import jobserver as _js",
            "import tools.jobserver as _js",
        ):
            sites = _sites_in(f"{line}\n_js._io.opening_seed(1)\n_js.Pool\n", ["tools"], _all_names())
            assert (2, "attribute", "tools.jobserver._io") in sites, (line, sites)
            assert not [site for site in sites if site[2].endswith("Pool")], sites
        sites = _sites_in("import tools.jobserver\ntools.jobserver.memory.x\n", ["tools"], _all_names())
        assert (2, "attribute", "tools.jobserver.memory") in sites, sites


class TestThePackageReachesNeitherTracerNorBga:
    def test_no_jobserver_module_imports_the_tracer_or_bga(self):
        offenders = []
        for path in sorted(JOBSERVER_PKG.glob("*.py")):
            for lineno, detail in _package_import_sites(path):
                offenders.append(f"{path.relative_to(REPO)}:{lineno} {detail}")
        assert not offenders, (
            "tools/jobserver/ imports stdlib and itself only, never the "
            "tracer or bga (UX-901's Decision):\n  " + "\n  ".join(offenders)
        )

    def test_the_shim_names_the_package_may_import_are_declared(self):
        """No module of the package imports a name from `bwrap_shim` beyond the ones this file declares."""
        import ast as _ast

        shim_names = set()
        for path in sorted(JOBSERVER_PKG.glob("*.py")):
            for node in _ast.walk(_ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
                if isinstance(node, _ast.ImportFrom) and node.module and (node.module.endswith("bwrap_shim")):
                    shim_names.update(alias.name for alias in node.names)
        assert shim_names == SHIM_ALLOWED_NAMES, (
            f"the package imports {shim_names or 'nothing'} from the shim; the declared list is {SHIM_ALLOWED_NAMES}"
        )

    def test_the_scan_actually_reads_modules(self):
        """A walk that found no files would pass every clause above."""
        modules = list(JOBSERVER_PKG.glob("*.py"))
        assert len(modules) >= 3, (
            f"only {len(modules)} modules under tools/jobserver/ - the "
            "package had 3 (__init__, pool, ledger) when this was written"
        )


def test_the_tracer_binds_both_readers():
    """An unbound reader degrades silently (no busy-core signal, no live
    pid refresh), so importing the tracer must leave both bound to its own."""
    from tools import bst_native_build_tracer as tracer
    from tools.jobserver import broker, controller

    assert controller.cpu_sampler is tracer.read_cpu_sample
    assert broker.pid_to_element_reader is tracer.read_pid_to_element


POOL_NAMES = re.compile(
    r"jobserver_fd|proxy_fds|PoolShutdown|close_jobserver|create_jobserver_proxies|open_jobserver\("
)
#: the one name that contains a token: the open-file-limit fit, which opens no pool fd (UX-1511)
POOL_NAME_ALLOWED = "_fit_proxy_fds"


def _pool_names(source: str) -> list:
    return POOL_NAMES.findall(source.replace(POOL_NAME_ALLOWED, ""))


def test_the_tracer_names_no_pool_fd():
    """The pool's fds are `Pool`'s from open to close; the tracer calls `with Pool(...)` and `pool.stop()`."""
    assert _pool_names(TRACER.read_text(encoding="utf-8")) == []


def test_the_name_scan_sees_a_pool_name_and_spares_the_fit():
    assert _pool_names("close_jobserver(fd)\nproxy_fds = 1") == ["close_jobserver", "proxy_fds"]
    assert _pool_names("_fit_proxy_fds(1, False)") == []
