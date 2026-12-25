"""UX-1403: one run's report says one thing: the joint order's elements are not 'worth nothing', its first leads, the caveat names its cause.

Field readings: dd4b4ece (openssl 'worth nothing' and 'step 2'), 783dba2b ('Start with gcc-base' vs Next's gcc.bst).
"""

import argparse
from types import SimpleNamespace

from bga import findings as findings_mod
from bga.cli import _compare_exit_code
from bga.compare import _compare_results
from bga.findings import _outlook_findings, _top_actions
from bga.ingest.models import Element
from bga.report._shared import low_confidence_sentence
from bga.report.ci_comment import render_ci_comment
from bga.report.text import format_compare_text

HOST_A = {"schema": "host/v2", "cpu_model": "EPYC", "cpu_count": 4, "memory_bytes": 16 * 1024**3}
HOST_B = {"schema": "host/v2", "cpu_model": "Xeon", "cpu_count": 64, "memory_bytes": 256 * 1024**3}
MIN = 60_000_000


def _outlook(elements, latent):
    joint = {
        'joint_saving_us': 30 * MIN,
        'sum_of_individual_us': 40 * MIN,
        'elements': elements,
        'relation': 'compound',
        'worth_more_after': [elements[1]],
    }
    horizon = [{'element_uid': uid, 'makespan_after_us': (60 - 10 * at) * MIN} for at, uid in enumerate(elements)]
    return SimpleNamespace(
        total_duration_us=100 * MIN,
        signals={'joint_saving': joint, 'optimization_horizon': horizon, 'latent_heavies': latent},
        run_instance={},
    )


def _latent(*uids):
    return [{'element_uid': uid, 'duration_us': 20 * MIN} for uid in uids]


class TestAnElementTheJointOrderNamesIsNotWorthNothing:
    def test_an_unpublished_joint_finding_leaves_the_latent_list_whole(self):
        result = _outlook(['cmake', 'openssl'], _latent('openssl', 'icu'))
        result.signals['joint_saving']['joint_saving_us'] = 0
        by_id = {f['id']: f for f in _outlook_findings(result)}
        assert 'joint-saving' not in by_id
        assert by_id['latent-heavies']['elements'] == ['openssl', 'icu']

    def test_it_leaves_the_off_path_list(self):
        result = _outlook(['cmake', 'openssl'], _latent('openssl', 'icu'))
        by_id = {f['id']: f for f in _outlook_findings(result)}
        assert by_id['latent-heavies']['elements'] == ['icu']
        assert 'openssl' not in ' '.join(by_id['latent-heavies']['detail'])

    def test_a_list_wholly_named_jointly_says_nothing(self):
        result = _outlook(['cmake', 'openssl'], _latent('openssl'))
        assert 'latent-heavies' not in {f['id'] for f in _outlook_findings(result)}

    def test_the_unnamed_stay_published_in_the_signal(self):
        result = _outlook(['cmake', 'openssl'], _latent('openssl', 'icu'))
        _outlook_findings(result)
        assert [e['element_uid'] for e in result.signals['latent_heavies']] == ['openssl', 'icu']


class TestNextLeadsWithTheElementStartWithNames:
    def _actions(self, monkeypatch, joint_first):
        monkeypatch.setattr(findings_mod, 'diagnose', lambda result: {'diagnosis': 'chain_bound'})
        rows = [{'element_uid': 'gcc', 'realizable_saving_us': 5}, {'element_uid': 'gcc-base'}]
        found = [
            {'id': 'time-concentration', 'evidence': {'rows': rows}},
            {'id': 'joint-saving', 'elements': [joint_first, 'gcc']},
        ]
        return _top_actions(SimpleNamespace(signals={}), found)

    def test_the_first_action_is_the_joint_first(self, monkeypatch):
        actions = self._actions(monkeypatch, 'gcc-base')
        assert [a['element_uid'] for a in actions] == ['gcc-base', 'gcc']

    def test_a_capacity_bound_run_leads_with_builders_then_the_joint_first(self, monkeypatch):
        monkeypatch.setattr(
            findings_mod, 'diagnose', lambda result: {'diagnosis': findings_mod.DIAGNOSIS_CAPACITY_BOUND}
        )
        monkeypatch.setattr(findings_mod, '_fix_actions', lambda result, by_id: ([{'step': 'raise builders'}], []))
        rows = [{'element_uid': 'gcc'}, {'element_uid': 'gcc-base'}]
        found = [
            {'id': 'time-concentration', 'evidence': {'rows': rows}},
            {'id': 'joint-saving', 'elements': ['gcc-base', 'gcc']},
        ]
        actions = _top_actions(SimpleNamespace(signals={}), found)
        assert actions[0] == {'step': 'raise builders'}
        assert next(a['element_uid'] for a in actions if 'element_uid' in a) == 'gcc-base'

    def test_a_joint_first_off_the_table_is_still_first(self, monkeypatch):
        actions = self._actions(monkeypatch, 'cmake')
        assert actions[0] == {'finding_id': 'joint-saving', 'element_uid': 'cmake'}
        assert [a['element_uid'] for a in actions].count('gcc') == 1


