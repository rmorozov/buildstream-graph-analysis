# Two held `mold`s in this sandbox: `live` outlives the audit, `kill` SIGKILLs its own wrapper.
# One token each: the capture's cap is its own pool ceiling, so the example pins what it audits.
BST_TRACE_WRAPPER_CAP=1
export BST_TRACE_WRAPPER_CAP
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
