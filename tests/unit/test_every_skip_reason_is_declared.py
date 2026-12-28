"""UX-449: a skip reason is only checked where the skip happens.

The census in `conftest.py` is a **runtime** instrument. It counts a
skip when one fires, so it can only ever see a reason on a machine that
lacks the thing being gated - which is never the machine that writes
the gate. Twice, five rounds apart, that shipped a coined reason to CI
and failed four interpreters *after every test passed*.

These clauses read the reason as **written**, so the same fact is
checked on the author's own machine whatever it happens to have
installed. `tests/skip_reasons.py` does the parsing and says why it
parses rather than greps.

What the scan found on its first run is the argument for it: eighteen
undeclared reasons on a tree where every session was green, and a
second blind spot nobody had named - sixteen of the eighteen were
`pytest.skip()` raised in a **test body**, which the census hook cannot
see at all because it counts `report.when == "setup"`.
"""

import pathlib
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tests"))

import conftest
import skip_reasons

#: What the scan could not read statically, measured 2026-08-31 on the
#: whole suite:
#:
#:     {'Name': 33, 'JoinedStr': 17, 'Attribute': 4, 'BinOp': 1}
#:
#: `Name` is a constant this scan cannot follow (defined in a class, or
#: imported through more than one hop); `JoinedStr` is an f-string;
#: `Attribute` is another module's constant reached by attribute rather
#: than by `from ... import`; `BinOp` is a computed concatenation.
#:
#: This is a **ceiling, not a target**. The number is asserted so that
#: a new unresolvable reason is a change somebody has to argue for
#: rather than a silence - which is the failure mode the whole item is
#: about. Lowering it is always welcome; the guard says so.
#:
#: `UX-523` argued one up, to 56: a thirty-eighth browser guard, whose
#: reason is `browser.NO_BROWSER` like the other thirty-seven. The scan
#: cannot follow it because it arrives through an import; making this
#: one file spell the sentence out would put the same string in two
#: places, which the sentence-as-contract rule (`UX-326`) likes less
#: than it likes a readable scan.
#:
#: `UX-528` argues **two** up, to 58, and for the same reason twice in
#: one file: `test_the_store_section_takes_a_window.py` gates its class
#: on `NO_BROWSER` and skips on it again inside a clause that needs a
#: second served page. Both are the thirty-ninth browser guard's, not a
#: new sentence.
#: `UX-640` argues **one** up: the fortieth browser guard, whose class
#: mark reads `browser.NO_BROWSER` like the other thirty-nine. Its
#: module-scoped fixture skips on nothing of its own, which is where
#: the second would have come from.
#: `UX-642` argues **one** more, to 60, on the same sentence — the
#: forty-first, filed in the same round. Two tracks each wrote 59
#: against a base of 58 and merged without conflicting, which is why
#: this constant is a sum and not a side.
#: `UX-643` argues **one** more, to 61: the forty-second browser guard,
#: `test_a_reader_role_demotes.py`, whose class mark reads
#: `browser.NO_BROWSER` like the other forty-one. Its module-scoped
#: fixture skips on nothing of its own.
#: `UX-669` argues **one** more, to 62: the forty-third browser
#: guard, `test_a_runbook_is_not_a_table.py`, whose module-level
#: `needs_browser` reads `browser.NO_BROWSER` like the other
#: forty-two. Its two module-scoped fixtures skip on nothing of
#: their own.
#: `UX-670` argues **one** more, to 63: the forty-fourth browser
#: guard, `test_a_rail_click_lands_on_its_section.py`, whose
#: module-level `needs_browser` reads `browser.NO_BROWSER` like
#: the other forty-three.
#: `UX-667` argues **one** more, to 64: the forty-fifth browser
#: guard, `test_the_rail_is_a_source_list.py`, same form again. Its
#: track reported this clause as failing on its base and worked
#: around it with `BGA_SKIP_SELECTOR=1`; it does not - checked out at
#: `origin/main` the clause passes, so the sixty-fourth is the file
#: the track itself added.
#: `UX-674` argues **one** more, to 65: the forty-sixth browser
#: guard, `test_the_type_scale_is_four_steps.py`, same form again.
#: `UX-773` argues **one** more, to 66: the forty-seventh, and the
#: first that is not a geometry check -
#: `test_a_killed_browser_does_not_outlive_the_worker.py`, whose
#: `needs_browser` reads `browser.NO_BROWSER` in the same form. The
#: reason itself is already declared; what cannot be read statically
#: is the module attribute, which is the form this scan asks for.
#: `UX-782` argues **one** more, to 67: not a browser guard - the
#: round-register date guard's shallow-clone skip names the depth
#: (`git rev-list --count HEAD`), so the reason is an f-string by the
#: Required Fix's own words ("skips ... naming the depth"). A static
#: constant would have to drop the number to be readable, which is the
#: opposite of what the row asked for.
#: `UX-825` argues **one** more, to 68: the forty-eighth browser
#: guard, `test_the_json_toggle_carries_the_key.py`, whose
#: `needs_browser` reads `browser.NO_BROWSER` in the same form.
#: `UX-822` argues **one** more, to 69: the forty-ninth browser
#: guard, `test_the_readers_are_drawn_once.py`, same form again.
#: `UX-828` argues **one** more, to 70: the fiftieth browser
#: guard, `test_the_header_keeps_its_budget.py`, same form again.
#: `UX-824` argues **one** more, to 71: the fifty-first browser
#: guard, `test_a_reader_never_sees_the_register.py`, same form again.
#: `UX-831` argues **one** more, to 72: the fifty-second browser
#: guard, `test_the_max_jobs_advice_is_one_level.py`, same form again.
#: `UX-1032` argues **one** more, to 73: the fifty-third browser
#: guard, `test_every_step_past_a_bound_is_bounded.py`, same form again.
#: `UX-1035`, `UX-1022` and `UX-1018` argue **three** more, to 76: three
#: new browser guards (`test_fonts_compute_to_two_stacks.py`,
#: `test_controls_meet_the_target_size.py`,
#: `test_the_heading_outline_has_three_levels.py`), same form again.
#: The UI batch's merged tree reads **two** more, to 78:
#: `test_the_type_scale_is_four_steps.py:32` (`UX-1033`) and
#: `test_the_vocabulary_has_the_shape.py:59`, same form again.
#: `UX-1168` argues **one** more, to 79:
#: `test_the_rail_mark_follows_the_reading_line.py`, same form again.
#: `UX-1173` argues **one** more, to 80:
#: `test_the_page_ids_are_unique.py`, same form again.
#: `UX-1184` argues **one** more, to 81:
#: `test_a_column_is_named_for_its_field.py`, same form again.
#: `UX-1186` argues **one** more, to 82:
#: `test_a_population_key_is_declared.py`, same form again.
#: `UX-1192`'s `test_a_mark_says_its_value.py` and `UX-1178`'s
#: `test_the_narrow_page_keeps_its_place.py` import `NO_BROWSER` from
#: `tests.browser`, which the scan reads: none more, 82 on round 158's merged tree.
UNRESOLVABLE = 82


