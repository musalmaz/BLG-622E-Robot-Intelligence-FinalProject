"""Faz 8: DexDiff-like scenario presets (config overrides). See docs/faz8_dexdiff_notlar.md.
DexDiff (Basic, Empty, Broad, Surround) is only reproduced approximately: robosuite/MuJoCo, our Panda mount and our thin objects."""
SCENARIOS = ("basic", "empty", "broad", "surround")


def override(name: str) -> list:
    if name not in SCENARIOS:
        raise KeyError(name)
    return [f"env.thin.scenario={name}"]
