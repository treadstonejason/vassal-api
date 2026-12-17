#!/bin/bash
# which idea helps the Germans most against the Soviets of the game (s5, s3b)?
cd "$(dirname "$0")/.."
G=duel/newgen; export THREADS=11
export GUESS="$G/foe1.txt $G/foe2.txt $G/foe3.txt -"
nice -n 12 duel/t/gain8.exe 1 foes 88 2500 600 $G/axis.txt $G/judge.bin $G/soviet/soviet.txt $G/soviet/soviet2.txt
export GUESS="$G/open_foe1.txt $G/open_foe2.txt $G/open_foe3.txt $G/open_foe4.txt"
nice -n 12 duel/t/gain8.exe 1 foes 88 2500 600 $G/axis.txt $G/judge.bin $G/soviet/soviet.txt $G/soviet/soviet2.txt
nice -n 12 duel/t/gain8.exe 1 think 88 2500 600 $G/axis.txt $G/judge.bin $G/soviet/soviet.txt $G/soviet/soviet2.txt
nice -n 12 duel/t/gain8.exe 1 far 88 2500 600 $G/axis.txt $G/judge.bin $G/soviet/soviet.txt $G/soviet/soviet2.txt
