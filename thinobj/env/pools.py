"""FlatLab asset pools for the generalisation experiments (names as accepted by `env.thin.object_pool`).

SEEN             used for train / val / test_seen  (new seeds, same objects)
UNSEEN_INSTANCE  same classes, covers never seen in training (held-out instance)
UNSEEN_CLASS     classes never seen in training (new geometry/appearance)
"""
SEEN = (["Book%d" % i for i in range(1, 5)]
        + ["Magazine/Magazine%d" % i for i in range(1, 6)]
        + ["Photo_Album/Photo_Album%d" % i for i in range(1, 4)])
UNSEEN_INSTANCE = ["Book5", "Magazine/Magazine6", "Photo_Album/Photo_Album4"]
UNSEEN_CLASS = (["Painting/Painting%d" % i for i in range(1, 5)]
                + ["Cutting_Board/Cutting_Board%d" % i for i in range(1, 7)])
KNIFE = ["Knife/Knife1", "Knife/Knife2"]   # procedural (tools/make_knife_asset.py), inspired by data/knife.png
POOLS = dict(knife=KNIFE, seen=SEEN, unseen_instance=UNSEEN_INSTANCE, unseen_class=UNSEEN_CLASS,
             unseen_all=UNSEEN_INSTANCE + UNSEEN_CLASS)


def override(pool: str) -> list:
    """Config overrides that restrict the box object to a named pool."""
    return ["env.thin.object_style=flatlab", "env.thin.object_pool=[" + ",".join(POOLS[pool]) + "]"]
