#!/bin/bash
# Cloth skill G on random difficulty (thinobj/env/cloth.py randomize), full pipeline, 4 seed shards, JOBS (2) at a time (osmesa, no GPU), resumable.
# Each process is limited to MEM (4G): over it only that process is killed and its loop restarts it (4 unlimited processes froze the 15 GB laptop).
# Only round 0 was run (2026-12-08); its models were evaluated with tools/run_cloth_final.sh instead of the rest of this script.
# Steps:
# round 0 (random theta, seeds 810000+) -> train -> round 1 (70 % model, 820000+) -> train -> evaluation (830000+, paired over conditions).
#   tools/run_cloth_hard.sh   -> data/cloth_hard, results/cloth_hard/<shard>/<cond>.jsonl, log data/cloth_hard/pipeline.log
cd "$(dirname "$0")/.."
export PYTHONPATH=. MUJOCO_GL=osmesa PYOPENGL_PLATFORM=osmesa OMP_NUM_THREADS=2
D=data/cloth_hard; R=results/cloth_hard
mkdir -p $D $R
py() { systemd-run --user --scope -q -p MemoryMax=${MEM:-4G} nice -n 10 conda run --no-capture-output -n robosuite_env python "$@"; }
slot() { while [ "$(jobs -rp | wc -l)" -ge ${JOBS:-2} ]; do wait -n; done; }   # wait for a free process slot
collect() {   # out, seed0, per shard, policy
  mkdir -p $1
  for i in 0 1 2 3; do
    slot
    ( for k in $(seq 1 30); do
        py tools/cloth_collect.py --hard --max-new 12 --n $3 --seed0 $(($2 + i * 1000)) --policy $4 --out $1 >> $1/run$i.log 2>&1
        tail -n 5 $1/run$i.log | grep -q '^done' && break
      done ) &
  done
  wait
  echo "$(date +%H:%M) $1 episodes $(ls $1/ep_*.pkl | wc -l)" >> $D/pipeline.log
  [ "$(ls $1/ep_*.pkl | wc -l)" = $(($3 * 4)) ] || exit 1
}
collect $D/r0 810000 ${N0:-120} random
if [ ! -f $D/recovery_round0.pkl ]; then
  MUJOCO_GL=egl PYOPENGL_PLATFORM=egl py tools/cloth_train.py --data $D/r0 --out $D --confirm 3 5 8 12 > $D/train_round0.log 2>&1 || exit 1
  cp $D/recovery.pkl $D/recovery_round0.pkl
fi
collect $D/r1 820000 ${N1:-80} mixed:$D/recovery_round0.pkl:0.7
MUJOCO_GL=egl PYOPENGL_PLATFORM=egl py tools/cloth_train.py --data $D/r0 $D/r1 --out $D --confirm 3 5 8 12 > $D/train_round1.log 2>&1 || exit 1
for c in open repeat learned learned1 rule; do
  for i in 0 1 2 3; do
    slot
    ( for k in $(seq 1 8); do
        py tools/cloth_eval.py --hard --max-new 12 --cond $c --models $D --n ${NE:-25} --seed0 $((830000 + i * 1000)) --out $R/s$i > $R/$c.s$i.log 2>&1
        grep -q '^done' $R/$c.s$i.log && break
      done ) &
  done
  wait
  echo "$(date +%H:%M) eval $c $(cat $R/s?/$c.jsonl | grep -c '"success": true')/$(cat $R/s?/$c.jsonl | wc -l)" >> $D/pipeline.log
done
