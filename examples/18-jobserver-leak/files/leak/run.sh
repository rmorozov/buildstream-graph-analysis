# Two held `mold`s in this sandbox: `live` outlives the audit, `kill` SIGKILLs its own wrapper.
PATH="$PATH:$PWD/stubbin"
export PATH
mold live &
live=$!
waited=0
while [ ! -e live.started ] && [ "$waited" -lt 60 ]; do
    sleep 1
    waited=$((waited + 1))
done
mold kill || :
wait "$live"
