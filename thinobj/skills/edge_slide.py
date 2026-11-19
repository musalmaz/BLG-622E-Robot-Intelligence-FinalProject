"""Skill C: edge slide (push to the free table edge, pinch the overhang). The Phase 0-8 system, unchanged, behind the skill interface."""
from __future__ import annotations

from .base import Applicability, GripperSpec, SceneFeatures, Skill
from ..control.fsm import STRATEGIES
from ..control.recovery import EDGE_SLIDE_RECOVERY

PUSH_START_BACK = 0.020         # primitives.slide: pusher start = centre - back_extent - this (y)
# Elbow (joint 4) limit: with the Phase 8 mount (base y=0.72, z=0.22) a pusher start below y ~0.125-0.13 saturates the joint, the pusher
# rises and never touches the object (docs/faz8_dexdiff_notlar.md, Broad). 0.13 = the measured boundary.
REACH_Y_MIN = 0.13


class EdgeSlide(Skill):
    name = "edge_slide"
    description = ("push the flat object toward the free table edge until it overhangs enough for the fingers, then pinch the "
                   "overhang from the side and lift; needs a reachable free edge with nothing in the way")
    recovery = EDGE_SLIDE_RECOVERY

    def __init__(self, g: GripperSpec | None = None, reach_y_min: float = REACH_Y_MIN):
        self.g = g or GripperSpec()
        self.reach_y_min = reach_y_min

    def applicable(self, f: SceneFeatures, g: GripperSpec | None, cfg) -> Applicability:
        """Formulation §2.C, with the constants of the running system:
          overhang range  o_min = l_c (the feedback target overhang_grip)  <=  o_max = back_extent - overhang_max_com (the COM cap of
                          primitives.overhang_goal); an empty range = the object is too short (a coin)
          reachable       the pusher start y (centre - back_extent - 2 cm) >= the elbow-limit boundary
          free edge       nothing between the object and the edge (unknown until 9.2 = assumed free)
          on the table    centre inside the edge
          flat            cross-section flat (a pushed round rod rolls; never tested)
        h_e < h_min is NOT a condition here: a thick object can still be slid; preferring the direct pinch (A) when h_e >= h_min is the
        selector's ranking, so C stays available as a fallback."""
        g = g or self.g
        m = {
            "overhang_range": (f.back_extent - cfg.control.overhang_max_com) - g.l_c,
            "reach": (f.pos[1] - f.back_extent - PUSH_START_BACK) - self.reach_y_min,
            "on_table": f.d_edge,
        }
        reasons = [k for k, v in m.items() if v < 0]
        if f.edge_blocked:
            reasons.append("edge_blocked")
        if f.cross_section != "flat":           # a pushed round rod rolls; the slide-and-pinch was only built and tested on flat objects
            reasons.append("cross_section_" + f.cross_section)
        m["h_e_below_h_min"] = g.h_min(f.cross_section) - f.h_e              # information only (see above)
        return Applicability(not reasons, reasons, {k: float(v) for k, v in m.items()})

    def overrides(self, f, cfg) -> list[str]:
        # feedback mode: push until the measured overhang reaches l_c (capped by the COM limit), Phase 7b / 8 final system
        return ["control.overhang_mode=feedback", f"control.overhang_grip={self.g.l_c}"]

    def phases(self) -> list:
        return list(STRATEGIES["slide_pinch"])
