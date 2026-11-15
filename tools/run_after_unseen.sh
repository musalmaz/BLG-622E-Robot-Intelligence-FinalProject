#!/bin/bash
# Faz 5/6 test_unseen yenilemesi bitince 7b geri besleme taramasini surdurur.
cd "$(dirname "$0")/.."
until [ -f results/faz6/finished_unseen_rerun.txt ]; do sleep 60; done
exec tools/run_grip_sweep.sh
