"""UX-3581: how many sandboxes of real captures the rule "the one element left is its owner" named.

`PYTHONPATH=. python docs/audits/data/round-327/by_elimination.py CAPTURE...`, from the repository's root: directories of the
`captures/fdsdk/*` branches, unpacked with their `logs/`. A sandbox counts where several elements were building, no log
held its commands, and one of the several had no whole log. Read over the captures whole and with one element's log
lost, each in turn; then with each sandbox in turn made one that no log describes, as a plugin's is."""

import importlib.util
import pathlib
import sys

ROUND_310 = pathlib.Path(__file__).parents[1] / "round-310" / "who_owns_it.py"


def eliminated(tracer, rows, spans, logs, lasted) -> int:
    """The sandboxes the old rule gave one name to and this one leaves without."""
    left = set(tracer.correlate_invocations(rows, spans, lasted, logs.digests, logs.settled)["ambiguous"])
    count = 0
    for row in rows:
        key, digest = str(row["invocation_id"]), row.get("commands_digest")
        if key not in left or logs.digests.get(digest or ""):
            continue
        began, ended = row["started_at"], row["started_at"] + lasted[key]
        early = tracer.START_LINE_TOLERANCE_S
        held = {
            span["element"]
            for span in spans
            if (span["start"] <= ended or span["start"] - early <= began) and ended <= span["end"]
        }
        count += len(held - logs.settled) == 1
    return count


def as_a_plugins(who, rows, spans, logs, lasted, truth) -> str:
    """Each sandbox in turn made one no log describes: what it is named, and whether its element is doubted."""
    named = wrong = unsaid = 0
    doubted = []
    for at, row in enumerate(rows):
        changed = [*rows[:at], {**row, "commands_digest": "0" * 64}, *rows[at + 1 :]]
        got = who.read(changed, spans, logs, lasted, truth)
        named, wrong, unsaid = named + got[0], wrong + got[1], unsaid + got[3]
        doubted.append(len(got[2]))
    middle = sorted(doubted)[len(doubted) // 2]
    return (
        f"each made a plugin's: {wrong} named wrongly, {unsaid} whose owner is not doubted, {middle} doubted (median)"
    )


def main(captures) -> None:
    spec = importlib.util.spec_from_file_location("who_owns_it", ROUND_310)
    who = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(who)
    for capture in captures:
        _log, rows, spans, logs, lasted, truth = who.load(capture)
        lost = of_them = 0
        for gone in sorted(set(truth.values())):
            digests = {digest: [el for el in held if el != gone] for digest, held in logs.digests.items()}
            cut = logs._replace(digests={d: held for d, held in digests.items() if held}, settled=logs.settled - {gone})
            lost += eliminated(who.tracer, rows, spans, cut, lasted)
            of_them += sum(owner == gone for owner in truth.values())
        whole = eliminated(who.tracer, rows, spans, logs, lasted)
        print(f"{pathlib.Path(capture).name}: whole {whole}; one log lost, each in turn, {lost} of {of_them}")
        print("  " + as_a_plugins(who, rows, spans, logs, lasted, truth))


if __name__ == "__main__":
    main(sys.argv[1:])
