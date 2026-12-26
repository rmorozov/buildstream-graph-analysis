#!/usr/bin/env python3
"""UX-336: the mechanical tail of closing a task, scaffolded.

Closing a `UX-*` row is four edits in three files, plus an Outcome
section whose headings are the same every time. None of it is judgement
— the judgement is the *content* — and all of it has drifted: round 11
found a row 🟢 over a 🔴 file, round 13 found five, and every round
since has hand-retyped the index counts.

So this does the parts that are mechanical and refuses to do the parts
that are not:

    python tools/dev_close_task.py UX-329 --outcome --round 47
    python tools/dev_close_task.py UX-329 --move --note-file /tmp/note.md
    python tools/dev_close_task.py --check

`--outcome` prints a skeleton to paste and fill: it writes the headings
the `verify` skill requires and leaves every measurement blank, because
a helper that pre-filled them would be inviting exactly the unmeasured
claim this repository keeps finding.

`--move` flips the task file's status marker and writes the closed row;
the open table is derived (`--index`), never edited (UX-2413). It refuses
when the task file has no Outcome section, when the note is empty, or
when the note carries a newline — a substituted note, not a written one (UX-768). `--note-file`
keeps the note off the command line; `--note` still takes a one-liner.
"""

import argparse
import pathlib
import re
import subprocess
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
import _close_task_checks as checks

SCENARIOS = REPO / "docs/backlog/scenarios"
TESTS_ROOT = REPO / "tests"
CLOSED = SCENARIOS / "closed.md"
#: `UX-1120`: the older closed rows live in `closed/NNNN.md`, 128 each; `UX-2471`: a later one in `closed/UX-NNNN.md`.
_CLOSED_HEADER = "| ID | Scenario | Priority | Depends on | Status | Task File |\n|---|---|---|---|---|---|\n"
#: A relative link in a chunk is one directory deeper than in the row.
_REL_LINK = re.compile(r"\]\((?!https?:|#|mailto:)([^)\s]*)")
#: UX-938: fixed at import, unlike `REPO` - a test that monkeypatches
#: `REPO` to a synthetic repo (`UX-935`) has no `.github` of its own,
#: and the CI job list is this repository's, not a sandbox's.
CI_YML = pathlib.Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml"

#: `UX-497`'s budget, printed under the skeleton so a session sees it
#: while writing rather than when the guard reds. One copy:
#: `test_the_register_is_terse.py` reads this constant.
OUTCOME_CAP = 80

OUTCOME_SKELETON = """
## Outcome (round {round}, {date}) — 🟢 Done

**Premise:** held | falsified — <the Motivation's claim, measured. A Fix
option that turned out unavailable is a Deviation below, not this.>

### The gap, measured

```text
<the command, and its real output - what was wrong, before>
```

<one paragraph: what that output says. Not how it was found.>

### After

```text
<the same command, after>
```

<one paragraph: what changed, and the number that shows it.>

### Mutations verified red and reverted ({n})

| # | mutation | reddened |
|---|---|---|
| A1 | <the defect this item was filed for, reintroduced> | <clause(s), count> |
| A2 | <the opposite direction, so the fix is a distinction> | <clause(s), count> |

<any guard of your own that turned out not to discriminate, and why.
This repository has found several and each was worth writing down.>

### Deviation from the Required Fix

<one line. "None." is a valid answer and has to be written, not
omitted. A design you rejected is one line with the number that
rejected it - not a paragraph about the alternatives.>

```text
<make test, make lint - the real lines>
```

<!-- {cap} lines, held by
     test_the_register_is_terse.py::TestOutcomes. The four
     measurements are the point; the room around them is not. -->
"""


_FILES_BY_NUMBER: dict = {}


def _task_files() -> dict:
    """`{number: path}` for every task file; UX-704: one listing per directory state, not one glob per row."""
    key = (SCENARIOS, SCENARIOS.stat().st_mtime_ns)
    if key not in _FILES_BY_NUMBER:
        by_number: dict = {}
        for path in sorted(SCENARIOS.glob("UX-*.md")):
            match = re.match(r"UX-(\d{4})-", path.name)
            if match:
                by_number.setdefault(int(match.group(1)), path)
        _FILES_BY_NUMBER.clear()
        _FILES_BY_NUMBER[key] = by_number
    return _FILES_BY_NUMBER[key]


def task_file(uid: str) -> pathlib.Path:
    path = _task_files().get(int(re.sub(r"[^0-9]", "", uid)))
    if path is None:
        raise SystemExit(f"no task file for {uid}")
    return path


#: `UX-2413`: one `**Key:** value` of a task file's header line.
_HEADER_FIELD = re.compile(r"\*\*([A-Za-z ]+):\*\* (.*?)(?= \| \*\*|$)")
INDEX_HEADER = "| ID | Scenario | Topic | Priority | Serves | Status |\n|---|---|---|---|---|---|"


def _index_row(number: int, path: pathlib.Path) -> tuple:
    """`(uid, title, file name, topic, priority, serves, status)` from the task file's header."""
    lines = path.read_text(encoding="utf-8").splitlines()
    header = next((line for line in lines[:8] if "**Priority:**" in line), "")
    fields = dict(_HEADER_FIELD.findall(header))
    found = _STATUS_LINE.search(header)
    status = f"{found.group(1)}{found.group(2)}" if found else "?"
    title = re.sub(r"^#\s*UX-\d+:\s*", "", lines[0] if lines else "")
    serves = fields.get("Serves", "").strip() or "—"
    cells = (title, fields.get("Topic", TOPIC_UNKNOWN), fields.get("Priority", "?").split()[0], serves)
    title, topic, priority, serves = (re.sub(r"(?<!\\)\|", r"\\|", c) for c in cells)
    return f"UX-{number}", title, path.name, topic, priority, serves, status


def open_rows() -> list:
    """`UX-2413`: the open index, derived - every task file whose id no closed row holds, by id.

    A lane that closes or files a row edits its own task file and the closed chunk; no shared table line.
    """
    shut = {int(re.sub(r"[^0-9]", "", uid)) for uid in closed_ids()}
    return [_index_row(number, path) for number, path in sorted(_task_files().items()) if number not in shut]


def render_row(row: tuple, link_base=None) -> str:
    uid, title, name, topic, priority, serves, status = row
    link = f"{link_base.rstrip('/')}/{name}" if link_base else name
    return f"| {uid} | [{title}]({link}) | {topic} | {priority} | {serves} | {status} |"


def render_index(link_base=None) -> str:
    """The open table, in the row format the README carried until `UX-2413`."""
    return "\n".join([INDEX_HEADER, *(render_row(row, link_base) for row in open_rows())])


def _is_priority(row: tuple, word: str) -> bool:
    return row[4] == word


def shown_rows(lows: bool = False) -> list:
    """`UX-2414`: the open rows an overview reads - High and Medium; `lows` flips it to the parked Lows."""
    return [row for row in open_rows() if _is_priority(row, "Low") == lows]


