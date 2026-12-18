"""UX-251: a release records a contract state, and the version is derived.

Measured when this was filed: `bga --version` said `0.1.0`, unmoved
across 29 rounds and 247 scenarios; `git tag` returned nothing; there
was no changelog. A number that has never moved cannot signal that
anything did.

The rule is in `docs/contributing/release-guide.md`: compare the
contract state on the previous release row with the state now, and the
kind falls out — a bumped contract or a removed command is `breaking`,
a new one is `extending`, neither is `patch`. This file checks that the
recorded version increments agree with the recorded states, because a
version somebody picked by feel is a number with no meaning.

The derivation is exercised on synthetic pairs as well as on the real
ledger. With one release row there is no pair to check, and a rule that
only runs once there are two would ship untested and stay untested
until the day it mattered.
"""

import hashlib
import pathlib
import re
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
CHANGELOG = REPO / "CHANGELOG.md"
REVIEWS = REPO / "docs/audits/architecture-review.md"
RELEASE_GUIDE = REPO / "docs/contributing/release-guide.md"

KINDS = ("initial", "breaking", "extending", "patch")

# `UX-339` dropped the `commit` column, for the reason `UX-332` dropped
# it from the review log: the one hash it carried was not reachable from
# `origin/main`, so it named a commit on one machine. A release row also
# cannot carry its own commit's hash, because the hash covers the row.
_ROW = re.compile(
    r"^\|\s*\[?(\d+\.\d+\.\d+)\]?[^|]*\|\s*([\d-]+)\s*\|\s*(\d+)\s*\|"
    r"\s*(\w+)\s*\|"
)
#: `UX-1078`'s precondition: the one row above the releases that has no
#: version, no date and no marker, and whose kind is what the next cut is.
UNRELEASED = "Unreleased"
_UNRELEASED_ROW = re.compile(r"^\|\s*\[?Unreleased\]?[^|]*\|[^|]*\|[^|]*\|\s*(\w+)\s*\|", re.M)
_STATE = re.compile(r"```text state\n(.*?)```", re.S)
#: `UX-820`: the generated block's body, to check what its last line is -
#: the marker pair itself, not the range or its content.
_GENERATED = re.compile(r"<!-- generated: UX-252 \d+→\d+ -->\n(.*?)<!-- /generated -->", re.S)


def _rows(text=None):
    rows = []
    text = CHANGELOG.read_text(encoding="utf-8") if text is None else text
    for line in text.splitlines():
        match = _ROW.match(line)
        if match:
            rows.append(
                {
                    "version": match.group(1),
                    "date": match.group(2),
                    "closed_rows": int(match.group(3)),
                    "kind": match.group(4),
                }
            )
    return rows


#: What a state block records. The digest covers these, in this order,
#: so a reordering is not a change and an edit is.
STATE_KEYS = ("contracts", "commands")
#: UX-2197: `flags` joins a state from 0.7.2 on; a row recorded before it keeps its digest.
OPTIONAL_KEYS = ("flags",)


def state_digest(recorded):
    """`UX-550`: twelve hex characters over one release's recorded state."""
    keys = STATE_KEYS + tuple(key for key in OPTIONAL_KEYS if key in recorded)
    payload = "\n".join(f"{key}: {' '.join(sorted(recorded[key]))}" for key in keys)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]


def _states(text=None):
    """`{version: {"contracts": [...], "commands": [...]}}` - the
    Unreleased section, when there is one, under `UNRELEASED`."""
    text = CHANGELOG.read_text(encoding="utf-8") if text is None else text
    states = {}
    for section in text.split("\n## ")[1:]:
        version = section.split(None, 1)[0]
        block = _STATE.search(section)
        if not block:
            continue
        recorded = {}
        for line in block.group(1).splitlines():
            if ":" in line:
                key, _, rest = line.partition(":")
                recorded[key.strip()] = sorted(rest.split())
        states[version] = recorded
    return states


def _unreleased_kind(text=None):
    """The kind the Unreleased table row records, or None without one."""
    text = CHANGELOG.read_text(encoding="utf-8") if text is None else text
    match = _UNRELEASED_ROW.search(text)
    return match.group(1) if match else None


