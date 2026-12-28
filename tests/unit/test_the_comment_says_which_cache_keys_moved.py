"""UX-3600: the CI comment's cache line counts the keys that moved, and does not call an unchanged one changed."""

from types import SimpleNamespace

import pytest

from bga.report.ci_comment import _cache_line


@pytest.mark.parametrize(
    ("churn", "said"),
    [
        (
            {"changed_keys": 1, "churned_count": 0, "rebuilt_in_both_count": 16},
            "**Cache** — 1 element changed cache key between the two runs; 16 with an unchanged key rebuilt in both runs, "
            "which is the cache's retention, not this change.",
        ),
        (
            {"changed_keys": 0, "churned_count": 2, "wasted_rebuild_us": 3_000_000, "rebuilt_in_both_count": 0},
            "**Cache** — no element changed cache key between the two runs; 2 elements rebuilt with an unchanged key that "
            "the baseline had cached, 3.0s that bought nothing.",
        ),
        ({"changed_keys": 0}, "**Cache** — no element changed cache key between the two runs."),
    ],
    ids=["one-moved", "cache-lost", "nothing"],
)
def test_the_line_counts_what_moved_and_what_the_cache_lost(churn, said):
    assert _cache_line(SimpleNamespace(cache_churn={"applicable": True, **churn})) == [said]
