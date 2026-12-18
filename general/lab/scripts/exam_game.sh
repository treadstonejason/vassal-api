#!/bin/bash
# exam_game.sh <deep program> <own plan> <soviet plan> <name> [games] [tries] [threads]
# The Germans with look-ahead as in the game (the files of python/general: expected foes, judge, the plans for an open
# Leningrad) against a Soviet who thinks too (RIVAL), the same dice for every run (seeds from 700000).
# Runs anywhere (Linux cloud session or Git Bash on the PC): build deep first (`bash general/build.sh deep`).
# FIRST: the first seed (default 700000). FOES: the Soviets the Germans expect (default: python/general/foe*.txt and -). OWNOPEN / JUDGEFILE: another plan for an open Leningrad / another judge. Paths are taken from where you are; the log exam_<name>.log is written there.
# Example (from general/): bash lab/scripts/exam_game.sh ./deep.exe lab/plans/a11.txt lab/plans/s6.txt a11_s6 24 80 4
G="$(cd "$(dirname "$0")/../../../python/general" && pwd)"
deep=$1 own=$2 foe=$3 name=$4 games=${5:-24} tries=${6:-80} threads=${7:-4}
OWNOPEN=${OWNOPEN:-$G/open_axis.txt} JUDGEFILE=${JUDGEFILE:-$G/judge.bin}
EXPECT="${FOES:-$G/foe1.txt $G/foe2.txt $G/foe3.txt -}" JUDGE=$JUDGEFILE RIVAL="$tries" THREADS=$threads \
OPEN="$OWNOPEN $G/open_judge.bin +$G/open_axis2.txt $G/open_foe1.txt $G/open_foe2.txt $G/open_foe3.txt $G/open_foe4.txt" \
  "$deep" 1 "$games" "$tries" "$own" "$foe" ${FIRST:-700000} > "exam_$name.log" 2>&1
tail -2 "exam_$name.log"
