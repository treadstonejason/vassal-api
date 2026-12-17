#!/bin/bash
# exam.sh <name> <before|new> <games> <tries> <threads> <own> <judge> <open own> <open judge> <open foes...>: against a Soviet like the user who thinks too
cd "$(dirname "$0")/.."
n=$1 e=$2 g=$3 t=$4 th=$5 own=$6 j=$7 oo=$8 oj=$9; shift 9
EXPECT="duel/s2.txt s1u.txt -" ; export EXPECT
THREADS=$th JUDGE=$j OPEN="$oo $oj $*" RIVAL="$t" ./duel/t/deep_$e.exe 1 $g $t $own ${FOE:-duel/s3h.txt} > duel/t/x_$n.log 2>&1
