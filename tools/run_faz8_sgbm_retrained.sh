#!/bin/bash
# Faz 8: SGBM tests repeated with the learned monitor retrained on SGBM failure data (data/monitor/gru_sgbm.pt).
#  (a) main grid `sgbm`: 5 thicknesses x {box, disk} x 50 = 500 episodes, seeds 800000-800049  -> results/faz8/sgbm_retrained/
#  (b) stereo grid sgbm/grip/learned: 4 scenarios x 2/5/10 mm x {box, disk} x 20 = 480 -> results/faz8/stereo/sgbm_grip_retrained/<scenario>
cd "$(dirname "$0")/.."
export PYTHONPATH=.
M="recovery.model=data/monitor/gru_sgbm.pt"
run() {  # out, log, extra args...
  out=$1; log=$2; shift 2
  for i in $(seq 1 120); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py "$@" --set $M --seed0 800000 --max-new 15 --out-dir $out >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
mkdir -p results/faz8/logs results/faz8/stereo/logs
run results/faz8/sgbm_retrained results/faz8/logs/sgbm_retrained.log --cond fixed_grip --perception sgbm --n 50
echo "sgbm_retrained rows=$(cat results/faz8/sgbm_retrained/plan_*.jsonl | wc -l)" >> results/faz8/logs/progress.txt
for sc in empty basic surround broad; do
  run results/faz8/stereo/sgbm_grip_retrained/$sc results/faz8/stereo/logs/sgbm_grip_retrained_$sc.log --cond fixed_grip --grip 20 --perception sgbm --scenario $sc --thick 2 5 10 --n 20
  echo "sgbm_grip_retrained/$sc rows=$(cat results/faz8/stereo/sgbm_grip_retrained/$sc/plan_*.jsonl | wc -l)" >> results/faz8/stereo/logs/progress.txt
done
echo SGBM_RETRAINED_DONE >> results/faz8/logs/progress.txt
