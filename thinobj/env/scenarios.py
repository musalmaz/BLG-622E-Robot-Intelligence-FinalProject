"""Faz 8: DexDiff-like scenario presets (config overrides). See docs/faz8_dexdiff_notlar.md.
DexDiff (Basic, Empty, Broad, Surround) is only reproduced approximately: robosuite/MuJoCo, our Panda mount and our thin objects.

Phase 9.1: skill scenes (formulation §4, docs/faz9_yol_haritasi.md). Each = config overrides + the expected skill.
`thickness_mm` keeps its meaning per shape: box/disk thickness, pen diameter, plate base thickness."""
SCENARIOS = ("basic", "empty", "broad", "surround")


def override(name: str) -> list:
    if name not in SCENARIOS:
        raise KeyError(name)
    return [f"env.thin.scenario={name}"]


# Phase 9.4: the Phase 8 mount (base z 0.22, 58 cm below the table) is built for the edge slide's under-edge pinch; over a pen holder
# the hand then reaches only ~10-14 cm above the table, below a pen tip (12-16 cm). The holder scene raises the base by 30 cm (user
# decision: scene-specific mount; docs/faz9_notlar.md). The other scenes keep the Phase 8 mount.
HIGH_MOUNT = "env.thin.robot_base_z=0.52"
TOP = "env.thin.stereo_top=true"      # overhead stereo pair (9.2); flat_table keeps the Phase 8 model unchanged
SKILL_SCENES = {
    # scene: (overrides, expected skill, default thicknesses mm)
    "flat_table":  (["env.thin.scenario=empty"], "edge_slide", [2, 3, 5, 7, 10]),                        # book / disk on an open table (C)
    "pen_table":   (["env.thin.shape=pen", "env.thin.scenario=empty", TOP], "direct_pinch", [6, 8, 10]),       # pen / straw lying (A)
    "plate_table": (["env.thin.shape=plate", "env.thin.scenario=empty", TOP, "env.thin.gripper_kp=20000"], "rim_lift", [3]),   # service plate, lifted from below its rim
    "pen_holder":  (["env.thin.shape=pen", "env.thin.scenario=holder", TOP, "env.thin.gripper_kp=20000", HIGH_MOUNT], "axial_extract", [8, 10]),        # pen in a holder (B)
    "card_drawer": (["env.thin.shape=box", "env.thin.scenario=drawer", TOP], "wall_lean", [2, 3, 5]),          # card / book in a drawer (D)
    # 9.5b (user request): a WIDE drawer, enclosed on all four sides, wide enough for the hand: back wall close behind the object (the
    # stop), side walls 7-8 cm away, front (robot-side) wall 10-12 cm away so a pitched hand reaches in over it; raised mount (reach).
    "wide_drawer": (["env.thin.shape=box", "env.thin.scenario=drawer", TOP, HIGH_MOUNT, "env.thin.yaw_range_deg=[0,0]",
                     "env.thin.drawer_gap=[0.015,0.03]", "env.thin.drawer_gap_x=[0.07,0.08]", "env.thin.drawer_gap_front=[0.10,0.12]"],
                    "wall_lean", [2, 5]),
    # 9.8: short objects at the limit of C. C needs a non-empty overhang range: o_min = 20 mm <= back extent (along the push) - 2 mm,
    # so a back extent >= 22 mm; A needs h >= h_min (7 mm). Coin and small card: expected infeasible (reported, arm not moved).
    # Short card: the boundary (C applies at most yaws: back extent up to the circumradius 20-27 mm).
    "coin_table":  (["env.thin.shape=disk", "env.thin.scenario=empty", "env.thin.disk_radius=0.0125"], None, [2, 3]),   # coin, 21-29 mm
    # object_style=plain: the default style (book) sizes every box from book_half_xy and ignores box_half_xy
    "small_card":  (["env.thin.shape=box", "env.thin.scenario=empty", "env.thin.object_style=plain", "env.thin.box_half_xy=[0.015,0.010]"],
                    None, [2, 3]),                                                                                    # 26-35 x 17-23 mm
    "short_card":  (["env.thin.shape=box", "env.thin.scenario=empty", "env.thin.object_style=plain", "env.thin.box_half_xy=[0.020,0.0125]"],
                    "edge_slide", [2, 3]),                                                                            # 34-46 x 21-29 mm
}

# Phase 10: language-commanded scenes ("kitchen counter"): the target scene of each kind plus 3 coloured distractors (a same-kind twin in
# another colour for pens, coins and cards). The target is sampled exactly as in the base scene at the same seed (separate rng stream).
DISTR = "env.thin.distractors=3"
KITCHEN_BASE = {"book": "flat_table", "pen": "pen_table", "coin": "coin_table", "card": "small_card", "plate": "plate_table"}
KITCHEN_EXPECTED = {"book": "edge_slide", "pen": "direct_pinch", "coin": "direct_pinch", "card": "direct_pinch", "plate": "rim_lift"}
for _k, _b in KITCHEN_BASE.items():
    SKILL_SCENES[f"kitchen_{_k}"] = (SKILL_SCENES[_b][0] + [DISTR], KITCHEN_EXPECTED[_k], SKILL_SCENES[_b][2])


def scene_override(name: str) -> list:
    return list(SKILL_SCENES[name][0])
