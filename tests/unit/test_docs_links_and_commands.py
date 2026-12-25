"""Documentation checks that a reader would otherwise have to perform.

Two failures this repository has actually shipped, both cheap to catch
mechanically and neither catchable by reading:

- **A link that does not resolve.** `UX-88` found a code comment whose
  scenario reference had a literal `...` where the filename should have
  been, and a stderr message naming a file that did not exist. Reorganising
  the docs tree into folders makes that failure mode routine rather than
  rare, so it is checked instead of watched for.

- **An instruction telling a user to run the wrong thing.** `UX-77`
  established `bga <alias>` as the front door and shipped a CI job that
  proves every alias runs from a clean install. Documentation then went
  on telling people to run `python3 -m tools.<module>`, which works only
  from a source checkout with the repository root on `sys.path` - so the
  documented command fails for exactly the user who installed the
  package as documented.

Both are style-guide rules (`docs/contributing/style-guide.md`); these are
that can be enforced rather than asked for.

holds: rules.md#one-status-line-the-open-table-is-derived-and-a-lane-writes-only-its-own-rounds-files-ux-2413
"""

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from bga import contracts, schemas

# `[text](target)` where the target is a repo file, not a URL or a bare
# anchor. Angle-bracket and title forms are not used in this repo.
_LINK_RE = re.compile(r'\[[^\]]*\]\(([^)\s]+)(?:\s+"[^"]*")?\)')

# Instructional documents - the ones that tell a reader what to type.
# `docs/spec/` and the backlog are excluded deliberately: a scenario
# file quoting the command a past round actually ran is a record of what
# happened, and rewriting history to match current style would make it
# false.
INSTRUCTIONAL = [
    "README.md",
    "docs/README.md",
    "docs/contributing",
    "docs/guides",
]


def _markdown_files():
    files = [REPO / "README.md"]
    files += sorted((REPO / "docs").rglob("*.md"))
    return [f for f in files if f.exists()]


def _links(path: Path):
    for match in _LINK_RE.finditer(path.read_text(encoding="utf-8")):
        target = match.group(1)
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        yield target


def test_every_relative_documentation_link_resolves():
    """A dangling link is a promise the docs cannot keep, and after a
    reorganisation it is the default outcome rather than an accident."""
    broken = []
    for path in _markdown_files():
        for target in _links(path):
            # Strip any `#anchor`; the file is what must exist.
            resolved = (path.parent / target.split("#", 1)[0]).resolve()
            if not resolved.exists():
                broken.append(f"{path.relative_to(REPO)} -> {target}")
    assert broken == [], "dangling documentation link(s):\n  " + "\n  ".join(broken)


def _instructional_files():
    files = []
    for entry in INSTRUCTIONAL:
        path = REPO / entry
        if path.is_dir():
            files.extend(sorted(path.rglob("*.md")))
        elif path.exists():
            files.append(path)
    return files


def test_no_instructional_doc_tells_a_user_to_run_python_dash_m_tools():
    """`bga <alias>` is the front door (`UX-77`).

    `python3 -m tools.<module>` works only from a source checkout with
    the repo root on `sys.path`. Telling an installed user to run it
    hands them a `ModuleNotFoundError` - the precise failure `UX-77` was
    filed for, in the document that was supposed to help.

    `docs/guides/cli.md` is where the direct-module form is *documented*
    as still supported, and `docs/contributing/style-guide.md` shows it
    as the anti-pattern. Both carry the `docs-style: allow-direct-module`
    marker; anywhere else is a failure.
    """
    offenders = []
    for path in _instructional_files():
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if "python3 -m tools." not in line and "python -m tools." not in line:
                continue
            if "docs-style: allow-direct-module" in line:
                continue
            offenders.append(f"{path.relative_to(REPO)}:{number}: {line.strip()}")
    assert offenders == [], (
        "instructional docs must use the `bga <alias>` form, not the direct module "
        "(see docs/contributing/style-guide.md):\n  " + "\n  ".join(offenders)
    )


@pytest.mark.parametrize(
    "required",
    ["docs/README.md", "docs/contributing/style-guide.md"],
)
def test_the_navigational_documents_exist(required):
    """The index and the style guide are load-bearing: the first is how
    a reader finds anything after the reorganisation, the second is what
    the two tests above enforce."""
    assert (REPO / required).exists()


# --- UX-97: the two counts that drifted within one commit range -------
#
# Both of these were shipped correct and falsified by a later commit in
# the same twenty-commit range, because both were checked once by a
# one-off script and then hand-maintained. A number a human has to
# remember to update is a number that goes stale; these make the
# checking automatic.


def _names_passed(tree, helper):
    """Every literal a call of `helper` names its finding by; one that hands on its own first parameter is read at its
    callers, and any other form is an error, so no call is skipped (`UX-1753`)."""
    named = sum(isinstance(node, ast.Name) and node.id == helper for node in ast.walk(tree))
    called = sum(isinstance(node, ast.Call) and getattr(node.func, "id", None) == helper for node in ast.walk(tree))
    assert named == called, f"{helper} is handed on under another name: its ids are out of sight"
    ids = set()
    inside = {
        id(call): function
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        for call in ast.walk(function)
        if isinstance(call, ast.Call)
    }
    for call in ast.walk(tree):
        if not (isinstance(call, ast.Call) and getattr(call.func, "id", None) == helper):
            continue
        name, function = call.args[0] if call.args else None, inside.get(id(call))
        first = function.args.args[0].arg if function and function.args.args else None
        if isinstance(name, ast.Constant):
            ids.add(name.value)
        elif isinstance(name, ast.Name) and name.id == first:
            ids |= _names_passed(tree, function.name)
        else:
            raise AssertionError(
                f"line {call.lineno}: {helper}() names its finding by neither a literal nor its caller's"
            )
    return ids


def _declared_finding_ids():
    """Every `id` `bga` can put in `findings[]`, and those the other three modules write as a dict literal."""
    ids = _names_passed(ast.parse((REPO / "bga/findings.py").read_text(encoding="utf-8")), "_finding")
    # `find_restructuring_findings` builds its dict literally rather than
    # through the `_finding(...)` helper read above, and
    # `UX-102`'s Plane 3 finding is built in the tool because it reads
    # BuildStream's own logs, which the analyzer never sees.
    for module in ("bga/correlate.py", "tools/bst_cache_logs.py", "bga/cache_trend.py"):
        ids |= set(re.findall(r"'id': '([a-z0-9-]+)'", (REPO / module).read_text(encoding="utf-8")))
    return ids


def test_an_id_a_helper_hands_on_is_read_at_its_callers():
    """`UX-1753`: both call forms the module uses, and a third is refused rather than passed over."""
    tree = ast.parse(
        "def low(name, x):\n    return _finding(name, x)\n\nlow('a-b', 1)\n_finding(\n    'c-d',\n    2)\n"
    )
    assert _names_passed(tree, "_finding") == {"a-b", "c-d"}
    with pytest.raises(AssertionError, match="line 1"):
        _names_passed(ast.parse("_finding('a' + tail, 1)"), "_finding")
    with pytest.raises(AssertionError, match="another name"):
        _names_passed(ast.parse("make = _finding\nmake('a', 1)"), "_finding")


def test_every_finding_id_appears_in_the_published_table():
    """`docs/guides/cli.md` publishes the id set as the contract a CI
    gate keys on, so an id missing from it is a documented contract that
    does not match the code.

    `UX-88` shipped that table with 15 ids and verified it with a
    throwaway script. `UX-92` added `cache-hit-ratio` and
    `cache-transfer-cost` days later and the table stayed at 15 - the
    same drift, inside one commit range. This is that script, kept.
    """
    published = (REPO / "docs/guides/cli.md").read_text(encoding="utf-8")
    missing = sorted(i for i in _declared_finding_ids() if f"| `{i}` |" not in published)
    # correlate's own table repeats some of these ids, so analyze's are looked for in analyze's.
    table = published.split("all defined in `bga/findings.py`", 1)[1].split("`bga correlate --format json`", 1)[0]
    analyze = _names_passed(ast.parse((REPO / "bga/findings.py").read_text(encoding="utf-8")), "_finding")
    missing += sorted(i for i in analyze if f"\n| `{i}` |" not in table)
    assert missing == [], f"finding id(s) declared in code but absent from the table in docs/guides/cli.md: {missing}"


