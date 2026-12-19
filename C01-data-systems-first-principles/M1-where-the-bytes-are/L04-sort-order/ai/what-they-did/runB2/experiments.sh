#!/bin/bash
# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# Round 1 (month folders, run with the first version of rewrite.py/queries.py -- its flags and the month-folder
# queries have since changed, so it does not re-run as is). Results: experiments.log, summarised in MEASUREMENTS.md
cd "$(dirname "$0")"
PY=python
run() { name=$1; shift
  $PY rewrite.py ../table/trips.parquet exp/$name "$@" 2>&1 | grep -E "^(rows|files|CHECK)" | sed "s/^/  [$name] /"
  $PY measure.py exp/$name; rm -rf exp/$name; }
{
run day_only        --target 0
run t32k            --target 32768
run t16k            --target 16384
run t8k             --target 8192
run t4k             --target 4096
run t16k_onefile    --target 16384 --no-partition
run t16k_allstats   --target 16384 --stats all
run t16k_zstd3      --target 16384 --level 3
run t16k_zstd19     --target 16384 --level 19
} > experiments.log 2>&1
echo EXIT=$? >> experiments.log
