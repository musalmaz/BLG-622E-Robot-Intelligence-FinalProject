"""FlatLab object pools of the Isaac I4/I5 runs."""
POOLS = {"seen": tuple([f"Book/Book{i}" for i in range(1, 5)] + [f"Magazine/Magazine{i}" for i in range(1, 6)]
                       + [f"Photo_Album/Photo_Album{i}" for i in range(1, 4)]),
         "unseen_instance": ("Book/Book5", "Magazine/Magazine6", "Photo_Album/Photo_Album4"),
         "unseen_class": tuple([f"Painting/Painting{i}" for i in range(1, 5)] + [f"Cutting_Board/Cutting_Board{i}" for i in range(1, 7)]),
         "disk": tuple(f"Disk/Disk{i}" for i in range(1, 7)),
         # flat assets only (docs/isaac_I3_notlar.md: top face within 0.5 mm of the bounding box); user decision 2026-12-12
         "seen_flat": tuple([f"Book/Book{i}" for i in range(1, 5)] + ["Photo_Album/Photo_Album1", "Photo_Album/Photo_Album3"]),
         "disk_flat": ("Disk/Disk1", "Disk/Disk4", "Disk/Disk5", "Disk/Disk6"),
         # non-flat rigid FlatLab objects (tools/flatlab_geometry.py, results/isaac/geometry/flatlab_rigid.txt): top median >= 0.15 H
         # below the bbox top, or bottom median >= 0.1 H above the table, or fill < 0.7, or footprint cover < 0.9. Dishes, domes,
         # frames, trays, keyboards. User decision 2026-12-20: learn these (docs/isaac_nonflat_notlar.md)
         "nonflat": ("Board/Board4", "Board/Board6", "Box/Box2", "Box/Box3", "Box/Box5", "Box/Box6", "Box/Box7", "Box/Box8",
                     "Clock/Clock2", "Clock/Clock3", "Disk/Disk2", "Disk/Disk3", "Disk_Case/Disk_Case1", "Disk_Case/Disk_Case2",
                     "Keyboard/Keyboard1", "Keyboard/Keyboard2", "Keyboard/Keyboard3", "Magazine/Magazine1", "Magazine/Magazine3",
                     "Magazine/Magazine4", "Magazine/Magazine5", "Magazine/Magazine6", "Pad/Pad2", "Pad/Pad6", "Painting/Painting1",
                     "Painting/Painting2", "Painting/Painting3", "Painting/Painting4", "Plate/Plate1", "Plate/Plate2", "Plate/Plate3",
                     "Plate/Plate4", "Plate/Plate5", "Plate/Plate6"),
         # learned skill L (isaac/skill_learn.py): every rigid FlatLab object, flat or not. Unseen classes Clock, Disk_Case; one unseen
         # instance per other class (I5's Book5, Magazine6, Photo_Album4 among them)
         "learn_test_class": tuple([f"Clock/Clock{i}" for i in range(1, 5)] + [f"Disk_Case/Disk_Case{i}" for i in range(1, 5)]),
         "learn_test_instance": ("Board/Board6", "Book/Book5", "Box/Box8", "Chessboard/Chessboard4", "Cutting_Board/Cutting_Board6",
                                 "Disk/Disk3", "Keyboard/Keyboard3", "Laptop/Laptop2", "Magazine/Magazine6", "Mouse_Pad/Mouse_Pad4",
                                 "Pad/Pad6", "Painting/Painting4", "Photo_Album/Photo_Album4", "Plate/Plate6")}
_N = {"Board": 6, "Book": 8, "Box": 8, "Chessboard": 4, "Cutting_Board": 6, "Disk": 6, "Keyboard": 6, "Laptop": 2, "Magazine": 6,
      "Mouse_Pad": 4, "Pad": 6, "Painting": 4, "Photo_Album": 4, "Plate": 6}
POOLS["learn_train"] = tuple(a for a in (f"{k}/{k}{i}" for k, n in _N.items() for i in range(1, n + 1))
                             if a not in POOLS["learn_test_instance"])
POOLS["rigid_all"] = POOLS["learn_train"] + POOLS["learn_test_instance"] + POOLS["learn_test_class"]
NAMES = {"Photo_Album": "photo album", "Disk": "disc", "Disk_Case": "disc case", "Cutting_Board": "cutting board", "Mouse_Pad": "mouse pad", "Pad": "tablet",
         "Board": "board", "Fabric": "cloth", "Plate": "plate"}


def class_name(obj):
    """Everyday name of an object for a language command: "Photo_Album/Photo_Album1" -> "photo album" """
    c = obj.split("/")[0]
    return NAMES.get(c, c.lower())
