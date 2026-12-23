"""UX-1253: the run's verdicts are checked against each other, and a
contradiction is published as a violation naming both sides.

Styleguide §1c."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from bga.consistency import PAIRS, READER_NAMES, VIOLATION_TYPE, disagreements, verdict_violations
from bga.findings import compute_headline
from tests.browser import NO_BROWSER, Browser, find_chrome
from tests.fixtures import topologies

REPO = Path(__file__).resolve().parents[2]
S = 1_000_000

#: Every verdict agreeing: the shape of a capacity-bound run read consistently.
AGREEING = {
    'diagnosis': 'chain_bound',
    'lb_us': 100,
    't_infinity_us': 100,
    'lb_share_of_wall': 0.99,
    'binding_constraint': 'graph',
    'potential_oversubscription': False,
    'capacity_checks_ran': True,
    'capacity_oversubscribed': False,
    'capacity_undersubscribed': False,
    'builders_change': 0,
}

#: A capacity verdict that agrees with a capacity-bound diagnosis.
OVER = {'capacity_oversubscribed': True}

#: One contradiction per pair.
DISAGREEING = {
    'diagnosis_vs_floors': {'diagnosis': 'scheduler_bound', 'lb_us': 2_817_875_000, 't_infinity_us': 277_500_000},
    'oversubscription_vs_capacity_verdict': {'potential_oversubscription': True},
    'capacity_bound_vs_recommendation': {'diagnosis': 'capacity_bound', **OVER},
    'capacity_bound_vs_capacity_verdict': {'diagnosis': 'capacity_bound', 'builders_change': 2},
}

#: The same sides read consistently: each pair's silent case.
SILENT = {
    'capacity_bound_beside_lb_at_the_wall': {
        'diagnosis': 'capacity_bound',
        'lb_us': 2_817_875_000,
        't_infinity_us': 277_500_000,
        'builders_change': 2,
        **OVER,
    },
    'capacity_bound_beside_a_host_cap_keep': {
        'diagnosis': 'capacity_bound',
        'binding_constraint': 'host_cores',
        **OVER,
    },
    # UX-1268: undersubscribed is UX-1259's host-core call, not this pair's.
    # UX-2846: the cores or the memory cap the builders, and capacity matched demand.
    'capacity_bound_on_the_cores': {'diagnosis': 'capacity_bound', 'binding_constraint': 'CPU'},
    'capacity_bound_on_the_memory': {'diagnosis': 'capacity_bound', 'binding_constraint': 'memory'},
    'capacity_bound_beside_an_undersubscribed_verdict': {
        'diagnosis': 'capacity_bound',
        'builders_change': 2,
        'capacity_undersubscribed': True,
    },
    'capacity_bound_beside_unran_checks': {
        'diagnosis': 'capacity_bound',
        'builders_change': 2,
        'capacity_checks_ran': False,
    },
}


@pytest.mark.parametrize('case', sorted(SILENT))
def test_agreeing_sides_report_nothing(case):
    assert disagreements({**AGREEING, **SILENT[case]}) == []


def test_every_pair_has_a_disagreeing_case():
    assert {row.pair for row in PAIRS} == set(DISAGREEING)


def test_agreeing_verdicts_report_nothing():
    assert disagreements(AGREEING) == []


@pytest.mark.parametrize('pair', sorted(DISAGREEING))
def test_one_disagreement_is_one_violation_naming_both_sides(pair):
    found = disagreements({**AGREEING, **DISAGREEING[pair]})
    assert [v['pair'] for v in found] == [pair], found
    (violation,) = found
    assert violation['type'] == VIOLATION_TYPE
    row = next(r for r in PAIRS if r.pair == pair)
    assert violation['left']['verdict'] == row.left and violation['right']['verdict'] == row.right
    assert READER_NAMES[row.left] in violation['detail'] and READER_NAMES[row.right] in violation['detail']


@pytest.mark.parametrize(
    'args',
    [
        ['tests/fixtures/golden/mixed_task_kinds'],
        ['tests/fixtures/macro_micro/run', '--plane2', 'tests/fixtures/macro_micro/plane2.json'],
    ],
    ids=['golden', 'macro_micro'],
)
def test_the_committed_fixtures_report_none(args):
    out = subprocess.run(
        [sys.executable, '-m', 'bga.cli', 'analyze', *args, '--format', 'json'],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    )
    published = json.loads(out.stdout)['violations']
    assert [v for v in published if v.get('type') == VIOLATION_TYPE] == []


def test_the_json_and_text_reports_publish_a_disagreement():
    from bga.analyzer import BuildEfficiencyAnalyzer
    from bga.report.json import build_document
    from bga.report.text import format_text

    golden = REPO / 'tests/fixtures/golden/mixed_task_kinds'
    analyzer = BuildEfficiencyAnalyzer()
    analyzer.load(golden)
    result = analyzer.analyze(golden)
    before = list(result.violations)
    result.utilisation = {**result.utilisation, 'potential_oversubscription': True}
    result.capacity_verdict = {**result.capacity_verdict, 'checks_ran': True, 'oversubscribed': False}
    published = [v['pair'] for v in build_document(result)['violations'] if v.get('type') == VIOLATION_TYPE]
    assert published == ['oversubscription_vs_capacity_verdict']
    assert result.violations == before
    assert 'verdicts disagree: What the machine cost: oversubscribed' in format_text(result)


def _full_slots_with_fetches(tmp_path):
    """Two builders full for 40 s while two sources download beside the first builds."""
    uids = [f"built{i}.bst" for i in range(4)]
    spans = [topologies._span(uid, i // 2 * 20 * S, 20 * S) for i, uid in enumerate(uids)]
    spans += [topologies._span(uid, 0, 10 * S, "FETCH", "FETCH", resources=("DOWNLOAD",)) for uid in uids[2:]]
    topology = topologies._build(
        [topologies._element(uid, requested_target=True) for uid in uids], [], spans, 40 * S, max_jobs=2
    )
    return topologies.build_analyzer(tmp_path, topology).analyze()


def test_a_full_run_with_fetches_beside_its_builds_reports_none(tmp_path):
    result = _full_slots_with_fetches(tmp_path)
    headline = compute_headline(result)
    assert headline['diagnosis'] == 'capacity_bound'
    result.capacity_verdict = {'checks_ran': True, 'oversubscribed': False, 'undersubscribed': False}
    assert result.utilisation['max_observed_concurrency'] == 2, 'a fetch counted as a CPU task'
    assert verdict_violations(result, headline) == []
    result.capacity_recommendation = {'binding_constraint': 'graph', 'builders_change': 0}
    assert [v['pair'] for v in verdict_violations(result, headline)] == ['capacity_bound_vs_recommendation']


#: The 2,402-element two-plane page: capacity-bound, its builders capped by the host's cores (`UX-1268`, `UX-2846`).
PAGE_SHAPE = ('--layers', '40', '--width', '60', '--workload', 'binaries')
_VIOLATIONS_TEXT = "document.getElementById('violations')?.textContent ?? ''"


def test_a_page_capped_by_its_cores_names_no_disagreement():
    sys.path.insert(0, str(REPO))
    from tests import pages

    chrome = find_chrome()
    if chrome is None:
        pytest.skip(NO_BROWSER)
    with Browser(chrome) as opened:
        text = opened.measure(
            pages.two_plane_uri(PAGE_SHAPE, runs=2),
            f'[{_VIOLATIONS_TEXT}, document.getElementById("capacity_recommendation").textContent]',
        )
    assert "the host's 4 cores cap it" in text[1], text
    assert 'verdict_disagreement' not in text[0], text
