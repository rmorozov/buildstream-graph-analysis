"""UX-1972, UX-1975, UX-1981, UX-1993: a statsd line moves the counter it is named for, by an ASCII count, in work
linear in its bytes. The tag lists are the ones real recc 1.4.7 wrote for `RECC_METRICS_TAG_*` naming a metric or
holding `|`, `,` and a whole `:1|c`; `RECC_LINES` is one miss and one hit of it, tag list left out.
"""

import time

import pytest

from tools.native_trace import recc_cost

RECC_LINES = """recc.upload_blobs_cache_miss{t}:4|c
recc.upload_blobs_cache_hit{t}:1|c
recc.action_cache_miss{t}:1|c
recc.input_size_bytes{t}:531|c
recc.compiler_deps{t}:40|ms
recc.build_merkle_tree{t}:0|ms
recc.query_action_cache{t}:2|ms
recc.execute_local_with_action_result{t}:48|ms
recc.find_missing_blobs{t}:1|ms
recc.upload_missing_local_build_output_blobs{t}:0|ms
digest.buildbox_thread_pool_queue_size{t}:0|g
recc.action_cache_hit{t}:1|c
recc.input_size_bytes{t}:531|c
recc.compiler_deps{t}:8|ms
recc.download_blobs{t}:1|ms
digest.buildbox_thread_pool_queue_size{t}:0|g
"""
TAGS = (
    ",job=recc.action_cache_miss,a2=q",
    ",a2=q,job=recc.action_cache_hit",
    ",host=recc.execute_ci,a2=q",
    ",x=a|b,a2=q",
    ",y=a,b,a2=q",
    ",y=a,recc.action_cache_miss",
    ",z=x:1|c,a2=q",
    ",z=recc.compiler_deps:7|ms",
)
FULL = recc_cost.MAX_LINE // 25


def _read(text):
    return recc_cost.parse_statsd(text.splitlines(True))


@pytest.mark.parametrize("tags", TAGS)
def test_a_tag_that_names_a_metric_leaves_every_counter_as_without_tags(tags):
    got = _read(RECC_LINES.format(t=tags))
    assert got == _read(RECC_LINES.format(t=""))
    assert (got["hits"], got["misses"], got["execute_local"], got["compiler_deps_ms"]) == (1, 1, 1, 48)
    assert (got["blocks"], got["unparsed_lines"]) == (2, 0)


@pytest.mark.parametrize("tags", (",job=recc.action_cache_miss", ",host=box,job=recc.compiler_deps"))
def test_a_block_cut_anywhere_never_gives_its_name_the_next_ones_value(tags):
    """A full disk cuts one block at any byte and the next glues on: the cut metric is lost and the whole one counted,
    but where the cut is past the name: there neither is, for the value may be either's."""
    cut, whole = f"recc.compiler_deps{tags}:90|ms", f"recc.action_cache_hit{tags}:1|c\n"
    for at in range(len(cut) + 1):
        got = _read(cut[:at] + whole)
        in_tags = cut.index(",") < at < len(cut)
        assert (got["hits"], got["misses"], got["unparsed_lines"]) == (not in_tags, 0, 0 < at < len(cut)), cut[:at]
        assert got["compiler_deps_ms"] == (90 if at == len(cut) else 0)


def test_a_tag_that_looks_like_a_cut_costs_the_count_and_never_moves_another():
    """A value that holds `,<its own key>=`: the one shape a tag list and a cut share."""
    got = _read(RECC_LINES.format(t=",job=recc.compiler_deps,job=x"))
    assert (got["hits"], got["misses"], got["compiler_deps_ms"], got["blocks"]) == (0, 0, 0, 0)
    assert got["unparsed_lines"] == RECC_LINES.count("\n")


def test_a_cut_name_with_the_other_tag_list_is_unparsed_never_the_wrong_counter():
    """Without a repeated key a cut cannot be told from a tag's value; the type a metric is written with still can."""
    got = _read("recc.compiler_deps,job=xrecc.action_cache_hit:1|c\n")
    assert (got["compiler_deps_ms"], got["hits"], got["unparsed_lines"]) == (0, 0, 1)


@pytest.mark.parametrize("value", ("-7", "\u0665", "\uff15", "-0"))
def test_a_signed_or_non_ascii_count_is_unparsed(value):
    """UX-1981 (brk400 finding 5): -7 and U+0665 were published as counts."""
    got = _read(f"recc.action_cache_hit:{value}|c\nrecc.compiler_deps,a=b:{value}|ms\ndigest.queue:-5|g\n")
    assert (got["hits"], got["compiler_deps_ms"], got["unparsed_lines"]) == (0, 0, 2)


#: One hostile line each, at `MAX_LINE`: glued counters (UX-1993), a name whose tag run never ends (UX-1975), cuts one
#: after another, and tag runs that hold every known name before one far value.
HOSTILE = {
    "glued": "recc.action_cache_hit:1|c" * FULL,
    "glued_tags": "recc.action_cache_hit,a=b:1|c" * (recc_cost.MAX_LINE // 29),
    "open_tags": "recc.action_cache_hit,:1" * (recc_cost.MAX_LINE // 24),
    "torn": "recc.action_cache_hit:x" * (recc_cost.MAX_LINE // 23),
    "cuts": "recc.action_cache_hit," * (recc_cost.MAX_LINE // 22 - 1) + ":1|c",
    "one_far_value": "recc.compiler_deps,a=" * (recc_cost.MAX_LINE // 21 - 1) + "x:1|ms",
    "values_no_end": "recc.a,b=" + ":1|c" * (recc_cost.MAX_LINE // 4 - 4),
    "names": "recc." * (recc_cost.MAX_LINE // 5),
}


def _cpu(text):
    """The least CPU seconds of three reads of half a MiB of `text`."""
    lines, spent = text.splitlines(True) * ((1 << 19) // len(text)), []
    for _ in range(3):
        start = time.process_time()
        recc_cost.parse_statsd(lines)
        spent.append(time.process_time() - start)
    return min(spent)


@pytest.mark.parametrize("shape", HOSTILE)
def test_a_hostile_file_costs_about_what_a_valid_one_does(shape):
    """1.3x at most here; the scans these rows replaced took 28x (glued) and 35x (open tags)."""
    assert len(HOSTILE[shape]) <= recc_cost.MAX_LINE
    assert _cpu(HOSTILE[shape] + "\n") < 6 * _cpu(RECC_LINES.format(t=""))


def test_the_glued_metrics_of_a_full_line_are_each_counted():
    assert _read(HOSTILE["glued"])["hits"] == FULL
