"""UX-1524: over a long run each pool reader takes, per tick, the bytes appended since its last call and at most
one row more (a torn row read again, the holder tail's 64-byte check), never the file again; the broker's final
row balances. `tests/jobserver_longrun.py` drives the real actors; 1,000,000 rows is its CLI, scaled here."""

import pytest

from tests import jobserver_longrun

ROWS, ELEMENTS, TICKS = 40_000, 1_000, 200


@pytest.fixture(scope="module", params=[0, 1, 2], ids=lambda seed: f"seed{seed}")
def longrun(request, tmp_path_factory):
    root = tmp_path_factory.mktemp(f"longrun{request.param}")
    return jobserver_longrun.run(str(root), ROWS, ELEMENTS, TICKS, seed=request.param)


def test_the_seed_injects_every_fault(longrun):
    table, _, _ = longrun
    assert {row["fault"] for row in table} >= {"append", "truncate", "half"}


@pytest.mark.parametrize("reader", sorted(jobserver_longrun.READERS))
def test_a_reader_takes_only_what_was_appended_since_its_last_tick(longrun, reader):
    table, _, max_row = longrun
    over = [(row["tick"], row["fault"], *row[reader]) for row in table if row[reader][0] > row[reader][1] + max_row]
    assert not over, f"{reader}: (tick, fault, bytes read, bytes appended) past one row of {max_row} B: {over[:3]}"
    assert sum(row[reader][0] for row in table) > 0, f"{reader} read nothing: the count is not wired"


def test_the_final_row_balances(longrun):
    _, finals, _ = longrun
    assert [(row["source"], row["balanced"]) for row in finals][-1] == ("broker", True), finals
