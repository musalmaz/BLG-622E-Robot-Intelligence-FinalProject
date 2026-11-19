"""Phase 9: skill-based evaluation. --skill <name> runs that skill on every scene (scene x skill matrix, regression); --skill auto selects
among the applicable skills (fixed priority for now, 9.7 adds the VLM / learned selectors).
Resumable: <out-dir>/skill_<skill>_<perception>.jsonl; exits after --max-new episodes (memory leak), prints 'done' at the end."""
import argparse, json, os
os.environ.setdefault("MUJOCO_GL", "egl")
from pathlib import Path

from thinobj.config import load_config
from thinobj.env.pools import override as pool_override
from thinobj.env.scenarios import SKILL_SCENES, scene_override, override as scenario_override
from thinobj.experiments.runner import make_env
from thinobj.skills import make_skills
from thinobj.skills.runner import run_skill_episode

p = argparse.ArgumentParser()
p.add_argument("--skill", default="auto", help="registered skill name or 'auto'")
p.add_argument("--config", default="configs/final.yaml")
p.add_argument("--perception", default="sgbm", choices=["oracle", "noisy_depth", "sgbm", "ffs"])
p.add_argument("--monitor", default="rule", choices=["learned", "rule", "none"])
p.add_argument("--no-recovery", action="store_true")
p.add_argument("--no-probe", action="store_true", help="named skill only: skip the scene probe (no features / applicability logged)")
p.add_argument("--pool", default=None)
p.add_argument("--scenario", default="empty", choices=["basic", "empty", "broad", "surround"])
p.add_argument("--scene", default=None, choices=sorted(SKILL_SCENES), help="Phase 9.1 skill scene (overrides --scenario)")
p.add_argument("--set", nargs="*", default=[])
p.add_argument("--shapes", nargs="+", default=["box", "disk"])
p.add_argument("--thick", type=int, nargs="+", default=[2, 3, 5, 7, 10])
p.add_argument("--n", type=int, default=20)
p.add_argument("--seed0", type=int, default=900000)
p.add_argument("--max-new", type=int, default=15)
p.add_argument("--max-steps", type=int, default=2400)
p.add_argument("--out-dir", default="results/faz9")
a = p.parse_args()

skills = make_skills()
assert a.skill == "auto" or a.skill in skills, f"unknown skill {a.skill!r}; registered: {sorted(skills)}"
path = Path(a.out_dir) / (f"skill_{a.skill}_{a.perception}.jsonl" if a.scene is None else f"{a.scene}_{a.skill}_{a.perception}.jsonl")
path.parent.mkdir(parents=True, exist_ok=True)
done = set()
if path.exists():
    done = {(r["shape"], r["thickness_mm"], r["seed"]) for r in map(json.loads, path.read_text().splitlines())}

env_cache, new = {}, 0
for shape in a.shapes:
    for th in a.thick:
        for e in range(a.n):
            seed = a.seed0 + e
            if (shape, th, seed) in done:
                continue
            if new >= a.max_new:
                print("max-new reached", flush=True)
                os._exit(0)
            new += 1
            if (shape, th) not in env_cache:
                for _, (_, old) in env_cache.items():
                    old.close()
                env_cache.clear()
                cfg = load_config(a.config, [f"env.thin.thickness_mm={th}", f"env.thin.shape={shape}",
                                             *(["ablation.perception=" + a.perception] if a.perception in ("oracle", "noisy_depth") else
                                               ["ablation.perception=stereo", f"perception.stereo_method={a.perception}"]),
                                             *(pool_override(a.pool) if a.pool else []),
                                             *(scene_override(a.scene) if a.scene else scenario_override(a.scenario)), *a.set,
                                             f"ablation.monitor={a.monitor}", f"ablation.recovery_on={str(not a.no_recovery).lower()}"])
                env_cache[(shape, th)] = (cfg, make_env(cfg))
            cfg, env = env_cache[(shape, th)]
            r = run_skill_episode(env, cfg, skills, seed, a.skill, a.max_steps, probe=not a.no_probe)
            row = dict(shape=shape, thickness_mm=th, scene=a.scene, **r)
            with open(path, "a") as f:
                f.write(json.dumps(row) + "\n")
            app = ",".join(f"{n}:{'ok' if v['ok'] else '/'.join(v['reasons'])}" for n, v in row["applicable"].items())
            ex = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.get("info", {}).items()}
            print(f"{a.scene or a.skill} {shape} {th}mm seed {seed} {'OK  ' if row['success'] else 'FAIL'} {str(row['result']):22s} "
                  f"skill={row['skill']} [{app}] {ex}", flush=True)
for _, (_, old) in env_cache.items():
    old.close()
print("done", flush=True)
