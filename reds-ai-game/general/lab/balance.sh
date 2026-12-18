#!/bin/bash
# balance.sh <rounds> <minutes per stint> <red start> <white start>: trains both sides in turn, each
# against the other side's two newest plans, and after every round plays the newest Red against the
# newest White on 3000 fresh campaign games (1918-21) and 1500 of 1918-19: the balance (the user expects
# Reds to win about 3 games in 4 with good play on both sides). Plans: lab/plans/bR<n>.txt, bW<n>.txt.
N=${1:-3}; M=${2:-20}
cd "$(dirname "$0")/.."
P=lab/plans
cp "$3" $P/bR0.txt; cp "$4" $P/bW0.txt
LOG=lab/balance_$(date +%Y-%m-%d_%H%M).txt
say(){ echo "== $*" | tee -a "$LOG"; }
say "balance.sh $N rounds, $M min a stint, from $3 and $4, $(date)"
for i in $(seq 1 $N); do
  j=$((i-1)); k=$((i>1?i-2:0))
  say "round $i: White against red $j and red $k"
  ./tune white "$M" $P/bW$i.txt $P/bW$j.txt $P/bR$j.txt $P/bR$k.txt 2>&1 | grep -E "start:|now:|end:|kept:" | tee -a "$LOG"
  say "round $i: Red against white $i and white $j"
  ./tune red "$M" $P/bR$i.txt $P/bR$j.txt $P/bW$i.txt $P/bW$j.txt 2>&1 | grep -E "start:|now:|end:|kept:" | tee -a "$LOG"
  say "round $i: red $i v white $i"
  ./match 3000 $P/bR$i.txt $P/bW$i.txt 800000000 1918-21 | tee -a "$LOG"
  ./match 1500 $P/bR$i.txt $P/bW$i.txt 810000000 1918-19 | tee -a "$LOG"
done
say "done $(date)"