def parked_line(rows: list) -> str:
    """One line: how many Lows are parked, and in which areas."""
    areas = file_areas()
    by_area: dict = {}
    for row in rows:
        area = areas.get(row[0], AREA_UNKNOWN)
        by_area[area] = by_area.get(area, 0) + 1
    spread = ", ".join(f"{a} {n}" for a, n in sorted(by_area.items(), key=lambda kv: (-kv[1], kv[0])))
    return f"{len(rows)} Lows parked, by area: {spread or 'none'}; `--open --lows` lists them"


def render_open(lows: bool = False) -> str:
    """`--open`: the index without the Lows and ending in the parked count; `--open --lows`: the Lows."""
    rows = shown_rows(lows)
    lines = [INDEX_HEADER, *(render_row(row) for row in rows)]
    if not lows:
        lines.append(parked_line(shown_rows(True)))
    return "\n".join(lines)


def outranked(ids) -> dict:
    """`UX-2414`: `{low: [high, ...]}` - each Low among `ids` with the open 🔴/🟡 Highs of its `**Area:**` outside `ids`."""
    batch = {f"UX-{int(re.sub(r'[^0-9]', '', one))}" for one in ids}
    rows = open_rows()
    areas = file_areas()
    highs: dict = {}
    for row in rows:
        if _is_priority(row, "High") and row[6][:1] in ("🔴", "🟡") and row[0] not in batch and row[0] in areas:
            highs.setdefault(areas[row[0]], []).append(row[0])
    return {
        row[0]: highs[areas[row[0]]]
        for row in rows
        if row[0] in batch and _is_priority(row, "Low") and areas.get(row[0]) in highs
    }


def open_ids() -> list:
    return [row[0] for row in open_rows()]


def open_row(uid: str):
    """`(line, topic)` for the row in the open index, or `(None, None)`."""
    short = f"UX-{int(re.sub(r'[^0-9]', '', uid))}"
    for row in open_rows():
        if row[0] == short:
            return render_row(row), row[3]
    return None, None


# UX-232 split the backlog by liveness: closed rows verbatim in closed/;
# `UX-2413` derives the open ones from the task files (`open_rows`), so
# the readers below read the closed rows alone.
#
# `UX-387`: this tool read only the open index, and the guard that
# holds the same property read both. Measured when that was filed, the
# open table had 7 rows and `closed.md` had 379 - so `--check` was
# answering for 1.8% of the backlog and printing "0 problem(s)" for the
# other 98%. Round 61 hit it live: `UX-382`'s row moved to `closed.md`
# and its file's marker stayed 🔴, `--check` passed, and a full
# `make test-fast` two items later was what noticed.
#
# The readers below are the single implementation of that property.
# `tests/unit/test_docs_links_and_commands.py` imports them rather than
# keeping its own copy, because the two asserting one property by two
# readings is how they came to disagree in the first place.
STATUS_EMOJI = ("🔴", "🟡", "🟢", "⚪")
_TABLE_ROW = re.compile(r"^\|\s*UX-0*(\d+)\s*\|")
_FILE_ID = re.compile(r"^UX-0*(\d+)-")


def backlog_files():
    """The closed rows' files, read at call time.

    A module-level tuple would be captured at import and `--scenarios`
    rebinds `SCENARIOS` and `CLOSED` after that, so a constant here would
    send every reader below at the real backlog while the caller
    believed it was pointed at a fixture.
    """
    return tuple(closed_files())


def closed_files(scenarios=None):
    """The frozen chunks in close order, then one file per later row by id, read at call time."""
    directory = pathlib.Path(scenarios or CLOSED.parent) / "closed"
    return sorted(directory.glob("[0-9]*.md")) + sorted(directory.glob("UX-[0-9]*.md"))


def fold_closed() -> int:
    """`UX-2471`: a cut moves the rows' own files into the next chunk, so a marker counts rows no later close precedes."""
    own = [path for path in closed_files() if path.name.startswith("UX-")]
    chunks = [path for path in closed_files() if path not in own]
    rows = [line for path in own for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("| UX-")]
    if rows:
        number = int(chunks[-1].stem) + 1 if chunks else 1
        chunk = CLOSED.parent / "closed" / f"{number:04d}.md"
        text = f"# Closed scenarios {number:04d}\n\n{_CLOSED_HEADER}" + "\n".join(rows) + "\n"
        chunk.write_text(text, encoding="utf-8")
        for path in own:
            path.unlink()
        print(f"{len(rows)} closed row(s) folded into {_shown(chunk)}")
    print(f"closed-row marker: {len(closed_rows())}")
    return 0