def test_the_pinned_bst_tier_count_matches_the_number_of_marked_tests():
    """CI pins how many `bst`-marked tests must run, so that a *skip*
    cannot read as a pass. The pin is the one hand-written copy of that
    number; this asserts it against the tests themselves.

    `UX-91` added the fifteenth marked test and moved the pin. Four
    documents still said fourteen. The fix for that is not to update
    four numbers - it is to stop writing the number down anywhere a
    check cannot reach.

    Counted by **collecting** the tier rather than by counting
    `@pytest.mark.bst` decorators. The two agree only while no marked
    test is parametrized, and the first one that was (`UX-119`'s
    status-parity check, three scripts) made the decorator count say 24
    where CI's own `N passed` said 26. CI greps the number pytest
    prints, so the pin has to mean what pytest means.

    `UX-480`: the number is written **twice** in that step - once in the
    `grep -qE` that decides, and once in the `echo` that explains - and
    this guard read only the echo. Round 72 raised the tier from 43 to
    45, edited the echo, missed the grep, and this stayed green over two
    commits while `bst-tests` failed on a suite where all 45 passed. Both
    are read now, and against each other as well as against pytest: the
    one that decides is the grep.
    """
    collected = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-m",
            "bst",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
            str(REPO / "tests"),
        ],
        capture_output=True,
        text=True,
        cwd=REPO,
    )
    assert collected.returncode == 0, collected.stdout[-2000:] + collected.stderr[-2000:]
    # pytest's own summary, because `pyproject.toml`'s `addopts = "-v"`
    # keeps `-q` from producing the one-line-per-test form.
    summary = re.search(r"(\d+)/\d+ tests collected", collected.stdout)
    assert summary, collected.stdout[-2000:]
    marked = int(summary.group(1))
    assert marked, "collected no bst-marked tests at all - the marker or the path moved"

    workflow = (REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    said = re.search(r"Expected exactly (\d+) bst-gated tests to run", workflow)
    assert said, "the bst-tests job no longer pins a count - that pin is the guard"
    # The one that actually decides the step's exit status.
    asserted = re.search(r"grep -qE \"\(\^\|\[\[:space:\]=\]\)(\d+) passed", workflow)
    assert asserted, (
        "the bst-tests job no longer greps for `N passed` - that grep is what "
        "fails the step, and this guard cannot read a pin that is not there"
    )
    assert int(asserted.group(1)) == int(said.group(1)), (
        f"the bst-tests job greps for {asserted.group(1)} passed and its message "
        f"says {said.group(1)}. The grep is what decides, so a reader who trusts "
        f"the message is told the wrong number - and this is exactly how round 72 "
        f"shipped a red job on a green tier (UX-480)."
    )
    assert int(asserted.group(1)) == marked, (
        f"{marked} bst-gated test(s) collect but .github/workflows/ci.yml greps for "
        f"{asserted.group(1)}. Update the pin deliberately - it is what stops a "
        f"skipped tier reading as a pass."
    )


def test_the_packaging_config_keeps_tools_out_of_the_top_level():
    """UX-94: the wheel must own exactly one top-level name.

    `UX-77` made the aliases work from an installed wheel by packaging
    `tools*`, which shipped a top-level package called `tools` into
    site-packages - about the most generic importable name in Python.
    Two distributions that both ship `tools/` overwrite each other's
    files, and pip does it silently.

    The directory stays `tools/` in the repository and installs as
    `bga._tools`, so nothing in the checkout had to move. This asserts
    the mapping is still declared; CI's `packaging` job asserts the
    built wheel actually behaves (every alias from an empty directory in
    a clean venv, `hook.c` present, and nothing importable as `tools`).
    """
    try:
        import tomllib
    except ModuleNotFoundError:  # pragma: no cover - Python 3.9/3.10
        pytest.skip("tomllib is 3.11+; CI's packaging job covers this everywhere")

    config = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))
    setuptools = config["tool"]["setuptools"]

    assert setuptools["package-dir"] == {"bga._tools": "tools"}
    packages = setuptools["packages"]
    top_level = {name.split(".")[0] for name in packages}
    assert top_level == {"bga"}, f"the wheel would ship top-level {sorted(top_level)}"
    assert "bga._tools" in packages and "bga._tools.native_trace" in packages
    assert "bga._tools.native_trace" in setuptools["package-data"]
    # UX-901: a new `tools/` package is invisible to the wheel until listed.
    subpackages = {
        "bga._tools." + p.parent.relative_to(REPO / "tools").as_posix().replace("/", ".")
        for p in (REPO / "tools").glob("*/__init__.py")
    }
    assert subpackages <= set(packages), f"unlisted: {sorted(subpackages - set(packages))}"


# --- UX-98: table rows GitHub will render as written ------------------
#
# The one markdown defect this repository has actually shipped, five
# times across three files, one of them broken since the P-task era: a
# table row whose cell count does not match its header, because a
# literal `|` inside the row was not escaped. GitHub splits table rows
# on `|` *even inside backtick spans*, so a quoted jq pipeline turns a
# 6-column row into 8 cells and the table collapses.
#
# This is checked here rather than by the markdown linter because
# `pymarkdownlnt` cannot see it: it implements MD001-MD048, and the
# table rules (MD055 pipe style, MD056 column count) are markdownlint
# v0.34+ additions with no PyMarkdown equivalent. Measured, not assumed
# - see UX-98. `make lint-docs` covers the rest of the correctness
# class; this covers the part that actually broke.


def _tables(text: str):
    """Yield each pipe table as a list of (line number, row).

    A table is a *contiguous* run of rows starting with `|`; anything
    else ends it. Tracking that matters — two tables of different widths
    in one file are normal, and treating the file as one table would
    fail on every document here.

    Fenced code blocks are skipped entirely: a `|` in a shell pipeline
    inside a fence is not a table row.
    """
    in_fence = False
    current = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            if current:
                yield current
                current = []
            continue
        if in_fence:
            continue
        if stripped.startswith("|"):
            current.append((number, stripped))
        elif current:
            yield current
            current = []
    if current:
        yield current


def _cell_count(row: str) -> int:
    """Cells in a table row, counted the way a renderer counts them.

    A backslash-escaped pipe does not split a cell; a leading and
    trailing pipe are delimiters rather than empty cells.
    """
    without_escapes = row.replace("\\|", "\x00")
    inner = without_escapes.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    return len(inner.split("|"))


def _is_separator(row: str) -> bool:
    return not row.replace("|", "").replace("-", "").replace(":", "").strip()


def test_every_table_row_has_its_header_cell_count():
    """A row that does not match its header renders as a broken table.

    The failure is invisible in every editor that renders leniently,
    which is how it survived in three files at once - including one
    broken since the P-task era.
    """
    broken = []
    for path in _markdown_files():
        for table in _tables(path.read_text(encoding="utf-8")):
            header_cells = _cell_count(table[0][1])
            for number, row in table[1:]:
                if _is_separator(row):
                    continue
                cells = _cell_count(row)
                if cells != header_cells:
                    broken.append(
                        f"{path.relative_to(REPO)}:{number}: {cells} cells against a "
                        f"{header_cells}-cell header - an unescaped pipe splits a cell"
                    )
    assert broken == [], "malformed markdown table row(s):\n  " + "\n  ".join(broken)


def test_no_table_is_split_by_a_blank_line():
    """A blank line inside a table ends it, and GitHub renders whatever
    follows as a second, headerless table.

    The rule is exact rather than heuristic: a well-formed table is a
    header row, a `|---|` separator, then body rows. So a run of table
    rows whose *second* row is not a separator is not a table at all —
    it is the tail of one that a blank line cut in half. The author sees
    one table in their editor; the reader sees two, the second with the
    first body row promoted to a header.

    Found three of these on first run — two in the backlog status table,
    one in `architecture.md` — after a report that the previewer was
    breaking at `docs/backlog/scenarios/README.md:111`.
    """
    fragments = []
    for path in _markdown_files():
        for table in _tables(path.read_text(encoding="utf-8")):
            if len(table) >= 2 and _is_separator(table[1][1]):
                continue
            number, row = table[0]
            fragments.append(
                f"{path.relative_to(REPO)}:{number}: table rows with no `|---|` "
                f"header separator — a blank line above split a table: {row[:60]}"
            )
    assert fragments == [], "split markdown table(s):\n  " + "\n  ".join(fragments)


def _lint_recipe():
    """`lint-docs`'s command line, out of the Makefile rather than
    restated here - the point is that the two agree."""
    body = (REPO / "Makefile").read_text(encoding="utf-8")
    found = re.search(r"^lint-docs:\n((?:\t.*\n)+)", body, flags=re.M)
    assert found, "no lint-docs recipe in the Makefile any more"
    return found.group(1).replace("\t", "").replace("\\\n", " ")


