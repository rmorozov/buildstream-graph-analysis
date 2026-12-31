#!/bin/bash
# UX-4601: `relay_starts.sh LOOPS`: seconds from make's parse to its first job, beside LOOPS busy loops.
# `relay_starts.sh first|every`: the `held` cells with 0.2 s added to the first start, or to each.
set -eu
cd "$(git rev-parse --show-toplevel)"
relay=tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py
copy=tests/unit/test_relay_starts.py
loops=()
trap 'kill "${loops[@]}" 2>/dev/null || true; rm -f "$copy"' EXIT
add=0 cells="held or late or false"
case $1 in
first) add='(0.2 if tmp_path.name.startswith("test_") else 0)' cells=held ;;
every) add=0.2 cells=held ;;
*) for _ in $(seq "$1"); do sh -c 'while :; do :; done' & loops+=($!); done ;;
esac
sed -e "s|^    return cell, _first_start|    return cell, $add + _first_start|" \
    -e 's|^    if relay in DEADLINE:|    print("START", relay, version, round(spawn, 3))\n&|' "$relay" >"$copy"
python3 -m pytest -q -p no:cacheprovider -n4 -rP "$copy" -k "not_answer_r and ($cells)" 2>&1 | grep -E '^START|^E +Fail|(passed|failed).* in ' | sort
