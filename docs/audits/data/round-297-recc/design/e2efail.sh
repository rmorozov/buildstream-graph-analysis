#!/bin/bash
# e2e.sh ARM PORT CONF ELEMENT [bst]
export W V; : ${W:?an empty directory with these files} ${V:?the venv}; A=$1; O=$W/e-$A; rm -rf $O; mkdir -p $O/xdg $O/farm; export OUT=$O
export PATH=$PATH:$V/bin:$V/lib/python3.13/site-packages/buildstream/subprojects/buildbox; export XDG_CONFIG_HOME=$O/xdg XDG_CACHE_HOME=$O/cache XDG_DATA_HOME=$O/data
printf '#!/bin/bash\ncase "$*" in *--capabilities*|*--validate*) ;; *) exit 1; echo run >> '$O'/farm.log ;; esac\nexec '$V'/lib/python3.13/site-packages/buildstream/subprojects/buildbox/buildbox-run "$@"\n' > $O/farmrun; chmod +x $O/farmrun
$V/lib/python3.13/site-packages/buildstream/subprojects/buildbox/buildbox-casd --bind=127.0.0.1:$2 --buildbox-run=$O/farmrun --jobs=32 --reserved=500M $O/farm > $O/farm.out 2>&1 & F=$!
sed "s/PORT/$2/g" $3 > $O/xdg/buildstream2.conf; cd $W/proj
s=$(date +%s); timeout 55 $V/bin/python ${5:-$W/route.py} --no-interactive --option recc on build $4 > $O/build.log 2>&1; rc=$?
echo "$A rc $rc $(($(date +%s)-s)) s; farm ran $(wc -l < $O/farm.log 2>/dev/null || echo 0) actions; $(sort $O/route.log 2>/dev/null | uniq -c | cut -c1-110 | tr '\n' ';')"
grep -E 'FAILURE|requires|Error' $O/build.log | head -5 | cut -c1-260
timeout 20 $V/bin/python -m buildstream --option recc on artifact log $4 2>/dev/null | grep -aoE 'recc\.[a-z_]*(hit|miss|remote_with|local)[a-z_]*' | sort | uniq -c | tr '\n' ';'; echo
timeout 25 $V/bin/python $W/stock.py --option recc on show -f "STATE %{name} %{state}" $4 2>/dev/null; timeout 30 $V/bin/python ${5:-$W/route.py} --no-interactive --option recc on build $4 2>&1 | grep -iE "cached failure|processed|FAILURE.*giant" | cut -c1-200 | tail -5
kill $F; wait $F 2>/dev/null
