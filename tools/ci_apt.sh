#!/usr/bin/env bash
# UX-2759: apt-get for a CI job, each try bounded: a mirror that stops answering costs one try, not the runner.
#
#   tools/ci_apt.sh strace ...
#
# Three tries of CI_APT_TRY_S seconds (240). A try is killed with everything it started, though a dpkg cut while it unpacks
# can outlast it: the next one waits for that lock (UX-4603), finishes what dpkg was cut in and keeps what apt had
# downloaded. Exit 1 when no try installed the packages.
set -uo pipefail
limit=${CI_APT_TRY_S:-240}
# shellcheck disable=SC2016
try_once='
until said=$(LC_ALL=C dpkg --configure -a 2>&1); do
    case $said in
    *"lock was locked by"*) sleep 1 ;;
    *) echo "$said" >&2; exit 1 ;;
    esac
done
apt-get update && apt-get -o DPkg::Lock::Timeout=-1 install -y "$@"'
for try in 1 2 3; do
    if sudo timeout -k 10 "$limit" sh -c "$try_once" ci_apt "$@"; then
        exit 0
    fi
    echo "::warning title=apt::try $try of 3 did not install $* within ${limit} s"
done
echo "ci_apt: three tries did not install $*" >&2
exit 1
