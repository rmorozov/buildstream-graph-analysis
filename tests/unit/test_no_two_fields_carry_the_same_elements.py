"""UX-288: `analyze/v6` publishes each element population once.

Measured on the 1,202-element synthetic run, in `analyze/v1`:

```text
leaf_analysis.leaves                 135 uids
leaf_analysis.leaves_detail          135 uids   identical: True
deferrability.{deferrable,non_}   135 uids   identical: True
signals.critical_path                         14 uids
critical_path_detail                  14 uids   identical, order too
elements.element_durations                  1,202 uids   both are subsets
```

The same membership three times for leaves and twice for the critical
path. A consumer meeting both copies had nothing telling it which was
authoritative if they ever disagreed - and nothing in the tool would
have noticed, because no guard said they must match.

The page rendered every copy it was given, which is how it surfaced:
19 tables over 13 distinct populations, seven pairs at 100% overlap
(Direction 14).

What is *not* duplication, and was nearly removed as if it were:
`deferrability` partitioned the leaves by a duration-risk
rule that disagrees with `is_potentially_deferrable` by design - 8
against 134 on that run. The membership was the third copy; the split
was information, and it is published now as `deferral_risk` on each
leaf, which the tool had always computed and always dropped.
"""

import json
import pathlib
import re
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
RUN = REPO / "tests/fixtures/macro_micro/run"

# Populations are **discovered**, not listed.
#
# The first draft named five fields by hand, and the two mutations that
# re-added the removed duplicates reddened only the "these fields are
# gone" test - the selection check itself sailed past, because a
# re-added field was not in the list. A guard that only sees what it was
# told about cannot catch the next instance of the defect it was written
# for.
#
# So the payload is walked: any list of uid-like strings, and any map
# keyed by them, is a population, wherever it lives.
UID = re.compile(r"^[\w][\w./-]*\.bst$")


def _is_uid(value):
    return isinstance(value, str) and bool(UID.match(value))


def _is_narrative(path):
    """A `findings[...]` path restates the data; it does not publish it.

    A finding is the "so what" layer: it names the elements it is about
    and cites the numbers it read. On the macro/micro run that makes
    four pairs the sweep flags and none of them is this item's defect -
    `joint_saving.elements` against the `joint-saving` finding
    that reports it, `time-concentration`'s `evidence.rows` against
    its own `elements`, and two findings whose elements match an
    `element_join[...].unused_dependencies` set.

    Findings travel into a CI comment as a unit (`UX-75`), so a finding
    that named no elements would be the regression. `UX-288` is about
    the **data** asserting one selection twice with nothing saying which
    copy is authoritative, so the guard checks the data the findings are
    derived from, and `_clashes` is exercised against a planted
    duplicate below so the exclusion cannot quietly become the whole
    check.

    Whether `joint_saving` should exist at all once a finding
    carries every one of its four fields is a fair question and a
    separate one - filed as `UX-291` rather than decided by loosening
    this guard until it passed.

    """
    return path.startswith("findings[")


def _per_element_measures(found):
    """Paths under `element_join` that every row answers for itself.

    `UX-329` made `bga analyze` attach the Plane 2 report beside a run,
    which put `element_join` into this fixture's payload for the first
    time - and the sweep immediately flagged two things that are not
    this item's defect:

    ```text
    element_join[i].worst_redundancy.elements   5 rows, 1 distinct set
    element_join[6].unused_dependencies         vs joint_saving.elements
    ```

    Both were checked before being excused, and both are coincidences of
    a small corpus:

    * the five `worst_redundancy` findings have **different signatures,
      different example commands and different durations** - five real
      findings about the same nine elements, because on this fixture
      those nine all run the same cmake commands;
    * `lib-c.bst`'s three unread dependencies are the same three
      elements `joint_saving` says are worth fixing together. Two
      questions, one answer by chance.

    The rule is the one `_clashes` already draws between a *selection*
    and a *measure*: a key that **every row of `element_join` answers
    for itself** is a measure over the population, like
    `element_durations`. It is derived from the payload rather than
    listed, so a genuinely duplicated selection under `element_join` -
    one that appears on a single row - is still caught.
    """
    import collections
    import re

    rows = collections.Counter()
    for path in found:
        match = re.match(r"^element_join\[\d+\]\.(.+)$", path)
        if match:
            rows[match.group(1)] += 1
    return {
        path
        for path in found
        for match in [re.match(r"^element_join\[\d+\]\.(.+)$", path)]
        if match and rows[match.group(1)] > 1
    }


