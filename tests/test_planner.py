import json
from types import SimpleNamespace

from thinobj.planner.planner import Plan, RulePlanner, SceneInfo, VLMPlanner, parse_plan, system_prompt
from thinobj.planner.strategies import STRATEGY_PRESETS, overrides


def info(**kw):
    d = dict(thickness_mm=2.0, sigma_mm=0.3, shape="box", size_mm=[30, 20], edge_dist_mm=100)
    d.update(kw)
    return SceneInfo(**d)


class FakeClient:
    def __init__(self, text=None, exc=None):
        self.text, self.exc, self.n = text, exc, 0
        self.messages = self

    def create(self, **kw):
        self.n += 1
        if self.exc:
            raise self.exc
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)])


def test_parse():
    assert parse_plan('{"strategy": "slide_pinch_mid", "reason": "ok"}') == ("slide_pinch_mid", "ok")
    assert parse_plan('```json\n{"strategy": "slide_pinch_deep"}\n```')[0] == "slide_pinch_deep"
    assert parse_plan("no json") is None
    assert parse_plan('{"strategy": "teleport"}') is None
    assert parse_plan('[1,2]') is None


def test_rule_initial_and_replan():
    p = RulePlanner()
    assert p.plan(info(shape="box", thickness_mm=2)).strategy == "slide_pinch_shallow"
    assert p.plan(info(shape="disk", thickness_mm=10)).strategy == "slide_pinch_mid"
    r = p.plan(info(thickness_mm=5, last_failure="overshoot", tried=["slide_pinch_mid"]))
    assert r.strategy == "slide_pinch_shallow"                      # overshoot -> shallower
    r = p.plan(info(thickness_mm=5, last_failure="miss", tried=["slide_pinch_mid"]))
    assert r.strategy == "slide_pinch_deep"


def test_vlm_valid_cache_and_fallback(tmp_path):
    c = FakeClient('{"strategy": "slide_pinch_mid", "reason": "medium"}')
    v = VLMPlanner(client=c, cache_dir=str(tmp_path))
    a = v.plan(info(), b"png")
    b = v.plan(info(), b"png")                                       # cache hit: no second call
    assert a.strategy == b.strategy == "slide_pinch_mid" and a.source == "vlm" and c.n == 1 and v.stats["cached"] == 1
    v2 = VLMPlanner(client=FakeClient("garbage"), cache_dir=None)
    p = v2.plan(info())
    assert p.source == "fallback" and not p.valid and p.strategy in STRATEGY_PRESETS
    v3 = VLMPlanner(client=FakeClient(exc=TimeoutError()), cache_dir=None)
    p = v3.plan(info())
    assert p.source == "fallback" and v3.stats["errors"] == 1


def test_prompt_and_overrides():
    s = system_prompt()
    assert all(n in s for n in STRATEGY_PRESETS)
    for n in STRATEGY_PRESETS:
        assert all("=" in o for o in overrides(n))


def test_frac_mode():
    from thinobj.planner.strategies import frac_name, is_valid
    assert frac_name(0.5) == "frac_0.5" and frac_name(0.55) == "frac_0.55" and frac_name(2) == "frac_0.8"
    assert is_valid("frac_0.6") and not is_valid("frac_0.9") and not is_valid("frac_x") and is_valid("slide_pinch_mid")
    assert overrides("frac_0.6")[1] == "control.overhang_frac=0.6"
    assert parse_plan('{"overhang_frac": 0.6, "reason": "thin"}') == ("frac_0.6", "thin")
    assert parse_plan('{"overhang_frac": 1.5}') is None and parse_plan('{"overhang_frac": "a"}') is None
    r = RulePlanner(mode="frac")
    assert r.plan(info(thickness_mm=2)).strategy == "frac_0.6" and r.plan(info(thickness_mm=8)).strategy == "frac_0.5"
    assert r.plan(info(last_failure="overshoot", tried=["frac_0.6"])).strategy == "frac_0.5"
    assert r.plan(info(last_failure="miss", tried=["frac_0.8"])).strategy == "frac_0.8"          # kirpilir
    assert "overhang_frac" in system_prompt("frac") and "strategy" not in system_prompt("frac").split("Reply with")[1].split("overhang_frac")[0]
