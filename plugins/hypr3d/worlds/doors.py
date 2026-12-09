# Automatic sliding doors. Every doorway of the station gets a pair of leaves. The engine (Interact.inl, updateDoors) slides
# them apart as the player walks up and closes them behind. Run by station.py in its own namespace, after furnish_big.py.

door_list = []      # one entry per doorway, as world["doors"] wants them
door_models = set()


def door_model(w, h):
    """The leaf model for a doorway w wide and h high. Built once per size. Returns its collection name."""
    name = f"door_{round(w * 100)}x{round(h * 100)}"
    if name in door_models:
        return name
    door_models.add(name)
    col = collection(name)
    # One leaf, centred on the doorway. Two of them, half the doorway each and a little over, close the gap.
    leaf = w * 0.5 + 0.02
    box(col, "door_leaf", (0.0, h * 0.5, 0.0), (leaf, h, 0.08), M["shell"])
    for s in (-1, 1):
        box(col, f"door_slit_{s}", (0.0, h * 0.6, s * 0.045), (0.12, h * 0.35, 0.01), M["dark"])
    box(col, "nocol_noshadow_door_edge", (leaf * 0.5 - 0.01, h * 0.5, 0.0), (0.02, h, 0.09), M["accent"])
    return name


def door(x, y, z, yaw, w, h):
    """A doorway at (x, y, z), where y is the floor. yaw 0 runs the doorway's width along world x."""
    i = len(door_list)
    glb = door_model(w, h) + ".glb"
    world["vehicles"][f"door_{i}_a"] = {"glb": glb, "position": [0.0, -500.0, 0.0]}
    world["vehicles"][f"door_{i}_b"] = {"glb": glb, "position": [0.0, -500.0, 0.0]}
    door_list.append({"at": [float(x), float(y), float(z)], "yaw": float(yaw), "w": float(w), "a": f"v_door_{i}_a", "b": f"v_door_{i}_b"})


# Corridors, at both ends.
door(0, 0, -9.4, 0, 3.0, 3.0)                  # office, hub end
door(0, 0, -16.6, 0, 3.0, 3.0)                 # office
door(9.4, 0, 0, 90, 3.0, 3.0)                  # cinema, hub end
door(14.6, 0, 0, 90, 3.0, 3.0)                 # cinema
door(0, 0, 9.4, 0, 3.0, 3.0)                   # observatory, hub end
door(0, 0, 15.9, 0, 3.0, 3.0)                  # observatory
door(-9.4, 0, 0, 90, 3.0, 3.0)                 # hangar, hub end
door(-14.6, 0, 0, 90, 3.0, 3.0)                # hangar
door(6.6, 0, 6.6, 45, 3.0, 3.0)                # zero-G lab, hub end
door(17.4, 0, 17.4, 45, 3.0, 3.0)              # zero-G lab
door(6.6, 0, -6.6, -45, 3.0, 3.0)              # transit, hub end
door(16.1, 0, -16.1, -45, 3.0, 3.0)            # transit, atrium end

# The spine: the atrium end, the quarters, the cargo bay and the docks.
door(SPINE_X0 + 0.2, 0, SPINE_Z, 90, 5.0, 4.2)
door(QUARTERS_X, 0, SPINE_N - 0.15, 0, 4.4, 3.6)
door(CARGO_X, 0, SPINE_N - 0.15, 0, 7.0, 5.5)
door(DOCKS_X, 0, SPINE_S + 0.15, 0, 9.0, 5.0)

# The cabins: each row has a door on both sides of the hall.
for d in HALL_DOORS:
    door(QX0 - 0.15, 0, QZ1 - d, 90, 1.5, 2.5)
    door(QX1 + 0.15, 0, QZ1 - d, 90, 1.5, 2.5)

# The player's room.
door(QUARTERS_X, 0, MZ1 + 0.15, 0, 2.4, 2.8)

# Engineering: the machine hall to the north, the workshop to the east.
door(ATR[0], ENG_Y, MACHINE[3] + 0.15, 0, 4.4, 3.4)
door(WORKSHOP[0] - 0.15, ENG_Y, ATR[1], 90, 4.4, 3.4)

# The Crew deck: the canteen, the bunks behind it, and the gym.
door(ATR[0], CREW_Y, CANTEEN[3] + 0.15, 0, 3.6, 3.0)
door(CANTEEN[0] + 19.5, CREW_Y, CANTEEN[2] - 0.15, 0, 2.4, 2.6)
door(GYM[1] + 0.15, CREW_Y, ATR[1], 90, 3.6, 3.0)

world["doors"] = door_list
