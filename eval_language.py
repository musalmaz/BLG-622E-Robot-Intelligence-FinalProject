"""Phase 10: language-commanded scenes. Per scene (target kind, seed): reset, perceive every object on the wide stereo pair, save the
marked overview image, write the three commands (basic / synonym / descriptive), then run the full Phase 9 system (applicability filter,
rule selector, closed loop) on the TARGET. Grounders are scored offline (tools/faz10_grounding.py): an episode succeeds when the grounder
picks the target and the run on the target succeeded (picking a wrong object is a failure).
Resumable: <out-dir>/kitchen_<perception>.jsonl; exits after --max-new episodes, prints 'done' at the end."""
import argparse, json, os
os.environ.setdefault("MUJOCO_GL", "egl")
from pathlib import Path

from thinobj.config import load_config
from thinobj.env.scenarios import scene_override
from thinobj.experiments.runner import make_env
from thinobj.language.commands import commands_for
from thinobj.language.scene_objects import perceive_objects
from thinobj.skills import make_skills
from thinobj.skills.base import depth_cfg
from thinobj.skills.runner import run_skill_episode

THICK = {"book": 3, "pen": 8, "coin": 2, "card": 3, "plate": 3}
p = argparse.ArgumentParser()
p.add_argument("--kinds", nargs="+", default=list(THICK))
p.add_argument("--config", default="configs/final.yaml")
p.add_argument("--perception", default="sgbm", choices=["sgbm", "ffs"])
p.add_argument("--n", type=int, default=20)
p.add_argument("--seed0", type=int, default=1300000)
p.add_argument("--max-new", type=int, default=30)
p.add_argument("--max-steps", type=int, default=2400)
p.add_argument("--no-exec", action="store_true", help="perception, image and commands only (the skill is not run)")
p.add_argument("--out-dir", default="results/faz10")
a = p.parse_args()

out = Path(a.out_dir)
path = out / f"kitchen_{a.perception}{'_noexec' if a.no_exec else ''}.jsonl"
path.parent.mkdir(parents=True, exist_ok=True)
done = {(r["kind"], r["seed"]) for r in map(json.loads, path.read_text().splitlines())} if path.exists() else set()
skills, new = make_skills(), 0
for kind in a.kinds:
    cfg = env = None
    for e in range(a.n):
        seed = a.seed0 + e
        if (kind, seed) in done:
            continue
        if new >= a.max_new:
            print("max-new reached", flush=True)
            os._exit(0)
        new += 1
        if env is None:
            cfg = load_config(a.config, [*scene_override(f"kitchen_{kind}"), f"env.thin.thickness_mm={THICK[kind]}",
                                         "ablation.perception=stereo", f"perception.stereo_method={a.perception}",
                                         "ablation.monitor=rule", "ablation.recovery_on=true"])
            env = make_env(cfg)
        img = out / "images" / f"{kind}_{seed}.png"
        scene = {}

        def hook(env, seed=seed, img=img):
            scene["objects"] = perceive_objects(env, depth_cfg(cfg), seed, image_path=img)
            scene["target_color"] = env.obj_info.get("color", "")
        if a.no_exec:
            env.reseed(seed); env.reset(); hook(env)
            r = dict(seed=seed, success=None, result="not_run", skill=None)
        else:
            r = run_skill_episode(env, cfg, skills, seed, "auto", a.max_steps, on_reset=hook)
        objs = scene["objects"]
        tid = next(o["id"] for o in objs if o["truth"]["target"])
        row = dict(kind=kind, thickness_mm=THICK[kind], target_id=tid, target_color=scene["target_color"], image=str(img),
                   objects=objs, commands=commands_for(kind, scene["target_color"], seed), **r)
        with open(path, "a") as f:
            f.write(json.dumps(row) + "\n")
        print(f"kitchen_{kind} seed {seed} {'OK  ' if row['success'] else 'FAIL'} {str(row['result']):22s} skill={row['skill']} "
              f"target={tid} objs={[(o['id'], o['cls'], o['color']) for o in objs]} cmd={row['commands']['basic']!r}", flush=True)
    if env is not None:
        env.close()
print("done", flush=True)
