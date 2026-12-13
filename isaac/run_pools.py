"""FlatLab object pools of the Isaac I4/I5 runs."""
POOLS = {"seen": tuple([f"Book/Book{i}" for i in range(1, 5)] + [f"Magazine/Magazine{i}" for i in range(1, 6)]
                       + [f"Photo_Album/Photo_Album{i}" for i in range(1, 4)]),
         "unseen_instance": ("Book/Book5", "Magazine/Magazine6", "Photo_Album/Photo_Album4"),
         "unseen_class": tuple([f"Painting/Painting{i}" for i in range(1, 5)] + [f"Cutting_Board/Cutting_Board{i}" for i in range(1, 7)]),
         "disk": tuple(f"Disk/Disk{i}" for i in range(1, 7)),
         # flat assets only (docs/isaac_I3_notlar.md: top face within 0.5 mm of the bounding box); user decision 2026-12-12
         "seen_flat": tuple([f"Book/Book{i}" for i in range(1, 5)] + ["Photo_Album/Photo_Album1", "Photo_Album/Photo_Album3"]),
         "disk_flat": ("Disk/Disk1", "Disk/Disk4", "Disk/Disk5", "Disk/Disk6")}