def test_scenario_filenames_are_zero_padded_so_they_sort():
    """Backlog filenames sort the way a reader expects in `ls`.

    Lexicographic sort is what every directory listing, file picker and
    `git status` uses, and it puts `UX-100` between `UX-10` and `UX-11`.
    With 103 scenarios that interleaving makes the listing unreadable.
    Four digits give room the project will not reach.

    The *identifier* stays unpadded — `UX-97` in prose, `UX-0097-…md` as
    a filename — because the id is what people say and write, and
    renaming it would invalidate every reference in every commit message
    and audit already written.
    """
    offenders = [
        path.name
        for path in sorted((REPO / "docs/backlog/scenarios").glob("UX-*.md"))
        if not re.match(r"^UX-\d{4}-", path.name)
    ]
    assert offenders == [], (
        f"scenario filenames must be zero-padded to four digits so they sort lexicographically: {offenders}"
    )


def test_the_docs_lint_scans_the_tree_it_names():
    """UX-109: `make lint-docs` ran PyMarkdown without `-r`, which does
    not recurse - so the gate scanned exactly two files, `README.md` and
    `docs/README.md`, while naming `docs/`. Every other document was
    unlinted, and with `-r` the same configuration reported **1300**
    violations across ~150 of them.

    Same shape as `UX-84` (a whole test tier gated on a binary CI did
    not have) and `UX-97` (a count grep anchored at a column the output
    never used): a gate that cannot fail, in a repository written as
    though it holds.

    `UX-509` replaced the walk with `git ls-files`, so there is no `-r`
    to pin any more - and the behaviour is now checkable directly,
    which is better than pinning the flag that used to stand for it.
    The claim is unchanged: a document nested under each named root is
    in the set the lint really receives.
    """
    recipe = _lint_recipe()
    listing = recipe.split("|", 1)[0]
    files = subprocess.run(listing, shell=True, cwd=REPO, capture_output=True, text=True).stdout.split("\0")
    files = [name for name in files if name]
    assert len(files) > 100, (
        f"the docs lint receives {len(files)} file(s) - it scanned two "
        f"before UX-109 and that is the state this guard exists to catch"
    )
    # One *nested* document per root: a listing that reached only the
    # top of each would pass a name check and be UX-109 again.
    for deep in (
        "README.md",
        "CLAUDE.md",
        "REVIEW.md",
        "docs/backlog/scenarios/README.md",
        ".claude/skills/verify/SKILL.md",
    ):
        assert deep in files, f"the docs lint no longer reaches {deep}: it received {len(files)} file(s)"


# `**Status:** 🟢 Done | ...` on the task file's header line, and the
# status cell of the backlog table's row for the same item.
_STATUS_EMOJI = ("🔴", "🟡", "🟢", "⚪")
_TABLE_ROW = re.compile(r"^\|\s*UX-0*(\d+)\s*\|")
_FILE_ID = re.compile(r"^UX-0*(\d+)-")


# UX-232 split the backlog by liveness: open rows in README.md, closed
# ones verbatim in closed.md. Both are the backlog, so every guard over
# it reads both - a guard that kept looking at one file would go quiet
# for 225 of the 234 rows the day the split landed.
#
# `UX-387`: that is exactly what had happened to `dev_close_task.py`,
# the *fast* check a contributor runs before committing - it read the
# open index only, so it answered for 7 rows of 386 and printed
# "0 problem(s)" for the rest. Two readings of one property is how they
# came to disagree, so there is now one: the tool's, imported here.
from tools.dev_close_task import (
    PRIORITIES as _PRIORITIES,
)
from tools.dev_close_task import (
    STATUS_WORDS as _STATUS_WORDS,
)
from tools.dev_close_task import (
    TOPIC_ORDER as _TOPIC_ORDER,
)
from tools.dev_close_task import (
    backlog_files as _backlog_files,
)
from tools.dev_close_task import (
    close_status_line as _close_status_line,
)
from tools.dev_close_task import closed_rows
from tools.dev_close_task import (
    file_priorities as _file_priorities,
)
from tools.dev_close_task import (
    file_statuses as _file_statuses,
)
from tools.dev_close_task import (
    file_topics as _file_topics,
)
from tools.dev_close_task import (
    header_topic as _header_topic,
)
from tools.dev_close_task import (
    index_header as _index_header,
)
from tools.dev_close_task import (
    open_rows as _open_rows,
)
from tools.dev_close_task import (
    priority_disagreements as _priority_disagreements,
)
from tools.dev_close_task import (
    status_marker as _status_marker,
)
from tools.dev_close_task import (
    status_words as _status_words,
)
from tools.dev_close_task import (
    table_priorities as _table_priorities,
)
from tools.dev_close_task import (
    table_statuses as _table_statuses,
)
from tools.dev_close_task import (
    topic_disagreements as _topic_disagreements,
)

OPEN = "the open index (derived from the task files, UX-2413)"


def _rows_by_file():
    """`{item number: [file, ...]}` - for the exactly-one-of-two guard."""
    where = {}
    for uid, *_rest in _open_rows():
        where.setdefault(int(uid[3:]), []).append(OPEN)
    for path in _backlog_files():
        if not path.exists():
            continue
        name = path.relative_to(REPO).as_posix()
        for line in path.read_text(encoding="utf-8").splitlines():
            match = _TABLE_ROW.match(line)
            if match:
                where.setdefault(int(match.group(1)), []).append(name)
    return where


def test_every_task_file_declares_a_status():
    """The guard below compares two markers; a file with none would make
    it vacuously pass for that item."""
    missing = [
        name
        for _number, (name, line) in sorted(_file_statuses().items())
        if line is None or _status_marker(line) is None
    ]
    assert missing == [], f"task file(s) with no `**Status:**` marker in their first 8 lines: {missing}"


def test_a_row_has_exactly_one_priority_cell():
    """`UX-657`'s instrument, before the claim that rests on it.

    The two tables have different column orders - the open index is
    `id, scenario, topic, priority, serves, status`, the closed one
    `id, scenario, priority, depends on, status, task file` - so the
    cell is found by value, as `table_statuses` finds its own. That
    read is sound only while no row has two cells equal to a priority
    word; `table_priorities` answers `None` for one that does, and the
    pair clause below would then go quiet on it rather than fail.
    """
    unreadable = sorted(number for number, cell in _table_priorities().items() if cell is None)
    assert unreadable == [], (
        "backlog row(s) with no single priority cell, so the pair guard "
        f"below cannot read them: {[f'UX-{n}' for n in unreadable]}"
    )


def test_every_task_file_declares_a_priority():
    """The other half of the same non-vacuity, and the twin of
    `test_every_task_file_declares_a_status` above: a header with no
    `**Priority:**` compares `None` to `None` for that item."""
    missing = [name for _number, (name, word) in sorted(_file_priorities().items()) if word not in _PRIORITIES]
    assert missing == [], f"task file(s) with no `**Priority:**` word in their first 8 lines: {missing}"


def test_every_rows_priority_matches_its_task_files():
    """`UX-657`. The twin of the status pair above.

    `UX-131` guarded status and `UX-387` gave it one reading in the
    tool; priority got neither, and three of 654 rows had drifted -
    two of them written by hand one round before this clause.
    """
    assert _priority_disagreements() == [], (
        "backlog row(s) whose priority disagrees with the task file's "
        "header:\n  "
        + "\n  ".join(_priority_disagreements())
        + "\nThe task file is the record; update the closed row to match it."
    )


def _in_a_linked_worktree():
    """`UX-561`: is this checkout a linked worktree rather than the
    shared one?

    `git worktree add` writes `.git` as a *file* holding `gitdir: ...`;
    the main checkout has a directory. No subprocess, so the guard
    costs nothing and works with git absent.
    """
    return (REPO / ".git").is_file()


#: `UX-736`: architecture.md's own history table, scoped by its own
#: heading rather than by row shape alone - a `| UX-N | ... |` row
#: elsewhere in the document (or a renamed heading) must not silently
#: take its place, which is how the backlog's population went unread
#: for this table in the first place.
_ARCHITECTURE_TABLE_HEADING = "## Real extensions beyond the original spec"


def _architecture_table_statuses():
    """`{item number: status cell}` from architecture.md's history table.

    Its cells carry `marker + words` (`🟡 Partial`), not the backlog's
    bare marker - `_status_marker` finds the glyph inside either shape,
    so the same comparison applies unchanged.
    """
    path = REPO / "docs/design/architecture.md"
    lines = path.read_text(encoding="utf-8").splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(_ARCHITECTURE_TABLE_HEADING)), None)
    if start is None:
        return {}
    end = next((i for i, line in enumerate(lines[start + 1 :], start + 1) if line.startswith("## ")), len(lines))
    statuses = {}
    for line in lines[start:end]:
        match = _TABLE_ROW.match(line)
        if not match:
            continue
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        marker = next((c for c in cells if c[:1] in _STATUS_EMOJI), "")
        if marker:
            statuses[int(match.group(1))] = marker
    return statuses


