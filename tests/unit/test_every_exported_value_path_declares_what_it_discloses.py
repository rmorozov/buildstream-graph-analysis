"""UX-1060: every value path a fixture's bundle member holds has a class.

Walks every member of every fixture under `tests/fixtures/` against
`bga.disclosure`'s policy for its contract; an unnamed path, a class B
value off an allowlist with no fallback, or a contract with no policy
is a red naming it. A fixture predates the keys added after it, so the
same holds over documents today's producers write (UX-2592, UX-2230).
"""

import ast
import json
import pathlib
import re

import pytest

from bga import disclosure, producer, schemas
from tests.unit import _current_capture as current
from tools import bst_native_build_tracer as tracer
from tools.bst_log_to_chrome_trace import WrapperTraceConverter
from tools.jobserver import audit, controller, ledger, shim_policy
from tools.native_trace import bwrap_shim, pool_escapes

REPO = pathlib.Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "fixtures"
MEMBERS = disclosure.layout_members()
_BY_NAME = {pathlib.PurePosixPath(m).name: m for m in MEMBERS}


def _documents(path: pathlib.Path) -> list:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return [json.loads(text)]


def _fixture_members() -> list:
    found = []
    for path in sorted(FIXTURES.rglob("*")):
        member = _BY_NAME.get(path.name)
        if (
            path.is_file()
            and member
            and member not in disclosure.LINE_MEMBERS
            and disclosure.TREATMENTS.get(member) == disclosure.TRANSFORM
        ):
            found.append((path.relative_to(REPO).as_posix(), member))
    return found


FIXTURE_MEMBERS = _fixture_members()


def test_the_fixtures_hold_every_contracted_transform_member():
    held = {member for _path, member in FIXTURE_MEMBERS}
    assert held >= {
        "run/graph.json",
        "run/trace.json",
        "run/run-context.json",
        "run/sources.json",
        "plane2.json",
        "host-samples.jsonl",
    }, held


@pytest.mark.parametrize("relative,member", FIXTURE_MEMBERS, ids=[p for p, _m in FIXTURE_MEMBERS])
def test_every_path_a_fixture_member_holds_is_named(relative, member):
    gaps = disclosure.gaps(member, MEMBERS[member], _documents(REPO / relative))
    assert not gaps, f"{relative} ({MEMBERS[member]}):\n" + "\n".join(map(str, gaps))


def test_every_layout_member_states_its_treatment():
    assert set(disclosure.TREATMENTS) == set(MEMBERS)
    unpoliced = [
        m
        for m, t in disclosure.TREATMENTS.items()
        if t == disclosure.TRANSFORM
        and m not in disclosure.LINE_MEMBERS
        and disclosure.policy_key(m, MEMBERS[m]) not in disclosure.POLICIES
    ]
    assert not unpoliced


def test_every_class_names_one_of_the_eight_or_a_vocabulary():
    for policy in disclosure.POLICIES.values():
        for pattern, klass in policy.items():
            keys = [s[1:-1] for s in disclosure._parse(pattern) if s.startswith("{")]
            for named in [klass, *keys]:
                assert (named in disclosure.CLASSES and named != "B") or (
                    named.startswith("B:") and named[2:] in disclosure.VOCABULARIES
                ), (pattern, named)


def _run_context() -> dict:
    return _documents(FIXTURES / "host_cpu" / "run" / "run-context.json")[0]


def test_an_added_key_is_named_by_its_path():
    document = _run_context()
    document["host_manifest"]["codename"] = "falcon"
    gaps = disclosure.gaps("run/run-context.json", "run-context/v9", [document])
    assert [g.path for g in gaps] == ["host_manifest.codename"]


@pytest.mark.parametrize(
    ("member", "contract"), [("run/run-context.json", "run-context/v9"), ("tail.json", schemas.TAIL)]
)
def test_the_stamp_written_today_has_no_gap(member, contract):
    """UX-3043: a word the stamp gained made every export of a new capture refuse, seen only by a real build."""
    assert disclosure.gaps(member, contract, [{"producer": producer.stamp()}]) == []


