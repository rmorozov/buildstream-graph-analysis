"""`UX-2695`: `linear.ratio` reads all its rounds, so code past the bound has no lucky round to pass on."""

import linear


def test_a_dip_under_the_bound_ends_nothing_and_the_least_of_each_size_is_the_ratio():
    smalls, larges = [4.0, 1.0, *[2.0] * 10], [16.0, 90.0, *[12.0] * 10]
    small, large = iter(smalls), iter(larges)
    assert linear.ratio(lambda: next(small), lambda: next(large)) == (12.0, 1.0, 12.0)
    assert next(small, None) is None and next(large, None) is None