def test_the_architecture_chapter_links_the_backlog_instead_of_copying_it():
    """`UX-1293`: the third copy is gone, and the chapter is still read -
    a heading rename fails here, and so does a status row typed back in."""
    text = (REPO / "docs/design/architecture.md").read_text(encoding="utf-8")
    assert _ARCHITECTURE_TABLE_HEADING in text, f"architecture.md lost {_ARCHITECTURE_TABLE_HEADING!r}"
    chapter = text.split(_ARCHITECTURE_TABLE_HEADING, 1)[1].split("\n## ", 1)[0]
    assert "](../backlog/scenarios/README.md)" in chapter, "the chapter no longer links the backlog"
    rows = _architecture_table_statuses()
    assert rows == {}, f"architecture.md types {len(rows)} status row(s) the backlog already holds"


def test_the_table_status_matches_the_task_files():
    """UX-131: two hand-maintained copies of one fact, for the third time.

    Round 11 found the table 🟢 where the file was 🔴 (`UX-85`); round 12
    found row wording drift; round 13 found **five** rows 🔴 against
    files that were 🟢 with full verification logs — the closing commit
    of a range simply never touched the table.

    The repo's own conclusion applies verbatim: every hand-maintained
    correspondence here has drifted within days, and every mechanically
    checked one has held. Only the marker is pinned — row *summaries*
    legitimately compress and stay prose.

    `UX-736`: a **third** copy, `docs/design/architecture.md`'s own
    history table, is checked the same way and folded into one report.

    `UX-791`: the loop below only ever visits an id `_file_statuses()`
    already knows, so a row for one it does not - no task file, no
    index row - was never looked at. The tables' own rows are walked
    too, and an id missing from `_file_statuses()` reds naming the
    table it sits in.
    """
    tables = {
        "the closed rows": _table_statuses(),
        "docs/design/architecture.md": _architecture_table_statuses(),
    }
    file_statuses = _file_statuses()
    disagreements, pending = [], []
    for number, (name, line) in sorted(file_statuses.items()):
        in_file = _status_marker(line or "")
        for table_name, rows in tables.items():
            if number not in rows:
                continue
            in_table = _status_marker(rows[number])
            if in_table == in_file:
                continue
            if _in_a_linked_worktree() and in_file == "🟢" and in_table == "🔴":
                # `UX-561`: a track closes its item and leaves the index
                # alone, because `decompose` makes README.md a merge hotspot
                # the orchestrator owns. In the track's tree that is the
                # instructed state, not drift - and failing on it made every
                # track disable `selector-before-commit.sh` to commit
                # correct work. Only this direction, and only here: 🟢 in
                # the table over 🔴 in the file is the drift `UX-131` found
                # three times, and it still fails everywhere.
                pending.append(f"UX-{number}: {name} is 🟢, its row not moved yet")
                continue
            disagreements.append(f"UX-{number} ({table_name}): table says {in_table}, {name} says {in_file}")
    # `UX-791`: absence, not disagreement - a row for an id with no task
    # file at all. `closed.md` is out of scope: `dev_close_task.py
    # --check` already owns that index (`topics()` calls `task_file()`
    # on every closed row and raises on exactly this). `README.md`'s own
    # rows are not covered by that and are read here, alongside
    # architecture.md's.
    open_only = {number for number, files in _rows_by_file().items() if files == [OPEN]}
    orphan_tables = {
        "the open index": open_only,
        "docs/design/architecture.md": set(tables["docs/design/architecture.md"]),
    }
    for table_name, numbers in orphan_tables.items():
        for number in sorted(numbers - set(file_statuses)):
            disagreements.append(f"UX-{number} ({table_name}): a row with no task file")
    if pending:
        print(
            "\n".join(
                [
                    "a track's tree: these rows are the orchestrator's to move "
                    "(UX-561), and `dev_close_task.py --move` is what moves them:"
                ]
                + [f"  {one}" for one in pending]
            )
        )
    assert disagreements == [], (
        "a status table and its task files disagree about status:\n  "
        + "\n  ".join(disagreements)
        + "\nUpdate the closed row in the same commit as the file (docs/contributing/fixing-guide.md)."
    )


def test_every_bga_command_the_docs_tell_you_to_type_exists():
    """UX-126 extended this: the guides now teach `bga snapshot` first,
    and a front door named in a guide but absent from the dispatch table
    is worse than an undocumented one - the reader types it and gets
    argparse's "invalid choice".

    Both halves of the CLI are checked, because a reader cannot tell
    them apart: the tool aliases in `tools_dispatch` and the analyzer's
    own subcommands.
    """
    from bga.cli import create_parser
    from bga.tools_dispatch import TOOL_ALIASES

    known = set(TOOL_ALIASES)
    for action in create_parser()._actions:
        if getattr(action, "choices", None) and action.dest == "command":
            known |= set(action.choices)

    command_re = re.compile(r"\bbga ([a-z][a-z-]*)")
    offenders = []
    for path in _instructional_files():
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for name in command_re.findall(line):
                # `bga --help`, `bga doctor` and friends are commands;
                # prose like "bga refuses" is not, so only flag a word
                # that looks like one and is not known.
                if name in known or name in {"is", "does", "refuses", "says", "and", "on", "can", "it"}:
                    continue
                offenders.append(f"{path.relative_to(REPO)}:{number}: bga {name}")
    assert offenders == [], "documented `bga <command>` with no such command:\n  " + "\n  ".join(offenders)


def test_the_guides_teach_the_two_line_loop():
    """UX-126's acceptance: the quick path is the loop, not the
    plumbing. Pinned because the three-command form is what three audit
    rounds actually ran, and it will drift back without a guard."""
    guide = (REPO / "docs" / "guides" / "real-project.md").read_text(encoding="utf-8")

    quick_path = guide.split("## Step 1", 1)[0]
    assert "bga snapshot -- bst build" in quick_path
    assert "bga compare @prev @last" in quick_path


def test_the_cli_reference_does_not_still_say_run_directories_only():
    """UX-134's acceptance asks for the note to be *deleted* rather than
    reworded: the seam it apologised for is closed, and a reference that
    still warns about it sends the reader to type the longer form."""
    reference = (REPO / "docs" / "guides" / "cli.md").read_text(encoding="utf-8")

    assert "Run *directories* only" not in reference
    assert "bga correlate @last\n" in reference, "the short form the note was standing in for is not documented"


def test_the_guide_teaches_the_one_command_baseline_set():
    """UX-154: UX-136's log claimed this guide taught `bga baseline`
    while `grep -c` returned 0 — the claim named a file the commit did
    not touch. A guard, because prose claims about prose are exactly what
    no other test catches."""
    guide = (REPO / "docs" / "guides" / "real-project.md").read_text(encoding="utf-8")

    assert "bga baseline" in guide, "the guide still teaches only the manual --baseline-run assembly"
    assert guide.index("bga baseline") < guide.index("--baseline-run"), (
        "the one-command form should lead; the explicit one is what it composes"
    )


# ---------------------------------------------------------------------------
# UX-180: the documents that describe the verdict, the gate and the source
# axis have to keep describing what the code does.


def _verdict_strings():
    """The verdicts a *comparable* pair can receive, read out of the
    code that emits them.

    Scoped to the significance chain, so the refusal a non-comparable
    pair gets (documented with the exit codes, not with the verdicts)
    does not join the list. Read rather than pinned as literals, so that
    renaming one reddens this guard instead of leaving two documents
    quoting a string `bga` no longer prints.

    `UX-214` moved the branch this used to scrape into
    `classify_against_band`, and the sentences into `VERDICT_SENTENCES`
    keyed by the same enum - which is a better source than a slice of
    source text, and still "read rather than pinned as literals".
    """
    from bga.compare import VERDICT_SENTENCES

    verdicts = set(VERDICT_SENTENCES.values())
    assert len(verdicts) == 6, (
        f"the significance chain now emits {sorted(verdicts)}"
    )  # UX-1323: different work; UX-1579: host speed
    return verdicts


def test_every_verdict_the_code_emits_is_listed_where_verdicts_are_listed():
    """UX-180 item 2: `UX-170` added a fourth duration verdict and left
    both verdict lists at three, so a reader who met
    `within the baseline set's own observed range` in real output could
    not find it in either document."""
    verdicts = _verdict_strings()
    assert "within the baseline set's own observed range" in verdicts, (
        "the disputed-region verdict is gone from bga/compare.py - update this guard and the documents together"
    )

    for name in ("README.md", "docs/guides/cli.md"):
        text = (REPO / name).read_text(encoding="utf-8")
        missing = sorted(v for v in verdicts if v not in text)
        assert not missing, f"{name} lists no {missing}"


