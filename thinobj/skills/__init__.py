"""Phase 9: skill library and selection (docs/faz9_yol_haritasi.md)."""
from .axial_extract import AxialExtract
from .base import Applicability, GripperSpec, SceneFeatures, Skill, features_from_state, probe_features, sim_features
from .direct_pinch import DirectPinch
from .edge_slide import EdgeSlide
from .rim_lift import RimLift

# formulation §3 initial ranking: direct pinch > axial extraction > wall lean > edge slide (fewer contacts and steps first).
# Only the registered skills take part; A, B, D are added in 9.3-9.5.
PRIORITY = ["direct_pinch", "rim_lift", "axial_extract", "wall_lean", "edge_slide"]


def make_skills(g: GripperSpec | None = None) -> dict:
    g = g or GripperSpec()
    return {s.name: s for s in (DirectPinch(g), RimLift(g), AxialExtract(g), EdgeSlide(g))}


def applicable_skills(skills: dict, f: SceneFeatures, cfg, g: GripperSpec | None = None) -> dict:
    """name -> Applicability for every registered skill."""
    return {n: s.applicable(f, g, cfg) for n, s in skills.items()}


def select_priority(app: dict, order=PRIORITY):
    """Fixed-priority selector (the 9.7 rule baseline): the first applicable skill in `order`, None = no skill applies (reported as
    infeasible)."""
    for n in order:
        if n in app and app[n].ok:
            return n
    return None