def answering(text=None):
    """`(label, state)` the tree answers for: Unreleased when it exists,
    else the newest versioned row (`UX-1078`)."""
    states = _states(text)
    if UNRELEASED in states:
        return UNRELEASED, states[UNRELEASED]
    newest = _rows(text)[0]["version"]
    return newest, states[newest]


def _flags(parser, path, out):
    """`command/--flag` for every long option under `parser`, subcommands included."""
    import argparse

    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, sub in action.choices.items():
                _flags(sub, [*path, name], out)
        for option in action.option_strings:
            if option.startswith("--") and option != "--help":
                out.add("/".join([*path, option]))
    return out


def _tree_state():
    from bga import cli, contracts, tools_dispatch

    commands = set(tools_dispatch.TOOL_ALIASES)
    for action in cli.create_parser()._subparsers._group_actions:
        if getattr(action, "choices", None):
            commands |= set(action.choices)
    flags = _flags(cli.create_parser(), [], set()) | {f"capture/run/{flag}" for flag in cli.CAPTURE_RUN_BGA_FLAGS}
    return {"contracts": contracts.ids(), "commands": sorted(commands), "flags": sorted(flags)}


def _version_tuple(version):
    return tuple(int(part) for part in version.split("."))


def derive(before, after):
    """The kind implied by two recorded states.

    Pure, and deliberately not reading anything: it is the rule, and
    the rule has to be testable against cases the real ledger does not
    contain yet.
    """

    def versions(names):
        return {name.rsplit("/v", 1)[0]: int(name.rsplit("/v", 1)[1]) for name in names if "/v" in name}

    old_contracts, new_contracts = versions(before["contracts"]), versions(after["contracts"])
    removed = set(old_contracts) - set(new_contracts)
    bumped = {
        name for name, version in old_contracts.items() if name in new_contracts and new_contracts[name] > version
    }
    gone = set(before["commands"]) - set(after["commands"])
    # UX-2197: flags compare only between two rows that both record them.
    both = "flags" in before and "flags" in after
    gone_flags = both and set(before["flags"]) - set(after["flags"])
    new_flags = both and set(after["flags"]) - set(before["flags"])
    if removed or bumped or gone or gone_flags:
        return "breaking"
    if set(new_contracts) - set(old_contracts) or set(after["commands"]) - set(before["commands"]) or new_flags:
        return "extending"
    return "patch"