def test_a_class_b_value_off_its_allowlist_without_fallback_is_named():
    document = _documents(FIXTURES / "host_cpu" / "run" / "graph.json")[0]
    document["dependencies"][0]["dependency_type"] = "acme_private_type"
    gaps = disclosure.gaps("run/graph.json", "graph/v9", [document])
    assert ["acme_private_type" in g.reason for g in gaps] == [True]


@pytest.mark.parametrize(
    ("phase", "gaps"),
    [
        ("Checking sources", 0),
        ("Loading artifacts", 0),
        ("Querying remotes for cached status", 0),
        ("Terminating buildbox-casd", 0),
        ("Removing workspace directory /home/someone/checkout", 1),
    ],
)
def test_a_phase_buildstream_times_is_no_gap_and_one_with_a_path_is(phase, gaps):
    """Read from the log as a capture reads it, so the name is the converter's (`UX-3085`)."""
    converter = WrapperTraceConverter()
    for ts, status in ((1_000_000, "START"), (3_000_000, "SUCCESS")):
        converter._handle_main_activity(ts, status, phase)
    run = {**_run_context(), "pipeline_overhead": converter.pipeline_overhead}
    assert [entry["phase"] for entry in run["pipeline_overhead"]] == [phase]
    assert len(disclosure.gaps("run/run-context.json", "run-context/v9", [run])) == gaps


def test_a_class_b_value_with_a_fallback_is_not_refused():
    document = _run_context()
    document["host_manifest"]["toolchain"]["acme-cc"] = "acme-cc 9.1"
    assert not disclosure.gaps("run/run-context.json", "run-context/v9", [document])


@pytest.mark.parametrize(
    "vocab,value,admitted",
    [
        ("toolchain", "cc (Ubuntu 13.3.0-6ubuntu2~24.04.1) 13.3.0", True),
        ("toolchain", "bubblewrap 0.9.0", True),
        ("toolchain", "2.7.0", True),
        ("toolchain", "acme-cc 9.1", False),
        ("tool", "bwrap", True),
        ("tool", "acme-cc", False),
        ("binary", "cc1plus", True),
        ("binary", "acme-gen", False),
    ],
)
def test_a_fallback_vocabulary_keeps_public_values_and_only_those(vocab, value, admitted):
    assert disclosure.VOCABULARIES[vocab].admits(value) is admitted


def test_an_unknown_contract_version_reports_the_whole_member():
    gaps = disclosure.gaps("run/run-context.json", "run-context/v10", [_run_context()])
    assert [g.path for g in gaps] == [""]


def test_a_jobserver_capture_written_today_has_no_gap(tmp_path):
    """UX-2230: `report_block` over a real ledger, the tracer's keys beside it, every escape row's shape."""
    block = current.jobserver_block(tmp_path)
    reasons = {row["reason"] for rows in block["jobserver_escapes"].values() for row in rows}
    assert reasons >= {pool_escapes.OWN_POOL, pool_escapes.SANDBOX}, reasons
    for contract in ("plane2/v3", "plane2/v4"):
        assert disclosure.gaps("plane2.json", contract, [block]) == []
    off = dict.fromkeys(block) | {"jobserver_decisions": []}
    assert disclosure.gaps("plane2.json", "plane2/v4", [off]) == []


@pytest.mark.parametrize("why", ["another pass", "reductions", "durations", "peaks", "waits"])
def test_a_ledger_not_read_whole_has_no_gap_and_keeps_its_reason(why):
    unread = {
        **ledger._unread_reductions(why),
        "jobserver_holds": ledger._unread_holds(why),
        "jobserver_waits": ledger._unread_waits(why),
    }
    assert disclosure.gaps("plane2.json", "plane2/v4", [unread]) == []
    assert disclosure.VOCABULARIES["jobserver_word"].admits(why)


