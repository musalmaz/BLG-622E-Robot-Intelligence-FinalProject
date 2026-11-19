#!/bin/bash
# Faz 8: FFS stereo grid (4 scenarios x 2/5/10 mm x {box, disk} x 20 = 480 episodes, seeds 800000-800019) with the learned monitor retrained on
# SGBM data (data/monitor/gru_sgbm.pt), i.e. transfer to a stereo method the monitor never saw. -> results/faz8/stereo/ffs_grip_sgbmmon/<scenario>
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz8/stereo/logs
for sc in empty basic surround broad; do
  out=results/faz8/stereo/ffs_grip_sgbmmon/$sc; log=results/faz8/stereo/logs/ffs_grip_sgbmmon_$sc.log
  for i in $(seq 1 120); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond fixed_grip --grip 20 --perception ffs --scenario $sc --thick 2 5 10 --n 20 --seed0 800000 --max-new 15 --set recovery.model=data/monitor/gru_sgbm.pt --out-dir $out >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
  echo "ffs_grip_sgbmmon/$sc rows=$(cat $out/plan_*.jsonl | wc -l)" >> results/faz8/stereo/logs/progress.txt
done
echo FFS_SGBMMON_DONE >> results/faz8/stereo/logs/progress.txt