def test_every_declared_skip_reason_is_known():
    """The item's fix, in one clause.

    A reason written into the suite but absent from
    `KNOWN_SKIP_REASONS` is a skip nobody has accounted for. The census
    says the same thing about a reason that *fired*; this says it about
    one that exists.
    """
    resolved, _ = skip_reasons.scan()
    known = set(conftest.KNOWN_SKIP_REASONS)
    undeclared = {reason: sorted(sites)[0] for reason, sites in resolved.items() if reason not in known}
    assert undeclared == {}, (
        "skip reason(s) written into the suite that tests/conftest.py's "
        "KNOWN_SKIP_REASONS has never declared. The runtime census cannot "
        "see these until a machine without the thing being gated runs the "
        "suite - which is what CI is, and is too late:\n  "
        + "\n  ".join(f"{reason!r} first at {site[0]}:{site[1]}" for reason, site in sorted(undeclared.items()))
    )


def test_the_unreadable_reasons_are_counted_not_ignored():
    """A reason built at runtime has no literal to compare.

    Dropping those silently would make the clause above pass by reading
    less, which is the way a guard goes quiet. So they are counted, and
    the count is the thing asserted.
    """
    _resolved, unresolved = skip_reasons.scan()
    assert len(unresolved) <= UNRESOLVABLE, (
        f"{len(unresolved)} skip reason(s) cannot be read statically, up "
        f"from the {UNRESOLVABLE} measured. A new one is a reason no guard "
        f"can check before it fires - prefer a module-level constant, which "
        f"this scan follows:\n  " + "\n  ".join(f"{f}:{line} ({what})" for f, line, what in unresolved[UNRESOLVABLE:])
    )


def test_the_scan_reads_calls_and_not_text(tmp_path):
    """Fixing guide §5, on this scan itself.

    A text search for `pytest.skip(` would find all four strings below.
    Only one of them is a skip; the other three are a comment, a
    docstring and a piece of data. Round 70 shipped exactly that
    mistake in `UX-429`'s first guard, which matched a comment.
    """
    (tmp_path / "test_decoy.py").write_text(
        'import pytest\n'
        '\n'
        '# pytest.skip("a reason in a comment")\n'
        'DOC = """pytest.skip("a reason in a docstring")"""\n'
        'DATA = {"sql": \'pytest.skip("a reason in data")\'}\n'
        '\n'
        '\n'
        'def test_real():\n'
        '    pytest.skip("the only real reason here")\n',
        encoding="utf-8",
    )
    resolved, _ = skip_reasons.scan(tmp_path)
    assert set(resolved) == {"the only real reason here"}, resolved