def test_no_document_still_promises_the_gate_and_the_verdict_agree():
    """UX-180 item 3: `--fail-on-regression` has never consulted the
    band, so the claim that the gate 'fails exactly when a human reading
    the report would call it a regression' became false twice over. The
    divergence is allowed; asserting it away is not."""
    surfaces = {
        "bga/compare.py": (REPO / "bga" / "compare.py").read_text(encoding="utf-8"),
        "docs/guides/cli.md": (REPO / "docs" / "guides" / "cli.md").read_text(encoding="utf-8"),
    }
    for name, text in surfaces.items():
        assert "never a second, silently-different definition" not in text, (
            f"{name} still promises an equivalence UX-59 and UX-170 removed"
        )

    assert "Where the gate and the verdict now diverge" in surfaces["bga/compare.py"], (
        "regression_exceeds_threshold's docstring should name the two divergences"
    )


_GLOSSARY_TERMS = (
    "**resource**",
    "**blast**",
    "**keying: ref vs content**",
    "**work vs wall clock**",
    "**building vs assembling**",
)


def test_the_glossary_defines_the_terms_the_source_axis_introduced():
    """UX-180 item 6, against UX-138's rule: a word three documents use
    precisely is defined once, in the index, or it drifts."""
    index = (REPO / "docs" / "README.md").read_text(encoding="utf-8")
    glossary = index.split("## Words this project uses precisely", 1)[1]
    glossary = glossary.split("\n---", 1)[0]

    missing = [term for term in _GLOSSARY_TERMS if term not in glossary]
    assert not missing, f"the glossary defines no {missing}"


def test_the_readme_stays_inside_its_measured_line_budget():
    """UX-135 set `wc -l README.md` <= 250 and measured 420 -> 245 to
    reach it; UX-180 item 7 found it at 266. Exceeding a measured target
    is allowed - doing it silently is what turned 420 into '430'."""
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    lines = len(readme.splitlines())

    if lines > 250:
        assert f"{lines} lines" in readme, (
            f"README is {lines} lines against UX-135's 250-line budget and "
            "carries no annotation restating the number and the reason"
        )


#: A bare duration - `5m11s`, `21s`, `5 min` - the shape `UX-236` gave
#: every `make test*` figure `UX-551` found was not reproducible: the
#: whole suite read 333s and 418s on the same commit an hour apart, and
#: the guide's own `make test-small` readings are 18.2s and 20.8s.
_WALL_CLOCK = re.compile(r"\b\d+\s*(?:m\d+s|min(?:ute)?s?|s)\b", re.I)

#: Any `make test` command line - the whole suite or a `-<suffix>`
#: tier/alias (`test-small`, `test-tiers`, `test-touching`, ...). Not
#: `(?!-)`, which let `test-tiers` etc. through the first version of
#: this guard.
_TEST_TARGET = re.compile(r"\bmake test(?:-\S+)?\b")


def test_no_readme_line_states_a_suite_wall_clock_beside_make_test():
    """UX-779: every `make test*` command's wall clock moves more than
    2x with the machine (`UX-551`), so no bare second-count belongs on
    its line inside a runnable block - or on the line directly below
    it, which is where a comment too long for one line wraps to
    (`(roughly 5 minutes)` on its own line reads as attached to the
    command above it). Scoped to fenced `bash` blocks: prose elsewhere
    in the README explains and dates the guide's own historical
    readings, which is the fix, not the defect."""
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    offenders = []
    for fence in re.findall(r"```bash\n(.*?)```", readme, re.S):
        lines = fence.splitlines()
        for number, line in enumerate(lines):
            if not _TEST_TARGET.search(line):
                continue
            window = [line]
            if number + 1 < len(lines):
                window.append(lines[number + 1])
            for text in window:
                if _WALL_CLOCK.search(text):
                    offenders.append(text.strip())
    assert offenders == [], (
        "README states a wall clock beside (or directly below) a "
        "`make test*` command, which UX-551 found is not reproducible "
        "across machines:\n  " + "\n  ".join(offenders)
    )


#: A clone-size figure - `50 MiB`, `5.3 MiB`, `47 KiB` - ages the way
#: `UX-551` found a wall clock does: the `captures/*` branches this repo
#: carries only grow (`UX-839`).
_CLONE_SIZE = re.compile(r"\d[\d.]*\s*(?:MiB|KiB)\b")
_CLONE_SIZE_DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
_CLONE_SIZE_CMD = re.compile(r"`[^`]*\b(?:du|git clone)\b[^`]*`")
_PAREN_GROUP = re.compile(r"\(([^()]*)\)")


def test_every_readme_clone_size_sits_in_a_dated_commanded_parenthetical():
    """UX-839: the Install section's default-vs-`--single-branch` sizes
    grow with every `captures/*` branch the repository picks up, so a
    bare figure ages like the wall clock above - each one must sit
    inside a parenthetical that also names a date and a `du`/`git
    clone` command, the shape the branch-count clause beside it already
    has."""
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    install = readme.split("\n## Install", 1)[1].split("\n## ", 1)[0]
    offenders = []
    for figure in _CLONE_SIZE.finditer(install):
        start, end = figure.span()
        group = next(
            (p.group(1) for p in _PAREN_GROUP.finditer(install) if p.start() <= start and end <= p.end()), None
        )
        if group is None or not _CLONE_SIZE_DATE.search(group) or not _CLONE_SIZE_CMD.search(group):
            offenders.append(figure.group(0))
    assert offenders == [], (
        "README's Install section states a clone-size figure that is "
        "not inside a parenthetical naming both a date and a `du`/`git "
        "clone` command:\n  " + "\n  ".join(offenders)
    )


def _github_slug(heading: str) -> str:
    """GitHub's heading-to-anchor rule: lowercase, drop everything but
    word characters/spaces/hyphens, then turn every remaining space
    into a hyphen - each one, not the run, so an em dash's two
    flanking spaces make a double hyphen. Confirmed against this repo's
    own `real-project.md#step-7--change-something-then-prove-it`."""
    heading = heading.strip().lower()
    heading = re.sub(r"[^\w\s-]", "", heading)
    return heading.replace(" ", "-")


def test_the_readmes_link_into_the_guide_names_a_heading_that_exists():
    """UX-779: `test_every_relative_documentation_link_resolves` strips
    the anchor before checking the target, so a hand-derived anchor
    that stops matching a renumbered heading is invisible to it. This
    reads the guide's own `## ` headings and slugs each one."""
    guide = (REPO / "docs/contributing/fixing-guide.md").read_text(encoding="utf-8")
    slugs = {_github_slug(h) for h in re.findall(r"(?m)^## (.+)$", guide)}
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    anchors = re.findall(r"\(docs/contributing/fixing-guide\.md#([a-z0-9-]+)\)", readme)
    assert anchors, "README links no anchor into the fixing guide"
    missing = [a for a in anchors if a not in slugs]
    assert missing == [], (
        f"README links fixing-guide.md anchor(s) {missing}, which no `## ` heading in the guide slugs to"
    )


def test_the_keying_claim_carries_the_provenance_it_was_accepted_with():
    """UX-174's acceptance asked for provenance on the `directory:`
    claim, measured preferred; UX-180 item 5 found none. The note names
    the BuildStream version, both key sites, and real `%{full-key}`
    output."""
    guide = (REPO / "docs" / "guides" / "real-project.md").read_text(encoding="utf-8")
    section = guide.split("## One repository, many elements", 1)[1]

    assert "get_unique_key()" in section
    assert 'key_dict["directory"] = source._directory' in section, (
        "the note should say where BuildStream keys the staging path, since that is the half a reader gets wrong"
    )
    assert "BuildStream 2.7.0" in section, "the measurement names no version"
    assert "%{full-key}" in section, "no measured keys, only an argument"


# ---------------------------------------------------------------------------
# UX-192: the reference has to name the flag that changes what the answer
# contains, and the round-trip's own precondition.


def test_the_cli_reference_documents_the_blast_command():
    """`bga blast` shipped in round 18 with a one-line mention in the
    entry-point block and no entry of its own, so `--no-cost` - which
    changes what the answer contains - was documented nowhere."""
    reference = (REPO / "docs" / "guides" / "cli.md").read_text(encoding="utf-8")

    assert "## `bga blast`" in reference, "the reference has no blast entry"
    entry = reference.split("## `bga blast`", 1)[1].split("\n## ", 1)[0]
    assert "--no-cost" in entry
    assert "--project" in entry
    for reading in ("url", "path", "element"):
        assert reading in entry, f"the resolution order does not name {reading}"
    assert "exits 0" in entry, "a question, not a gate - and the entry should say so"