class TestTheLedgerIsWellFormed:
    def test_there_is_at_least_one_release(self):
        assert _rows(), (
            "CHANGELOG.md has no release row this guard can read; the "
            "table is `| version | date | closed rows | kind |`"
        )

    def test_every_row_has_a_recorded_state(self):
        states = _states()
        missing = [row["version"] for row in _rows() if row["version"] not in states]
        assert missing == [], (
            f"release(s) with no ```text state``` block: {missing}. The "
            f"derivation reads that block; a row without one records no "
            f"contract state and is a date with a number attached."
        )

    def test_every_generated_block_ends_on_a_blank_line(self):
        """`UX-820`: `<!-- /generated -->` on the next line after the
        last bullet is a list with no blank line after it - MD032."""
        text = CHANGELOG.read_text(encoding="utf-8")
        blocks = _GENERATED.findall(text)
        assert blocks, "CHANGELOG.md has no generated block this guard can read"
        not_blank = [i for i, body in enumerate(blocks) if not body.endswith("\n\n")]
        assert not_blank == [], (
            f"generated block(s) at index {not_blank} do not end on a blank line before `<!-- /generated -->`"
        )

    def test_every_kind_is_one_of_the_four(self):
        wrong = [(row["version"], row["kind"]) for row in _rows() if row["kind"] not in KINDS]
        assert wrong == [], f"unknown release kind(s): {wrong}"

    def test_only_the_oldest_release_may_be_initial(self):
        rows = _rows()
        later = [row["version"] for row in rows[:-1] if row["kind"] == "initial"]
        assert later == [], f"release(s) claiming `initial` with an older release below them: {later}"
        assert rows[-1]["kind"] == "initial", (
            "the oldest release row is not `initial`; it has no previous "
            "state to derive from, so it cannot be anything else"
        )

    def test_versions_increase_and_do_not_repeat(self):
        versions = [_version_tuple(row["version"]) for row in _rows()]
        assert versions == sorted(versions, reverse=True), f"release rows are not newest-first: {versions}"
        assert len(set(versions)) == len(versions), "a version is reused"

    def test_the_recorded_state_is_the_real_one_for_the_newest_release(self):
        """The row is a claim about this tree, and this tree can answer.
        `UX-1078`: the Unreleased row when there is one, since a versioned
        row is what shipped and the tree may have moved past it."""
        label, state = answering()
        tree = _tree_state()
        assert state["contracts"] == tree["contracts"], (
            f"{label} records a contract set that is "
            f"not this tree's:\n  recorded {state['contracts']}\n  real     "
            f"{tree['contracts']}"
        )
        assert state["commands"] == tree["commands"]
        assert state.get("flags") == tree["flags"], (
            f"{label} records a flag set that is not this tree's (UX-2197):\n"
            f"  only recorded {sorted(set(state.get('flags', [])) - set(tree['flags']))}\n"
            f"  only real     {sorted(set(tree['flags']) - set(state.get('flags', [])))}"
        )

    def test_a_superseded_release_is_frozen_by_a_digest(self):
        """`UX-550`: the newest row is checked against the tree, which
        is satisfiable two ways - cut a release, or rewrite the last
        row. For five rounds the second was cheaper: `0.3.0`'s block
        was edited by five commits, none of them a release, and five
        contracts that did not exist on its date ended up inside it. A
        row stops being the newest and gains a digest; an edit after
        that reddens.
        """
        states = _states()
        missing = [row["version"] for row in _rows()[1:] if "digest" not in states[row["version"]]]
        assert missing == [], (
            f"superseded release(s) recording no digest: {missing}. A "
            f"released row is frozen when the next one is cut - see "
            f"docs/contributing/release-guide.md"
        )

    def test_a_superseded_releases_state_matches_its_digest(self):
        """The mutation the clause above cannot see on its own: the
        contract list edited after the release shipped.

        The digest does not make the block unwritable - nothing in a
        text file is - but it makes an edit fail rather than pass, and
        rewriting it too is a deliberate act rather than the cheapest
        path.
        """
        states = _states()
        wrong = []
        for row in _rows()[1:]:
            recorded = states[row["version"]]
            if "digest" not in recorded:
                continue
            real = state_digest(recorded)
            if recorded["digest"] != [real]:
                wrong.append(
                    f"{row['version']}: records digest {' '.join(recorded['digest'])}, its state hashes to {real}"
                )
        assert wrong == [], f"a shipped release's recorded state has been edited since it was written: {wrong}"

    def test_the_newest_release_carries_no_digest(self):
        """The decision, asserted rather than assumed. The newest row is
        the one the tree answers for, so freezing it as well would give
        that check a second way to be satisfied - edit the state, edit
        the digest - which is the defect this item was filed for.
        """
        newest = _rows()[0]["version"]
        assert "digest" not in _states()[newest], (
            f"release {newest} is the newest row and carries a digest; "
            f"when the tree moves past it the answer is a new row"
        )

    def test_the_package_version_is_the_newest_release(self):
        """Three copies of one number - `bga/__init__.py`,
        `pyproject.toml` and the ledger - which is exactly the shape
        this repository has watched drift five times."""
        from bga import __version__

        newest = _rows()[0]["version"]
        assert __version__ == newest, f"bga.__version__ is {__version__}, the newest release row is {newest}"
        pyproject = (REPO / "pyproject.toml").read_text(encoding="utf-8")
        assert f'version = "{newest}"' in pyproject, f"pyproject.toml does not declare {newest}"


_SYNTHETIC = """| release | date | closed rows | kind |
|---|---|---|---|
| [Unreleased](#unreleased) | — | — | extending |
| [0.2.0](#020) | 2026-01-02 | 20 | patch |
| [0.1.0](#010) | 2026-01-01 | 10 | initial |

## Unreleased

```text state
contracts: a/v1 b/v1
commands: analyze
```

## 0.2.0 — two

```text state
contracts: a/v1
commands: analyze
```

## 0.1.0 — one

```text state
digest: 000000000000
contracts: a/v1
commands: analyze
```
"""