def _is_an_edge(path):
    """A member of a published **edge list** is a relation, not a claim.

    `UX-407` put `restructuring[].edges` into `analyze/v6`, and the
    sweep immediately flagged seven pairs of it against
    `batch_opportunities.serialized_pairs`:

    ```text
    restructuring[0].edges[0]  and batch_opportunities.serialized_pairs[3]
    restructuring[0].edges[13] and batch_opportunities.serialized_pairs[8]
    ...                                                    (7 in all)
    ```

    Both lists hold `[from, to]` pairs over one dependency graph, so
    every unread declared edge *is* a pair on a dependency chain and
    coincides with one by construction - the two lists answer different
    questions ("which declared edges did Plane 2 measure never-read"
    against "which pairs cannot be batched") about the same edges.

    This is the two-element floor `_clashes` already documents, met
    from the other side: a pair is the smallest set above it, and a
    graph publishes many. The exclusion is on the **member**, not on
    the list - `restructuring[0].elements` (8) is still swept against
    everything, which is where a real duplicate selection here would
    show.
    """
    return bool(re.search(r"(edges|_pairs)\[\d+\]$", path))


def _is_a_fan_in_measure(path):
    """`UX-829`: `elements.fan_in.<uid>.direct` is `direct_count`'s own
    population, one element at a time - a *measure* by construction,
    the list-typed sibling of `blast_radius`/`element_durations`'s
    scalar ones. The full-population exclusion above cannot catch it:
    no single element's `direct` list is the *whole* population, and
    `_per_element_measures`'s row-count cannot either, because most
    small fixtures cross the two-element floor on only one element -
    `lib-a.bst` against `bottleneck.high_fanout_elements` here, by
    coincidence, the same shape `_per_element_measures`'s own docstring
    already excuses twice.
    """
    # UX-1187: `dependents` is `dependent_count`'s population, the same construction.
    return bool(re.match(r"^elements\.fan_in\.[\w./-]+\.bst\.(direct|dependents)$", path))


def _is_a_two_hop_chain(path, members):
    """`UX-830`'s `bottleneck.serial_chains[].members` at length 2 is
    the same coincidence `_is_an_edge` already excuses, one field over:
    a two-element chain *is* a graph edge under another name, and it
    coincides with `restructuring[0].edges` by the same construction -
    `lib-a.bst -> lib-b.bst` is both an unread declared edge and the
    whole of a length-2 chain. A **longer** chain is not exempted: three
    or more elements is a real walk, and a duplicate of one there would
    be worth seeing.
    """
    return bool(re.search(r"serial_chains\[\d+\]\.members$", path)) and len(members) == 2


def _is_the_chain_on_the_axis(path):
    """`UX-4481`: `build_over_time.chain` says *when* each build of the critical path ran, a measure over
    `critical_path_detail`'s population and no second selection."""
    return path == "build_over_time.chain"


def _clashes(payload):
    """Every pair of published fields carrying one element selection.

    **Selections, not measures.** Written first over every element-keyed
    field, this immediately found `elements.blast_radius` and
    `elements.element_durations` carrying the same 11 elements - true,
    and not this item's defect. Those are two *measures* over the whole
    population ("the duration of each element", "the blast radius of
    each"), not two claims about which elements are interesting. Their
    shared membership is real repetition and it is `UX-289`'s subject.
    So the full population is excluded, deliberately and with the
    reason, rather than the guard being loosened until it passes.

    **Two elements, not one.** A one-element set matches any other
    one-element set, so the floor is where the signal starts. Measured
    on this fixture, which has a single leaf and a single serialization
    point:

    ```text
    v1 floor=1: 12 clashes      v1 floor=2: 2 clashes
    v2 floor=1:  5 clashes      v2 floor=2: 0 clashes
    ```

    Every one of the five that survive at floor 1 in `v2` is a
    coincidence - `leaf_analysis.leaves_detail` against
    `cache.target_closure.targets`, unrelated fields that both happen to
    name `all.bst`.

    The cost is stated rather than hidden: on *this* fixture the leaves
    duplication is one element and so below the floor. The sweep catches
    it on the 1,202-element run (135 elements, three ways), and
    `test_the_removed_fields_are_gone` names those fields directly so a
    re-add is caught here too.
    """
    everyone = frozenset((payload.get("elements") or {}).get("element_durations") or {})
    found = {
        name: members
        for name, members in sorted(_populations(payload).items())
        if len(members) >= 2 and members != everyone
    }
    # UX-329: and the per-element measures `element_join` publishes, for
    # the reason the full population is excluded above - see
    # `_per_element_measures`.
    measures = _per_element_measures(found)
    clashes = []
    for name, members in found.items():
        for other, others in found.items():
            if other >= name or members != others:
                continue
            if _is_narrative(name) or _is_narrative(other):
                continue
            name_is_edge = _is_an_edge(name) or _is_a_two_hop_chain(name, members)
            other_is_edge = _is_an_edge(other) or _is_a_two_hop_chain(other, members)
            if name_is_edge and other_is_edge:
                continue
            if name in measures or other in measures:
                continue
            if _is_a_fan_in_measure(name) or _is_a_fan_in_measure(other):
                continue
            if _is_the_chain_on_the_axis(name) or _is_the_chain_on_the_axis(other):
                continue
            clashes.append(f"`{name}` and `{other}` ({len(members)} elements)")
    return clashes


