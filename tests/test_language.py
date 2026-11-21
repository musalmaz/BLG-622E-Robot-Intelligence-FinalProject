"""Phase 10: commands, parser grounder, colour naming (no simulator)."""
from types import SimpleNamespace

from thinobj.env.thin_lift import COLORS, target_kind
from thinobj.language.commands import NOUN, SHADE, SYN_NOUN, TIERS, commands_for
from thinobj.language.grounders import NOUN_CLASS, OracleGrounder, ParserGrounder, RandomGrounder
from thinobj.language.scene_objects import color_name, describe

OBJS = [dict(id=1, cls="rod", color="red", L_mm=140, W_mm=8, h_mm=8, truth=dict(target=False)),
        dict(id=2, cls="rod", color="blue", L_mm=130, W_mm=7, h_mm=7, truth=dict(target=True)),
        dict(id=3, cls="small_disk", color="blue", L_mm=25, W_mm=25, h_mm=2, truth=dict(target=False)),
        dict(id=4, cls="dish", color="white", L_mm=200, W_mm=200, h_mm=25, truth=dict(target=False))]


def test_commands_deterministic_and_tiered():
    a, b = commands_for("pen", "blue", 7), commands_for("pen", "blue", 7)
    assert a == b and set(a) == set(TIERS)
    assert "blue pen" in a["basic"]
    assert "pen" not in a["synonym"] and "blue" not in a["synonym"]          # synonym tier: no canonical noun / colour word
    assert "blue" in a["descriptive"] and "pen" not in a["descriptive"]
    assert "plate" in commands_for("plate", "", 3)["basic"]


def test_synonyms_avoid_canonical_words():
    for k, syns in SYN_NOUN.items():
        for s in syns:
            assert not set(s.split()) & set(NOUN.values()), s
    for c, shades in SHADE.items():
        for s in shades:
            assert s not in COLORS, s


def test_parser_basic_tier():
    g = ParserGrounder()
    assert g.ground("pick up the blue pen", OBJS) == 2
    assert g.ground("grab the plate", OBJS) == 4
    assert g.ground("lift the blue coin", OBJS) == 3
    assert g.ground("grab the navy marker", OBJS) in {1, 2, 3, 4}           # unknown words: random fallback


def test_baselines():
    assert OracleGrounder().ground("x", OBJS) == 2
    assert RandomGrounder().ground("x", OBJS, key=1) == RandomGrounder().ground("x", OBJS, key=1)
    assert set(NOUN_CLASS) == set(NOUN)


def test_colour_names_of_the_tints():
    for name, rgb in COLORS.items():
        assert color_name([255 * v * 0.8 for v in rgb]) == name                 # darker (texture x light) keeps the hue
    assert color_name([230, 228, 220]) == "white"


def test_target_kind_and_describe():
    c = lambda **k: SimpleNamespace(**{"shape": "box", "object_style": "book", **k})
    assert [target_kind(c(shape="pen")), target_kind(c(shape="disk")), target_kind(c()), target_kind(c(object_style="plain"))] == \
        ["pen", "coin", "book", "card"]
    assert describe(OBJS).splitlines()[1].startswith("2: long thin rod")
