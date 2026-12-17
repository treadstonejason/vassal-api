#!/bin/bash
# sexam.sh: old and new Soviet orders, both thinking, against the new Germans who think too (same dice for both)
cd "$(dirname "$0")/.."
new=$1 games=${2:-24} tries=${3:-80}
run(){ EXPECT="duel/a11.txt duel/a5.txt" MORE="duel/sov2_game.txt" JUDGE=duel/j7.bin RIVAL="$tries duel/s5.txt duel/s3b.txt duel/s3h.txt duel/s2.txt" THREADS=6 ./duel/t/deep_x.exe 2 $games $tries $1 duel/a11.txt > duel/t/sx_$2.log 2>&1; }
run duel/s5.txt old & run $new new & wait
for x in old new; do echo "== $x"; cat duel/t/sx_$x.log; echo; done
