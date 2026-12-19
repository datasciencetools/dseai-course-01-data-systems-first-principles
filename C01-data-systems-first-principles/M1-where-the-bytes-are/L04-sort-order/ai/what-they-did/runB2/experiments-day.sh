#!/bin/bash
# DSEAI · Course 1 · Lesson 4 — Sort order is a decision · AI trial run B2 · written by the agent, verbatim (only its machine's paths replaced: /data/tlc/, /work/trial)
# Round 2: one folder per pickup DAY; the row-group cut inside a day swept. Output: experiments-day.log
cd "$(dirname "$0")"
PY=python
run() { name=$1; shift
  $PY rewrite.py ../table/trips.parquet exp/$name "$@" 2>&1 | grep -E "^(files|CHECK)" | sed "s/^/  [$name] /"
  $PY measure.py exp/$name; rm -rf exp/$name; }
{
run d_day_only   --target 0
run d32k         --target 32768
run d16k         --target 16384
run d12k         --target 12288
run d8k          --target 8192
run d6k          --target 6144
run d4k          --target 4096
run d32k_own2k   --target 32768 --own 2048
run d16k_own2k   --target 16384 --own 2048
run d16k_own4k   --target 16384 --own 4096
run d8k_own2k    --target 8192  --own 2048
run d8k_locstats --target 8192  --stats-columns PULocationID
} > experiments-day.log 2>&1
echo EXIT=$? >> experiments-day.log