class TestAnUnreleasedRowAnswersForTheTree:
    """`UX-1078`: features land between releases; the Unreleased row is
    where their state accumulates, above a versioned row that stays as
    it shipped."""

    def test_the_unreleased_row_is_what_the_tree_answers_for(self):
        assert answering(_SYNTHETIC) == (UNRELEASED, {"contracts": ["a/v1", "b/v1"], "commands": ["analyze"]})

    def test_without_one_the_newest_versioned_row_answers(self):
        text = re.sub(r"## Unreleased\n.*?(?=## 0\.2\.0)", "", _SYNTHETIC, flags=re.S)
        assert UNRELEASED not in _states(text)
        assert answering(text)[0] == "0.2.0"

    def test_it_is_not_a_versioned_row(self):
        assert [row["version"] for row in _rows(_SYNTHETIC)] == ["0.2.0", "0.1.0"]

    def test_its_kind_is_what_the_next_cut_would_be(self):
        """So the rename at the cut is already derived, not chosen then."""
        text = CHANGELOG.read_text(encoding="utf-8")
        if UNRELEASED not in _states(text):
            assert _unreleased_kind(text) is None, "a kind with no Unreleased state"
            return
        newest = _rows(text)[0]["version"]
        expected = derive(_states(text)[newest], _states(text)[UNRELEASED])
        assert _unreleased_kind(text) == expected, (
            f"the Unreleased row records {_unreleased_kind(text)}; its state against {newest} derives {expected}"
        )

    def test_it_carries_no_digest(self):
        states = _states()
        assert "digest" not in states.get(UNRELEASED, {}), (
            "the Unreleased row is the one the tree answers for; a digest "
            "would give that check a second way to be satisfied"
        )


class TestTheVersionIsDerived:
    """The rule itself, on cases the ledger does not contain yet.

    Every one of these is a release this repository has not cut. That
    is the point: a derivation first exercised on the day a contract
    breaks is a derivation nobody has ever seen work.
    """

    BASE = {"contracts": ["analyze/v2", "store/v1"], "commands": ["analyze", "compare"]}

    def test_an_unchanged_state_is_a_patch(self):
        assert derive(self.BASE, dict(self.BASE)) == "patch"

    def test_a_bumped_contract_is_breaking(self):
        after = {"contracts": ["analyze/v3", "store/v1"], "commands": self.BASE["commands"]}
        assert derive(self.BASE, after) == "breaking"

    def test_a_removed_contract_is_breaking(self):
        after = {"contracts": ["analyze/v2"], "commands": self.BASE["commands"]}
        assert derive(self.BASE, after) == "breaking"

    def test_a_removed_command_is_breaking(self):
        after = {"contracts": self.BASE["contracts"], "commands": ["analyze"]}
        assert derive(self.BASE, after) == "breaking"

    def test_a_new_contract_is_extending(self):
        after = {"contracts": ["analyze/v2", "store/v1", "whatif/v1"], "commands": self.BASE["commands"]}
        assert derive(self.BASE, after) == "extending"

    def test_a_new_command_is_extending(self):
        after = {"contracts": self.BASE["contracts"], "commands": ["analyze", "compare", "whatif"]}
        assert derive(self.BASE, after) == "extending"

    def test_a_new_flag_is_extending(self):
        """UX-2197: `--bst-patch` moved no contract and no command."""
        before = {**self.BASE, "flags": ["capture/run/--lto-cap"]}
        after = {**self.BASE, "flags": ["capture/run/--bst-patch", "capture/run/--lto-cap"]}
        assert derive(before, after) == "extending"

    def test_a_removed_flag_is_breaking(self):
        before = {**self.BASE, "flags": ["capture/run/--bst-patch", "capture/run/--lto-cap"]}
        after = {**self.BASE, "flags": ["capture/run/--lto-cap"]}
        assert derive(before, after) == "breaking"

    def test_a_row_with_no_flags_compares_none(self):
        assert derive(self.BASE, {**self.BASE, "flags": ["capture/run/--bst-patch"]}) == "patch"

    def test_breaking_wins_over_extending(self):
        """A release that both adds and breaks is breaking. The reader
        this protects is the one who upgrades for the new thing."""
        after = {"contracts": ["analyze/v3", "store/v1", "whatif/v1"], "commands": ["analyze", "compare", "blast"]}
        assert derive(self.BASE, after) == "breaking"

    def test_the_ledgers_own_kinds_agree_with_its_states(self):
        rows, states = _rows(), _states()
        wrong = []
        for newer, older in zip(rows, rows[1:]):
            expected = derive(states[older["version"]], states[newer["version"]])
            if newer["kind"] != expected:
                wrong.append(f"{newer['version']}: records {newer['kind']}, its state delta says {expected}")
        assert wrong == [], f"release kind(s) disagreeing with the states: {wrong}"

    def test_the_increment_matches_the_kind(self):
        rows = _rows()
        wrong = []
        for newer, older in zip(rows, rows[1:]):
            new_v, old_v = _version_tuple(newer["version"]), _version_tuple(older["version"])
            minor_moved = new_v[1] > old_v[1]
            if newer["kind"] in ("breaking", "extending") and not minor_moved:
                wrong.append(f"{newer['version']} is {newer['kind']} and did not move MINOR")
            if newer["kind"] == "patch" and minor_moved:
                wrong.append(f"{newer['version']} is a patch and moved MINOR")
        assert wrong == [], wrong


