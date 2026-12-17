#!/bin/bash
# ev.sh <plan> [dial=value ...]: 3000 quick games each against the Soviets of the game (s5) and those most like the user (s3b)
cd "$(dirname "$0")"
PY=/c/Users/YOU/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe
p=$1; shift; t=duel/t/ev_$$.txt
$PY dials.py $p $t "$@" > /dev/null || exit 1
for f in ${F:-duel/s5.txt duel/s3b.txt}; do THREADS=12 ./why.exe 1 ${N:-3000} 0 $t $f | tail -13 > duel/t/ev_$$.log
  awk -v f=$(basename $f .txt) '/^ +4 \|/{split($0,a,"|");split(a[7],c," ");r4=c[2];k4=c[1]} /^ +5 \|/{split($0,a,"|");split(a[7],c," ");r5=c[2]} /^ +7 \|/{split($0,a,"|");split(a[4],c," ");d7=c[1]} /games,/{split($0,a,"|"); printf "%s: %s | Kaunas t4 %s Riga t4 %s t5 %s, to Tallinn t7 %s |%s\n",f,substr(a[1],index(a[1],"VP")),k4,r4,r5,d7,substr(a[2],8)}' duel/t/ev_$$.log; done; rm -f $t duel/t/ev_$$.log
