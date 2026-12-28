"""UX-1813: a compile recc's metrics say ran in casd's execution pool is flagged; a hit's tree reads the same and is not.

holds: from the `recc` block per element (UX-1808's shape), `execute_remote` is the count; `m_only - hits` is printed
beside it; no metrics reads a bound that names `metrics_reason`, never a count; no recc block, no finding. UX-3392: an element
whose compiles were lent to a farm is told where they ran, and is given no advice.
"""

from types import SimpleNamespace

import pytest

from bga.findings import FINDING_READERS, _plane2_findings


def _block(m_only, *, hits=0, misses=0, local=0, remote=0, reason=None, metrics=True):
    return {
        'invocations': m_only + local,
        'deps_runs': m_only + local,
        'compile_runs': local,
        'm_only': m_only,
        'metrics': (
            {
                'hits': hits,
                'misses': misses,
                'execute_local': local,
                'execute_remote': remote,
                'compiler_deps_ms': 10,
                'unparsed_lines': 0,
            }
            if metrics
            else None
        ),
        'metrics_reason': reason,
    }


def _found(recc, **report):
    out = _plane2_findings(SimpleNamespace(plane2_report={'recc': recc, **report}))
    return [f for f in out if f['id'] == 'recc-compiled-elsewhere']


def test_a_m_only_run_the_metrics_call_a_hit_reads_none_escaped():
    assert _found({'a.bst': _block(1, hits=1)}) == []


def test_a_m_only_miss_with_execute_remote_reads_one_and_prints_the_cross_check():
    (finding,) = _found({'a.bst': _block(1, misses=1, remote=1)})
    assert finding['evidence']['escaped'] == 1
    assert finding['evidence']['counted']['a.bst'] == {'execute_remote': 1, 'm_only_not_hits': 1}
    assert '1 compile ran in casd' in finding['detail'][0] and 'not hits: 1' in finding['detail'][0]
    assert finding['severity'] == 'medium' and finding['elements'] == ['a.bst']


def test_a_torn_block_with_misses_but_no_execute_remote_reads_none():
    assert _found({'a.bst': _block(2, misses=2, remote=0)}) == []


def test_empty_metrics_still_count_rather_than_bound():
    block = _block(1)
    block['metrics'] = {}
    assert _found({'a.bst': block}) == []


def test_a_local_miss_reads_none():
    assert _found({'a.bst': _block(0, misses=1, local=1)}) == []


def test_with_metrics_off_the_bound_is_printed_and_no_count():
    (finding,) = _found({'a.bst': _block(4, metrics=False, reason='off')})
    assert finding['severity'] == 'info'
    assert finding['evidence']['escaped'] is None and finding['evidence']['counted'] == {}
    assert finding['evidence']['bounded'] == {'a.bst': {'up_to': 4, 'metrics_reason': 'off'}}
    assert 'up to 4 compiles, hit or escaped' in finding['detail'][0]
    assert 'RECC_ENABLE_METRICS' in finding['detail'][0]


def test_the_bound_names_the_reason_the_metrics_are_missing():
    said = {}
    for reason in ('off', 'stderr', 'udp', 'unattributed'):
        (finding,) = _found({'a.bst': _block(2, metrics=False, reason=reason)})
        said[reason] = finding['detail'][0]
    assert len(set(said.values())) == 4, said
    assert 'RECC_ENABLE_METRICS' in said['off'] and 'RECC_ENABLE_METRICS' not in said['stderr']
    assert 'RECC_METRICS_FILE' in said['stderr'] and 'UDP' in said['udp'] and 'attributed' in said['unattributed']


def test_metrics_off_and_no_m_only_run_is_no_finding():
    assert _found({'a.bst': _block(0, metrics=False, reason='off')}) == []


def test_recc_absent_is_no_finding():
    assert _found({}) == []
    assert _plane2_findings(SimpleNamespace(plane2_report={'binaries': []})) == []


def test_an_element_with_local_and_remote_misses_counts_only_the_remote():
    (finding,) = _found({'a.bst': _block(3, hits=1, misses=4, local=2, remote=2)})
    assert finding['evidence']['counted']['a.bst'] == {'execute_remote': 2, 'm_only_not_hits': 2}
    assert finding['evidence']['escaped'] == 2


def test_counted_and_bounded_elements_share_one_finding_and_the_count_leads():
    (finding,) = _found(
        {
            'a.bst': _block(1, misses=1, remote=1),
            'b.bst': _block(5, metrics=False, reason='udp'),
            'c.bst': _block(1, hits=1),
        }
    )
    assert finding['severity'] == 'medium' and finding['elements'] == ['a.bst', 'b.bst']
    assert finding['evidence']['escaped'] == 1, 'the bound must not be added into the count'


# UX-3392: under --jobserver-farm the compiles are away on purpose

