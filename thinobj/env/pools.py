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
# Google Scanned Objects (tools/convert_gso_objects.py): flat, rectangular, rigid scans; classes never seen in training.
GSO = ["gso/" + n for n in (
    "Melissa_Doug_Chunky_Puzzle_Vehicles",                                                                    # board
    "Animal_Crossing_New_Leaf_Nintendo_3DS_Game", "Luigis_Mansion_Dark_Moon_Nintendo_3DS_Game",               # game cases
    "Mario_Luigi_Dream_Team_Nintendo_3DS_Game", "Paper_Mario_Sticker_Star_Nintendo_3DS_Game",
    "Pokmon_X_Nintendo_3DS_Game", "Pokmon_Y_Nintendo_3DS_Game", "Pokmon_Conquest_Nintendo_DS_Game",
    "Mario_Party_9_Wii_Game", "New_Super_Mario_BrosWii_Wii_Game", "Super_Mario_3D_World_Wii_U_Game",
    "Beyonc_Life_is_But_a_Dream_DVD", "Blue_Jasmine_Includes_Digital_Copy_UltraViolet_DVD",                   # DVD cases
    "HP_1800_Tablet_8GB_7", "Nintendo_2DS_Crimson_Red",                                                       # devices
    "Google_Cardboard_Original_package")]                                                                      # package
POOLS = dict(knife=KNIFE, seen=SEEN, unseen_instance=UNSEEN_INSTANCE, unseen_class=UNSEEN_CLASS,
             unseen_all=UNSEEN_INSTANCE + UNSEEN_CLASS, gso=GSO)


def override(pool: str) -> list:
    """Config overrides that restrict the box object to a named pool."""
    return ["env.thin.object_style=flatlab", "env.thin.object_pool=[" + ",".join(POOLS[pool]) + "]"]
