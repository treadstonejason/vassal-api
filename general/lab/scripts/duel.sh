#!/bin/bash
# The two sides train against each other in turns. Waits for the first Soviet round, then goes on by itself.
cd "$(dirname "$0")/.."
export THREADS=11
until grep -q finished duel/s2.log; do sleep 5; done
nice -n 19 ./tune3.exe 1 18 duel/a3.txt a1g.txt duel/s2.txt duel/s2.txt s1u.txt s1r.txt - s1.txt > duel/a3.log 2>&1
nice -n 19 ./tune3.exe 2 8 duel/s3.txt duel/s2.txt duel/a3.txt duel/a3.txt a1g.txt > duel/s3.log 2>&1
nice -n 19 ./tune3.exe 1 18 duel/a4.txt duel/a3.txt duel/s3.txt duel/s3.txt duel/s2.txt s1u.txt - s1.txt > duel/a4.log 2>&1
for a in a1.txt a1g.txt duel/a3.txt duel/a4.txt; do for s in - s1.txt s1u.txt s1r.txt duel/s2.txt duel/s3.txt; do echo "$a v $s"; g=""; [ $a = a1.txt ] && g="Gmany=0"; nice -n 19 ./match.exe 3000 $a $s $g; done; done > duel/table.txt 2>&1
echo done
