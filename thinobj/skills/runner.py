"""Phase 9: one episode = probe the scene -> applicability of every skill -> select -> run the selected skill (closed loop)."""
from __future__ import annotations

import numpy as np

from ..control.arm import ArmController
from ..control.fsm import Ctx, StrategyFSM
from ..control.recovery import ClosedLoopFSM, make_monitor
from . import applicable_skills, probe_features, select_priority


def prepare_skill_episode(env, cfg, skills: dict, seed: int, skill: str = "auto", probe: bool = True, grasp_offset=None,
                          on_reset=None):
    """Reset, probe the scene, select. Returns (ctx, fsm, row): fsm is None when no skill applies (row result `infeasible`) or when a
    forced skill cannot run on this scene at all (`not_executable`: features it needs are missing, e.g. B without a holder).
    on_reset(env): called right after the reset (9.7: save the scene image for the VLM selector)."""
    env.reseed(seed)
    obs = env.reset()
    if on_reset is not None:
        on_reset(env)
    ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
    # the monitor (torch/CUDA for the learned one) must be built BEFORE the first perception render, or the EGL context breaks
    monitor = make_monitor(cfg) if cfg.ablation.recovery_on else None
    feats, app = None, {}
    if probe or skill == "auto":
        feats = probe_features(ctx, seed)
        app = applicable_skills(skills, feats, cfg)
    ctx.feat = feats
    chosen = select_priority(app) if skill == "auto" else skill
    row = dict(seed=seed, skill_req=skill, skill=chosen, features=feats.to_dict() if feats else None,
               applicable={n: dict(ok=a.ok, reasons=a.reasons, margins=a.margins) for n, a in app.items()})
    if chosen is None:
        return ctx, None, dict(row, success=False, result="infeasible", steps=0, log=[])
    sk = skills[chosen]
    if feats is not None and not sk.executable(feats):
        return ctx, None, dict(row, success=False, result="not_executable", steps=0, log=[])
    sk.configure(cfg, feats)
    if grasp_offset is not None:
        ctx.grasp_offset = np.asarray(grasp_offset, float)    # 9.6: deliberate first-attempt grasp error
    if cfg.ablation.recovery_on and sk.recovery is not None:
        fsm = ClosedLoopFSM(ctx, sk.phases(), monitor, spec=sk.recovery)
    elif cfg.ablation.recovery_on:                           # Phase 9 skills: rule monitor + re-measure / re-select / restart (9.6)
        from .closed_loop import SkillLoop
        fsm = SkillLoop(ctx, skills, chosen, max_retries=cfg.recovery.max_per_type, monitor=cfg.ablation.monitor != "none", seed=seed,
                        reselect=(skill == "auto"))
    else:
        fsm = StrategyFSM(ctx, sk.phases())
    return ctx, fsm, row


def finish_row(env, ctx, fsm, row, steps):
    info = {k: v for k, v in ctx.info.items() if isinstance(v, (int, float, str, bool))}
    return dict(row, success=bool(env._check_success()), result=fsm.result, steps=steps, log=getattr(fsm, "log", []), info=info)


def run_skill_episode(env, cfg, skills: dict, seed: int, skill: str = "auto", max_steps: int = 2400, probe: bool = True,
                      grasp_offset=None, on_reset=None) -> dict:
    """`skill`: a registered skill name (run it whatever the applicability says, the regression / scene x skill matrix mode) or
    `auto` (fixed-priority selector; no applicable skill -> the episode is reported as `infeasible` without moving the arm)."""
    ctx, fsm, row = prepare_skill_episode(env, cfg, skills, seed, skill, probe, grasp_offset, on_reset)
    if fsm is None:
        return row
    steps = 0
    while steps < max_steps:
        act = fsm.step()
        if act is None:
            break
        obs, *_ = env.step(act)
        ctx.obs = obs
        steps += 1
    return finish_row(env, ctx, fsm, row, steps)