def test_the_other_documents_written_today_have_no_gap(tmp_path):
    graph = {"cache_fingerprint": current.fingerprint()}
    assert disclosure.gaps("run/graph.json", "graph/v9", [graph]) == []
    samples = current.host_samples(tmp_path)
    assert any("affine_cores" in row for row in samples), samples
    assert disclosure.gaps("host-samples.jsonl", "host-samples/v1", samples) == []
    series = current.cpu_series()
    assert series
    report = {"cpu_time": {"per_element_series": series}, "redundant_operations": [{"element_count": 2}]}
    assert disclosure.gaps("plane2.json", "plane2/v4", [report]) == []


@pytest.mark.parametrize("key", ["jobserver_falcon", "jobserver_pool", "jobserver_holds", "jobserver_decisions"])
def test_a_key_a_producer_gains_is_a_gap_by_its_path(key, tmp_path):
    block = current.jobserver_block(tmp_path)
    if key in block:
        inner = block[key][0] if isinstance(block[key], list) else block[key]
        inner["falcon"] = 1
        key += "[].falcon" if isinstance(block[key], list) else ".falcon"
    else:
        block[key] = 1
    assert [g.path for g in disclosure.gaps("plane2.json", "plane2/v4", [block])] == [key]


def _policies(monkeypatch) -> set:
    """Every policy `kind_job_env` names, over each kind, promise and ninja probe."""
    monkeypatch.setenv("BST_TRACE_JOBSERVER_ENV", "FALCON=-j")
    monkeypatch.setattr(shim_policy, "_project_max_jobs_env", lambda: 4)
    client, plain = {"available": True, "jobserver_client": True}, {"available": True}
    return {
        shim_policy.kind_job_env(kind, "auth", probe, wrappers, promise)[2]
        for kind in ("make", "cargo", "cmake", "falcon")
        for promise in (None, "MAKEFLAGS", "MAXJOBS", "DECLARED", "JOBS")
        for probe, wrappers in ((None, None), (client, None), (plain, "/w"), (plain, None))
    }


def test_the_words_the_jobserver_writes_are_on_its_vocabulary(monkeypatch, tmp_path):
    """A word off the list still exports, as a pseudonym nobody can read."""
    causes, _final = audit._refills_by_cause("/nonexistent")
    policies = _policies(monkeypatch)
    assert len(policies) >= 10, policies
    injected = ["--setenv", "BGA_TOKEN", "x", "--setenv", "BST_TRACE_JOBSERVER_POOL", "x"]
    gates = {bwrap_shim.gate_reason(words, str(tmp_path)) for words in ([], injected)}
    words = {*controller.CONTROLLER_CAUSES, *causes, *policies, *gates, *shim_policy._AUTH_OVERRIDE_STYLES}
    words |= {pool_escapes.OWN_POOL, pool_escapes.NO_CLIENT, pool_escapes.SANDBOX, *pool_escapes.FRAMED}
    words |= {shim_policy.JOBSERVER_PINNED, shim_policy.JOBSERVER_JOINED, shim_policy.JOBSERVER_CAPPED_PENDING}
    vocab = disclosure.VOCABULARIES["jobserver_word"]
    assert sorted(word for word in words if not vocab.admits(word)) == []
    tools = {*tracer.JOBSERVER_WRAPPED_TOOLS, ledger.SCHEDULER_TOOL}
    assert sorted(tool for tool in tools if not disclosure.VOCABULARIES["jobserver_tool"].admits(tool)) == []


@pytest.mark.parametrize(
    "vocab,value,admitted",
    [
        ("jobserver_version", "GNU Make 4.4.1", True),
        ("jobserver_version", "GNU gold (GNU Binutils for Ubuntu 2.42) 1.16", True),
        ("jobserver_version", "Ubuntu LLD 18.1.3 (compatible with GNU linkers)", True),
        ("jobserver_version", "mold 2.30.0 (compatible with GNU ld)", True),
        ("jobserver_version", "1.11.1", True),
        ("jobserver_version", "GNU Make 4.4.1-falcon", False),
        ("jobserver_version", "mold 2.30.0 (deadbeef; compatible with GNU ld)", False),
        ("jobserver_width", 8, True),
        ("jobserver_width", "unlimited", True),
        ("jobserver_width", True, False),
        ("jobserver_width", "falcon", False),
        ("jobserver_word_auth", "3,4", True),
        ("jobserver_word_auth", "fifo:/tmp/falcon/pool", False),
    ],
)
def test_a_jobserver_value_travels_only_when_it_is_public(vocab, value, admitted):
    assert disclosure.VOCABULARIES[vocab].admits(value) is admitted


