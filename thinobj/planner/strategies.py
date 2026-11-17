"""Faz 7: strateji kutuphanesi. VLM / kural planlayici bu stratejilerden birini ve parametrelerini secer.

Strateji = ayni durum makinesi (slide_pinch) + yurutme parametresi onayari. Faz 2 taramasi (docs/faz2_notlar.md) tek bir
`overhang_frac` degerinin hem ince diski (frac >= 0.6) hem kalin kutuyu (frac = 0.4) cozmedigini gosterdi; bu yuzden
stratejiler, nesneyi masa kenarindan ne kadar disari ittigimizi (tasma orani) degistirir."""
from __future__ import annotations

STRATEGY_PRESETS = {
    "slide_pinch_shallow": ["control.overhang_mode=adaptive", "control.overhang_frac=0.4"],
    "slide_pinch_mid":     ["control.overhang_mode=adaptive", "control.overhang_frac=0.6"],
    "slide_pinch_deep":    ["control.overhang_mode=adaptive", "control.overhang_frac=0.8"],
}
FSM_STRATEGY = "slide_pinch"          # hepsi ayni durum makinesini kullanir
DESCRIPTIONS = {
    "slide_pinch_shallow": "push the object only slightly past the table edge (overhang fraction 0.4); safest against pushing the centre of mass over the edge, best for thick objects",
    "slide_pinch_mid":     "push to a medium overhang (fraction 0.6); balanced",
    "slide_pinch_deep":    "push far past the edge (fraction 0.8); needed so the gripper can reach very thin objects, risky for thick ones",
}


FRAC_MIN, FRAC_MAX = 0.3, 0.8         # surekli mod: tarama araligi (results/faz7/frac_*.jsonl)


def frac_name(x: float) -> str:
    return f"frac_{min(max(float(x), FRAC_MIN), FRAC_MAX):.2f}".rstrip("0").rstrip(".")


def is_valid(name: str) -> bool:
    if name in STRATEGY_PRESETS:
        return True
    try:
        return name.startswith("frac_") and FRAC_MIN - 1e-9 <= float(name[5:]) <= FRAC_MAX + 1e-9
    except ValueError:
        return False


def overrides(name: str) -> list[str]:
    """Strateji adi -> cfg onayarlari. `frac_<x>` = surekli tasma orani (adaptive mod)."""
    if name in STRATEGY_PRESETS:
        return list(STRATEGY_PRESETS[name])
    if name.startswith("fixed_"):                 # Faz 8 Slide-like baseline: constant overhang target (mm), no adaptation
        return ["control.overhang_mode=fixed", f"control.overhang_target={float(name[6:]) / 1000}"]
    if name.startswith("grip_"):                  # Faz 7b: geri besleme modu, grip_<mm> = kavrama icin gereken tasma
        return ["control.overhang_mode=feedback", f"control.overhang_grip={float(name[5:]) / 1000}"]
    if is_valid(name):
        return ["control.overhang_mode=adaptive", f"control.overhang_frac={float(name[5:])}"]
    raise KeyError(name)