class TestTheReleaseConsumesTheReview:
    """`UX-251` clause 4, and the one argument in Direction 10 that is
    about *not* building something: a release must not become a second
    trigger for documentation review."""

    def test_the_release_guide_says_it_consumes_rather_than_duplicates(self):
        text = RELEASE_GUIDE.read_text(encoding="utf-8")
        assert "consumes the review" in text
        assert "architecture-review.md" in text

    def test_every_release_has_a_review_at_or_after_the_previous_one(self):
        """The documentation half of a release, entirely by reference."""
        review_markers = [
            int(m.group(1))
            for m in re.finditer(
                r"^\|\s*\d+\s*\|\s*[\d-]+\s*\|\s*(\d+)\s*\|", REVIEWS.read_text(encoding="utf-8"), re.M
            )
        ]
        assert review_markers, "the review log has no parseable row"
        rows = _rows()
        unreviewed = []
        for newer, older in zip(rows, rows[1:]):
            if not any(marker >= older["closed_rows"] for marker in review_markers):
                unreviewed.append(
                    f"{newer['version']} was cut with no review at or after closed-row marker {older['closed_rows']}"
                )
        assert unreviewed == [], unreviewed

    def test_the_first_release_names_the_findings_it_carries(self):
        """A release that ships known-open documentation findings says
        so, or "we knew" lives in someone's memory."""
        text = CHANGELOG.read_text(encoding="utf-8")
        assert "Carried findings" in text
        for finding in ("UX-245", "UX-246", "UX-247"):
            assert finding in text, f"{finding} is open and unnamed in the release"


# `UX-686`: the candidate is over-approximated on purpose - the files
# backing `bga.contracts.inventory()` plus the command surface, so
# touching `schemas.py` without moving a `/vN` still counts. Bisecting
# `contracts.ids()` for the exact commit is cheaper to state and more
# expensive to run, and is not worth it here.
_CANDIDATE_FILES = (
    "bga/bundle.py",
    "bga/hostinfo.py",
    "bga/plane2.py",
    "bga/run_store.py",
    "bga/schemas.py",
    "bga/sources.py",
    "bga/cli.py",
    "bga/tools_dispatch.py",
)
from tools.dev_audit_reports import REPORT_DATE as _WALK_DATE
from tools.dev_audit_reports import filed_findings


def candidate_commit_date():
    """`%cs` of the newest commit over `_CANDIDATE_FILES` - `git log -1`,
    over-approximated on purpose (`UX-686`)."""
    code, out = _git("log", "-1", "--format=%cs", "--", *_CANDIDATE_FILES)
    assert code == 0 and out, "no commit touches the candidate file set"
    return out