WHOLE = {'element': 'arm.bst', 'why': 'aarch64 is not a compatible ISA'}


def _farm(lent=3, lent_nothing=(), whole=(), **more):
    farm = {'lent': lent, 'lent_nothing': lent_nothing, 'whole': whole, **more}
    return {'jobserver_pool': {'mode': 'auto', 'farm': farm}}


def test_without_a_farm_the_finding_is_the_one_it_was():
    counted = _found({'a.bst': _block(2, misses=2, remote=2)})
    bounded = _found({'a.bst': _block(2, metrics=False, reason='off')})
    assert counted == [
        {
            'id': 'recc-compiled-elsewhere',
            'severity': 'medium',
            'title': "2 compiles in 1 element ran in buildbox-casd's execution pool, outside the sandbox Plane 2 hooks",
            'detail': [
                "    a.bst: 2 compiles ran in casd's execution pool (recc's execute_remote); -M-only runs that were not hits: 2"
            ],
            'elements': ['a.bst'],
            'evidence': {
                'escaped': 2,
                'counted': {'a.bst': {'execute_remote': 2, 'm_only_not_hits': 2}},
                'bounded': {},
            },
            'step': {
                'text': 'Set RECC_CACHE_ONLY and RECC_CACHE_UPLOAD_LOCAL_BUILD so recc compiles in the sandbox, '
                'where Plane 2 reads it.'
            },
        }
    ]
    assert bounded == [
        {
            'id': 'recc-compiled-elsewhere',
            'severity': 'info',
            'title': "1 element may have compiled in buildbox-casd's execution pool: up to 2 compiles, hit or escaped",
            'detail': ['    a.bst: up to 2 compiles, hit or escaped (no count: RECC_ENABLE_METRICS is unset: set it)'],
            'elements': ['a.bst'],
            'evidence': {
                'escaped': None,
                'counted': {},
                'bounded': {'a.bst': {'up_to': 2, 'metrics_reason': 'off'}},
            },
            'step': {'text': "Read recc's metrics: the process tree shows a hit and an escaped compile alike."},
        }
    ]


def test_a_lent_compile_ran_on_the_farm_and_there_is_no_advice():
    (finding,) = _found({'a.bst': _block(3, misses=3, remote=3)}, **_farm())
    assert 'RECC_CACHE_ONLY' not in str(finding) and list(finding['step']) == ['why_none']
    assert '3 compiles in 1 element ran on the build farm' in finding['title'] and finding['severity'] == 'info'
    assert (
        'a.bst: 3 compiles ran on the build farm' in finding['detail'][0]
        and 'CPU here lacks them' in finding['detail'][0]
    )
    assert finding['elements'] == ['a.bst'] and finding['evidence']['farm'] == {'a.bst': {'compiles': 3, 'exact': True}}


def test_with_no_metrics_a_lent_element_reads_a_bound():
    (finding,) = _found({'a.bst': _block(4, metrics=False, reason='off')}, **_farm())
    assert finding['title'].startswith('Up to 4 compiles') and 'up to 4 compiles, hit or ran on' in finding['detail'][0]


def test_a_lent_element_whose_compiles_were_all_hits_is_no_finding():
    assert _found({'a.bst': _block(3, hits=3)}, **_farm()) == []


@pytest.mark.parametrize('metrics', [True, False])
@pytest.mark.parametrize(
    'farm',
    [_farm(lent=0), _farm(lent_nothing=['a.bst']), _farm(whole=[{**WHOLE, 'element': 'a.bst'}]), {'jobserver_pool': None},
     {'jobserver_pool': {'mode': 'auto'}}, _farm(seats=2, seats_bad=0, seats_alone=['a.bst'])],
    ids=['nothing lent', 'this one lent nothing', 'built whole there', 'no pool', 'no farm', 'only its link sent'],
)  # fmt: skip
def test_an_element_that_lent_nothing_reads_as_today(farm, metrics):
    recc = {'a.bst': _block(2, misses=2, remote=2, metrics=metrics, reason=None if metrics else 'off')}
    assert _found(recc, **farm) == _found(recc) != []


def test_the_advice_stays_for_the_element_beside_a_lent_one():
    recc = {'a.bst': _block(3, misses=3, remote=3), 'b.bst': _block(1, misses=1, remote=1)}
    (finding,), (alone,) = _found(recc, **_farm(lent_nothing=['b.bst'])), _found({'b.bst': recc['b.bst']})
    assert (finding['title'], finding['step']) == (alone['title'], alone['step']), (
        'the count and the advice are of b.bst'
    )
    assert finding['elements'] == ['b.bst', 'a.bst'] and 'build farm' in finding['detail'][1]


def test_the_finding_is_the_capacity_operator_s():
    assert FINDING_READERS['recc-compiled-elsewhere'] == 'capacity-operator'