def closed_rows(scenarios=None):
    """Every closed row, in `closed_files` order, as written before the split."""
    rows = []
    for path in closed_files(scenarios):
        rows += [
            _REL_LINK.sub(lambda m: "](" + m.group(1)[3:], line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.startswith("| UX-")
        ]
    return rows


def closed_ids():
    return [row.split("|")[1].strip() for row in closed_rows()]


#: `UX-454`: the words a status line may carry after its glyph.
#:
#: `move()` below rewrites the glyph **and the word**, keeping whatever
#: verdict prose follows an em-dash. It has to name every word it might
#: be replacing, including the closed ones - a pattern that names only
#: the open words matches the glyph alone against an already-closed
#: line and leaves the old word standing, which is how twenty-four
#: files came to say `🟢 Done Done`. `Fixed & Verified` is in the list
#: because 54 files use it and it would double the same way; `Done\.?`
#: because eight write a full stop.
#:
#: `UX-627`: the list is the tree's whole vocabulary, not the words that
#: existed when it was written. `Open` arrived on 2026-09-03 and was not
#: here, so seventeen rows closed to `🟢 Done Open` -
#: `test_docs_links_and_commands.py` derives its cases from the tree so
#: the next new word reddens rather than doubling.
STATUS_WORDS = (
    "Not Started",
    "In Progress",
    "Fixed & Verified",
    "Blocked / Deferred",
    "Blocked",
    "Deferred",
    "Open",
    "Done",
)


def _alternation():
    """The words as a regex alternation, longest first - `Blocked`
    before `Blocked / Deferred` leaves `/ Deferred` standing."""
    return "|".join(re.escape(word) for word in sorted(STATUS_WORDS, key=len, reverse=True))


_STATUS_WORD = re.compile(r"(?: (?:" + _alternation() + r")\.?)*")
_ONE_STATUS_WORD = re.compile(r"(?:" + _alternation() + r")\.?")
_STATUS_LINE = re.compile(r"\*\*Status:\*\* (\S+)((?: (?:" + _alternation() + r")\.?)*)")


def status_marker(text):
    """The status glyph in a cell or a header line, or `None`."""
    return next((emoji for emoji in STATUS_EMOJI if emoji in text), None)


def status_words(text):
    """The word(s) a status line carries after its glyph, or `None`.

    `UX-454`: `status_marker` above answers with the **glyph**, which is
    the only thing the two copies of the marker have to agree on - and
    is therefore blind to a line that says its word twice. This reads
    the other half, so a guard can assert the line rather than its
    parse. Returns a list, because the whole point is that there can
    wrongly be more than one.
    """
    found = _STATUS_LINE.search(text)
    if not found:
        return None
    # Matched as whole words, never split on spaces: `Fixed & Verified`
    # is one word and splitting would make every one of its 54 files
    # look like three, which is the shape the caller is counting.
    return [word.rstrip(".") for word in _ONE_STATUS_WORD.findall(found.group(2))]


def close_status_line(body):
    """`body` with its first status line flipped to `🟢 Done`.

    `UX-454`: lifted out of `move()` so the guard can exercise **this**
    rather than a copy of it - `UX-387`'s lesson, that two readings of
    one property is how they came to disagree.

    Idempotent, because `_STATUS_WORD` repeats: applied to a line that
    already says `🟢 Done` it says it once, and applied to one that says
    it twice it repairs it. The pattern it replaced named only the two
    *open* words, so against an already-closed line it matched the glyph
    alone and left the old word standing - twenty-five files.
    """
    return re.sub(r"\*\*Status:\*\* \S+" + _STATUS_WORD.pattern, "**Status:** 🟢 Done", body, count=1)


def table_statuses():
    """`{item number: status cell}` across both backlog files.

    The two tables have different shapes on purpose - the open one is
    an index (id, title, topic, priority, serves, status), the closed
    one keeps its full narrative - so the status cell is found by
    *marker* rather than by column number, which is the only thing both
    promise.
    """
    statuses = {}
    for path in backlog_files():
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            match = _TABLE_ROW.match(line)
            if not match:
                continue
            cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            marker = next((c for c in cells if c[:1] in "🔴🟡🟢⚪"), "")
            statuses[int(match.group(1))] = marker
    return statuses


def file_statuses():
    """`{item number: (filename, status line)}` from the task files."""
    statuses = {}
    for path in sorted(SCENARIOS.glob("UX-*.md")):
        match = _FILE_ID.match(path.name)
        if not match:
            continue
        header = path.read_text(encoding="utf-8").splitlines()[:8]
        line = next((line for line in header if "**Status:**" in line), None)
        statuses[int(match.group(1))] = (path.name, line)
    return statuses


def status_disagreements():
    """`UX-131`'s property: each row's glyph equals its file's glyph.

    Symmetric by construction - it compares the pair and does not care
    which half moved - so flipping either one alone is reported.
    """
    rows = table_statuses()
    problems = []
    for number, (name, line) in sorted(file_statuses().items()):
        if number not in rows:
            continue
        in_table = status_marker(rows[number])
        in_file = status_marker(line or "")
        if in_table != in_file:
            problems.append(f"UX-{number}: table says {in_table}, {name} says {in_file}")
    return problems


#: `UX-657`: priority's twin of `STATUS_EMOJI`. Measured over all 654
#: rows, exactly one cell per row equals one of these, in both tables
#: and whatever their column order - which is why the cell is found by
#: value, the way `table_statuses` finds its own.
PRIORITIES = ("High", "Medium", "Low")


def priority_cell(cells):
    """The priority cell of a split row, or `None`."""
    found = [cell for cell in cells if cell in PRIORITIES]
    return found[0] if len(found) == 1 else None


def table_priorities():
    """`{item number: priority cell}` across both backlog files."""
    priorities = {}
    for path in backlog_files():
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            match = _TABLE_ROW.match(line)
            if not match:
                continue
            cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
            priorities[int(match.group(1))] = priority_cell(cells)
    return priorities


def file_priorities():
    """`{item number: (filename, priority word)}` from the task files."""
    priorities = {}
    for path in sorted(SCENARIOS.glob("UX-*.md")):
        match = _FILE_ID.match(path.name)
        if not match:
            continue
        header = path.read_text(encoding="utf-8").splitlines()[:8]
        line = next((line for line in header if "**Priority:**" in line), None)
        word = re.search(r"\*\*Priority:\*\* (\S+)", line or "")
        priorities[int(match.group(1))] = (path.name, word.group(1) if word else None)
    return priorities


def priority_disagreements():
    """`UX-657`: each row's priority equals its file's.

    Symmetric like `status_disagreements`, and for the same reason - it
    compares the pair without deciding which half is authoritative, so
    moving either one alone is reported.
    """
    rows = table_priorities()
    problems = []
    for number, (name, word) in sorted(file_priorities().items()):
        if number not in rows:
            continue
        if rows[number] != word:
            problems.append(f"UX-{number}: table says {rows[number]}, {name} says {word}")
    return problems


#: What `--check` holds, in the order it prints them. `UX-387`: the
#: output used to be a bare "0 problem(s)", which reads the same for "I
#: checked four properties and all passed" and "I checked three and the
#: fourth is not implemented" - and a contributor cannot tell those
#: apart, which is how the missing one went unnoticed for as long as it
#: did.
#: The order the topic table has always been written in. A derived
#: table still has to be *read*, and alphabetical would reshuffle it
#: every time a topic appears. Anything not listed sorts after these.
#: `UX-658`: it is also `UX-232`'s closed set itself - the one
#: statement of it. `test_docs_links_and_commands.py` held a second,
#: hardcoded copy, and a topic no open row could carry reached the
#: derived table through a row filed and closed in one round.
TOPIC_ORDER = ("capture", "analysis", "contracts", "viewer", "cli", "store", "docs", "guards")

#: One reading of the header, for `topics()` and `file_topics()` both.
#: The hyphen is in the class because a two-word topic would otherwise
#: be read as its first word and pass a set it is not in.
_TOPIC_HEADER = re.compile(r"\*\*Topic:\*\*\s*([a-z-]+)")


def header_topic(text):
    """The `**Topic:**` a task file declares, from its first 8 lines.

    The bound `file_statuses` and `file_priorities` already use, and
    for the same reason: two Outcomes quote a `**Topic:**` line in
    their prose, so a whole-file read takes the argument for the
    subject in any file whose header is missing.
    """
    found = _TOPIC_HEADER.search("\n".join(text.splitlines()[:8]))
    return found.group(1) if found else None


#: `UX-501`: 223 of the 489 closed rows predate the `**Topic:**` header
#: and are in no historical index either, so no topic can be *derived*
#: for them. They go here rather than being distributed by guesswork -
#: a bucket that shrinks as they are classified, and a table that sums
#: to the row count instead of to 495 of 504.
TOPIC_UNKNOWN = "unclassified"


#: `UX-688`: the areas are the module tree the fixing guide's §6
#: already maintains, read from it rather than typed here - a second
#: list of directories is a second list to drift.
AREA_GUIDE = REPO / "docs/contributing/fixing-guide.md"

#: `UX-501`'s bucket, one field over. 269 of 714 rows touch no code at
#: all (they are documents or process) and 145 more name two areas at
#: once; both go here rather than being distributed by guesswork, and
#: the bucket shrinks as rounds classify.
AREA_UNKNOWN = "unassigned"

_AREA_HEADER = re.compile(r"\*\*Area:\*\*\s*([a-z0-9_/]+)")


def declared_areas():
    """The area vocabulary, read out of the fixing guide's §6 tree."""
    return checks.declared_areas(AREA_GUIDE, AREA_UNKNOWN)


def header_area(text):
    """The `**Area:**` a task file declares, from its first 8 lines."""
    found = _AREA_HEADER.search("\n".join(text.splitlines()[:8]))
    return found.group(1) if found else None


def file_areas():
    """`{uid: area}` for every task file that declares one.

    The task files, the population `file_topics` uses - not
    `backlog_files()`, which is the two index documents.
    """
    found = {}
    for path in sorted(SCENARIOS.glob("UX-*.md")):
        if not _FILE_ID.match(path.name):
            continue
        area = header_area(path.read_text(encoding="utf-8"))
        if area:
            found["UX-" + str(int(re.search(r"UX-0*(\d+)", path.name).group(1)))] = area
    return found


def area_problems():
    """An `**Area:**` the §6 tree does not know, named with its file."""
    known, areas = declared_areas(), file_areas()
    return [
        f"{uid}: area {area!r} is not in the fixing guide's §6 tree"
        for uid, area in sorted(areas.items())
        if area not in known
    ] + [
        # `UX-2414`: an arealess Low could never be outranked, so a new one must say its area.
        f"{row[0]}: a Low filed from UX-{checks.LOW_FILED_FROM} on names no **Area:**"
        for row in open_rows()
        if _is_priority(row, "Low") and int(row[0][3:]) >= checks.LOW_FILED_FROM and row[0] not in areas
    ]


def area_pages():
    """`{area: [uid, …]}` - the hierarchy, derived from the headers.

    Stays here (`dev_area_pages.py` takes the printing/writing that
    reads it, `UX-1000`): `dev_scenario.py` imports this alone.
    """
    pages = {}
    for uid, area in file_areas().items():
        pages.setdefault(area, []).append(uid)
    return {a: sorted(u, key=lambda i: int(i.split("-")[1])) for a, u in sorted(pages.items())}


def topics():
    """`{uid: topic}` for every row in both lists.

    The task file's `**Topic:**` header - one authority, and the only
    one a closed row still has. A file without one is `TOPIC_UNKNOWN`,
    said out loud.
    """
    found = {}
    for uid in open_ids() + closed_ids():
        found[uid] = header_topic(task_file(uid).read_text(encoding="utf-8")) or TOPIC_UNKNOWN
    return found


def file_topics():
    """`{filename: the `**Topic:**` header it declares, or None}`.

    Every task file, not every row: `UX-656` was filed and closed
    inside one round, so its row went straight to the closed chunks and the
    open index never carried it.
    """
    found = {}
    for path in sorted(SCENARIOS.glob("UX-*.md")):
        if not _FILE_ID.match(path.name):
            continue
        found[path.name] = header_topic(path.read_text(encoding="utf-8"))
    return found


def topic_disagreements():
    """`UX-658`: no task file declares a topic `TOPIC_ORDER` omits.

    The index's table is derived from these headers and sorts an
    unlisted one after the eight, so a topic the set does not name
    still prints as a row a reader may not use.
    """
    return [
        f"{name}: topic {topic!r} is outside the closed set {sorted(TOPIC_ORDER)}"
        for name, topic in sorted(file_topics().items())
        if topic is not None and topic not in TOPIC_ORDER
    ]


#: `UX-690`: the topics a `## Decomposition` block is required for,
#: from this item's own id on - the `UX-498` decline, revisited.
DECOMPOSITION_TOPICS = frozenset({"analysis", "viewer", "capture"})
DECOMPOSITION_FLOOR = 690

#: `UX-690`'s own filing already had 14 ids past its floor with the
#: matching topics and no block - filed before this check existed, so
#: "existing filings are not retro-fitted" exempts them by number
#: rather than by a check that could not see them yet. The same shape
#: as `UNDOCUMENTED_WHEN_THE_POPULATION_BECAME_KEYS`
#: (`test_the_documents_keep_up_with_the_contracts.py`): a frozen set
#: that shrinks as rows are given the block, never grows.
DECOMPOSITION_GRANDFATHERED = frozenset(
    {
        699,
        717,
        719,
        721,
        722,
        724,
        726,
        729,
        733,
        738,
        739,
        740,
        753,
        758,
    }
)


def decomposition_problems():
    """A `Topic: analysis|viewer|capture` filing past `DECOMPOSITION_FLOOR`
    with no `## Decomposition` block, naming its number.

    Existing filings are not retro-fitted: `DECOMPOSITION_GRANDFATHERED`
    is the population past the floor when this check was written, and a
    row leaving it because it now carries the block is not put back.
    """
    problems = []
    for path in sorted(SCENARIOS.glob("UX-*.md")):
        match = _FILE_ID.match(path.name)
        if not match:
            continue
        number = int(match.group(1))
        if number <= DECOMPOSITION_FLOOR or number in DECOMPOSITION_GRANDFATHERED:
            continue
        text = path.read_text(encoding="utf-8")
        topic = header_topic(text)
        if topic not in DECOMPOSITION_TOPICS:
            continue
        if "\n## Decomposition" not in text:
            problems.append(
                f"UX-{number}: Topic {topic} needs a `## Decomposition` "
                "block naming its input classes and the journey it "
                "extends (`UX-690`)"
            )
    return problems


def index_header():
    """The counts sentence and the topic table, derived from the rows.

    `UX-501`. Both are aggregates of the row lists, and being hand-typed
    made them the line two parallel tracks collide on even when neither
    touched the other's row.
    """
    open_list, closed = open_ids(), closed_ids()
    of = topics()
    every = sorted(
        {of[uid] for uid in of},
        key=lambda name: (
            name == TOPIC_UNKNOWN,
            TOPIC_ORDER.index(name) if name in TOPIC_ORDER else len(TOPIC_ORDER),
            name,
        ),
    )
    rows = ["| Topic | Open | Total |", "|---|---|---|"]
    for topic in every:
        open_here = sum(1 for uid in open_list if of[uid] == topic)
        every_here = sum(1 for uid in of if of[uid] == topic)
        rows.append(f"| {topic} | {open_here} | {every_here} |")
    sentence = f"{len(open_list) + len(closed)} scenarios: **{len(open_list)} open**, {len(closed)} closed."
    return sentence, "\n".join(rows)


def _on_the_real_index():
    """`--scenarios` points the index checks at a sandbox: `UX-935`'s
    merge-in-progress refusal only applies to the repository's own
    git index, not a test's temp directory."""
    return SCENARIOS == REPO / "docs/backlog/scenarios"


def _ls_files(*extra):
    """Every path `git ls-files` lists, for `UX-935`'s merge check."""
    out = subprocess.run(
        ["git", "ls-files", *extra], cwd=REPO, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    return {"all": out}


def _backlog_counts():
    """`{directory: file count a commit from here would carry}` for
    `docs/backlog/scenarios/` and `docs/backlog/tasks/`.

    `UX-996` stopped this being written into `architecture.md`'s opening
    sentence - `dev_tier_drift.py`'s population scaling (`UX-716`) still
    reads it live, which is not a committed figure.

    Git's answer and not a glob's - a checkout holds
    `.claude/worktrees/<agent>/` (`UX-577`), and git does not descend
    into one: `--others` lists it as the single entry
    `.claude/worktrees/agent-1/`, measured. `--others --exclude-standard`
    is the untracked, non-ignored half - a task file written and not
    yet staged (`UX-617`).
    """
    tracked, untracked = _ls_files()["all"], _ls_files("--others", "--exclude-standard")["all"]

    def _for(directory):
        prefix = f"docs/backlog/{directory}/"
        return sum(1 for p in tracked + untracked if p.startswith(prefix) and not p.endswith("/"))

    return {one: _for(one) for one in ("scenarios", "tasks")}


#: UX-706: which model runs a task is derived from its text, never typed.
_SHAPE_PATH = re.compile(
    r"`((?:(?:bga|tools|tests|docs|\.claude|\.github)/[\w./-]+"
    r"|pyproject\.toml|Makefile|CLAUDE\.md|REVIEW\.md))[ `]"
)
_SHAPE_GUARD = re.compile(r"\btest_\w+\.py\b")
_SHAPE_JUDGEMENT = (
    "bga/schemas.py",
    "bga/contracts.py",
    "docs/spec/",
    ".github/",
    ".claude/",
    "docs/contributing/",
    "docs/design/directions.md",
    "pyproject.toml",
    "Makefile",
    "CLAUDE.md",
    "REVIEW.md",
)
_SHAPE_HEADER = re.compile(r" \| \*\*Shape:\*\* [a-z]+")
SHAPES = ("mechanical", "bounded", "judgement")


def _section(text, name):
    if f"\n## {name}" not in text:
        return ""
    return text.split(f"\n## {name}", 1)[1].split("\n## ", 1)[0]


def shape_signals(text):
    """Three yes/no readings of a task file: names a file, names a guard
    and a mutation, touches a contract or process surface."""
    fix, test = _section(text, "Required Fix"), _section(text, "Acceptance Test")
    return {
        "names a file": bool(_SHAPE_PATH.search(fix)),
        "names a guard and a mutation": bool(_SHAPE_GUARD.search(test) and "mutat" in test.lower()),
        "touches a contract or process surface": any(s in fix or s in test for s in _SHAPE_JUDGEMENT),
    }


def shaped_by_architect(text):
    """UX-993: a `## Decision` naming its files, a guard and a mutation
    has taken the judgement, so the process surface no longer holds it."""
    decision = _section(text, "Decision")
    return "Files:" in decision and "Mutation:" in decision and bool(_SHAPE_GUARD.search(decision))


def derived_shape(text):
    if shaped_by_architect(text):
        return "mechanical"
    a, b, c = shape_signals(text).values()
    if c or not a:
        return "judgement"
    return "mechanical" if b else "bounded"


def declared_shape(text):
    match = re.search(r"\*\*Shape:\*\* ([a-z]+)", "\n".join(text.splitlines()[:8]))
    return match.group(1) if match else None


def with_shape(text, shape):
    """The header line carrying `**Shape:** shape`, replaced in place, else before Reading, else appended."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines[:8]):
        if line.startswith("**Priority:**"):
            body = line.rstrip("\n")
            field = f" | **Shape:** {shape}"
            if _SHAPE_HEADER.search(body):
                lines[i] = _SHAPE_HEADER.sub(field, body) + "\n"
            elif " | **Reading:**" in body:
                lines[i] = body.replace(" | **Reading:**", field + " | **Reading:**", 1) + "\n"
            else:
                lines[i] = body + field + "\n"
            return "".join(lines)
    return text


#: UX-938: the environment whose reading settles a clause - the
#: development container, a named `ci.yml` job, an owner's machine, or
#: filed unpayable with the reason. The value runs to end of line, so
#: `owner:` and `unpayable:` may carry spaces.
_READING = re.compile(r"\*\*Reading:\*\*\s*(.+)")
_READING_HEADER = re.compile(r"\s*\|\s*\*\*Reading:\*\*.*")
#: UX-938 is the first row this convention applies from (`UX-497`'s
#: precedent: a cap dates from the row that added it, not backfilled).
READING_FROM = 938


def header_reading(text):
    """The `**Reading:** ...` a task file declares, from its first 8 lines."""
    found = _READING.search("\n".join(text.splitlines()[:8]))
    return found.group(1).strip() if found else None


def with_reading(text, reading):
    """The header line carrying `**Reading:** reading`, replaced or appended."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines[:8]):
        if line.startswith("**Priority:**"):
            body = _READING_HEADER.sub("", line.rstrip("\n"))
            lines[i] = f"{body} | **Reading:** {reading}\n"
            return "".join(lines)
    return text


def ci_jobs():
    """The top-level job names under `jobs:` in `ci.yml`."""
    text = CI_YML.read_text(encoding="utf-8")
    body = text.split("\njobs:\n", 1)[1]
    return set(re.findall(r"^  ([a-z][\w-]*):$", body, re.M))


def reading_problems():
    """UX-938: an open row at `UX-938` or later names a takeable reading.

    `container`, a `runner:<job>` under `ci.yml`'s `jobs:`, an
    `owner:<machine>` naming one, or `unpayable:<reason>` naming one -
    anything else, including no field at all, reds.
    """
    jobs = ci_jobs()
    found = []
    for number in open_uids():
        if number < READING_FROM:
            continue
        try:
            path = task_file(f"UX-{number}")
        except SystemExit:
            continue
        reading = header_reading(path.read_text(encoding="utf-8"))
        if reading is None:
            found.append(f"UX-{number}: no Reading field")
        elif reading == "container":
            pass
        elif reading.startswith("runner:"):
            job = reading[len("runner:") :].strip()
            if job not in jobs:
                found.append(f"UX-{number}: runner job {job!r} is not under ci.yml's jobs:")
        elif reading.startswith("owner:") or reading.startswith("unpayable:"):
            _, _, rest = reading.partition(":")
            if not rest.strip():
                found.append(f"UX-{number}: {reading!r} names no reason")
        else:
            found.append(f"UX-{number}: Reading {reading!r} names neither an environment nor a reason")
    return found


def open_uids():
    return [int(uid[3:]) for uid in open_ids()]


def shape_disagreements():
    """Open tasks whose declared shape is missing or not the derived one."""
    found = []
    for number in open_uids():
        try:
            path = task_file(f"UX-{number}")
        except SystemExit:
            continue
        text = path.read_text(encoding="utf-8")
        declared, derived = declared_shape(text), derived_shape(text)
        if declared != derived:
            found.append(f"UX-{number}: declares {declared or 'no shape'}, its text derives {derived}")
    return found


def report_shapes(uids, write):
    for number in uids:
        path = task_file(f"UX-{number}")
        text = path.read_text(encoding="utf-8")
        shape = derived_shape(text)
        flags = "".join("y" if v else "." for v in shape_signals(text).values())
        print(f"UX-{number:<5} {shape:<11} {flags}  {path.name}")
        if write and declared_shape(text) != shape:
            path.write_text(with_shape(text, shape), encoding="utf-8")
    return 0


def _audits_beside(scenarios):
    """The round documents of the tree `scenarios` sits in; this repository's for a bare copy (`UX-2652`)."""
    beside = scenarios.parents[1] / "audits"
    return beside if beside.is_dir() else REPO / "docs/audits"


CHECKS = (
    ("every closed row's status glyph matches its task file's", lambda: status_disagreements()),
    ("every closed row's priority matches its task file's", lambda: priority_disagreements()),
    ("every task file's topic is one the closed set names", lambda: topic_disagreements()),
    ("no 🟢 task file is left without a closed row", lambda: _closed_rows_left_open()),
    ("every open task declares the shape its text derives", lambda: shape_disagreements()),
    ("every declared area is one the fixing guide's tree knows", lambda: area_problems()),
    ("every analysis/viewer/capture filing past UX-690 names its Decomposition", lambda: decomposition_problems()),
    ("every id names one task file, and its heading names that id", lambda: checks.id_problems(SCENARIOS, REPO)),
    (
        "every open row at UX-938 or later names where its Acceptance Test's reading is taken",
        lambda: reading_problems(),
    ),
    (
        "every task file names its guard, and the guard exists (UX-1092)",
        lambda: checks.guard_problems(SCENARIOS, TESTS_ROOT),
    ),
    (
        "a breaker Low is a line until its group repeats (UX-2414, UX-3751)",
        lambda: checks.low_problems(SCENARIOS, _audits_beside(SCENARIOS)),
    ),
)


#: `UX-493`: a figure is `450,000` in prose and `450_000` in Python.
_FIGURE = re.compile(r"\d{1,3}(?:[,_]\d{3})+")


def figures_removed(diff: str):
    """Thousands-separated numbers a diff deletes from the file that had them.

    Digits only, so the two spellings of one figure are one figure -
    `UX-469` deleted `("golden", GOLDEN, 406_000)` and the backlog said
    `406,000`. Kept **per file**: that same commit wrote `406,000 →
    411,000` into its own task file, so a whole-diff subtraction
    cancelled the figure it had just moved and reported nothing.
    """
    per_file, gone, kept = {}, set(), set()

    def close():
        per_file.update(dict.fromkeys(gone - kept))

    for line in diff.splitlines():
        if line.startswith("+++ "):
            close()
            gone, kept = set(), set()
        elif line[:1] in ("-", "+") and not line.startswith("--- "):
            found = {f.replace(",", "").replace("_", "") for f in _FIGURE.findall(line[1:])}
            (gone if line[0] == "-" else kept).update(found)
    close()
    return sorted(per_file, key=int)


def figures_still_written(figures, skip=None):
    """`{digits: [(path, lineno, line)]}` for each figure the backlog says.

    Not a verdict. §3.6 is judgement-shaped - an Outcome quoting a
    figure it measured is history and a sentence presenting one as
    current is not - and `UX-132` declined to make that a test. This is
    the half that is not judgement: the grep, run rather than
    remembered, which is the half round 73 skipped.
    """
    wanted = {
        d: re.compile(
            r"\b"
            + r"[,_]?".join([d[: len(d) % 3 or 3]] + [d[i : i + 3] for i in range(len(d) % 3 or 3, len(d), 3)])
            + r"\b"
        )
        for d in figures
    }
    hits = {d: [] for d in figures}
    for path in sorted(SCENARIOS.glob("*.md")):
        if skip is not None and path.name == skip.name:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for digits, pattern in wanted.items():
                if pattern.search(line):
                    hits[digits].append((path, number, line.strip()))
    return hits


def report_figures(diff: str, skip=None) -> int:
    """Print §3.6's grep. Always 0: the annotation call is the author's."""
    figures = figures_removed(diff)
    hits = figures_still_written(figures, skip=skip)
    written = [d for d in figures if hits[d]]
    print(
        f"§3.6: {len(figures)} figure(s) removed by this diff, "
        f"{len(written) or 'none'} still written in {_shown(SCENARIOS)}."
    )
    for digits in written:
        print(f"  {int(digits):,}")
        for path, number, line in hits[digits]:
            print(f"    {path.name}:{number}  {line[:72]}")
    if written:
        print(
            "  Each is a judgement: annotate the file, or record it in "
            "your Outcome as history. Nothing here decides that."
        )
    return 0


def working_diff() -> str:
    """Staged and unstaged, against `HEAD`. Empty when git cannot answer.

    Decoded leniently rather than strictly: a diff touching a binary
    file carries bytes no codec has to accept, and `UX-907`'s CAS
    fixture - the tree's first - made `--move` crash on a
    `UnicodeDecodeError` where the only reader is a grep for figures.
    """
    try:
        done = subprocess.run(["git", "diff", "HEAD"], cwd=str(REPO), capture_output=True, timeout=60)
    except OSError:
        return ""
    if done.returncode != 0:
        return ""
    return done.stdout.decode("utf-8", "replace")


def _closed_rows_left_open():
    """A task file marked 🟢 with no closed row is open by derivation and done by its own word."""
    return [
        f"{row[0]}: file {row[6].split()[0]} - a closed task belongs in closed/"
        for row in open_rows()
        if row[6].startswith("🟢")
    ]


def check():
    """Every place the two copies of a status can disagree."""
    return [problem for _what, run in CHECKS for problem in run()]


def _shown(path: pathlib.Path) -> str:
    """A path to print: repo-relative when it is in the repo.

    `--scenarios` accepts a directory anywhere - a `tmp_path` copy is
    the whole point of it - and `relative_to` raises on one that is
    outside. It raised *after* the row was written, so the move
    succeeded and the command still exited with a traceback.
    """
    try:
        return str(path.relative_to(REPO))
    except ValueError:
        return str(path)


def _validate_close(uid: str):
    """`(path, line, topic, None)` when `uid` may close, else `(None,
    None, None, message)`.

    # UX-709: the two refusals `move()` always ran, lifted out so a
    # batch can run every id's check before writing any of them.
    """
    path = task_file(uid)
    body = path.read_text(encoding="utf-8")
    if "## Outcome" not in body:
        return (
            None,
            None,
            None,
            (
                f"{path.name} has no Outcome section. Write it first - a row "
                f"moved without one is the thing the guides warn about."
            ),
        )
    line, topic = open_row(uid)
    if line is None:
        return None, None, None, (f"{uid} is not open - it has a closed row (already closed?).")
    return path, line, topic, None


def _refuse_multiline_note(uid: str, note: str) -> str:
    """`""` for a clean one-line note, the refusal text otherwise. A
    newline embedded in the note is command substitution's mark, not a
    typed one - `git status`'s stdout landing in a closing note is
    `UX-768`'s measurement. Checked before any write, by every caller,
    so the row never splits for the cell-count guard to find later."""
    if "\n" not in note:
        return ""
    return f"{uid}: --note is one line; a multi-line note is a substituted note (UX-768)"


def report_open(ids: list, lows: bool) -> int:
    """`--open`: the overview; with `ids`, 1 and the Highs each outranked Low waits on."""
    if not ids:
        print(render_open(lows))
        return 0
    held = outranked(ids)
    for low, highs in held.items():
        print(f"{low}: a Low; its area's open High(s) come first: {', '.join(highs)}")
    return 1 if held else 0


def _reasoned(note: str, over_high: str, outranked_lows: bool) -> str:
    """The note with the `--over-high` reason appended when the Low was outranked."""
    return f"{note} (over open High: {over_high.strip()})" if outranked_lows and over_high.strip() else note


def _refuse_outranked(ids: list, over_high: str) -> str:
    """`UX-2414`: `""` or the refusal for a Low closed over its area's open High without `--over-high <why>`."""
    held = outranked(ids)
    if not held:
        return ""
    if "\n" in over_high:
        return "--over-high is one line"
    if over_high.strip():
        return ""
    return "\n".join(
        f"{low}: a Low; its area's open High(s) come first: {', '.join(highs)} - take them, or --over-high <why>"
        for low, highs in held.items()
    )


def _close_one(uid: str, note: str, path, line: str, topic) -> str:
    """The write `move()` and `move_batch()` both perform, once the
    caller has already validated `uid` with `_validate_close`. Returns
    `""` on success or a refusal (UX-768) - the last check before the
    write, in case a future caller forgets the earlier one."""
    refusal = _refuse_multiline_note(uid, note)
    if refusal:
        return refusal
    body = close_status_line(path.read_text(encoding="utf-8"))
    path.write_text(body, encoding="utf-8")

    cells = list(line.split("|"))
    scenario, priority, serves = cells[2].strip(), cells[4].strip(), cells[5].strip()
    # The last cell is the **task file link**, not the scenario text
    # again. The first draft of this function copied the scenario into
    # both and the row rendered with a duplicated title - caught by
    # reading the row it produced, which is why `--move` prints a line
    # telling you to.
    # The verdict is this function's to write, so a note that already
    # opens with one is not doubled. `🟢 Done — 🟢 Done — …` is what the
    # first row written from a note drafted elsewhere looked like -
    # caught, again, by reading the row it produced.
    said = note.strip()
    for opener in ("🟢 Done —", "🟢 Done -", "Done —", "Done -"):
        if said.startswith(opener):
            said = said[len(opener) :].strip()
            break
    said = re.sub(r"(?<!\\)\|", r"\\|", said)
    closed_row = f"| {uid} | {scenario} | {priority} | {serves} | 🟢 Done — {said} | [{uid}]({path.name}) |"

    # UX-2471: a file of its own; GitHub's merge ignores `merge=union`, so two lanes may share none.
    row = _REL_LINK.sub(lambda m: "](../" + m.group(1), closed_row)
    own = CLOSED.parent / "closed" / f"UX-{int(uid[3:]):04d}.md"
    own.parent.mkdir(exist_ok=True)
    own.write_text(f"# Closed: {uid}\n\n{_CLOSED_HEADER}{row}\n", encoding="utf-8")
    return ""


def move(uid: str, note: str, over_high: str = "") -> int:
    path, line, topic, refusal = _validate_close(uid)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    refusal = _refuse_outranked([uid], over_high)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    refusal = _refuse_multiline_note(uid, note)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    note = _reasoned(note, over_high, bool(outranked([uid])))
    _close_one(uid, note, path, line, topic)
    # `UX-501`/`UX-996`: the aggregates are never committed. Measured on
    # two branches each closing one item: writing them made the topic
    # table conflict - the two topics' rows are adjacent, so git reads
    # them as one hunk - and auto-merged the counts sentence to a number
    # neither branch meant, "16 open" over 14 rows. `--counts` prints
    # the sentence and table where a reader needs them, never commits it.
    print(
        f"{uid}: status flipped, row moved.\n"
        f"  Read the row it just wrote. The scenario text is copied from "
        f"the open row and usually wants rewriting into what was *found*, "
        f"and this function's own first run produced a malformed row -\n"
        f"    grep -rh '^| {uid} |' {_shown(CLOSED.parent / 'closed')}\n"
        f"  The counts sentence and topic table (UX-501) are printed, "
        f"never committed:\n"
        f"    python tools/dev_close_task.py --counts"
    )
    report_figures(working_diff(), skip=path)
    return 0


def move_batch(pairs: list, over_high: str = "") -> int:
    """Several `(uid, note)` pairs, closed as one unit.

    # UX-709: every id validated before any of them writes - a bad note
    # or a missing Outcome four ids in must not leave the first three
    # half-closed. The counts are derived once, after the last row
    # moves - `UX-501`'s reasoning applies *between* commits, not inside
    # the one batch a single command is about to make.
    """
    validated = []
    seen = set()
    for uid, note in pairs:
        # UX-709: the open table still shows an id as open until its
        # own write runs, so a repeat passes `_validate_close` twice -
        # caught here, by the batch's own id list, before any write.
        short = f"UX-{int(re.sub(r'[^0-9]', '', uid))}"
        if short in seen:
            print(f"{uid}: given twice in one --move batch.", file=sys.stderr)
            return 2
        seen.add(short)
        if not note.strip():
            print(
                f"{uid}: --move needs --note: the closed row is a "
                f"sentence about what was found, and nothing can write "
                f"it for you",
                file=sys.stderr,
            )
            return 2
        refusal = _refuse_multiline_note(uid, note)
        if refusal:
            print(refusal, file=sys.stderr)
            return 2
        path, line, topic, refusal = _validate_close(uid)
        if refusal:
            print(refusal, file=sys.stderr)
            return 2
        validated.append((uid, note, path, line, topic))

    refusal = _refuse_outranked([one[0] for one in validated], over_high)
    if refusal:
        print(refusal, file=sys.stderr)
        return 2
    held = outranked([one[0] for one in validated])
    for uid, note, path, line, topic in validated:
        note = _reasoned(note, over_high, uid in held)
        refusal = _close_one(uid, note, path, line, topic)
        if refusal:
            print(refusal, file=sys.stderr)
            return 2
        print(f"{uid}: status flipped, row moved.")

    sentence, _table = index_header()
    print(f"counts derived, never committed: {sentence}")
    return 0


#: `UX-709`: the argparse flags that take a value, vs. the plain
#: switches - `_split_move_batch` needs both to walk past them without
#: mistaking a flag's value for a bare id.
_FLAGS_WITH_VALUE = (
    "--note",
    "--note-file",
    "--over-high",
    "--scenarios",
    "--round",
    "--date",
    "--mutations",
    "--diff",
)
_FLAGS_BOOL = (
    "--move",
    "--check",
    "--write",
    "--shape",
    "--counts",
    "--index",
    "--open",
    "--lows",
    "--figures",
    "--outcome",
    "-h",
    "--help",
)


def _split_move_batch(argv):
    """`(pairs, leftover_bare, filtered_argv)` for a `--move` call.

    A bare token immediately followed by `--note <value>` is one batch
    pair, pulled out of the stream; everything else - including a
    single legacy `UID --move --note "..."` call, where the id is not
    adjacent to `--note` - passes through `filtered_argv` unchanged, so
    `main()` hands it to argparse exactly as before. `leftover_bare` is
    a bare token that looked like an id but had no `--note` next to it
    - the batch's missing-note case.
    """
    pairs, leftover_bare, filtered = [], [], []
    i, n = 0, len(argv)
    while i < n:
        token = argv[i]
        if token in _FLAGS_WITH_VALUE:
            filtered.append(token)
            i += 1
            if i < n:
                filtered.append(argv[i])
                i += 1
            continue
        if token in _FLAGS_BOOL:
            filtered.append(token)
            i += 1
            continue
        if i + 2 < n and argv[i + 1] == "--note":
            pairs.append((token, argv[i + 2]))
            i += 3
            continue
        leftover_bare.append(token)
        filtered.append(token)
        i += 1
    return pairs, leftover_bare, filtered


def run_checks() -> int:
    """`--check`: every property, then the suite's shape (`UX-690`)."""
    problems = []
    for what, run in CHECKS:
        found = run()
        problems.extend(found)
        print(f"  {'FAIL' if found else 'ok  '}  {what}" + (f" - {len(found)} problem(s)" if found else ""))
        for problem in found:
            print(f"          {problem}")
    rows = len(open_ids()) + len(closed_ids())
    print(f"{len(problems)} problem(s) over {len(CHECKS)} propert(y/ies), {rows} backlog row(s)")
    # `UX-690`: the suite's shape, regenerated every run rather than
    # typed into a round document by hand - `dev_flake_census.py`'s
    # `top()` is the same convention, for the Standing section a
    # round document writes.
    sys.path.insert(0, str(REPO / "tools"))
    import dev_shape_budget

    print()
    print(dev_shape_budget.table())
    return 1 if problems else 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("uid", nargs="?", help="e.g. UX-329")
    parser.add_argument("--outcome", action="store_true", help="print the Outcome skeleton to fill in")
    parser.add_argument("--round", default="NN")
    parser.add_argument("--date", default="YYYY-MM-DD")
    parser.add_argument("--mutations", type=int, default=2)
    parser.add_argument("--move", action="store_true", help="flip both markers, move the row, fix the counts")
    parser.add_argument(
        "--note",
        default="",
        help="the one-line narrative for the closed row "
        "- a shell word, so a backtick in it runs "
        "(UX-768); prefer --note-file",
    )
    parser.add_argument(
        "--note-file",
        default=None,
        help="read the note from this file instead - it never transits a shell word (UX-768)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="report every status/priority/shape/area/id disagreement - read-only (UX-996)",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="with --shape: put the derived shape in the "
        "header (UX-706). Nothing else writes - a "
        "derived figure is printed, never committed "
        "(UX-996)",
    )
    parser.add_argument(
        "--shape",
        action="store_true",
        help="print the shape a task's text derives - "
        "mechanical, bounded or judgement - for one "
        "id or every open row; with --write, put it "
        "in the header (UX-706)",
    )
    parser.add_argument(
        "--counts",
        action="store_true",
        help="print the counts sentence and topic table (UX-501); never committed (UX-996)",
    )
    parser.add_argument(
        "--index",
        action="store_true",
        help="print the open table, derived from the task-file headers (UX-2413); never committed",
    )
    parser.add_argument(
        "--open",
        action="store_true",
        help="print the open index without the Lows, ending in the parked count (UX-2414); "
        "with ids, exit 1 naming each Low an open High of its area outranks",
    )
    parser.add_argument(
        "--fold", action="store_true", help="at a release cut: move the closed/UX-NNNN.md rows into the next chunk"
    )
    parser.add_argument("--lows", action="store_true", help="with --open: list the parked Lows")
    parser.add_argument(
        "--over-high", default="", help="with --move: why a Low closes over its area's open High (UX-2414)"
    )
    parser.add_argument(
        "--areas",
        nargs="?",
        const="",
        default=None,
        metavar="NAME",
        help="print an area page (UX-688) - one named area, or every one; never committed (UX-996)",
    )
    parser.add_argument(
        "--figures",
        action="store_true",
        help="fixing guide §3.6's grep: figures this diff removed that the backlog still writes",
    )
    parser.add_argument(
        "--diff", default=None, help="read the diff from this file instead of `git diff HEAD` (for a guard)"
    )
    # UX-336: so a guard can exercise `--move` against a copy. Found by
    # falsifying this file's own refusal: with the Outcome check removed
    # the clause *performed* the move, on the real backlog. A test that
    # edits the repository when the code under test misbehaves is a
    # worse instrument than the thing it is testing.
    parser.add_argument(
        "--scenarios", default=None, help="the scenarios directory to act on (default: this repository's)"
    )
    # UX-709: several ids, each with its own --note, pulled out before
    # argparse sees them - a single positional can't hold more than one.
    raw = list(sys.argv[1:] if argv is None else argv)
    pairs, leftover_bare, filtered = _split_move_batch(raw)
    batch = bool(pairs) and "--move" in filtered
    if "--open" in filtered:
        filtered = [token for token in filtered if token not in leftover_bare]
    if batch and leftover_bare:
        parser.error("--move needs --note for every id; missing for: " + ", ".join(leftover_bare))
    args = parser.parse_args(filtered)

    if args.scenarios:
        global SCENARIOS, CLOSED
        SCENARIOS = pathlib.Path(args.scenarios).resolve()
        CLOSED = SCENARIOS / "closed.md"

    if args.write and not args.shape:
        parser.error("--write is what --shape does instead of reporting; give both - nothing else writes (UX-996)")
    if args.shape:
        numbers = [int(re.sub(r"[^0-9]", "", args.uid))] if args.uid else open_uids()
        return report_shapes(numbers, args.write)
    if args.counts:
        sentence, table = index_header()
        print(sentence)
        print()
        print(table)
        return 0
    if args.index:
        print(render_index())
        return 0
    if args.fold:
        return fold_closed()
    if args.open:
        return report_open(leftover_bare, args.lows)
    if args.areas is not None:
        # UX-1000: the page (Guard column, covered N/M) moved out; this
        # id stays the read-only entry point (--areas never writes).
        sys.path.insert(0, str(REPO / "tools"))
        import dev_area_pages

        return dev_area_pages.report_areas(args.areas or None)
    if args.check and checks.index_is_merged(_ls_files, _on_the_real_index()):
        return run_checks()
    if args.figures:
        diff = pathlib.Path(args.diff).read_text(encoding="utf-8") if args.diff else working_diff()
        return report_figures(diff, skip=task_file(args.uid) if args.uid else None)
    if not args.uid and not batch:
        parser.error("a UX id is required unless --check, --counts, --index, --open, --areas or --figures is given")
    if args.outcome:
        print(OUTCOME_SKELETON.format(round=args.round, date=args.date, n=args.mutations, cap=OUTCOME_CAP))
        return 0
    if args.move:
        if batch:
            return move_batch(pairs, args.over_high)
        if args.note and args.note_file:
            parser.error("--note and --note-file: give one, not both")
        note = pathlib.Path(args.note_file).read_text(encoding="utf-8").rstrip("\n") if args.note_file else args.note
        if not note:
            parser.error(
                "--move needs --note or --note-file: the "
                "closed row is a sentence about what was "
                "found, and nothing can write it for you"
            )
        return move(args.uid, note, args.over_high)
    parser.error("give --outcome, --move, --check, --counts, --index, --open, --areas or --figures")


if __name__ == "__main__":
    sys.exit(main())