@pytest.mark.parametrize("pair", [[5], [5, 1, "falcon"], []])
def test_a_pair_of_another_length_is_a_gap(pair):
    """`[0]` and `[1]` name the whole array: a third place would travel unnamed."""
    gaps = disclosure.gaps("plane2.json", "plane2/v4", [{"jobserver_pool_series": [[5, 1], pair]}])
    assert [g.path for g in gaps] == ["jobserver_pool_series[]"]


def test_the_jobservers_free_text_and_host_ties_are_dropped():
    """UX-2230: words, paths and ids no analysis reads."""
    policy = disclosure.POLICIES["plane2/v4"]
    dropped = (
        "pool.decisions.rule",
        "pool.conservation.unknown",
        "pool.broker.plan",
        "decisions[].nonce",
        "decisions[].start",
    )
    assert {policy[f"jobserver_{path}"] for path in dropped} == {"F"}


def test_a_private_plugin_kind_is_no_gap():
    """UX-2712: the export pseudonymizes it (`test_a_jobserver_capture_exports_anonymized.py`)."""
    document = _documents(FIXTURES / "host_cpu" / "run" / "graph.json")[0]
    document["elements"][0]["element_kind"] = "acme_private_kind"
    assert disclosure.gaps("run/graph.json", "graph/v9", [document]) == []
    assert disclosure.VOCABULARIES["source_kind"].fallback == "b-"


def test_every_key_the_tracer_sets_on_its_report_is_named():
    """UX-2592: read from the source, since only a real build runs the whole assembly."""
    source = (REPO / "tools" / "bst_native_build_tracer.py").read_text(encoding="utf-8")
    targets = [t for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Assign) for t in n.targets]
    targets = [e for t in targets for e in (t.elts if isinstance(t, ast.Tuple) else [t])]
    keys = {
        t.slice.value
        for t in targets
        if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "report"
        if isinstance(t.slice, ast.Constant)
    }
    assert {"cache_key_set", "bst_patch_version", "jobserver_escapes"} <= keys
    named = {re.split(r"[.\[]", pattern)[0] for pattern in disclosure.POLICIES["plane2/v4"]}
    assert not keys - named


def _measured(node: dict, path: str = ""):
    """Each class C leaf of a compiled policy, and its path."""
    for step, child in node.items():
        if step != ".":
            yield from _measured(child, f"{path}.{step}")
        elif child == "C":
            yield path, node


@pytest.mark.parametrize("policy", sorted(disclosure.POLICIES))
def test_words_at_a_measured_path_are_a_gap(policy):
    """UX-2715: a producer that starts to write text beside a count would send it verbatim."""
    for path, node in _measured(disclosure.compile_policy(disclosure.POLICIES[policy])):
        for words in ("no such device: /srv/falcon", "12", ""):
            assert len(list(disclosure.walk(node, words, path))) == 1, (path, words)
        for measure in (12, 0.5, False, None):
            assert list(disclosure.walk(node, measure, path)) == [], (path, measure)


def test_the_policies_hold_measured_paths():
    assert sum(len(list(_measured(disclosure.compile_policy(p)))) for p in disclosure.POLICIES.values()) > 300


@pytest.mark.parametrize(
    "vocab,value,admitted",
    [
        ("invocation", "4121", True),
        ("invocation", "None", True),
        ("invocation", "falcon", False),
        ("cache_size", "50%", True),
        ("cache_size", "50G", True),
        ("cache_size", "1.5T", True),
        ("cache_size", "infinity", True),
        ("cache_size", 5 * 10**9, True),
        ("cache_size", "50G on /srv/falcon", False),
    ],
)
def test_the_words_two_measured_paths_did_hold(vocab, value, admitted):
    assert disclosure.VOCABULARIES[vocab].admits(value) is admitted
