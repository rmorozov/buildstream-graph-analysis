#!/usr/bin/env bash
# UX-2759: apt-get for a CI job, each try bounded: a mirror that stops answering costs one try, not the runner.
#
#   tools/ci_apt.sh strace ...
#
# Three tries of CI_APT_TRY_S seconds (240). A try is killed with everything it started; the next one finishes
# what dpkg was cut in and keeps what apt had downloaded. Exit 1 when no try installed the packages.
set -uo pipefail
limit=${CI_APT_TRY_S:-240}
for try in 1 2 3; do
    # shellcheck disable=SC2016
    if sudo timeout -k 10 "$limit" \
        sh -c 'dpkg --configure -a && apt-get update && apt-get install -y "$@"' ci_apt "$@"; then
        exit 0
    fi
    echo "::warning title=apt::try $try of 3 did not install $* within ${limit} s"
done
echo "ci_apt: three tries did not install $*" >&2
exit 1