def test_every_flag_blast_accepts_is_in_its_entry():
    """The entry cannot fall behind the parser: a flag that exists and is
    undocumented is how `--no-cost` shipped invisible."""
    from bga.cli import create_parser

    blast = None
    for action in create_parser()._actions:
        if getattr(action, "choices", None) and hasattr(action.choices, "keys"):
            blast = action.choices.get("blast")
    assert blast is not None, "no `blast` subparser"

    entry = (
        (REPO / "docs" / "guides" / "cli.md")
        .read_text(encoding="utf-8")
        .split("## `bga blast`", 1)[1]
        .split("\n## ", 1)[0]
    )
    flags = {option for action in blast._actions for option in action.option_strings if option.startswith("--")} - {
        "--help"
    }
    missing = sorted(flag for flag in flags if flag not in entry)
    assert not missing, f"cli.md's blast entry documents no {missing}"


def test_the_ci_journey_documents_the_cross_host_gate():
    """UX-186's acceptance: the journey this most affects has to name
    the flag that decides whether a CI farm's gates fire at all."""
    guide = (REPO / "docs" / "guides" / "ci-comment.md").read_text(encoding="utf-8")

    assert "--allow-cross-host" in guide
    assert "host_manifest" in guide, "the field a reader would go looking for"
    assert "exit 6" in guide, "the code a pipeline branches on"
    assert "host unknown" in guide.lower(), "old captures still compare, and the guide should say so"


def _versioning_history():
    """§3.7 after its pinning clause: the `UX-288` sentence and what
    follows. The pinning clause's live ids are read by
    `test_the_process_documents_derive_their_figures.py`; two guards on
    one sentence is how the two disagree."""
    item = (
        (REPO / "docs" / "contributing" / "fixing-guide.md")
        .read_text(encoding="utf-8")
        .split("\n7. **If your fix renames", 1)[1]
    )
    return item.split("are what a consumer pins", 1)[1].split("\n8. ", 1)[0]


def test_the_fixing_guide_names_the_output_versioning_rule():
    """UX-190: a rule that lives only in a module docstring is a rule
    the next fixer does not meet. The checklist is where they look.

    `UX-599`: the version this asserts is read off `bga/schemas.py`,
    not typed. **It is checking a historical version, not the current
    one** - the sentence says what `analyze` was bumped *to* first, so
    the id it names must be one `schemas.py` lists as superseded. A
    later bump leaves it green, which is correct; a history sentence
    rewritten to a live id reds.
    """
    guide = (REPO / "docs" / "contributing" / "fixing-guide.md").read_text(encoding="utf-8")

    named = set(re.findall(r"`([a-z][a-z0-9-]*/v\d+)`", _versioning_history()))
    assert named, "§3.7's history names no contract id"
    live = named - set(contracts.superseded())
    assert not live, (
        f"§3.7's history names {sorted(live)}, which `bga/schemas.py` does "
        f"not list as superseded - a history sentence naming a live id "
        f"either dates the wrong bump or is the current {schemas.ANALYZE} "
        f"typed in"
    )
    assert "bump" in guide.lower()
    assert "additionalProperties" in guide, "the rule's other half - an addition is not a breaking change"


def test_the_reference_documents_the_full_flags():
    """UX-187: a flag that restores a folded section is only useful to
    a reader who knows it exists - and the elision line names it, so
    the reference must too."""
    reference = (REPO / "docs" / "guides" / "cli.md").read_text(encoding="utf-8")

    for flag in ("--full-path", "--full-sources"):
        assert flag in reference, f"cli.md does not document {flag}"
    assert "JSON never truncates" in reference


def test_the_reference_documents_the_suspend_contract():
    """UX-185: a user whose three-hour capture just refused needs to
    find both halves - why it refused, and the flag that prevents it."""
    reference = (REPO / "docs" / "guides" / "cli.md").read_text(encoding="utf-8")

    assert "--inhibit" in reference
    assert "CLOCK_MONOTONIC" in reference, "the mechanism, not just the symptom"
    assert "spans a suspend" in reference


def test_the_reference_documents_the_timeline_command():
    """UX-188: the merge existed and worked for two rounds with no way
    to reach it. A documented command is half of the route."""
    reference = (REPO / "docs" / "guides" / "cli.md").read_text(encoding="utf-8")

    assert "bga timeline" in reference
    assert "--no-keep-raw" in reference
    assert "Perfetto" in reference


def test_the_docs_explain_how_to_turn_completion_on():
    """UX-191: completion that nobody activates is completion nobody
    has. The activation line is the feature."""
    reference = (REPO / "docs" / "guides" / "cli.md").read_text(encoding="utf-8")
    readme = (REPO / "README.md").read_text(encoding="utf-8")

    for text in (reference, readme):
        assert "register-python-argcomplete bga" in text
        assert "bga[completion]" in text
    assert "click" in reference.lower(), "the declined alternative should be recorded where a reader asks"


def test_every_scenario_has_exactly_one_row_across_the_two_files():
    """UX-232 clause 5: the split must not duplicate or drop a row.

    A row is open until a closed row names it (`UX-2413`: the open index
    is the task files). Two rows means a close written twice.
    """
    duplicated = {number: files for number, files in _rows_by_file().items() if len(files) != 1}
    assert duplicated == {}, (
        f"a scenario must appear in exactly one of the open index and the closed rows: {duplicated}"
    )


def test_open_rows_are_open_and_closed_rows_are_closed():
    """Liveness is what the split is *for*."""
    misplaced = []
    for uid, *_rest, status in _open_rows():
        if status.startswith("🟢"):
            misplaced.append(f"{uid} is 🟢 but has no closed row")
    for number, marker in _table_statuses().items():
        if marker[:1] in ("🔴", "🟡"):
            misplaced.append(f"UX-{number} is {marker[:1]} but has a closed row")
    assert misplaced == [], misplaced


def test_every_open_row_carries_a_topic_from_the_closed_set():
    """UX-232 clause 3. The taxonomy is a closed set so the index can be
    counted; a free-text topic is a second title.

    `UX-658`: the set was written here as well as in the tool, and the
    two drifted - so it is read from `TOPIC_ORDER`, which is what the
    index's table already orders by.
    """
    topics = set(_TOPIC_ORDER)
    rows = _open_rows()
    # `UX-562`: 0 open rows is a backlog a round emptied, not a parser
    # that matched nothing - so the vacuity refusal stands on closed.md,
    # which only grows, and the open rows are checked however many.
    closed = [line for line in closed_rows() if _TABLE_ROW.match(line)]
    assert closed, "the row pattern matches nothing in closed.md"
    bad = [f"{row[0]}: {row[3]!r}" for row in rows if row[3] not in topics]
    assert bad == [], f"topic outside the closed set {sorted(topics)}: {bad}"


def test_every_task_file_declares_a_topic():
    """The non-vacuity of the clause below: a file with no
    `**Topic:**` header declares nothing to be outside the set, and the
    twin of `test_every_task_file_declares_a_status` above."""
    missing = sorted(name for name, topic in _file_topics().items() if topic is None)
    assert missing == [], f"task file(s) with no `**Topic:**` header: {missing}"


def test_a_topic_quoted_below_the_header_is_not_the_files_topic():
    """The header is the subject; an Outcome arguing about a topic is
    the argument. `UX-657`'s Outcome quotes `**Topic:** process` in its
    prose, so a whole-file read would report that file as declaring it
    the day its header went missing - a wrong name, not a missing one.
    """
    header = "**Priority:** Low | **Status:** \U0001f534 Open"
    quoted = (
        "# UX-9999: a thing\n\n"
        + header
        + "\n\n## Motivation\n\n"
        + "x\n" * 8
        + "\n## Outcome\n\nFiled with `**Topic:** process` "
        "and refused.\n"
    )
    assert _header_topic(quoted) is None
    assert _header_topic(quoted.replace(header, "**Topic:** docs | " + header, 1)) == "docs"


def test_no_task_file_declares_a_topic_outside_the_set():
    """`UX-658`. The population the open-row clause above cannot see.

    `UX-656` was filed and closed inside round 88, so its row went
    straight to `closed.md` and never sat in the open index - and its
    `process` reached the index's derived topic table, which sorts a
    topic `TOPIC_ORDER` does not name after the eight. The set is
    declared by task files, so the file is what is checked.
    """
    assert _topic_disagreements() == [], (
        "task file(s) declaring a topic outside "
        f"{sorted(_TOPIC_ORDER)}:\n  "
        + "\n  ".join(_topic_disagreements())
        + "\nEither the topic joins TOPIC_ORDER in tools/dev_close_task.py "
        "or the file takes one the set names."
    )


