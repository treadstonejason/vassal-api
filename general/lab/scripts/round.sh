#!/bin/bash
# judge from the new plans, the Soviets old against new, then the Germans old against new
cd "$(dirname "$0")/.."
S="C:/Users/YOU/AppData/Local/Temp/claude/s/928955716943/scratchpad"
PY=/c/Users/YOU/.dsh/dsh-runtimes/dsh-primary-runtime/dependencies/python/python.exe
export PYTHONHASHSEED=0 OPENBLAS_NUM_THREADS=1 PYTHONIOENCODING=utf-8 PYTHONDONTWRITEBYTECODE=1
THREADS=11 nice -n 19 ./learn.exe duel/j9.bin 3 0.6 duel/a9.txt duel/s5.txt duel/s3b.txt duel/s5.txt duel/s3h.txt s1u.txt - > duel/j9.log 2>&1
tail -3 duel/j9.log
export RULES="$S/gw/python" GENERAL="$S/gw/python/general" FIX=150
for f in look gen; do nice -n 19 $PY whole.py 11 11 $f 0 0 980000 1 > duel/t/w_$f.log 2>&1; echo "== Germans (installed) v $f"; grep -E "seed|general v" duel/t/w_$f.log; done
unset FIX
for foe in s5 s3b; do
  FOE=duel/$foe.txt nice -n 19 bash duel/exam.sh now_$foe now 12 80 6 duel/a8w.txt duel/j7.bin duel/a8w.txt duel/j7.bin +duel/a5.txt duel/s3b.txt duel/s3h.txt duel/s3.txt duel/s2.txt &
  FOE=duel/$foe.txt nice -n 19 bash duel/exam.sh a9_$foe now 12 80 6 duel/a9.txt duel/j9.bin duel/a9.txt duel/j9.bin +duel/a5.txt duel/s3b.txt duel/s5.txt duel/s3h.txt duel/s2.txt &
  wait
  for x in now_$foe a9_$foe; do echo "== $x"; cat duel/t/x_$x.log; echo; done
done
date +%T