def walk_covers_candidate(candidate_date, walk_date, filed, closed, carried):
    """The release guide's third condition, pure (`UX-686`): a walk at
    or after the candidate, and every finding it filed closed or
    carried (named in the release's CHANGELOG row)."""
    if walk_date < candidate_date:
        return False
    return all(name in closed or name in carried for name in filed)


class TestTheWalkGateIsDerived:
    """Synthetic pairs, on cases the real ledger does not contain yet -
    no release has been cut through this condition (`UX-686`)."""

    def test_a_walk_before_the_candidate_refuses(self):
        assert walk_covers_candidate("2026-09-06", "2026-09-05", set(), set(), set()) is False

    def test_a_walk_on_the_candidates_date_clears_it(self):
        assert walk_covers_candidate("2026-09-06", "2026-09-06", set(), set(), set()) is True

    def test_a_walk_after_with_its_finding_closed_passes(self):
        assert walk_covers_candidate("2026-09-06", "2026-09-07", {"UX-1"}, {"UX-1"}, set()) is True

    def test_an_open_unnamed_finding_refuses(self):
        assert walk_covers_candidate("2026-09-06", "2026-09-07", {"UX-1"}, set(), set()) is False

    def test_an_open_finding_named_in_the_changelog_passes(self):
        assert walk_covers_candidate("2026-09-06", "2026-09-07", {"UX-1"}, set(), {"UX-1"}) is True


class TestTheReleaseConsumesTheWalk:
    """`UX-686`'s third condition. `UX-727` defers the design-review
    half a walk's report also promises, so this reads the walk only."""

    def test_the_release_guide_names_the_walk_condition(self):
        text = RELEASE_GUIDE.read_text(encoding="utf-8")
        assert "UX-685" in text
        assert "walk" in text.lower()

    def test_the_candidate_commit_is_computable(self):
        assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate_commit_date())

    def test_a_walk_reports_date_and_filings_are_read_from_the_real_tree(self):
        """`is_walk_report`/`audits_documents` (`UX-685`) pick the shape
        and the tracked set; this adds the date and `→ UX-NNN`
        filings on top of both real reports, not reimplemented."""
        from tools.dev_scenario import audits_documents, is_walk_report

        reports = {path: text for path, text in audits_documents() if is_walk_report(text)}
        assert reports, "no walk report under docs/audits/"
        found = {}
        for path, text in reports.items():
            date = _WALK_DATE.search(text)
            assert date, f"{path}: no `Base \\`<hash>\\`, <date>` line"
            found[path] = (date.group(1), filed_findings(text))
        assert found.get("docs/audits/walk-seed-1.md") == ("2026-09-06", {"UX-723"})
        assert found.get("docs/audits/walk-seed-2.md") == ("2026-09-06", {"UX-724", "UX-725"})

    def test_every_filed_finding_resolves_to_exactly_one_backlog_row(self):
        """The status half `walk_covers_candidate` needs, derived. Which
        of the two indexes a filing sits in is today's state and moves
        the day it closes; that it sits in exactly one of them is the
        claim - a filing in neither was lost, and one in both is a row
        the move left behind."""
        from tools.dev_close_task import closed_rows
        from tools.dev_scenario import audits_documents, is_walk_report

        indexes = {
            "README.md": (REPO / "docs/backlog/scenarios/README.md").read_text(encoding="utf-8"),
            "closed rows": "\n".join(closed_rows()),
        }
        filed = set()
        for _, text in audits_documents():
            if is_walk_report(text):
                filed |= filed_findings(text)
        assert filed, "no walk report filed a finding"
        for name in sorted(filed):
            rows = [index for index, text in indexes.items() if re.search(rf"^\| {name} \|", text, re.M)]
            assert len(rows) == 1, f"{name} has rows in {rows or 'neither index'}"


