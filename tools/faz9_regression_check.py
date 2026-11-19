"""Phase 9.0 regression check: skill path (results/faz9/regression) vs the Phase 8 final system (results/faz8/final/rule), per episode."""
import json
import sys
from pathlib import Path

new = [json.loads(l) for l in Path(sys.argv[1] if len(sys.argv) > 1 else
                                    "results/faz9/regression/skill_edge_slide_sgbm.jsonl").read_text().splitlines()]
old = {(r["shape"], r["thickness_mm"], r["seed"]): r for r in map(json.loads, Path(
    "results/faz8/final/rule/plan_fixed_grip_g20_sgbm.jsonl").read_text().splitlines())}
same = diff = 0
for r in new:
    o = old[(r["shape"], r["thickness_mm"], r["seed"])]
    if (o["success"], o["result"], o["steps"]) == (r["success"], r["result"], r["steps"]):
        same += 1
    else:
        diff += 1
        print("DIFF", r["shape"], r["thickness_mm"], r["seed"], "old", o["result"], o["steps"], "new", r["result"], r["steps"])
app = sum(r["applicable"]["edge_slide"]["ok"] for r in new if r["applicable"])
print(f"identical {same}/{len(new)}, different {diff}; edge_slide applicable in {app}/{len(new)}; "
      f"success new {sum(r['success'] for r in new)} old {sum(old[(r['shape'], r['thickness_mm'], r['seed'])]['success'] for r in new)}")