def _populations(node, path="", found=None):
    """Every `{path: element set}` the document publishes."""
    found = {} if found is None else found
    if isinstance(node, dict):
        keys = list(node)
        if keys and all(_is_uid(k) for k in keys):
            found[path] = frozenset(keys)
        for key, value in node.items():
            _populations(value, f"{path}.{key}" if path else key, found)
    elif isinstance(node, list):
        if node and all(_is_uid(v) for v in node):
            found[path] = frozenset(node)
        # a list of records that name an element each
        uids = [v.get("element_uid") for v in node if isinstance(v, dict) and _is_uid(v.get("element_uid"))]
        if uids and len(uids) == len(node):
            found[path] = frozenset(uids)
        for at, value in enumerate(node):
            _populations(value, f"{path}[{at}]", found)
    return found


@pytest.fixture(scope="module")
def payload():
    done = subprocess.run(
        [sys.executable, "-m", "bga.cli", "analyze", str(RUN), "--format", "json"],
        capture_output=True,
        text=True,
        cwd=REPO,
        timeout=180,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout)


class TestEachPopulationIsPublishedOnce:
    def test_no_two_selections_carry_the_same_element_set(self, payload):
        """The guard the contract did not have. Two fields naming the
        same *selection* are two answers to one question, and nothing
        says which one a reader should believe if they disagree."""
        assert _clashes(payload) == [], (
            "field(s) publishing the same selection twice - one is a copy, "
            "the other is the place it belongs:\n  " + "\n  ".join(_clashes(payload))
        )

    def test_the_check_would_see_a_planted_duplicate(self, payload):
        """The positive control. Both exclusions above - the full
        population and the narrative - subtract from what is compared,
        and a check that excludes everything passes for the wrong
        reason. So the removed field is put back and the check is asked
        about it: `signals.critical_path`, exactly the shape `UX-288`
        was filed for, in the half of the document the exclusions do not
        cover."""
        planted = json.loads(json.dumps(payload))
        planted["critical_path"] = [entry["element_uid"] for entry in planted["critical_path_detail"]]
        assert len(planted["critical_path"]) >= 2, "the run's path is too short for the plant to mean anything"
        assert any("critical_path`" in clash for clash in _clashes(planted)), _clashes(planted)

    def test_the_narrative_exclusion_is_bounded(self, payload):
        """`_is_narrative` excuses `findings[...]`, so this pins what it
        is excusing: findings that really do name elements. If the
        payload stopped publishing them the exclusion would still be
        there, silently covering nothing, and the docstring explaining
        it would be describing a document that no longer exists."""
        named = [name for name in _populations(payload) if _is_narrative(name)]
        assert named, "no finding names any element - the exclusion is dead"
        assert any(name.endswith(".elements") for name in named), named

    def test_the_chain_on_the_axis_is_the_critical_path(self, payload):
        """`UX-4481`: the exclusion holds only while the chain is a subset of the path and says when."""
        chain = payload["build_over_time"]["chain"]
        path = {row["element_uid"] for row in payload["critical_path_detail"]}
        assert len(chain) >= 2 and {row["element_uid"] for row in chain} <= path, chain
        assert all("start_offset_us" in row for row in chain), chain

    def test_the_per_element_exclusion_is_bounded(self, payload):
        """`UX-329`'s exclusion is derived, so this pins that it derives
        something - and that it does not cover `element_join` whole."""
        found = {name: members for name, members in _populations(payload).items() if len(members) >= 2}
        measures = _per_element_measures(found)
        assert measures, (
            "nothing under element_join is a per-element measure any more, "
            "so the exclusion covers nothing and its docstring describes a "
            "payload that no longer exists"
        )
        under_join = {n for n in found if n.startswith("element_join[")}
        assert measures < under_join or not (under_join - measures), (
            "the exclusion is not a subset of what element_join publishes"
        )

    def test_a_duplicate_on_one_element_row_is_still_caught(self, payload):
        """The positive control for `UX-329`'s exclusion. It excuses a
        key **every** row answers; a selection copied onto one row is
        exactly what `UX-288` is about and must still fail."""
        planted = json.loads(json.dumps(payload))
        path = planted["critical_path_detail"]
        assert len(path) >= 2, "the run's path is too short to plant with"
        planted["element_join"][0]["copied_critical_path"] = [entry["element_uid"] for entry in path]
        planted["critical_path"] = [entry["element_uid"] for entry in path]
        assert any("copied_critical_path" in clash for clash in _clashes(planted)), _clashes(planted)

    def test_the_exclusion_is_not_a_hole(self, payload):
        """The full population is excluded in `_clashes`, so this
        asserts it is genuinely the full population and not an empty set
        that would silently excuse everything."""
        everyone = frozenset((payload.get("elements") or {}).get("element_durations") or {})
        assert len(everyone) >= 4, f"the run has {len(everyone)} elements, too few for the exclusion to mean anything"

    def test_the_removed_fields_are_gone(self, payload):
        """Named, so re-adding one is a decision rather than a slip."""
        # `UX-344` lifted the two namespaces; the fields `UX-288`
        # removed are named where they live now.
        assert "critical_path" not in payload
        assert "leaves" not in (payload.get("leaf_analysis") or {})
        deferrability = payload.get("deferrability") or {}
        assert "deferrable_leaves" not in deferrability
        assert "non_deferrable_leaves" not in deferrability
        assert "choke_point_impact" not in (payload.get("bottleneck") or {})

    def test_the_version_moved_with_them(self, payload):
        """`architecture.md`'s rule: a removal bumps the version. This is
        the first time it has been exercised."""
        assert payload["schema"] == "analyze/v7", payload["schema"]


