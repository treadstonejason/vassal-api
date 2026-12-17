#!/bin/bash
# after the training: a judge for the new orders, then the old and the new Germans with look-ahead against thinking Soviets
cd "$(dirname "$0")/.."
while tasklist //FI "IMAGENAME eq tune.exe" 2>/dev/null | grep -q tune.exe; do sleep 10; done
sleep 30
THREADS=12 ./duel/t/learn_x.exe duel/j11.bin 3 0.6 duel/a11.txt duel/s5.txt duel/s3b.txt duel/s5.txt duel/s3h.txt s1u.txt - > duel/j11.log 2>&1
tail -3 duel/j11.log
G=duel/newgen
for foe in s5 s3b; do
  FOE=duel/$foe.txt bash duel/exam.sh old_$foe x 24 80 6 $G/axis.txt $G/judge.bin $G/axis.txt $G/judge.bin +duel/a5.txt duel/s3b.txt duel/s3h.txt duel/s3.txt duel/s2.txt &
  FOE=duel/$foe.txt bash duel/exam.sh a11_$foe x 24 80 6 duel/a11.txt duel/j11.bin duel/a11.txt duel/j11.bin +duel/a5.txt duel/s3b.txt duel/s5.txt duel/s3h.txt duel/s2.txt &
  wait
  for x in old_$foe a11_$foe; do echo "== $x"; cat duel/t/x_$x.log; echo; done
done
date +%T
