#!/bin/bash
# lend.sh NAME : build.sh with the farm route, the most compilers and reccs alive, and the lending client's own ledger
# W: an empty directory; V: a venv with BuildStream 2.8.2; T: this repository
cd $W; N=$1; rm -f $N/build.log
python3 watch.py $N.watch & pid=$!
PRE=slot.bst PROJ=$W/${P:-projl} BST=$W/bst_route.py LIMIT=${LIMIT:-100} ./build.sh $N ${C:-$W/farm.conf} 2>&1 | cut -c1-450; kill $pid
f=$(ls -t $N/bga-own-cache/cache/buildstream/logs/recc-cache-only-example/giant/*.log| head -1); python3 - $f $N.watch <<'P'
import re,sys
r=[tuple(map(int,l.split())) for l in open(sys.argv[2]) if len(l.split())==3]
t=open(sys.argv[1],errors='replace').read(); ev=re.findall(r'^(lent|returned|fellback) (\d+) ([\d.]+)$',t,re.M)
n=m=0
for k,_,_ in ev:
    n+={'lent':1,'returned':-1}.get(k,0); m=max(m,n)
print('ledger',{k:sum(e[0]==k for e in ev) for k in('lent','returned','fellback')},'open at end',n,'most lent at once',m)
print('most at once: compilers',max(a for a,b,c in r),'outside casd',max(a-b for a,b,c in r),'reccs',max(c for a,b,c in r), 'samples',len(r),'units',t.count('Building C object'))
P