def test_the_index_counts_match_the_rows_they_index():
    """`UX-996`: the index carries neither the counts sentence nor the
    topic table any more - `--counts` prints them, derived, and this
    holds the derivation itself to the rows it is about, the way the
    committed pair used to be held to each other (`UX-131`)."""
    path = REPO / "docs/backlog/scenarios/README.md"
    text = path.read_text(encoding="utf-8")
    rows = _open_rows()
    assert not re.search(r"\*\*\d+ open\*\*", text), "the index states the open count; `--counts` prints it instead"
    assert "| Topic | Open | Total |" not in text, "the index states the topic table; `--counts` prints it instead"
    sentence, table = _index_header()
    assert f"**{len(rows)} open**" in sentence, (
        f"index_header() claims a different open count than the {len(rows)} rows in the table"
    )
    per_topic = {}
    for line in table.splitlines():
        match = re.match(r"^\| (\w+) \| (\d+) \| (\d+) \|$", line)
        if match:
            per_topic[match.group(1)] = int(match.group(2))
    counted = {}
    for row in rows:
        counted[row[3]] = counted.get(row[3], 0) + 1
    for topic, number in counted.items():
        assert per_topic.get(topic) == number, (
            f"index_header() says {per_topic.get(topic)} open {topic} rows; the table has {number}"
        )


def _out_of_scope_entries(path):
    """Each `Out of Scope` bullet, with wrapped continuations joined."""
    text = path.read_text(encoding="utf-8")
    if "## Out of Scope" not in text:
        return None
    body = text.split("## Out of Scope", 1)[1].split("\n## ", 1)[0]
    entries, current = [], None
    for line in body.splitlines():
        if line.strip().startswith("- "):
            if current:
                entries.append(current)
            current = line.strip()[2:]
        elif current is not None and line.strip():
            current += " " + line.strip()
    if current:
        entries.append(current)
    return entries


def test_every_out_of_scope_entry_names_a_task_or_states_a_decline():
    """UX-232 clause 4: an idea parked in `Out of Scope` has been lost
    and dug out again at least once.

    Each entry either references a task id — existing or newly stubbed —
    or says in a clause *why* it is declined. Held for filings from
    UX-227 on; earlier ones are history, and mining them was a one-time
    sweep rather than a rule applied backwards.
    """
    unjustified = []
    for path in sorted((REPO / "docs/backlog/scenarios").glob("UX-*.md")):
        match = _FILE_ID.match(path.name)
        if not match or int(match.group(1)) < 227:
            continue
        entries = _out_of_scope_entries(path)
        assert entries is not None, f"{path.name} has no Out of Scope section"
        for entry in entries:
            names_task = re.search(r"UX-\d+", entry)
            # A reason in a parenthesis, after an em-dash, after a
            # colon - or as a following sentence, which is how most of
            # them are actually written. The first three patterns were
            # derived from the three bare entries UX-232 mined, and
            # under-fit the ninth filing that used the fourth shape:
            # eight of ten round-29 entries stated their reason in a
            # second sentence and were reported as bare. A bare noun
            # phrase still cannot pass - it has no second sentence to
            # put six words in.
            gives_reason = (
                re.search(r"\([^)]{12,}\)", entry)
                or re.search(r"—[^—]{12,}", entry)
                or re.search(r":\s+\S", entry)
                or re.search(r"\.\s+(?:\S+\s+){5,}\S", entry)
            )
            if not (names_task or gives_reason):
                unjustified.append(f"{path.name}: {entry[:70]}")
    assert unjustified == [], (
        f"an Out of Scope entry must reference a task or state why it is "
        f"declined, or the idea is lost again: {unjustified}"
    )


# `UX-454`. The guard above compares the two copies of the marker by
# `status_marker`, which answers with the **glyph** - the only thing the
# two halves have to agree on, and therefore blind to a line that says
# its word twice. Twenty-five files said `🟢 Done Done` under a green
# suite. These two read the other half.
#
# They are deliberately a pair, and neither alone would have caught it:
# the first sees damage in the tree and stays green under the defect
# until someone re-closes a task; the second sees the *mechanism* and
# reddens the moment the substitution stops naming the closed words.


def _status_value(line):
    """`(glyph, words)` from a status line, read **literally**.

    `UX-627`: `status_words()` parses with the very vocabulary under
    test, so a word missing from it is invisible - `🟢 Done Open` reads
    back as `['Done']`. This splits the text instead, and stops at the
    verdict prose `move()` is meant to keep.
    """
    segment = re.search(r"\*\*Status:\*\*\s*([^|]*)", line).group(1)
    segment = re.split(r"\s+[—(]|\s+-\s+", segment)[0]
    glyph, _, words = segment.strip().partition(" ")
    return glyph, words.strip()


def _tree_status_forms():
    """`{(glyph, words): (file, line)}` over the whole backlog.

    Derived from the tree, never enumerated: five literals here stayed
    green while `🔴 Open` - the form every row filed since 2026-09-03
    carries - closed to `🟢 Done Open` seventeen times (`UX-627`).
    """
    forms = {}
    for _number, (name, line) in sorted(_file_statuses().items()):
        if line:
            forms.setdefault(_status_value(line), (name, line))
    return forms


def test_no_task_file_repeats_its_status_word():
    """The tree, read literally rather than parsed."""
    wrong = []
    for _number, (name, line) in sorted(_file_statuses().items()):
        if not line:
            continue
        _glyph, words = _status_value(line)
        if words not in _STATUS_WORDS:
            wrong.append(f"{name}: {words!r}")
        elif _status_words(line) != [words]:
            # The two readings of one property, asserted to agree: the
            # parse is what `--check` trusts and the text is the truth.
            wrong.append(f"{name}: {words!r} parses as {_status_words(line)}")
    assert wrong == [], (
        "task file(s) whose status line carries a word `STATUS_WORDS` "
        "does not name - either `--move` doubled it against a word the "
        "substitution could not see, or the tree has grown a status the "
        "helper has to learn:\n  " + "\n  ".join(wrong)
    )


@pytest.mark.parametrize("value", sorted(_tree_status_forms()))
def test_closing_a_task_twice_says_done_once(value):
    """The mechanism, over every form the tree actually carries.

    Asserted on the closed *text*, not on `status_words()` of it: for
    `🔴 Open` the old clause was already idempotent and already parsed
    back as `['Done']`, so a sixth literal would have passed too.
    """
    name, line = _tree_status_forms()[value]
    once = _close_status_line(line)
    twice = _close_status_line(once)
    assert _status_value(once) == ("🟢", "Done"), (
        f"{name} carries {value!r} and closes to {_status_value(once)!r} - "
        f"the substitution did not name the word it was replacing, so the "
        f"glyph moved and the word stayed"
    )
    assert twice == once, f"closing {name} twice is not idempotent:\n  {once!r}\n  {twice!r}"


def test_the_closing_sweep_reads_more_than_the_closed_form():
    """A sweep over a tree of nothing but `🟢 Done` would pass whatever
    the substitution did to an open row. This is its floor."""
    forms = _tree_status_forms()
    open_words = {words for glyph, words in forms if glyph != "🟢"}
    assert len(forms) >= 4 and len(open_words) >= 2, (
        "the backlog no longer carries enough distinct status forms for the sweep above to mean anything",
        sorted(forms),
    )


def test_the_verdict_prose_survives_a_close():
    """The other half of the same substitution, so a pattern made
    idempotent by swallowing the whole line would not pass.

    `move()` replaces the status *word* and keeps whatever verdict
    follows an em-dash - eleven closed rows carry one.
    """
    closed = _close_status_line("**Status:** 🟡 In Progress — stages 1 and 2 done |")
    assert closed == "**Status:** 🟢 Done — stages 1 and 2 done |", closed


# --- `UX-569`: a file name in code font is a reference too -----------------
#
# `test_every_relative_documentation_link_resolves` above reads markdown
# links only, so a backticked name that resolves to nothing passes.
# Measured over the 36 tracked `.md` outside the dated record:
#
# ```text
# 212 backticked `*.md` spans, 88 distinct names
#     105 repo-root paths   80 beside the document   23 bare basenames
#       4 resolve to nothing:
#         docs/design/architecture.md:1021  `optimization-walkthrough-06.md`
#                                           `design-directions.md`
#         docs/contributing/style-guide.md:48   `design-directions.md`
#                                         :172  `UX-0097-short-slug.md`
# ```
#
# The rule is the one links obey - the name must resolve - widened to
# the three shorthands this tree actually uses. Requiring
# document-relative resolution alone would red 128 of the 212.

_CODE_SPAN = re.compile(r"`([^`\n]+)`")

#: A code span that is only a markdown file name: no spaces, no flags,
#: no glob, no `#anchor` (links own those).
_MD_NAME = re.compile(r"^[\w./+-]+\.md$")

#: `UX-749`: a backlog citation shaped like a path but missing `.md`,
#: which `_MD_NAME` never sees.
_SCENARIO_PSEUDO_PATH = re.compile(r"^docs/backlog/scenarios/[\w.+-]+$")

