import json

from thinobj.env.pools import KNIFE, POOLS, override
from thinobj.env.thin_lift import ASSET_DIR, asset_pool, load_manifest


def test_knife_assets_have_valid_manifests():
    for name in KNIFE:
        man = load_manifest(name)
        x, y, z = man["size"]
        assert y > 3 * x > 0 and z > 0                      # long thin blade: x = short side, y = long side
        for part in man["parts"]:
            assert (ASSET_DIR / "flatlab" / name / part["obj"]).exists()


def test_knife_not_in_default_pool_but_selectable():
    assert not any(n.startswith("Knife") for n in asset_pool([]))
    assert asset_pool(KNIFE) == KNIFE and POOLS["knife"] == KNIFE
    assert "env.thin.object_pool=[Knife/Knife1,Knife/Knife2]" in override("knife")