#: `UX-727`: no conforming design-review report exists yet
#: (`docs/audits/round-90.md` predates the skill and the task file
#: declines retrofitting it), so this half is synthetic - the skill's
#: declared head, exercised on a document written to it, not on a real
#: one under `docs/audits/`.
_DESIGN_REVIEW_GOOD = (
    "# Design review — synthetic (UX-727)\n\n"
    "design review   the served export, run r1, screenshots s1-s7\n"
    "controls        12 classes, 2 differ from label\n"
    "filed           UX-900, UX-901\n\n"
    "measured: the rail shows 9 entries without scrolling.\n"
)
_ROUND_DOCUMENT = "# Round 96\n\nSome prose about a review, no fields.\n"


class TestADesignReviewReportHasAShapeAGuardCanRead:
    """`UX-727`: `dev_audit_reports` gives the `design-review` skill's
    report the same fixed-head recognition `UX-685` gave the walk."""

    def test_a_conforming_report_is_recognised_and_its_filings_extracted(self):
        from tools.dev_audit_reports import filed_findings, report_kind

        assert report_kind(_DESIGN_REVIEW_GOOD) == "design-review"
        assert filed_findings(_DESIGN_REVIEW_GOOD) == {"UX-900", "UX-901"}

    def test_a_round_document_is_not_a_design_review(self):
        from tools.dev_audit_reports import report_kind

        assert report_kind(_ROUND_DOCUMENT) is None

    def test_dropping_the_filed_line_reds_the_guard_naming_the_file(self):
        """The Acceptance Test's mutation: a design-review-shaped
        document that drops its filed-findings line is still
        recognised as one, but `report_problems` names it."""
        from tools.dev_audit_reports import report_problems

        mutated = _DESIGN_REVIEW_GOOD.replace("filed           UX-900, UX-901\n", "")
        problems = report_problems([("r.md", mutated)])
        assert problems == ["r.md: no filed findings line"], problems

    def test_a_wrapped_head_line_is_still_recognised(self):
        """Not vacuous: `UX-686` read a walk report's `Base` line and
        found nothing because the markdown line wraps it - the same
        head labels here use `\\s+`, not a literal space, so a label
        and its content split across a wrapped line still matches."""
        from tools.dev_audit_reports import report_kind

        wrapped = _DESIGN_REVIEW_GOOD.replace(
            "design review   the served export, run r1, screenshots s1-s7\n",
            "design review\nthe served export, run r1, screenshots s1-s7\n",
        )
        assert report_kind(wrapped) == "design-review"


#: `UX-637`: a shallow clone answers reachability from a history that
#: stops at a boundary, and says so to nobody. `UX-633` was filed, a
#: user decision was taken and an exemption shipped on exactly that -
#: `v0.2.0` read as unreachable here and reachable on CI, and CI was
#: right. The clauses below refuse to conclude rather than conclude
#: from a truncated history.
def _shallow():
    return _git("rev-parse", "--is-shallow-repository")[1] == "true"


def _reaches(commit):
    """Is `commit` an ancestor of `HEAD`? By the definition, not the
    predicate: `merge-base` hands back a value the message can carry,
    and `--is-ancestor` only an exit code."""
    code, out = _git("merge-base", commit, "HEAD")
    return (code == 0 and out == commit), (out or "no common ancestor")


def _pyproject_version(rev):
    """`version` in `pyproject.toml` at `rev`, or `None`."""
    found = re.search(r'^version = "(.*)"', _git("show", f"{rev}:pyproject.toml")[1], re.M)
    return found.group(1) if found else None


def _git(*argv):
    done = subprocess.run(("git",) + argv, capture_output=True, text=True, cwd=REPO, timeout=60)
    return done.returncode, done.stdout.strip()