#: Names written on purpose that are not files, each with why. Every
#: entry is asserted still present, so an exemption cannot outlive its
#: reason (`UX-576`'s `HISTORICAL`).
_NOT_A_FILE = {
    (
        "docs/contributing/style-guide.md",
        "design-directions.md",
    ): "§3's worked example is about the document that reached 1237 "
    "lines before round 11 split it into docs/design/directions.md",
    (
        "docs/contributing/style-guide.md",
        "UX-0097-short-slug.md",
    ): "§9's illustration of the padded-filename form, not a file",
}


def _tracked_paths():
    """The paths the index has. Not the paths on disk: a checkout holds
    `.claude/worktrees/<agent>/`, a whole second copy of the tree."""
    out = subprocess.run(["git", "ls-files"], cwd=REPO, check=True, capture_output=True, text=True).stdout
    return out.splitlines()


def _reference_documents():
    """The `.md` a reader navigates by. `docs/backlog/` and
    `docs/audits/` are the dated record - a task file naming the
    document a past round read is a fact, and renaming it would make
    that record false. The same exclusion `INSTRUCTIONAL` makes."""
    return [
        one for one in _tracked_paths() if one.endswith(".md") and not one.startswith(("docs/backlog/", "docs/audits/"))
    ]


def _locate(rel, name, tracked):
    """The three ways a reader resolves a backticked name, in order:
    beside the document, from the repository root, and as a basename no
    other tracked file shares - `cli.md` is `docs/guides/cli.md` only
    because nothing else ends that way. Returns the tracked path, or
    None."""
    beside = (REPO / rel).parent / name
    try:
        candidate = beside.resolve().relative_to(REPO).as_posix()
        if candidate in tracked:
            return candidate
    except ValueError:
        pass
    if name in tracked:
        return name
    matches = [one for one in tracked if one == name or one.endswith("/" + name)]
    return matches[0] if len(matches) == 1 else None


def _resolves(rel, name, tracked):
    """Whether `_locate` finds `name`."""
    return _locate(rel, name, tracked) is not None


#: `UX-979`: a `file.py::Name` citation in a reference document, e.g.
#: `test_a_run_is_priced.py::TestEveryRegisteredRoundPricesItsAgents`.
_TEST_CITATION = re.compile(r"^(?:tests/unit/)?test_[A-Za-z_]*\.py::[A-Za-z_]+$")

#: A top-level `class` or `def` name, wherever it is indented.
_DEF_NAME = re.compile(r"^\s*(?:class|def)\s+(\w+)", re.MULTILINE)


def _member_exists(path, member):
    """True if the tracked file `path` defines a `class` or `def` named
    `member`."""
    text = (REPO / path).read_text(encoding="utf-8")
    return member in _DEF_NAME.findall(text)


def test_every_backticked_markdown_name_resolves():
    """`UX-88` fixed a link with a literal `...` in it; the same
    document went on naming two files in code font that do not exist,
    because nothing read code spans."""
    tracked = set(_tracked_paths())
    dangling = []
    citations = 0
    for rel in _reference_documents():
        text = (REPO / rel).read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), 1):
            for match in _CODE_SPAN.finditer(line):
                name = match.group(1).strip()
                if (rel, name) in _NOT_A_FILE:
                    continue
                is_name = _MD_NAME.match(name)
                is_pseudo_path = not is_name and _SCENARIO_PSEUDO_PATH.match(name)
                is_test_citation = not is_name and not is_pseudo_path and _TEST_CITATION.match(name)
                if is_test_citation:
                    citations += 1
                    file_part, _, member = name.partition("::")
                    path = _locate(rel, file_part, tracked)
                    if path is None or not _member_exists(path, member):
                        dangling.append(f"{rel}:{number} -> `{name}`")
                    continue
                if not (is_name or is_pseudo_path):
                    continue
                if not _resolves(rel, name, tracked):
                    dangling.append(f"{rel}:{number} -> `{name}`")
    assert dangling == [], "backticked markdown name(s) that resolve to no file:\n  " + "\n  ".join(dangling)
    #: `UX-979`'s Decision: a floor, so shrinking the population to
    #: nothing (matching no citation) passes silently no longer.
    assert citations >= 7, (
        f"only {citations} `file.py::Name` citation(s) read - the population shrank; measured 7 on 398b4db9"
    )


def test_the_code_span_sweep_reads_a_population():
    """A sweep that finds nothing passes. This is the floor: the
    documents the fix was measured on are read, and what is read is
    code spans rather than links."""
    documents = _reference_documents()
    for rel in ("docs/design/architecture.md", "README.md", "docs/contributing/style-guide.md"):
        assert rel in documents, f"the sweep does not read {rel}"
    names = [
        match.group(1).strip()
        for rel in documents
        for match in _CODE_SPAN.finditer((REPO / rel).read_text(encoding="utf-8"))
        if _MD_NAME.match(match.group(1).strip())
    ]
    assert len(names) > 100, ("the code-span sweep reads too few names to be reading these documents", len(names))
    architecture = (REPO / "docs/design/architecture.md").read_text(encoding="utf-8")
    assert "`real-project.md` (what that felt like)" in architecture, (
        "the reading order's names are not code spans any more, so this guard is not what holds them"
    )


def test_every_exempt_name_is_still_written():
    """`_NOT_A_FILE` is an exemption list, and an exemption nothing uses
    is one nobody rechecks."""
    stale = [
        f"{rel} no longer writes `{name}` ({why})"
        for (rel, name), why in sorted(_NOT_A_FILE.items())
        if f"`{name}`" not in (REPO / rel).read_text(encoding="utf-8")
    ]
    assert stale == [], "stale exemption(s):\n  " + "\n  ".join(stale)


# --- `UX-569`: the planes' entry points, named as files --------------------
#
# The chapters named them as commands only. Measured against
# `docs/design/architecture.md` when this was filed:
#
# ```text
# bst_run_wrapped.py bst_extract_run.py bst_cache_logs.py bga_snapshot.py
# tools/native_trace/bwrap_shim.py  tools/dev_run.sh        0 hits each
# trackevent.py 5   hook.c 3   spine.c 2   - in the prose and the
#                                            verification log, not the map
# ```

_ARCHITECTURE = REPO / "docs/design/architecture.md"
_CLI_CHAPTER = "## Real current CLI surface"

#: The planes' own entry points. The floor for the parse below: if the
#: CLI chapter stops naming these, it is not the table this guard reads.
_PLANE_ALIASES = frozenset({"wrap", "extract", "capture", "cache-logs"})


def _dispatched_aliases():
    """`{alias: the file it runs}` for every `bga <alias>` the CLI
    chapter's first column names that dispatches into `tools/`. Read off
    the dispatch table, so a new alias joins this guard by being added
    there rather than by being remembered here."""
    from bga.tools_dispatch import TOOL_ALIASES

    chapter = _ARCHITECTURE.read_text(encoding="utf-8").split(_CLI_CHAPTER, 1)[1].split("\n## ", 1)[0]
    named = set()
    for line in chapter.splitlines():
        if line.startswith("|"):
            match = re.match(r"`bga ([a-z][a-z-]*)", line.split("|")[1].strip())
            if match:
                named.add(match.group(1))
    return {
        alias: TOOL_ALIASES[alias][0].replace("tools.", "tools/") + ".py"
        for alias in sorted(named)
        if alias in TOOL_ALIASES
    }


def test_the_architecture_names_the_file_behind_each_command():
    """A reader pricing a change needs the file, and the chapter gave
    only the command. The population is the dispatch table's own."""
    aliases = _dispatched_aliases()
    assert set(aliases) >= _PLANE_ALIASES, (
        "the CLI chapter no longer names the planes' own entry points, so "
        "this guard is not reading the table it is for",
        sorted(aliases),
    )
    text = _ARCHITECTURE.read_text(encoding="utf-8")
    missing = sorted(f"{alias} -> {path}" for alias, path in aliases.items() if path not in text)
    assert missing == [], "architecture.md names these commands and not the file each one runs:\n  " + "\n  ".join(
        missing
    )


def test_the_architecture_lists_every_native_trace_member():
    """Plane 2's mechanism is twelve members under `tools/native_trace/` (`UX-1519` moved the
    wrappers and `token.c` to the jobserver's client); the document named three in prose and
    the map named none. `bwrap_shim.py`, the piece that puts the hook in front of the real
    `bwrap`, was nowhere.
    """
    members = sorted(
        one
        for one in _tracked_paths()
        # A package marker is not a member of the mechanism.
        if one.startswith("tools/native_trace/") and not one.endswith("__init__.py")
    )
    assert len(members) == 12, ("tools/native_trace/ no longer holds the twelve members this guard is for", members)
    text = _ARCHITECTURE.read_text(encoding="utf-8")
    missing = [one for one in members if one not in text]
    assert missing == [], "architecture.md describes Plane 2 without naming:\n  " + "\n  ".join(missing)
