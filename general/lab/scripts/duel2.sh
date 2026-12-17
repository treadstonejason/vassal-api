#!/bin/bash
cd "$(dirname "$0")/.."
export THREADS=11
nice -n 19 ./tune3.exe 2 8 duel/s3.txt duel/s2.txt duel/a3.txt > duel/s3.log 2>&1
nice -n 19 ./tune3.exe 1 15 duel/a4.txt duel/a3.txt duel/s3.txt duel/s3.txt duel/s2.txt s1u.txt - s1.txt > duel/a4.log 2>&1
for a in duel/a3.txt duel/a4.txt; do for s in - s1.txt s1u.txt duel/s2.txt duel/s3.txt; do echo "$a v $s"; nice -n 19 ./match.exe 3000 $a $s; done; done > duel/table2.txt 2>&1
cat duel/table2.txt
