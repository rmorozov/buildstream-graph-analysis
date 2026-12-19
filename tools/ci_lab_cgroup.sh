#!/usr/bin/env bash
# UX-2275 v4.6, v4.7: run a command born inside a cgroup v2 the runner owns, so the lab can make its run cgroups.
#
#   tools/ci_lab_cgroup.sh make test ...
#
# sudo makes /sys/fs/cgroup/bga-ci (mkdir -p: a second wrapped step reuses it when the runner owns it), chowns it
# to the runner, moves this shell's pid in and checks the 0:: line landed there; then execs the command, so make,
# pytest and every xdist worker are born inside. A hybrid host (/sys/fs/cgroup not cgroup2fs) is refused.
set -euo pipefail
root=/sys/fs/cgroup
ci="$root/bga-ci"
kind=$(stat -f -c %T "$root")
if [ "$kind" != cgroup2fs ]; then
    echo "ci_lab_cgroup: $root is $kind, not cgroup2fs: refused" >&2
    exit 2
fi
sudo -n mkdir -p "$ci"
owner=$(stat -c %u "$ci")
if [ "$owner" != "$(id -u)" ] && [ "$owner" != 0 ]; then
    echo "ci_lab_cgroup: $ci is owned by uid $owner, not this runner: refused" >&2
    exit 2
fi
sudo -n chown -R "$(id -u):$(id -g)" "$ci"
echo $$ | sudo -n tee "$ci/cgroup.procs" >/dev/null
if ! grep -qx '0::/bga-ci' /proc/self/cgroup; then
    echo "ci_lab_cgroup: the join did not land: $(grep '^0::' /proc/self/cgroup)" >&2
    exit 2
fi
exec "$@"