def test_the_order_guards_fake_reasons_are_not_in_the_population():
    """The item's second bullet, confirmed rather than excluded.

    `test_the_order_the_page_has.py` passes invented reasons
    (`"because I said so"`, `"x"`, `"gone"`) straight to
    `census_complaints` to test the census itself. They are arguments
    to a function, not skips - so a scan that reads skip call sites has
    them out of its population already, and needs no exclusion list.

    Written as a clause because "it already works" is the kind of claim
    that stops being true silently: if the scan ever widened to any
    string near the word `skip`, this is what would notice.
    """
    resolved, _ = skip_reasons.scan()
    invented = {"because I said so", "x", "gone"}
    assert invented & set(resolved) == set(), (
        "the scan picked up a reason that is test *data* for the census, "
        "not a skip: it is reading more than the call sites"
    )


def test_the_scan_knows_the_forms_the_suite_uses():
    """A form the scan does not know is a family it cannot see.

    `pytest.mark.skip` is deliberately not among the forms read, on the
    measurement that the suite has none. If one appears, this fails and
    the scan gains a line - rather than the skip being invisible.
    """
    import ast

    # Parsed, not searched. The first cut of this clause did search the
    # text, and matched the `pytest.mark.skip(` written in its own
    # docstring one paragraph up - fixing guide §5, committed inside
    # the guard built to enforce §5. Left recorded rather than tidied.
    used = set()
    for path in sorted((REPO / "tests").rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        aliases = skip_reasons._aliases(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if skip_reasons._dotted(node.func, aliases) == ("pytest", "mark", "skip"):
                used.add(path.relative_to(REPO).as_posix())
    assert used == set(), (
        f"`pytest.mark.skip(` now appears in {sorted(used)}, and "
        f"tests/skip_reasons.py's SKIP_FORMS does not read it - so those "
        f"reasons are invisible to the clause above. Add the form."
    )


def test_the_census_cannot_see_an_in_body_skip(pytester=None):
    """Why the scan is not a duplicate of the census.

    Measured, not asserted: the session census in `conftest.py` counts
    `report.when == "setup"`, and a `pytest.skip()` raised in a test
    body reports at `call`. 42 of the suite's 195 skip sites are that
    shape, and the census has never counted one of them. A `-m lab_root`
    session's own census counts a body skip (`UX-2275`), and a whole run a
    refused namespace's under `BGA_EXPECT_DEV` (`UX-1953`).
    """
    import collections

    class Report:
        def __init__(self, when, reason):
            self.when, self.skipped = when, True
            self.longrepr = ("f", 1, f"Skipped: {reason}")

    # The hook, called with the two reports pytest would produce.
    original = conftest._SKIPS, conftest._BODY_SKIPS
    conftest._SKIPS, conftest._BODY_SKIPS = collections.Counter(), collections.Counter()
    try:
        conftest.pytest_runtest_logreport(Report("setup", "a marker"))
        conftest.pytest_runtest_logreport(Report("call", "an in-body skip"))
        session, lab_root = conftest.skip_census(), conftest.lab_root_census()
    finally:
        conftest._SKIPS, conftest._BODY_SKIPS = original
    assert session == {"a marker": 1}, (
        "the census counted an in-body skip, so this scan's second reason "
        "for existing is gone and this clause should be deleted rather "
        "than adjusted"
    )
    assert lab_root == {"a marker": 1, "an in-body skip": 1}, (
        f"a `-m lab_root` session's census must count the body skip too (UX-2275 pass 7): {lab_root}"
    )


WALK = "sys.monitoring is 3.12+; the 3.12-3.14 cells run the check-point walk"

_COUNT = """
import sys, pytest
class Count:
    def pytest_collection_finish(self, session):
        marked = [i for i in session.items if any(m.kwargs.get("reason") == sys.argv[1] for m in i.iter_markers("skipif"))]
        print("COUNTED", len(marked))
sys.exit(pytest.main(["--collect-only", "-qq", "-p", "no:xdist", "-p", "no:cacheprovider", *sys.argv[2:]], plugins=[Count()]))
"""


def test_the_census_allows_what_only_3_11_skips():
    """`UX-2755`: a pull request runs one Python, not 3.11, so the walk's cells are counted here, on any."""
    files = [str(p) for p in sorted((REPO / "tests/unit").glob("test_*.py")) if f'reason="{WALK}"' in p.read_text()]
    run = subprocess.run([sys.executable, "-c", _COUNT, WALK, *files], cwd=REPO, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    cells = int(run.stdout.split("COUNTED ")[1].split()[0])
    assert cells > 0, files
    assert conftest.census_complaints({WALK: cells}) == []


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
