#!/bin/bash
# Phase 9.7: compare the selectors on the matrix. One VLM per process, the other models unloaded first (two 3-4 GB models in RAM at once
# made most calls fail in the first run). Responses are cached (results/faz9/selector_cache), so a rerun only asks what is missing.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
unload() { for m in gemma3:latest qwen2.5vl:3b; do curl -s http://localhost:11434/api/generate -d "{\"model\": \"$m\", \"keep_alive\": 0}" >/dev/null; done; }
for m in gemma3:latest qwen2.5vl:3b; do
  unload
  nice -n 10 conda run --no-capture-output -n robosuite_env python tools/faz9_selectors.py --vlm $m \
    --out results/faz9/selectors_${m%%:*}.json > results/faz9/selectors_${m%%:*}.log 2>&1
done
unload
echo SELECTORS_DONE >> results/faz9/selectors_qwen2.5vl.log
