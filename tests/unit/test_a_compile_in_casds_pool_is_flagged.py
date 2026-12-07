"""UX-1813: a compile recc's metrics say ran in casd's execution pool is flagged; a hit's tree reads the same and is not.

holds: from the `recc` block per element (UX-1808's shape), `execute_remote` is the count; `m_only - hits` is printed
beside it; no metrics reads a bound that names `metrics_reason`, never a count; no recc block, no finding.
"""

from types import SimpleNamespace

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


def _found(recc):
    out = _plane2_findings(SimpleNamespace(plane2_report={'recc': recc}))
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


def test_the_finding_is_the_capacity_operator_s():
    assert FINDING_READERS['recc-compiled-elsewhere'] == 'capacity-operator'