class TestWhatReplacedThem:
    def test_the_path_is_still_reachable_in_order(self, payload):
        from bga import schemas

        path = schemas.critical_path_uids(payload)
        assert path, "the critical path is unreachable"
        assert path == [e["element_uid"] for e in payload["critical_path_detail"]]

    def test_a_v1_document_is_still_readable(self):
        """`bga` reads its own past output (`UX-249`) and `bga compare`
        reads two runs at once, so a v2 reader that could not read a v1
        path would break the loop this tool exists for."""
        from bga import schemas

        v1 = {"critical_path": ["a.bst", "b.bst"]}
        assert schemas.critical_path_uids(v1) == ["a.bst", "b.bst"]

    def test_the_choke_points_keep_their_rank_and_their_value(self, payload):
        """`choke_points` was ranked and `choke_point_impact` valued the
        same nine elements. One list of records carries both, so neither
        the order the report prints nor the number the page shows had to
        be given up to publish the membership once."""
        from bga import schemas

        points = payload["bottleneck"]["choke_points"]
        assert points, "no choke points on this run"
        counts = [entry["downstream_count"] for entry in points]
        assert counts == sorted(counts, reverse=True), counts
        assert schemas.choke_point_uids(payload["bottleneck"]) == [entry["element_uid"] for entry in points]

    def test_a_v1_bottleneck_is_still_readable(self):
        """Same reason as the critical path above: a v1 document names
        its choke points as bare uids, and a v2 reader still understands
        them."""
        from bga import schemas

        assert schemas.choke_point_uids({"choke_points": ["a.bst", "b.bst"]}) == ["a.bst", "b.bst"]

    def test_each_leaf_carries_its_risk(self, payload):
        """The information the split used to carry, now on the record."""
        detail = (payload.get("leaf_analysis") or {}).get("leaves_detail") or {}
        assert detail, "no leaves on this run"
        assert all("deferral_risk" in leaf for leaf in detail.values())

    def test_the_risk_does_not_depend_on_which_sections_ran(self):
        """The defect `test_section_stage_gating` caught while this was
        being built: the risk was joined from the structural stage, so
        `--section diagnostics` published `None` where a full run
        published `medium` - a different answer for the same run. The
        rule reads only the task's kind and duration, so both stages
        apply it without either depending on the other."""
        from bga.structural.models import deferral_risk_for

        assert deferral_risk_for("BUILD", 500_000) == "medium"
        assert deferral_risk_for("BUILD", 2_000_000) == "high"
        assert deferral_risk_for("TEST", 9_000_000) == "low"
        assert deferral_risk_for("BUILD", None) is None


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
