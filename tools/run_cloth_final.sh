#!/bin/bash
# Cloth skill G, final comparison on random difficulty: 100 fresh seeds (831000-834024, 4 shards of 25), paired over conditions, models of
# round 0 only (data/cloth_hard). Single pinch with 2 / 3.5 mm press, then 3.5 mm with monitor (width rule / GRU, P(fail) > 0.97) x
# recovery (nominal pinch again / learned success model). JOBS (2) processes, MEM (4G) each, resumable.
#   tools/run_cloth_final.sh   -> results/cloth_final/s<shard>/<tag>.jsonl, results/cloth_final/progress.log; table: tools/cloth_table.py
cd "$(dirname "$0")/.."
export PYTHONPATH=. MUJOCO_GL=osmesa PYOPENGL_PLATFORM=osmesa OMP_NUM_THREADS=2
R=${R:-results/cloth_final}; N=${N:-25}; S=${S:-831000}
mkdir -p $R
slot() { while [ "$(jobs -rp | wc -l)" -ge ${JOBS:-2} ]; do wait -n; done; }
run() {   # tag, eval arguments
  local tag=$1; shift
  for i in 0 1 2 3; do
    slot
    ( for k in $(seq 1 8); do
        systemd-run --user --scope -q -p MemoryMax=${MEM:-4G} nice -n 10 conda run --no-capture-output -n robosuite_env python tools/cloth_eval.py \
          --hard --max-new 12 --models data/cloth_hard --n $N --seed0 $((S + i * 1000)) --out $R/s$i --tag $tag "$@" >> $R/$tag.s$i.log 2>&1
        tail -n 3 $R/$tag.s$i.log | grep -q '^done' && break
      done ) &
  done
  wait
  echo "$(date +%H:%M) $tag $(cat $R/s?/$tag.jsonl | grep -c '"success": true')/$(cat $R/s?/$tag.jsonl | wc -l)" >> $R/progress.log
}
run open_p2 --cond open --press 2
run open_p35 --cond open --press 3.5
run rule_repeat --cond rule_repeat --press 3.5
run gru_repeat --cond repeat --press 3.5 --p-fail 0.97
run rule_learned --cond rule --press 3.5
run gru_learned --cond learned --press 3.5 --p-fail 0.97
echo finished >> $R/progress.log
