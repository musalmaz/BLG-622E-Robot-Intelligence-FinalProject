"""Phase 10: language commands for the target, three tiers (seeded templates, written before any grounder was run):

  basic        canonical noun + canonical colour word            "pick up the red pen"
  synonym      another noun + a colour shade                     "grab the crimson marker"
  descriptive  function / appearance, no noun, canonical colour  "hand me the red thing I can write with"

The colour is said for the kinds that always have a same-kind twin in another colour (pen, coin, card); the book and the plate are unique
in a scene. The fixed-vocabulary parser baseline knows only the canonical nouns and colour words (the basic tier)."""
from __future__ import annotations

import numpy as np

NOUN = {"book": "book", "pen": "pen", "coin": "coin", "card": "card", "plate": "plate"}
SYN_NOUN = {"book": ["notebook", "paperback", "booklet"], "pen": ["marker", "ballpoint", "felt-tip"],
            "coin": ["token", "penny", "piece of change"], "card": ["ticket", "pass", "voucher"],
            "plate": ["dish", "platter", "saucer"]}
SHADE = {"red": ["crimson", "scarlet", "cherry"], "blue": ["navy", "azure", "cobalt"], "green": ["emerald", "jade", "mint"],
         "yellow": ["golden", "lemon", "canary"], "purple": ["violet", "lavender", "plum"], "orange": ["tangerine", "pumpkin", "carrot"]}
# (shades between two palette colours were dropped after the first smoke test: lime / olive (green-yellow), mustard, amber / apricot
# (yellow-orange): a scene can hold a yellow and an orange object, so those words do not name one colour)
DESCR = {"book": ["something I can read", "the thing with pages in it"],
         "pen": ["thing I can write with", "one I could sign a letter with"],
         "coin": ["thing I could drop into a parking meter", "little round piece of money"],
         "card": ["small flat rectangle that fits in a wallet", "little rectangle I could write a phone number on"],
         "plate": ["something to serve dinner on", "the thing food goes on"]}
VERB = ["pick up", "grab", "lift", "please pick up", "hand me", "get me"]
TIERS = ("basic", "synonym", "descriptive")


def make_command(kind: str, color: str, tier: str, rng) -> str:
    v = VERB[int(rng.integers(len(VERB)))]
    pick = lambda xs: xs[int(rng.integers(len(xs)))]
    if tier == "basic":
        return f"{v} the {color + ' ' if color else ''}{NOUN[kind]}"
    if tier == "synonym":
        return f"{v} the {pick(SHADE[color]) + ' ' if color else ''}{pick(SYN_NOUN[kind])}"
    d = pick(DESCR[kind])
    if color:                                    # "the red thing I can write with" / "the red little round piece of money"
        return f"{v} the {color} {d}"
    return f"{v} {d}"


def commands_for(kind: str, color: str, seed: int) -> dict:
    rng = np.random.default_rng([seed, 10])
    return {t: make_command(kind, color, t, rng) for t in TIERS}
