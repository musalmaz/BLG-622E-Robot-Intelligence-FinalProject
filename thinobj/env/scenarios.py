"""Faz 8: DexDiff-like scenario presets (config overrides). See docs/faz8_dexdiff_notlar.md.
DexDiff (Basic, Empty, Broad, Surround) is only reproduced approximately: robosuite/MuJoCo, our Panda mount and our thin objects.

Phase 9.1: skill scenes (formulation §4, docs/faz9_yol_haritasi.md). Each = config overrides + the expected skill.
`thickness_mm` keeps its meaning per shape: box/disk thickness, pen diameter, plate base thickness."""
SCENARIOS = ("basic", "empty", "broad", "surround")


def override(name: str) -> list:
    if name not in SCENARIOS:
        raise KeyError(name)
    return [f"env.thin.scenario={name}"]


TOP = "env.thin.stereo_top=true"      # overhead stereo pair (9.2); flat_table keeps the Phase 8 model unchanged
SKILL_SCENES = {
    # scene: (overrides, expected skill, default thicknesses mm)
    "flat_table":  (["env.thin.scenario=empty"], "edge_slide", [2, 3, 5, 7, 10]),                        # book / disk on an open table (C)
    "pen_table":   (["env.thin.shape=pen", "env.thin.scenario=empty", TOP], "direct_pinch", [6, 8, 10]),       # pen / straw lying (A)
    "plate_table": (["env.thin.shape=plate", "env.thin.scenario=empty", TOP, "env.thin.gripper_kp=20000"], "rim_lift", [3]),   # service plate, lifted from below its rim
    "pen_holder":  (["env.thin.shape=pen", "env.thin.scenario=holder", TOP], "axial_extract", [8, 10]),        # pen in a holder (B)
    "card_drawer": (["env.thin.shape=box", "env.thin.scenario=drawer", TOP], "wall_lean", [2, 3, 5]),          # card / book in a drawer (D)
}


def scene_override(name: str) -> list:
    return list(SKILL_SCENES[name][0])
