#!/bin/bash
# train.sh [minutes per stint]: trains both sides in turn with tune, each against the other side's
# newest plan and its usual weights, then measures the result. Plans go to lab/plans/, the log to
# lab/train_<date>.txt. Run from general/ after build.sh tune match.
M=${1:-30}
cd "$(dirname "$0")/.."
P=lab/plans
LOG=lab/train_$(date +%Y-%m-%d_%H%M).txt
say(){ echo "== $*" | tee -a "$LOG"; }
say "train.sh $M min a stint, $(date)"
say "red 1: against the usual White";            ./tune red   "$M" $P/r1.txt -        -              | tee -a "$LOG"
say "white 1: against red 1 and the usual Red";  ./tune white "$M" $P/w1.txt -        $P/r1.txt -    | tee -a "$LOG"
say "red 2: against white 1 and the usual White";./tune red   "$M" $P/r2.txt $P/r1.txt $P/w1.txt -   | tee -a "$LOG"
say "white 2: against red 2, red 1, usual Red";  ./tune white "$M" $P/w2.txt $P/w1.txt $P/r2.txt $P/r1.txt - | tee -a "$LOG"
say "measure on fresh games (seeds 900000000 on)"
for pair in "- -" "$P/r2.txt -" "- $P/w2.txt" "$P/r2.txt $P/w2.txt" "$P/r1.txt $P/w2.txt" "$P/r2.txt $P/w1.txt"; do
  set -- $pair; echo "-- red $1, white $2" | tee -a "$LOG"; ./match 4000 $1 $2 900000000 mix | tee -a "$LOG"
done
say "done $(date)"