class TestEveryVersionedReleaseIsTagged:
    """`UX-597`: step 8 of the release guide cuts a tag, and until this
    round nothing read one - so it went unexecuted for three releases.

    Reachability is a clause of its own because `UX-339` removed the
    review log's commit column for exactly this: a ref that names a
    commit no clone can reach is a ref that names one machine.
    """

    def _require_tags(self):
        code, out = _git("tag", "--list", "v*")
        if code != 0 or not out:
            pytest.skip(
                "this checkout carries no release tag, so there is nothing "
                "to read; CI fetches them (the clause below holds that)"
            )
        return out.splitlines()

    def test_ci_asks_for_the_tags_this_class_reads(self):
        """Without `fetch-tags`, `actions/checkout` brings none, every
        clause below skips, and the class is green on the one machine
        that cannot check it - `UX-213`'s shape."""
        workflow = (REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        assert "fetch-tags: true" in workflow, (
            "ci.yml's checkout does not ask for tags, so the release-tag clauses skip on CI and guard nothing there"
        )

    def test_there_is_more_than_one_row_to_check(self):
        """Non-vacuity: with one row the clauses below are one assertion
        about one string, and an empty list passes all of them."""
        assert len(_rows()) >= 2, f"only {len(_rows())} release row(s); the clauses below are not exercised"

    def test_every_versioned_release_has_its_tag(self):
        tags = set(self._require_tags())
        missing = [row["version"] for row in _rows() if f"v{row['version']}" not in tags]
        assert missing == [], (
            f"release row(s) with no tag: {missing}. Release guide step 8 cuts `v<version>` on the commit that sets it"
        )

    def test_every_tag_names_the_commit_that_set_its_version(self):
        self._require_tags()
        wrong = []
        for row in _rows():
            tag = f"v{row['version']}"
            code, text = _git("show", f"{tag}:pyproject.toml")
            found = re.search(r'^version = "(.*)"', text, re.M)
            if code != 0 or not found:
                wrong.append(f"{tag}: no pyproject.toml at that commit")
            elif found.group(1) != row["version"]:
                wrong.append(f"{tag} names a commit whose pyproject.toml says {found.group(1)}, not {row['version']}")
        assert wrong == [], wrong

    def test_no_later_commit_sets_a_tagged_version_again(self):
        """A reverted cut keeps its version, its ancestry and its tag, so
        the three clauses above pass on it; a re-cut is a later commit that
        moves the version up to the same one again (`UX-1395`)."""
        self._require_tags()
        if _shallow():
            pytest.skip(
                "this checkout is shallow, so its history stops at a "
                "boundary and reachability here is not the tree's answer"
            )
        stale = []
        for row in _rows():
            tag = f"v{row['version']}"
            code, out = _git("log", "--format=%H", f"{tag}..HEAD", "-G", "^version = ", "--", "pyproject.toml")
            for sha in out.split() if code == 0 else []:
                now, before = (_pyproject_version(f"{sha}{hop}") for hop in ("", "^"))
                if now == row["version"] and before and _version_tuple(before) < _version_tuple(now):
                    stale.append(
                        f"{tag} -> {_git('rev-parse', '--short', f'{tag}^{{commit}}')[1]}, re-cut at {sha[:8]}"
                    )
        assert stale == [], f"release tag(s) on a cut a later commit re-made: {stale}. Move the tag to the re-cut"

    def test_every_release_tag_is_reachable_from_here(self):
        """A tag on a commit this history cannot reach hands a reader
        code that was never shipped (`UX-339`)."""
        self._require_tags()
        if _shallow():
            pytest.skip(
                "this checkout is shallow, so its history stops at a "
                "boundary and reachability here is not the tree's answer"
            )
        unreachable = []
        for row in _rows():
            tag = f"v{row['version']}"
            at = _git("rev-parse", f"{tag}^{{commit}}")[1]
            reaches, base = _reaches(at)
            if not reaches:
                unreachable.append(f"{tag} -> {at} (merge-base: {base})")
        assert unreachable == [], (
            f"release tag(s) naming a commit no clone of this branch can "
            f"reach: {unreachable}. Either the tag moves, or it joins "
            f"UNREACHABLE_BY_DECISION with its reason"
        )

    def test_ci_asks_for_the_history_this_class_reads(self):
        """`UX-637`: the clause above skips on a shallow clone, so the
        machine that runs every commit must not have one. Without
        `fetch-depth: 0` this class would be green everywhere and check
        reachability nowhere - `UX-213`'s shape, one door along from the
        `fetch-tags` clause above."""
        workflow = (REPO / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        assert "fetch-depth: 0" in workflow, (
            "ci.yml's checkout does not ask for the whole history, so the "
            "reachability clause skips on CI and guards nothing there"
        )


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
