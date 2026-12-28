"""UX-2843: declared-against-used reads `build-depends:` as well as `depends:`, and never `runtime-depends:`."""

import pytest

from tools import bst_native_build_tracer as tracer

FORMS = {
    "depends:\n- dep.bst\n": ["dep.bst"],
    "build-depends:\n- dep.bst\n": ["dep.bst"],
    "runtime-depends:\n- dep.bst\n": [],
    "depends:\n- filename: dep.bst\n  type: runtime\nbuild-depends:\n- dep.bst\n": ["dep.bst"],
    "depends:\n- dep.bst\nbuild-depends:\n- dep.bst\n- filename: b.bst\n": ["dep.bst", "b.bst"],
    "build-depends:\n- filename: [a.bst, b.bst]\n  junction: j.bst\n": ["j.bst:a.bst", "j.bst:b.bst"],
    "build-depends:\n  (>):\n  - dep.bst\n": [],
}


@pytest.mark.parametrize(("body", "expected"), FORMS.items())
def test_each_key_is_read_as_buildstream_reads_it(body, expected, tmp_path):
    (tmp_path / "project.conf").write_text("name: x\nmin-version: 2.0\nelement-path: elements\n")
    (tmp_path / "elements").mkdir()
    (tmp_path / "elements/e.bst").write_text("kind: manual\n" + body)
    assert tracer.read_declared_build_deps(str(tmp_path), ["e.bst"]) == {"e.bst": expected}


def test_every_declared_edge_of_a_covered_element_lands_in_a_bucket():
    declared = {"e.bst": ["read.bst", "unread.bst", "stack.bst", "unknown.bst"]}
    contents = {
        "read.bst": {f"/usr/include/r{n}.h" for n in range(9)},
        "unread.bst": {f"/usr/include/u{n}.h" for n in range(9)},
        "stack.bst": {"/usr/one"},
        "unknown.bst": None,
    }
    opens = {"e.bst": {"paths": {"/usr/include/r1.h"}, "dropped": 0, "processes": 1}}
    found = tracer.compute_declared_vs_used(opens, declared, contents)
    rows = [found[k] for k in ("used", "unused_candidates", "aggregating_dependencies", "skipped")]
    assert [[r["dependency"] for r in row] for row in rows] == [
        ["read.bst"],
        ["unread.bst"],
        ["stack.bst"],
        ["unknown.bst"],
    ]
    assert "include or an option" in found["note"]
