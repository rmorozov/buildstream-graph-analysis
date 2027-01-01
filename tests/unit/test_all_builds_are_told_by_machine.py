"""`UX-4663`: over many builds a middle is one machine's, and the machines a day needs are the fewest whose wait is short enough."""

from bga import capacity_model, other_builds, release_trend

MINUTE = 60_000_000


def _row(n, minutes, host="fast · 4 cores", kind="night", reason=None):
    return {
        "stamp": f"202601{n // 24 + 1:02d}T{n % 24:02d}0000Z",
        "total_duration_us": minutes * MINUTE,
        "host_class": host,
        "build_class": {"type": kind, "variant": {}} if kind else None,
        "incomplete_reason": reason,
        "cache_hit_rate": 0.8,
    }


def _store(rows, monkeypatch):
    monkeypatch.setattr(release_trend, "read", lambda project, kind=None: {"classes": []})
    return other_builds.store("/p", {"project": "/p", "snapshots": rows})


def test_no_middle_stands_over_two_machines(monkeypatch):
    rows = [_row(n, m) for n, m in enumerate((10, 12, 14))] + [
        _row(n, m, "slow · 4 cores") for n, m in enumerate((50, 60), 5)
    ]
    rows += [_row(8, 1, reason="failed"), _row(9, 90, "slow · 4 cores", "review")]
    got = _store(rows, monkeypatch)
    assert (got["builds"], got["left_out"]["count"]) == (6, 1) and got["fleet"][
        "most_machines"
    ] == capacity_model.FLEET_MAX
    night, review = got["kinds"]
    assert (night["kind"], night["builds"], review["kind"]) == ("night", 5, "review")
    assert "median_us" not in night, "a middle over two machines is nobody's build"
    assert [(one["host_class"], one["median_us"]) for one in night["machines"]] == [
        ("fast · 4 cores", 12 * MINUTE),
        ("slow · 4 cores", None),
    ], "two builds have no middle to give"
    assert review["longest"]["duration_us"] == 90 * MINUTE and review["longest"]["host_class"] == "slow · 4 cores"


def test_the_marks_are_the_newest_and_the_figures_are_over_all(monkeypatch):
    got = _store([_row(n, 100 if n == 0 else 10) for n in range(other_builds.MARKS + 5)], monkeypatch)
    [machine] = got["kinds"][0]["machines"]
    assert len(machine["marks"]) == other_builds.MARKS and machine["builds"] == other_builds.MARKS + 5
    assert machine["marks"][-1]["stamp"] == _row(other_builds.MARKS + 4, 10)["stamp"]
    assert machine["longest_us"] == 100 * MINUTE


def test_the_fewest_machines_within_the_wait_are_the_answer():
    listing = {"snapshots": [_row(n, 28 + n % 5) for n in range(12)] + [_row(n, 5, "rare") for n in range(20, 23)]}
    [fleet] = capacity_model.fleets(listing, (100, 400), 5 * MINUTE)
    assert fleet["host_class"] == "fast · 4 cores", "three builds are too few to size anything by"
    day_and_a_half = {"snapshots": [_row(n, 36 * 60) for n in range(10)]}
    [slow] = capacity_model.fleets(day_and_a_half, (400,), 5 * MINUTE)
    assert slow["rates"][0]["builders"] is None
    [wider] = capacity_model.model(day_and_a_half, 650, 400)["host_classes"]
    assert any(one["name"] == "wait_us" and one["value"] < MINUTE for one in wider["answers"]), (
        "the search stopped; it did not fail"
    )
    for rate in fleet["rates"]:
        waits = {row["builders"]: row["wait_us"] for row in rate["rows"]}
        answer = rate["builders"]
        assert waits[answer] <= 5 * MINUTE
        assert waits[answer - 1] is None or waits[answer - 1] > 5 * MINUTE, "one fewer would do"
        for count, wait in waits.items():
            said = capacity_model.model(listing, count, rate["arrivals_per_day"])["host_classes"][0]["answers"]
            assert wait == next((one["value"] for one in said if one["name"] == "wait_us"), None)
