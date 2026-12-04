"""A shim that ran in a sandbox whose sysroot is static is not reported as never reached."""

from tools.bst_native_build_tracer import format_untraced_build_warning
from tools.bst_untraced_cause import shim_ran_count


def _report(**rows):
    return {"invocation_correlation": {"resolved": [], "ambiguous": [], "unmatched": [], **rows}}


def test_a_shim_that_ran_with_no_hooked_process_names_the_static_sysroot():
    said = format_untraced_build_warning(0, 1, _report(resolved=[{}]))
    assert "never reached" not in said
    assert "static" in said and "1 sandbox(es)" in said


def test_the_static_text_is_a_likely_cause_not_a_certain_one():
    said = format_untraced_build_warning(0, 1, _report(resolved=[{}]))
    assert "most likely" in said and "BST_TRACE_LOG" in said and "--diagnose" in said


def test_an_unreached_shim_keeps_the_never_reached_text():
    assert "never reached" in format_untraced_build_warning(0, 1)
    assert "never reached" in format_untraced_build_warning(0, 1, _report())


def test_an_ambiguous_or_unmatched_invocation_is_still_a_shim_that_ran():
    assert shim_ran_count(_report(ambiguous=[{}], unmatched=[{}, {}])) == 3
    said = format_untraced_build_warning(0, 1, _report(unmatched=[{}]))
    assert "never reached" not in said


def test_no_correlation_means_the_shim_is_not_known_to_have_run():
    assert shim_ran_count({}) == 0
    assert shim_ran_count({"invocation_correlation": None}) == 0


def test_main_hands_the_report_to_the_warning():
    import inspect
    import re

    from tools import bst_native_build_tracer as tracer

    call = re.search(r"format_untraced_build_warning\((.*?)\n\s*\)", inspect.getsource(tracer.main), re.S)
    assert call and re.search(r"\breport\s*$", call.group(1).strip()), call and call.group(1)
