"""`UX-939`: the version CI installs and the version the facts claim.

`docs/spec/ingestion-pipeline.md`'s "Last exercised on" line used to
name two versions because the tier ran in two environments and nothing
pinned either. `UX-571`'s guard reads the binary, so it only fires
where a binary exists - a container without `bst` skips it, which is
every session container, so a runner image moving the version reddened
CI and nothing else.

`ci.yml` pins `BST_VERSION` now. This asks the one question that needs
no binary: does the pin say what the document says. Both move together
or neither moves.

`UX-1406`: the sites that cannot read `ci.yml`'s `env:` are found by
walking the runnable tree, not by name. Two of them drifted a release
behind while the guard watched the two it was written with.
"""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DOC = REPO / "docs" / "spec" / "ingestion-pipeline.md"
WORKFLOW = REPO / ".github" / "workflows" / "ci.yml"
PROJECT = REPO / "pyproject.toml"

# Where a version is a version something installs. `docs/` names old
# ones on purpose - a task file records the run it recorded.
RUNNABLE_ROOTS = (".github", ".circleci", "tools")
RUNNABLE_SUFFIXES = (".yml", ".yaml", ".sh")
# The scan must at least reach these: a glob that reaches nothing
# passes every assertion below.
REACHED = (
    ".github/workflows/ci.yml",
    ".github/workflows/real-project-capture.yml",
    ".github/workflows/codspeed-probe.yml",
    ".circleci/real-project-capture.sh",
)

PINNED = re.compile(r'^\s*BST_VERSION:\s*"(?P<version>[0-9]+(?:\.[0-9]+)*)"\s*$', re.M)
EXERCISED = re.compile(r"\*\*Last exercised on `bst` (?P<version>[0-9]+(?:\.[0-9]+)*), ")
LITERAL = re.compile(r"\bbuildstream==(?P<version>[0-9]+(?:\.[0-9]+)*)", re.I)
INSTALL = re.compile(r"pip install\b.*\bbuildstream(-plugins)?\b", re.I)
# The requirement, not the line: a line keeps its `==` from
# `buildstream-plugins` while `buildstream` itself loses the pin.
REQUIREMENT = re.compile(r"\bbuildstream(-plugins)?(?![\w.-])(?P<spec>[=<>!~]=[^\s'\"]*)?", re.I)
FLOOR = re.compile(r'"buildstream>=(?P<version>[0-9]+(?:\.[0-9]+)*)"')


def pinned():
    found = PINNED.findall(WORKFLOW.read_text(encoding="utf-8"))
    assert found, "ci.yml declares no BST_VERSION"
    assert len(set(found)) == 1, f"ci.yml pins more than one version: {found}"
    return found[0]


def documented():
    found = EXERCISED.findall(DOC.read_text(encoding="utf-8"))
    assert found, "the document has no 'Last exercised on' line"
    return found


def runnable():
    """Every file CI or a capture runs, whoever added it."""
    for root in RUNNABLE_ROOTS:
        for path in sorted((REPO / root).rglob("*")):
            if path.is_file() and path.suffix in RUNNABLE_SUFFIXES:
                yield path


def installs():
    return [
        (path, line.strip())
        for path in runnable()
        for line in path.read_text(encoding="utf-8").splitlines()
        if INSTALL.search(line)
    ]


def test_the_workflow_pins_one_bst_version():
    assert pinned()


def test_every_exercised_line_names_the_pinned_version():
    """One version, not a set: `UX-939`'s finding is that a second
    entry named an environment nothing could read."""
    assert documented(), "no exercised line"
    assert set(documented()) == {pinned()}, (
        f"ci.yml pins {pinned()}; the document says {sorted(set(documented()))}. Bump both - they are one decision"
    )


def test_the_scan_reaches_every_install_site_it_is_written_for():
    """The floor, not the scope: a new site is covered with no edit
    here, and a glob that stops reaching these is the bug `UX-1406`
    filed, one level up."""
    seen = {str(path.relative_to(REPO)) for path, _ in installs()}
    assert set(REACHED) <= seen, f"the scan no longer reaches {sorted(set(REACHED) - seen)}"


def test_every_literal_install_names_the_pinned_version():
    """A file that cannot read `ci.yml`'s `env:` repeats the version
    literally, and a literal is what drifts - two of them did."""
    wrong = [
        f"{path.relative_to(REPO)}: {line}"
        for path, line in installs()
        for version in LITERAL.findall(line)
        if version != pinned()
    ]
    assert wrong == [], f"ci.yml pins {pinned()}; these install another version: {wrong}"


def test_every_install_uses_the_pin_rather_than_a_floor():
    """A `pip install buildstream` with no version is what let the
    runner move: the floor in `pyproject.toml`'s extras resolves to
    whatever is newest that day."""
    loose = [
        f"{path.relative_to(REPO)}: {line}"
        for path, line in installs()
        for plugins, spec in REQUIREMENT.findall(line)
        if not plugins and not spec.startswith("==")
    ]
    assert loose == [], f"unpinned buildstream install(s): {loose}"


def test_the_extras_floor_is_the_pinned_version():
    """`UX-939`'s own cause: the extras said `buildstream>=2.0`, so the
    bst tier installed whatever PyPI had that morning."""
    found = FLOOR.findall(PROJECT.read_text(encoding="utf-8"))
    assert found, "pyproject.toml declares no buildstream floor"
    assert set(found) == {pinned()}, (
        f"ci.yml pins {pinned()}; the extras floor says {sorted(set(found))}. A floor below the pin resolves above it"
    )