def _side(host, build_class=None, confidence=1.0):
    return SimpleNamespace(
        run_id='r',
        total_duration_us=10,
        floors={},
        confidence={'primary': confidence, 'run_mode': 'incremental'},
        attribution={},
        violations=[],
        signals={'element_durations': {'a': 10}},
        run_instance={'host_manifest': host, 'build_class': build_class},
        built_elements={'a'},
    )


def _compare(base_host, cand_host, base_class=None, cand_class=None, base_conf=1.0, cand_conf=1.0):
    elements = [Element(uid='a')]
    return _compare_results(
        _side(base_host, base_class, base_conf), _side(cand_host, cand_class, cand_conf), elements, elements
    )


class TestTheCaveatNamesItsCause:
    def test_two_high_confidences_on_two_hosts_do_not_say_confidence_is_low(self):
        comparison = _compare(HOST_A, HOST_B)
        assert (comparison.baseline_confidence, comparison.candidate_confidence) == (1.0, 1.0)
        assert comparison.low_confidence_reasons == ['cross_host']
        for text in (format_compare_text(comparison), low_confidence_sentence(comparison)):
            assert 'different hosts' in text
        assert "confidence is below the 'high' band" not in format_compare_text(comparison)

    def test_the_same_host_is_not_low_confidence(self):
        comparison = _compare(HOST_A, HOST_A)
        assert not comparison.low_confidence and comparison.low_confidence_reasons == []

    def test_a_confidence_cause_still_says_the_band(self):
        comparison = _compare(HOST_A, HOST_A)
        comparison.low_confidence_reasons = ['candidate_confidence']
        assert "candidate run's confidence is below the 'high' band" in low_confidence_sentence(comparison)

    def test_the_ci_comment_and_json_carry_the_same_reason(self):
        comparison = _compare(HOST_A, HOST_B)
        assert comparison.to_dict()['low_confidence_reasons'] == ['cross_host']
        body = render_ci_comment(comparison, SimpleNamespace(fail_on_low_confidence=False))
        assert 'different hosts' in body and "confidence is below the 'high' band" not in body


class TestEveryReasonIsRecordedAndLabelled:
    def test_a_build_class_difference_is_recorded(self):
        comparison = _compare(HOST_A, HOST_A, {'type': 'release', 'variant': {}}, {'type': 'nightly', 'variant': {}})
        assert comparison.low_confidence_reasons == ['build_class']
        assert 'different build classes' in low_confidence_sentence(comparison)

    def test_the_baseline_and_candidate_are_not_swapped(self):
        base = _compare(HOST_A, HOST_A, base_conf=0.5)
        cand = _compare(HOST_A, HOST_A, cand_conf=0.5)
        assert base.low_confidence_reasons == ['baseline_confidence']
        assert cand.low_confidence_reasons == ['candidate_confidence']
        assert low_confidence_sentence(base) == "the baseline run's confidence is below the 'high' band"
        assert low_confidence_sentence(cand) == "the candidate run's confidence is below the 'high' band"

    def test_several_reasons_are_all_named_in_order(self):
        comparison = SimpleNamespace(low_confidence_reasons=['baseline_confidence', 'cross_host', 'build_class'])
        assert low_confidence_sentence(comparison) == (
            "the baseline run's confidence is below the 'high' band, the two runs were measured on different hosts"
            " and the two runs declare different build classes"
        )
        two = SimpleNamespace(low_confidence_reasons=['cross_host', 'build_class'])
        assert low_confidence_sentence(two) == (
            "the two runs were measured on different hosts and the two runs declare different build classes"
        )

    def test_no_recorded_reason_falls_back_to_the_band(self):
        band = "at least one run's confidence is below the 'high' band"
        assert low_confidence_sentence(SimpleNamespace(low_confidence_reasons=[])) == band
        assert low_confidence_sentence(SimpleNamespace(low_confidence_reasons=['unheard_of'])) == band
        assert low_confidence_sentence(SimpleNamespace()) == band


class TestTheGateMessagesNameTheCause:
    def _exit(self, capsys, **flags):
        args = argparse.Namespace(fail_on_regression=True, allow_cross_host=True, **flags)
        comparison = _compare(HOST_A, HOST_B)
        # `UX-3560`: the flag accepts the hosts, so a second reason is what stops the gates.
        comparison.low_confidence_reasons.append('build_class')
        code = _compare_exit_code(args, comparison)
        return code, capsys.readouterr().err

    def test_the_failing_gate_names_the_cause(self, capsys):
        code, err = self._exit(capsys, fail_on_low_confidence=True)
        assert code != 0
        assert (
            "Confidence gate FAILED: the two runs were measured on different hosts and the two runs declare different "
            "build classes and --fail-on-low-confidence" in err
        )
        assert "below the 'high' band" not in err

    def test_the_fail_open_warning_names_the_cause(self, capsys):
        code, err = self._exit(capsys, fail_on_low_confidence=False)
        assert code == 0
        assert (
            "--fail-on-regression not applied - the two runs were measured on different hosts and the two runs declare "
            "different build classes, so this comparison" in err
        )
        assert "below the 'high' band" not in err
