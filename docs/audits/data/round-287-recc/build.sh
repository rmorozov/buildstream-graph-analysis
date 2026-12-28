#!/bin/bash
# build.sh NAME CONFIG : one build of examples/19 giant.bst through recc in its own cache; one line of figures. KEEP=1 keeps the cache.
# W: an empty directory; V: a venv with BuildStream 2.8.2; T: this repository, its examples staged
N=$1; C=$2; O=$W/$N; mkdir -p $O/xdg; export OUT=$O PATH=$V/bin:$PATH
cd ${PROJ:-$T/examples/19-recc-cache-only}; . $T/examples/own_cache.sh; [ -n "$KEEP" ] || wipe_own_cache
cp $C $O/xdg/buildstream2.conf; export XDG_CONFIG_HOME=$O/xdg
${BST:-bst} --option recc on ${X:-} build toolchain.bst recc.bst ${PRE:-} > $O/pre.log 2>&1 || { echo PRE FAIL; tail -20 $O/pre.log; exit 1; }
rx0=$(cat /sys/class/net/lo/statistics/rx_bytes); s=$(date +%s.%N)
timeout ${LIMIT:-400} ${BST:-bst} --option recc on ${X:-} build giant.bst > $O/build.log 2>&1; rc=$?
e=$(date +%s.%N); rx1=$(cat /sys/class/net/lo/statistics/rx_bytes)
bst --option recc on ${X:-} artifact log giant.bst > $O/giant.log 2>/dev/null
python3 - $O $N $rc $s $e $((rx1-rx0)) <<'P'
import re,sys,collections
t=open(sys.argv[1]+'/giant.log',errors='replace').read(); c=collections.defaultdict(list)
for k,v in re.findall(r'^(recc\.\w+):(\d+)\|\w+$',t,re.M): c[k].append(int(v))
f=lambda k:sum(c.get(k,[]))
b=open(sys.argv[1]+'/build.log',errors='replace').read()
m=re.search(r'\[(\d\d:\d\d:\d\d)\]\[.*?build:.*?giant.bst.*?\] SUCCESS (?!Running|Staging|Caching)',b)
print(sys.argv[2],'rc',sys.argv[3],'wall %.1f'%(float(sys.argv[5])-float(sys.argv[4])),'lo MB %.1f'%(int(sys.argv[6])/1e6),'hit',f('recc.action_cache_hit'),'miss',f('recc.action_cache_miss'),'blocks',len(c['recc.input_size_bytes']),
 {k[5:]:(len(v),'med',sorted(v)[len(v)//2]) for k,v in c.items() if k.split('.')[1] not in('action_cache_hit','action_cache_miss')})
P
