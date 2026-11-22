# The big expansion: the spine, quarters, docks, cargo and the outside of the station. decks.py builds the atrium and everything stacked on it.
# Run by station.py in its own namespace, so it shares the materials and helpers.

M["wood_wall"] = textured("st_wood_wall", "american_walnut_veneer", tint=(0.8, 0.72, 0.62), normal=0.5)
M["core"] = plain("st_core", (0, 0, 0), emit=(0.35, 0.8, 1.0), strength=16.0)
M["core_dim"] = plain("st_core_dim", (0, 0, 0), emit=(0.16, 0.42, 0.7), strength=5.0)
M["windows"] = plain("st_windows", (0, 0, 0), emit=(1.0, 0.86, 0.62), strength=5.0)
M["red"] = plain("st_red", (0, 0, 0), emit=(1.0, 0.16, 0.1), strength=6.0)
M["mattress"] = textured("st_mattress", "denim_fabric", tint=(0.52, 0.5, 0.48))

# The atrium stands on the hub's diagonal, clear of the office and the cinema, and the spine leaves it heading east.
ATR = (25.5, -25.5)
AR, AV = 13.0, 7.5     # radius of its wall, and of the open shaft the decks look into
SPINE_Z, SPINE_W, SPINE_H = ATR[1], 10.0, 7.0
SPINE_X0, SPINE_X1 = ATR[0] + AR - 0.2, 146.0
SPINE_N, SPINE_S = SPINE_Z - SPINE_W * 0.5, SPINE_Z + SPINE_W * 0.5
REACTOR_Y, ENG_Y, CREW_Y, BRIDGE_Y = -30.0, -13.0, 8.5, 16.0
QUARTERS_X, DOCKS_X, CARGO_X = 66.0, 100.0, 131.0
CARGO_Z0, CARGO_Z1 = -68.5, SPINE_N


def lit_stripe(col, name, center, size, mat=None):
    box(col, f"nocol_noshadow_{name}", center, size, mat or M["strip"])


def switch(col, name, center, face, prompt, action):
    """A small wall button with a lit dot. face is the (x, z) direction into the room."""
    size = (0.05, 0.2, 0.14) if face[0] else (0.14, 0.2, 0.05)
    box(col, f"{name}_switch", center, size, M["rib"], bevel=0.008)
    box(col, f"nocol_noshadow_{name}_led", (center[0] + face[0] * 0.03, center[1] + 0.06, center[2] + face[1] * 0.03), (0.015, 0.015, 0.015), M["amber"])
    add_hotspot(name, center, (0.14, 0.18, 0.14), prompt, action)


# --- transit: the way from the hub to the atrium ---------------------------------------------------------------------
transit = collection("transit")
corridor(transit, "c_transit", (6.15, -6.15), (ATR[0] - 9.1, ATR[1] + 9.1), CW, CH, M["floor"], M["ceiling"], M["wall"], M["rib"], M["strip"])
add_probe((10.6, 1.5, -10.6), (5, 0, -16), (16, 3, -5))

# --- spine ------------------------------------------------------------------------------------------------------------
spine = collection("spine")
SL = SPINE_X1 - SPINE_X0
SX = (SPINE_X0 + SPINE_X1) * 0.5
box(spine, "spine_floor", (SX, -0.15, SPINE_Z), (SL, 0.3, SPINE_W + 0.6), M["floor"], tile=3.0)
box(spine, "spine_ceiling", (SX, SPINE_H + 0.15, SPINE_Z), (SL, 0.3, SPINE_W + 0.6), M["ceiling"], tile=3.0)
wall_with_gaps(spine, "spine_wall_w", (SPINE_X0, SPINE_N - 0.15), (SPINE_X0, SPINE_S + 0.15), 0, SPINE_H, 0.3, M["wall"], [(SPINE_W * 0.5 + 0.15, 5.0, 0, 4.2)])
box(spine, "spine_end", (SPINE_X1 + 0.15, SPINE_H * 0.5, SPINE_Z), (0.3, SPINE_H, SPINE_W + 0.6), M["rib"])
# North wall: windows onto the ring, broken by the doors of the quarters and the cargo bay.
NORTH_DOORS = ((QUARTERS_X - SPINE_X0, 4.4, 0, 3.6), (CARGO_X - SPINE_X0, 7.0, 0, 5.5))
wall_with_gaps(spine, "spine_wall_n_low", (SPINE_X0, SPINE_N - 0.15), (SPINE_X1, SPINE_N - 0.15), 0, 1.1, 0.3, M["shell"], [(d[0], d[1], 0, 1.1) for d in NORTH_DOORS])
wall_with_gaps(spine, "spine_wall_n_high", (SPINE_X0, SPINE_N - 0.15), (SPINE_X1, SPINE_N - 0.15), 5.6, SPINE_H, 0.3, M["shell"])
wall_with_gaps(spine, "noshadow_spine_glass", (SPINE_X0, SPINE_N - 0.15), (SPINE_X1, SPINE_N - 0.15), 1.1, 5.6, 0.05, M["glass"], [(d[0], d[1], 1.1, d[3]) for d in NORTH_DOORS])
for d in NORTH_DOORS:
    if d[3] < 5.6:
        wall(spine, f"spine_header_{d[0]}", (SPINE_X0 + d[0] - d[1] * 0.5, SPINE_N - 0.15), (SPINE_X0 + d[0] + d[1] * 0.5, SPINE_N - 0.15), d[3], 5.6, 0.3, M["shell"])
# South wall: solid, with the doors of the docks.
wall_with_gaps(spine, "spine_wall_s", (SPINE_X0, SPINE_S + 0.15), (SPINE_X1, SPINE_S + 0.15), 0, SPINE_H, 0.3, M["wall"], [(DOCKS_X - SPINE_X0, 9.0, 0, 5.0)])
panels(spine, "spine_panel_s", (SPINE_X0, SPINE_S), (SPINE_X1, SPINE_S), 0.2, SPINE_H - 0.3, (0, -1), M["shell"], spacing=4.0, gaps=[(DOCKS_X - SPINE_X0, 9.0, 0, 5.0)])
# Ribs carry the eye down the length of the tube. The roof glows between them.
RIB = 6.0
n = int(SL / RIB)
for i in range(n + 1):
    x = SPINE_X0 + SL * i / n
    box(spine, f"spine_rib_top_{i}", (x, SPINE_H - 0.15, SPINE_Z), (0.34, 0.3, SPINE_W), M["rib"], bevel=0.02)
    box(spine, f"spine_rib_s_{i}", (x, SPINE_H * 0.5, SPINE_S - 0.12), (0.34, SPINE_H, 0.24), M["rib"], bevel=0.02)
    box(spine, f"spine_rib_n_{i}", (x, SPINE_H * 0.5, SPINE_N + 0.12), (0.34, SPINE_H, 0.24), M["rib"], bevel=0.02)
    if i < n:
        lit_stripe(spine, f"spine_lamp_a_{i}", (x + SL / n * 0.5, SPINE_H - 0.02, SPINE_Z - 3.1), (SL / n - 1.2, 0.03, 0.35))
        lit_stripe(spine, f"spine_lamp_b_{i}", (x + SL / n * 0.5, SPINE_H - 0.02, SPINE_Z + 3.1), (SL / n - 1.2, 0.03, 0.35))
for i in range(5):
    add_probe((SPINE_X0 + SL * (i + 0.5) / 5, 2.8, SPINE_Z), (SPINE_X0 + SL * i / 5, 0, SPINE_N), (SPINE_X0 + SL * (i + 1) / 5, SPINE_H, SPINE_S))
for name, x, y, w, h, role in (("spine_info", 50.0, 3.4, 4.0, 2.25, "work"), ("spine_info2", 116.0, 3.4, 4.0, 2.25, "work")):
    screen_housing(spine, name, (x, y, SPINE_S - 0.3), 180, w, h, M["dark"])
    add_screen(name, (x, y, SPINE_S - 0.3), 180, w, h, role)

# Fill light down the spine, so it does not rely on the sun alone.
for i in range(6):
    add_light(f"spine_fill_{i}", type="spot", position=[SPINE_X0 + SL * (i + 0.5) / 6, SPINE_H - 0.2, SPINE_Z], direction=[0, -1, 0], color=[0.8, 0.9, 1.0], intensity=70.0, range=12.0, inner=55.0, outer=80.0, shadow=False)

# --- quarters: warm wood, cabins either side of a hall, the player's own room at the end -------------------------------
quarters = collection("quarters")
QX0, QX1 = QUARTERS_X - 3.2, QUARTERS_X + 3.2
QZ1, QZ0 = SPINE_N - 0.3, -68.5
QH = 3.6
HALL_DOORS = []
CABIN_D, CABIN_W = 11.0, 11.0
for row in range(3):
    HALL_DOORS.append(1.5 + CABIN_D * (row + 0.5))
gaps = [(d, 1.5, 0, 2.5) for d in HALL_DOORS]
box(quarters, "q_hall_floor", (QUARTERS_X, -0.15, (QZ0 + QZ1) * 0.5), (QX1 - QX0 + 0.6, 0.3, QZ1 - QZ0), M["lam"], tile=2.4)
box(quarters, "q_hall_ceiling", (QUARTERS_X, QH + 0.15, (QZ0 + QZ1) * 0.5), (QX1 - QX0 + 0.6, 0.3, QZ1 - QZ0), M["ceiling"])
wall_with_gaps(quarters, "q_hall_w", (QX0 - 0.15, QZ1), (QX0 - 0.15, QZ0), 0, QH, 0.3, M["wood_wall"], gaps)
wall_with_gaps(quarters, "q_hall_e", (QX1 + 0.15, QZ1), (QX1 + 0.15, QZ0), 0, QH, 0.3, M["wood_wall"], gaps)
sign(quarters, "q_sign", "QUARTERS", (QUARTERS_X, 3.1, QZ1 - 0.1), 180, 0.34, M["sign"])
lit_stripe(quarters, "q_cove_w", (QX0 + 0.08, QH - 0.12, (QZ0 + QZ1) * 0.5), (0.03, 0.03, QZ1 - QZ0), M["warm"])
lit_stripe(quarters, "q_cove_e", (QX1 - 0.08, QH - 0.12, (QZ0 + QZ1) * 0.5), (0.03, 0.03, QZ1 - QZ0), M["warm"])
for i in range(7):
    z = QZ1 - 3 - i * 5.5
    box(quarters, f"q_beam_{i}", (QUARTERS_X, QH - 0.08, z), (QX1 - QX0, 0.16, 0.2), M["wood"], tile=1.0)
    place_model(quarters, "potted_plant_02", (QX0 + 0.5, 0, z), scale=1.1, name=f"nocol_q_plant_{i}") if i % 3 == 1 else None
add_probe((QUARTERS_X, 1.8, (QZ0 + QZ1) * 0.5), (QX0, 0, QZ0), (QX1, QH, QZ1))
for i in range(5):
    z = QZ1 - 4 - i * 8.0
    add_light(f"q_hall_{i}", type="spot", position=[QUARTERS_X, QH - 0.1, z], direction=[0, -1, 0], color=[1, 0.82, 0.62], intensity=24.0, range=7.0, inner=55.0, outer=80.0, shadow=False)
    box(quarters, f"nocol_noshadow_q_hall_lamp_{i}", (QUARTERS_X, QH - 0.015, z), (1.4, 0.03, 0.4), M["warm"])


# Bedding: linen, pillows, and four muted duvets.
M["linen"] = plain("st_linen", (0.72, 0.69, 0.63), rough=0.9)
M["pillow"] = plain("st_pillow", (0.8, 0.78, 0.74), rough=0.9)
M["duvet_0"] = plain("st_duvet_0", (0.25, 0.32, 0.45), rough=0.9)  # slate blue
M["duvet_1"] = plain("st_duvet_1", (0.6, 0.42, 0.18), rough=0.9)   # ochre
M["duvet_2"] = plain("st_duvet_2", (0.42, 0.5, 0.38), rough=0.9)   # sage
M["duvet_3"] = plain("st_duvet_3", (0.55, 0.3, 0.22), rough=0.9)   # clay


def bed(col, tag, x, y, z, yaw, width=1.7, length=2.1, duvet=0, frame=True):
    """A made bed. (x, y, z) is the middle of the floor under it. The head is at local -z when yaw is 0, and every part turns with yaw."""
    a = math.radians(yaw)
    ca, sa = math.cos(a), math.sin(a)
    hw, hl = width * 0.5, length * 0.5

    def at(dx, dz):
        return x + ca * dx + sa * dz, z - sa * dx + ca * dz

    def part(name, dx, dy, dz, size, mat, bevel=0.0, tile=1.0):
        px, pz = at(dx, dz)
        box(col, name, (px, dy, pz), size, mat, tile=tile, bevel=bevel, yaw=yaw)

    def soft(name, dx, dy, dz, size, mat, radius, turn=0.0):
        px, pz = at(dx, dz)
        soft_box(col, name, (px, dy, pz), size, mat, radius, yaw=yaw + turn)

    top = y + (0.36 if frame else 0.0) + 0.24  # top of the mattress
    if frame:
        part(f"{tag}_base", 0.0, y + 0.27, 0.0, (width, 0.18, length), M["wood"], bevel=0.02, tile=1.2)
        for i, (sx, sz) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1))):
            part(f"nocol_{tag}_leg_{i}", sx * (hw - 0.08), y + 0.09, sz * (hl - 0.08), (0.08, 0.18, 0.08), M["dark"], bevel=0.01)
        # The headboard: three upholstered panels under a thin wood cap.
        for i, dx in enumerate((-width / 3, 0.0, width / 3)):
            soft(f"nocol_{tag}_headpanel_{i}", dx, y + 0.73, -hl + 0.07, (width / 3 - 0.03, 0.74, 0.14), M["mattress"], 0.04)
        part(f"{tag}_headcap", 0.0, y + 1.125, -hl + 0.07, (width + 0.02, 0.05, 0.16), M["wood"], bevel=0.01)
    soft(f"{tag}_mattress", 0.0, top - 0.12, 0.0, (width - 0.06, 0.24, length - 0.06), M["linen"], 0.05)
    # The duvet runs from 30% of the length down to the foot, hangs over the sides, and has a turned-down band at its top edge.
    d0, d1 = -hl + 0.3 * length, hl + 0.04
    duvet_top = top + 0.05
    soft(f"nocol_{tag}_duvet", 0.0, duvet_top - 0.075, (d0 + d1) * 0.5, (width + 0.02, 0.15, d1 - d0), M[f"duvet_{duvet % 4}"], 0.04)
    soft(f"nocol_{tag}_band", 0.0, top + 0.01, d0 + 0.15, (width + 0.06, 0.12, 0.3), M["linen"], 0.03)
    # Pillows at the head: two side by side for a double, one centred otherwise, turned a little apart.
    pz = -hl + (0.36 if frame else 0.25)
    pillows = ((-width * 0.22, 5.0), (width * 0.22, -4.0)) if width >= 1.2 else ((0.0, 4.0),)
    for i, (dx, turn) in enumerate(pillows):
        soft(f"nocol_{tag}_pillow_{i}", dx, top + 0.06, pz, (0.62, 0.15, 0.42), M["pillow"], 0.06, turn)
    # A folded throw across the foot, in the contrasting colour.
    soft(f"nocol_{tag}_throw", 0.0, duvet_top + 0.03, hl - 0.3, (width - 0.12, 0.07, 0.42), M[f"duvet_{(duvet + 2) % 4}"], 0.03)


def cabin(col, tag, x0, x1, z0, z1, door_side, number):
    """One cabin. door_side is the wall facing the hall ("w" or "e"); the far wall is a window."""
    h = 3.2
    far = "e" if door_side == "w" else "w"
    door_z = (z0 + z1) * 0.5
    door_gap = (z1 - door_z, 1.5, 0, 2.5)
    box(col, f"{tag}_floor", ((x0 + x1) * 0.5, -0.15, (z0 + z1) * 0.5), (x1 - x0, 0.3, z1 - z0), M["lam"], tile=2.4)
    box(col, f"{tag}_ceil", ((x0 + x1) * 0.5, h + 0.15, (z0 + z1) * 0.5), (x1 - x0, 0.3, z1 - z0), M["wood"], tile=1.6)
    wall(col, f"{tag}_n", (x0, z0 - 0.15), (x1, z0 - 0.15), 0, h, 0.3, M["wood_wall"])
    wall(col, f"{tag}_s", (x0, z1 + 0.15), (x1, z1 + 0.15), 0, h, 0.3, M["wood_wall"])
    fx = x1 + 0.15 if far == "e" else x0 - 0.15
    wall(col, f"{tag}_sill", (fx, z0), (fx, z1), 0, 0.55, 0.3, M["rib"])
    wall(col, f"{tag}_head", (fx, z0), (fx, z1), 2.75, h, 0.3, M["rib"])
    wall(col, f"noshadow_{tag}_glass", (fx, z0), (fx, z1), 0.55, 2.75, 0.04, M["glass"])
    inward = -1 if far == "e" else 1
    bedx = fx + inward * 1.45
    # The bed's head is against the north wall.
    bed(col, tag + "_bed", bedx, 0, z0 + 1.15, 0.0, duvet=number % 4)
    add_seat(f"{tag}_bed", (bedx, 1.05, z0 + 1.6), 180.0 if far == "e" else 180.0, (bedx, 0.5, z0 + 1.15), (0.85, 0.5, 1.05))
    # A desk with a display on the south wall.
    dx = (x0 + x1) * 0.5
    box(col, f"{tag}_desk", (dx, 0.74, z1 - 0.45), (2.4, 0.05, 0.85), M["wood"], tile=1.2, bevel=0.012)
    for side in (-1.1, 1.1):
        box(col, f"{tag}_deskleg_{side}", (dx + side, 0.36, z1 - 0.45), (0.06, 0.72, 0.75), M["dark"])
    screen_housing(col, f"{tag}_screen", (dx, 1.45, z1 - 0.12), 180, 1.7, 0.96, M["dark"])
    add_screen(f"{tag}_screen", (dx, 1.45, z1 - 0.12), 180, 1.7, 0.96, "work")
    place_model(col, "modern_arm_chair_01", (dx, 0, z1 - 1.5), yaw=0, name=f"nocol_{tag}_chair")
    add_seat(f"{tag}_chair", (dx, 1.14, z1 - 1.62), 180.0, (dx, 0.5, z1 - 1.5))
    place_model(col, "potted_plant_01", (fx + inward * 0.5, 0, z1 - 0.5), scale=1.3, name=f"nocol_{tag}_plant")
    box(col, f"nocol_noshadow_{tag}_lamp", ((x0 + x1) * 0.5, h - 0.015, (z0 + z1) * 0.5), (3.0, 0.03, 0.5), M["warm"])
    add_probe(((x0 + x1) * 0.5, 1.6, (z0 + z1) * 0.5), (x0, 0, z0), (x1, h, z1))
    light = f"{tag}_lamp"
    add_light(light, type="spot", position=[(x0 + x1) * 0.5, h - 0.1, (z0 + z1) * 0.5], direction=[0, -1, 0], color=[1, 0.82, 0.62], intensity=22.0, range=7.0, inner=40.0, outer=70.0, shadow=False)
    sx = x0 + 0.1 if door_side == "w" else x1 - 0.1
    switch(col, f"{tag}_lights", (sx, 1.3, door_z + 1.1), (1 if door_side == "w" else -1, 0), "Switch the light", {"light": light})
    return door_z


for row in range(3):
    z1 = QZ1 - 1.5 - row * CABIN_D
    z0 = z1 - CABIN_D + 0.6
    # Each cabin gets its own number, so the duvets (number % 4) vary across the row and not just down it.
    cabin(quarters, f"cabin_w{row}", QX0 - 0.3 - CABIN_W, QX0 - 0.3, z0, z1, "e", row * 2)
    cabin(quarters, f"cabin_e{row}", QX1 + 0.3, QX1 + 0.3 + CABIN_W, z0, z1, "w", row * 2 + 1)
    # Doors of the hall line up with the cabins.
# The player's own room closes the hall, with the whole north wall as window.
MX0, MX1, MZ0, MZ1, MH = QUARTERS_X - 11.0, QUARTERS_X + 11.0, -84.5, QZ0, 4.4
box(quarters, "my_floor", (QUARTERS_X, -0.15, (MZ0 + MZ1) * 0.5), (MX1 - MX0 + 0.6, 0.3, MZ1 - MZ0 + 0.6), M["wood"], tile=1.6)
box(quarters, "my_ceiling", (QUARTERS_X, MH + 0.15, (MZ0 + MZ1) * 0.5), (MX1 - MX0 + 0.6, 0.3, MZ1 - MZ0 + 0.6), M["wood"], tile=1.6)
wall(quarters, "my_w", (MX0 - 0.15, MZ0), (MX0 - 0.15, MZ1), 0, MH, 0.3, M["wood_wall"])
wall(quarters, "my_e", (MX1 + 0.15, MZ0), (MX1 + 0.15, MZ1), 0, MH, 0.3, M["wood_wall"])
wall_with_gaps(quarters, "my_s", (MX0, MZ1 + 0.15), (MX1, MZ1 + 0.15), 0, MH, 0.3, M["wood_wall"], [((MX1 - MX0) * 0.5, 2.4, 0, 2.8)])
wall(quarters, "my_sill", (MX0, MZ0 - 0.15), (MX1, MZ0 - 0.15), 0, 0.3, 0.4, M["rib"])
wall(quarters, "my_head", (MX0, MZ0 - 0.15), (MX1, MZ0 - 0.15), MH - 0.3, MH, 0.4, M["rib"])
wall(quarters, "noshadow_my_glass", (MX0, MZ0 - 0.15), (MX1, MZ0 - 0.15), 0.3, MH - 0.3, 0.05, M["glass"])
for i in range(8):
    x = MX0 + (MX1 - MX0) * i / 7
    box(quarters, f"my_mullion_{i}", (x, MH * 0.5, MZ0 - 0.15), (0.14, MH, 0.36), M["rib"], bevel=0.015)
# The head is against the south wall. A 2.5 m bed centred on MZ1 - 2.4 would leave its head 1.15 m out from that wall, so the centre is MZ1 - 1.35.
bed(quarters, "my_bed", MX1 - 3.0, 0, MZ1 - 1.35, 180.0, width=2.2, length=2.5, duvet=0)
add_seat("my_bed", (MX1 - 3.0, 1.1, MZ1 - 3.0), 0.0, (MX1 - 3.0, 0.55, MZ1 - 2.4), (1.3, 0.5, 1.5))
place_model(quarters, "sofa_02", (QUARTERS_X - 5.0, 0, MZ0 + 5.0), yaw=180, scale=1.2, name="my_sofa")
for s, side in enumerate((-0.8, 0.0, 0.8)):
    add_seat(f"my_sofa_{s}", (QUARTERS_X - 5.0 + side, 1.16, MZ0 + 5.0), 0.0, (QUARTERS_X - 5.0 + side, 0.45, MZ0 + 5.0), (0.42, 0.5, 0.5))
place_model(quarters, "modern_coffee_table_01", (QUARTERS_X - 5.0, 0, MZ0 + 3.0), name="my_table")
place_model(quarters, "mid_century_lounge_chair", (QUARTERS_X + 2.5, 0, MZ0 + 2.6), yaw=155, name="my_lounge")
add_seat("my_lounge", (QUARTERS_X + 2.5, 1.02, MZ0 + 2.6), model_seat_yaw(155), (QUARTERS_X + 2.5, 0.45, MZ0 + 2.6))
screen_housing(quarters, "my_wall_screen", (MX0 + 0.1, 2.2, MZ1 - 6.0), 90, 5.2, 2.9, M["dark"])
add_screen("my_wall", (MX0 + 0.1, 2.2, MZ1 - 6.0), 90, 5.2, 2.9, "work")
box(quarters, "my_desk", (QUARTERS_X - 6.0, 0.74, MZ1 - 0.6), (3.4, 0.05, 1.0), M["wood"], tile=1.2, bevel=0.012)
for side in (-1.6, 1.6):
    box(quarters, f"my_deskleg_{side}", (QUARTERS_X - 6.0 + side, 0.36, MZ1 - 0.6), (0.07, 0.72, 0.9), M["dark"])
screen_housing(quarters, "my_desk_screen", (QUARTERS_X - 6.0, 1.42, MZ1 - 0.2), 180, 1.9, 1.06, M["dark"])
add_screen("my_desk", (QUARTERS_X - 6.0, 1.42, MZ1 - 0.2), 180, 1.9, 1.06, "work")
place_model(quarters, "modern_arm_chair_01", (QUARTERS_X - 6.0, 0, MZ1 - 1.7), yaw=0, name="nocol_my_chair")
add_seat("my_chair", (QUARTERS_X - 6.0, 1.14, MZ1 - 1.82), 180.0, (QUARTERS_X - 6.0, 0.5, MZ1 - 1.7))
place_model(quarters, "boombox", (QUARTERS_X - 7.2, 0.765, MZ1 - 0.6), yaw=180, name="nocol_noshadow_my_stereo")
add_hotspot("my_stereo", (QUARTERS_X - 7.2, 0.9, MZ1 - 0.6), (0.4, 0.25, 0.35), "Play or pause music", {"exec": "playerctl play-pause"})
for x in (MX0 + 1.0, MX1 - 1.0):
    place_model(quarters, "potted_plant_04", (x, 0, MZ0 + 1.0), scale=1.7, name=f"nocol_my_plant_{x}")
for i, x in enumerate((-7.0, 0.0, 7.0)):
    box(quarters, f"nocol_noshadow_my_lamp_{i}", (QUARTERS_X + x, MH - 0.015, (MZ0 + MZ1) * 0.5), (3.6, 0.03, 0.5), M["warm"])
add_light("my_room", type="spot", position=[QUARTERS_X, MH - 0.1, (MZ0 + MZ1) * 0.5], direction=[0, -1, 0], color=[1, 0.82, 0.62], intensity=48.0, range=11.0, inner=48.0, outer=78.0, shadow=True)
switch(quarters, "my_lights", (QUARTERS_X + 1.8, 1.3, MZ1 - 0.1), (0, -1), "Switch the light", {"light": "my_room"})
add_probe((QUARTERS_X, 2.0, (MZ0 + MZ1) * 0.5), (MX0, 0, MZ0), (MX1, MH, MZ1))

# --- docks: the big hall, a balcony, and ships at the glass -------------------------------------------------------------
docks = collection("docks")
DX0, DX1, DZ0, DZ1, DH = DOCKS_X - 22.0, DOCKS_X + 22.0, SPINE_S + 0.3, 40.0, 14.0
box(docks, "docks_floor", (DOCKS_X, -0.15, (DZ0 + DZ1) * 0.5), (DX1 - DX0 + 0.6, 0.3, DZ1 - DZ0 + 0.6), M["hangar"], tile=4.0)
box(docks, "docks_ceiling", (DOCKS_X, DH + 0.15, (DZ0 + DZ1) * 0.5), (DX1 - DX0 + 0.6, 0.3, DZ1 - DZ0 + 0.6), M["shell"], tile=4.0)
wall(docks, "docks_w", (DX0 - 0.15, DZ0), (DX0 - 0.15, DZ1), 0, DH, 0.3, M["shell"])
wall(docks, "docks_e", (DX1 + 0.15, DZ0), (DX1 + 0.15, DZ1), 0, DH, 0.3, M["shell"])
wall_with_gaps(docks, "docks_n", (DX0, DZ0 - 0.15), (DX1, DZ0 - 0.15), 0, DH, 0.3, M["shell"], [((DX1 - DX0) * 0.5, 9.0, 0, 5.0)])
# The south wall is glass, with two gates through to the ships' tubes.
wall(docks, "docks_sill", (DX0, DZ1 + 0.15), (DX1, DZ1 + 0.15), 0, 0.5, 0.3, M["rib"])
wall(docks, "docks_head", (DX0, DZ1 + 0.15), (DX1, DZ1 + 0.15), DH - 1.0, DH, 0.3, M["rib"])
wall(docks, "noshadow_docks_glass", (DX0, DZ1 + 0.15), (DX1, DZ1 + 0.15), 0.5, DH - 1.0, 0.05, M["glass"])
for i in range(12):
    x = DX0 + (DX1 - DX0) * i / 11
    box(docks, f"docks_mullion_{i}", (x, DH * 0.5, DZ1 + 0.1), (0.4, DH, 0.5), M["rib"], bevel=0.03)
for z, nz in ((DZ0, 1),):
    panels(docks, "docks_panel_n", (DX0, z), (DX1, z), 0.3, DH - 0.3, (0, nz), M["wall"], spacing=4.4, depth=0.1, gaps=[((DX1 - DX0) * 0.5, 9.0, 0, 5.0)])
for x, nx, a, b in ((DX0, 1, (DX0, DZ1), (DX0, DZ0)), (DX1, -1, (DX1, DZ0), (DX1, DZ1))):
    panels(docks, f"docks_panel_{x}", a, b, 0.3, DH - 0.3, (nx, 0), M["wall"], spacing=4.4, depth=0.1)
for i in range(9):
    x = DX0 + 2.4 + i * 4.9
    box(docks, f"docks_truss_{i}", (x, DH - 0.6, (DZ0 + DZ1) * 0.5), (0.4, 0.6, DZ1 - DZ0), M["rib"], bevel=0.02)
    lit_stripe(docks, f"docks_lamp_{i}", (x + 2.45, DH - 0.04, (DZ0 + DZ1) * 0.5), (0.5, 0.05, DZ1 - DZ0 - 6), M["panel"]) if i < 8 else None
sign(docks, "docks_sign", "DOCKS", (DOCKS_X, 6.3, DZ0 + 0.15), 0, 0.9, M["sign"])
# Balcony along the north wall, up a ramp at each end.
BY = 5.2
box(docks, "docks_balcony", (DOCKS_X, BY - 0.12, DZ0 + 3.0), (DX1 - DX0, 0.24, 6.0), M["floor"], tile=3.0)
wedge(docks, "docks_ramp_w", DX0 + 0.2, DX0 + 13.0, DZ0 + 6.0, DZ0 + 9.0, 0.0, BY, M["floor"], tile=3.0) if False else None
wall(docks, "docks_rail", (DX0, DZ0 + 6.05), (DX1, DZ0 + 6.05), BY, BY + 1.05, 0.06, M["rib"])
for i in range(15):
    x = DX0 + 1.0 + i * 3.0
    if abs(x - DOCKS_X) > 6.0:
        box(docks, f"docks_post_{i}", (x, BY * 0.5, DZ0 + 5.9), (0.26, BY, 0.26), M["rib"], bevel=0.02)
# Waiting seats, a kiosk with screens, floor lines to the gates.
for row, z in enumerate((14.0, 20.0)):
    for i, x in enumerate((DOCKS_X - 12.0, DOCKS_X + 12.0)):
        box(docks, f"docks_bench_{row}_{i}", (x, 0.42, z), (6.0, 0.14, 0.8), M["wood"], tile=1.0, bevel=0.02)
        box(docks, f"docks_bench_leg_{row}_{i}", (x, 0.18, z), (5.2, 0.36, 0.3), M["rib"])
        for s, side in enumerate((-2.0, 0.0, 2.0)):
            add_seat(f"docks_bench_{row}_{i}_{s}", (x + side, 1.22, z), 0.0 if False else 180.0, (x + side, 0.5, z), (0.5, 0.45, 0.5))
    place_model(docks, "potted_plant_04", (DOCKS_X + (row * 2 - 1) * 5.5, 0, z + 2.0), scale=2.0, name=f"nocol_docks_plant_{row}")
for s, x in enumerate((DOCKS_X - 12.0, DOCKS_X + 12.0)):
    lit_stripe(docks, f"docks_line_{s}", (x, 0.006, (DZ0 + DZ1) * 0.5 + 6), (0.18, 0.012, DZ1 - DZ0 - 14), M["stripe"])
    sign(docks, f"docks_gate_{s}", f"BERTH {s + 1}", (x, 11.6, DZ1 - 0.2), 180, 0.8, M["sign"])
# Departure boards on the side walls, so the middle of the hall keeps its view of the ships.
for i, (x, yaw) in enumerate(((DX0 + 0.12, 90), (DX1 - 0.12, -90))):
    screen_housing(docks, f"docks_board_{i}", (x, 3.0, 12.0), yaw, 6.0, 3.4, M["dark"])
    add_screen(f"docks_board_{i}", (x, 3.0, 12.0), yaw, 6.0, 3.4, "work")
for i, (asset, x, z, yaw) in enumerate((("industrial_storage_cart", DX0 + 3, 30.0, 20), ("metal_tool_chest", DX0 + 2, 34.0, 90), ("tool_cart", DX1 - 3, 31.0, 200), ("portable_generator", DX1 - 2.5, 35.0, -30))):
    place_model(docks, asset, (x, 0, z), yaw=yaw, name=f"docks_gear_{i}")
add_probe((DOCKS_X, 5.0, (DZ0 + DZ1) * 0.5), (DX0, 0, DZ0), (DX1, DH, DZ1))
for i, x in enumerate((DOCKS_X - 11.0, DOCKS_X + 11.0)):
    add_light(f"docks_{i}", type="spot", position=[x, DH - 0.5, 18.0], direction=[0, -1, 0], color=[0.9, 0.95, 1.0], intensity=900.0, range=30.0, inner=44.0, outer=74.0, shadow=i == 0)
for i, (x, z) in enumerate(((DOCKS_X - 11.0, 30.0), (DOCKS_X + 11.0, 30.0), (DOCKS_X, 6.0))):
    add_light(f"docks_fill_{i}", type="spot", position=[x, DH - 0.5, z], direction=[0, -1, 0], color=[0.9, 0.95, 1.0], intensity=700.0, range=26.0, inner=44.0, outer=74.0, shadow=False)
switch(docks, "docks_lights", (DX1 - 0.1, 1.3, DZ0 + 4.0), (-1, 0), "Switch the floodlights", {"lights": ["docks_0", "docks_1", "docks_fill_0", "docks_fill_1", "docks_fill_2"]})

# --- cargo: a tall bay of racks ------------------------------------------------------
cargo = collection("cargo")
GX0, GX1, GH = CARGO_X - 15.0, CARGO_X + 15.0, 16.0
GZ0, GZ1 = CARGO_Z0, CARGO_Z1 - 0.3
box(cargo, "cargo_floor", (CARGO_X, -0.15, (GZ0 + GZ1) * 0.5), (GX1 - GX0 + 0.6, 0.3, GZ1 - GZ0 + 0.6), M["hangar"], tile=4.0)
box(cargo, "cargo_ceiling", (CARGO_X, GH + 0.15, (GZ0 + GZ1) * 0.5), (GX1 - GX0 + 0.6, 0.3, GZ1 - GZ0 + 0.6), M["shell"], tile=4.0)
wall(cargo, "cargo_n", (GX0, GZ0 - 0.15), (GX1, GZ0 - 0.15), 0, GH, 0.3, M["shell"])
wall(cargo, "cargo_w", (GX0 - 0.15, GZ0), (GX0 - 0.15, GZ1), 0, GH, 0.3, M["shell"])
wall(cargo, "cargo_e", (GX1 + 0.15, GZ0), (GX1 + 0.15, GZ1), 0, GH, 0.3, M["shell"])
wall_with_gaps(cargo, "cargo_s", (GX0, GZ1 + 0.15), (GX1, GZ1 + 0.15), 0, GH, 0.3, M["shell"], [((GX1 - GX0) * 0.5, 7.0, 0, 5.5)])
sign(cargo, "cargo_sign", "CARGO", (CARGO_X, 6.4, GZ1 - 0.1), 180, 0.9, M["sign"])
# Racks: uprights and three shelves, with crates built in. The loose ones are props.
RACK_XS = (GX0 + 2.0, GX0 + 7.5, GX1 - 7.5, GX1 - 2.0)
for r, rx in enumerate(RACK_XS):
    rz0, rz1 = GZ0 + 2.0, GZ1 - 14.0
    for k in range(6):
        z = rz0 + (rz1 - rz0) * k / 5
        for s in (-0.95, 0.95):
            box(cargo, f"rack_{r}_up_{k}_{s}", (rx + s, 6.0, z), (0.14, 12.0, 0.14), M["rib"])
    for lv, y in enumerate((0.25, 3.2, 6.2, 9.2)):
        box(cargo, f"rack_{r}_shelf_{lv}", (rx, y, (rz0 + rz1) * 0.5), (2.1, 0.12, rz1 - rz0 + 0.3), M["stripe"] if lv == 0 else M["rib"])
        for c in range(9):
            if (r * 3 + lv * 5 + c * 7) % 4 == 0:
                continue
            z = rz0 + 0.9 + c * (rz1 - rz0 - 1.8) / 8
            mat = (M["wood"], M["shell"], M["hull"])[(r + lv + c) % 3]
            size = 1.2 + ((r + c + lv) % 3) * 0.25
            box(cargo, f"rack_{r}_box_{lv}_{c}", (rx, y + 0.06 + size * 0.5, z), (size, size, size), mat, tile=1.0, bevel=0.02)
place_model(cargo, "overhead_crane", (CARGO_X, 11.5, -50.5), yaw=90, name="cargo_crane")
for i in range(5):
    x = GX0 + 3.0 + i * 6.0
    lit_stripe(cargo, f"cargo_lamp_{i}", (x, GH - 0.04, (GZ0 + GZ1) * 0.5), (0.6, 0.05, GZ1 - GZ0 - 6), M["panel"])
add_probe((CARGO_X, 5.0, (GZ0 + GZ1) * 0.5), (GX0, 0, GZ0), (GX1, GH, GZ1))
for i, z in enumerate((-56.5, -42.5)):
    add_light(f"cargo_{i}", type="spot", position=[CARGO_X, GH - 0.5, z], direction=[0, -1, 0], color=[1, 0.95, 0.85], intensity=800.0, range=30.0, inner=44.0, outer=72.0, shadow=i == 0)

# --- outside: the hull you see from every window, the great ring, and the ships at the docks ---------------------------
outside = collection("outside")
# It rises above the horizon of every window, so it reads as part of the same station.
RING_C = (70.0, -42.0, -40.0)
RING_R, RING_W, RING_H = 300.0, 70.0, 56.0
M["ring_hull"] = plain("st_ring_hull", (0.1, 0.11, 0.13), rough=0.55, metal=0.4)
ring_wall(outside, "nocol_ring_hull", (RING_C[0], 0, RING_C[2]), RING_R, RING_C[1] - RING_H * 0.5, RING_C[1] + RING_H * 0.5, RING_W, M["ring_hull"], segments=256, tile=12.0)
# Rows of lit windows in separate blocks, so it reads as decks far away and not as painted stripes.
for row, (y, mat, step, width) in enumerate(((RING_C[1] + 21.0, M["windows"], 2.4, 1.3), (RING_C[1] + 13.0, M["windows"], 1.8, 0.8), (RING_C[1] + 5.0, M["windows"], 3.0, 1.9), (RING_C[1] + 26.5, M["accent"], 12.0, 0.5))):
    for k in range(int(360 / step)):
        # Some blocks are dark, as a real station's would be.
        if (k * 7 + row * 3) % 5 == 0:
            continue
        a0 = k * step
        ring_wall(outside, f"nocol_noshadow_ring_lit_{row}_{k}", (RING_C[0], 0, RING_C[2]), RING_R - 0.4, y, y + 1.6, 0.3, mat, segments=2, a0=a0, a1=a0 + width)
for k in range(8):
    a = k * 45 + 11.0
    ar = math.radians(a)
    length = RING_R - 30.0
    box(outside, f"nocol_spoke_{k}", (RING_C[0] + math.cos(ar) * (length * 0.5 + 30), RING_C[1], RING_C[2] - math.sin(ar) * (length * 0.5 + 30)), (length, 9.0, 11.0), M["shell"], tile=10.0, yaw=a)
    lit_stripe(outside, f"spoke_lit_{k}", (RING_C[0] + math.cos(ar) * (length * 0.5 + 30), RING_C[1] + 4.6, RING_C[2] - math.sin(ar) * (length * 0.5 + 30)), (length, 0.3, 1.0), M["accent"]) if False else None
# The hull around the spine, seen from the great windows of quarters and cargo.
HULL_X0 = ATR[0] + AR + 1.0  # past the atrium and the bridge above it
box(outside, "nocol_spine_hull_top", ((HULL_X0 + SPINE_X1 + 2) * 0.5, SPINE_H + 2.5, SPINE_Z), (SPINE_X1 + 2 - HULL_X0, 4.4, SPINE_W + 3), M["shell"], tile=8.0, bevel=0.4)


def ship(col, tag, x, z, scale, yaw_flip=1):
    """A docked freighter, nose towards the glass."""
    S = scale
    def part(name, c, size, mat, bevel=0.3):
        box(col, f"nocol_{tag}_{name}", (x + c[0] * S, 5.0 + c[1] * S, z + c[2] * S), (size[0] * S, size[1] * S, size[2] * S), mat, bevel=bevel * S)
    part("hull", (0, 0, 16), (9, 6, 30), M["hull"], 0.8)
    part("nose", (0, -0.4, -1.5), (6.8, 4.2, 6), M["hull"], 1.2)
    part("bridge", (0, 3.7, 3), (4.4, 2.0, 7), M["shell"], 0.5)
    part("spine", (0, 3.5, 18), (2.4, 1.2, 22), M["dark"], 0.2)
    for s in (-1, 1):
        part(f"pod_{s}", (s * 7.2, -0.6, 18), (4.2, 3.8, 18), M["shell"], 0.7)
        part(f"wing_{s}", (s * 5.6, 0.4, 25), (5.0, 0.5, 9), M["hull"], 0.1)
        part(f"cont_{s}a", (s * 3.0, -3.6, 12), (2.6, 2.0, 7), M["stripe"], 0.1)
        part(f"cont_{s}b", (s * 3.0, -3.6, 20), (2.6, 2.0, 7), M["wood"], 0.1)
        box(col, f"nocol_noshadow_{tag}_thrust_{s}", (x + s * 7.2 * S, 5.0 - 0.6 * S, z + 27.2 * S), (3.0 * S, 2.6 * S, 0.1), M["accent"])
    box(col, f"nocol_noshadow_{tag}_canopy", (x, 5.0 + 3.9 * S, z + (-0.1) * S), (3.6 * S, 0.9 * S, 0.1), M["panel"])
    for i in range(10):
        box(col, f"nocol_noshadow_{tag}_port_{i}", (x + 4.56 * S, 5.0 + 1.0 * S, z + (4 + i * 2.6) * S), (0.1, 0.4 * S, 1.2 * S), M["windows"])
        box(col, f"nocol_noshadow_{tag}_port2_{i}", (x - 4.56 * S, 5.0 + 1.0 * S, z + (4 + i * 2.6) * S), (0.1, 0.4 * S, 1.2 * S), M["windows"])


ship(outside, "ship_a", DOCKS_X - 13.0, DZ1 + 9.0, 1.0)
ship(outside, "ship_b", DOCKS_X + 13.0, DZ1 + 6.0, 0.8)
for x in (DOCKS_X - 13.0, DOCKS_X + 13.0):
    box(outside, f"nocol_gangway_{x}", (x, 3.6, DZ1 + 3.5), (2.8, 2.6, 7.0), M["shell"], tile=3.0, bevel=0.25)

exec(compile((pathlib.Path(__file__).parent / "decks.py").read_text(), "decks.py", "exec"))
world["places"] = [
    {"name": "Central hub", "eye": [0, 1.62, 3.5], "yaw": 0, "min": [-9.5, 0, -9.5], "max": [9.5, 8, 9.5]},
    {"name": "Bridge", "eye": [ATR[0], BRIDGE_Y + 1.62, ATR[1] - 9.5], "yaw": 0, "min": [ATR[0] - AR, BRIDGE_Y - 0.5, ATR[1] - AR], "max": [ATR[0] + AR, BRIDGE_Y + 16, ATR[1] + AR]},
    {"name": "Crew deck", "eye": [ATR[0] - 9.5, CREW_Y + 1.62, ATR[1]], "yaw": 90, "min": [ATR[0] - AR, CREW_Y - 0.5, ATR[1] - AR], "max": [ATR[0] + AR, BRIDGE_Y - 0.5, ATR[1] + AR]},
    {"name": "Canteen", "eye": [ATR[0], CREW_Y + 1.62, CANTEEN[3] - 2.0], "yaw": 0, "min": [CANTEEN[0], CREW_Y, CANTEEN[2]], "max": [CANTEEN[1], CREW_Y + 4, CANTEEN[3]]},
    {"name": "Bunks", "eye": [BUNKS[0] + 3, CREW_Y + 1.62, BUNKS[3] - 2.0], "yaw": 0, "min": [BUNKS[0], CREW_Y, BUNKS[2]], "max": [BUNKS[1], CREW_Y + 4, BUNKS[3]]},
    {"name": "Gym", "eye": [GYM[1] - 2.0, CREW_Y + 1.62, ATR[1]], "yaw": 90, "min": [GYM[0], CREW_Y, GYM[2]], "max": [GYM[1], CREW_Y + 4, GYM[3]]},
    {"name": "Atrium", "eye": [ATR[0] - 9.5, 1.62, ATR[1]], "yaw": 90, "min": [ATR[0] - AR, 0, ATR[1] - AR], "max": [ATR[0] + AR, CREW_Y - 0.5, ATR[1] + AR]},
    {"name": "Engineering", "eye": [ATR[0], ENG_Y + 1.62, ATR[1] - 9.5], "yaw": 0, "min": [ATR[0] - AR, ENG_Y - 0.5, ATR[1] - AR], "max": [ATR[0] + AR, -0.5, ATR[1] + AR]},
    {"name": "Machine hall", "eye": [ATR[0], ENG_Y + 1.62, MACHINE[3] - 3.0], "yaw": 0, "min": [MACHINE[0], ENG_Y, MACHINE[2]], "max": [MACHINE[1], ENG_Y + 7, MACHINE[3]]},
    {"name": "Workshop", "eye": [WORKSHOP[0] + 3.0, ENG_Y + 1.62, ATR[1]], "yaw": -90, "min": [WORKSHOP[0], ENG_Y, WORKSHOP[2]], "max": [WORKSHOP[1], ENG_Y + 6, WORKSHOP[3]]},
    {"name": "Office", "eye": [0, 1.62, -21.5], "yaw": 0, "min": [OX0, 0, OZ0], "max": [OX1, OH, OZ1]},
    {"name": "Cinema", "eye": [20, 2.42, 0], "yaw": 90, "min": [CX0, 0, CZ0], "max": [CX1, CHT, CZ1]},
    {"name": "Hangar", "eye": [-20, 1.62, 0], "yaw": -90, "min": [HX0, 0, HZ0], "max": [HX1, HHT, HZ1]},
    {"name": "Zero-G lab", "eye": [20, 1.62, 20], "yaw": 135, "min": [LC[0] - LR, 0, LC[2] - LR], "max": [LC[0] + LR, LH, LC[2] + LR]},
    {"name": "Observatory", "eye": [0, 1.62, 22], "yaw": 180, "min": [OBC[0] - OR, 0, OBC[2] - OR], "max": [OBC[0] + OR, 14, OBC[2] + OR]},
    {"name": "Quarters", "eye": [QUARTERS_X, 1.62, QZ1 - 3], "yaw": 0, "min": [QUARTERS_X - 15, 0, QZ0], "max": [QUARTERS_X + 15, QH, QZ1]},
    {"name": "My room", "eye": [QUARTERS_X, 1.62, MZ1 - 3], "yaw": 0, "min": [MX0, 0, MZ0], "max": [MX1, MH, MZ1]},
    {"name": "Docks", "eye": [DOCKS_X, 1.62, DZ0 + 8], "yaw": 180, "min": [DX0, 0, DZ0], "max": [DX1, DH, DZ1]},
    {"name": "Cargo", "eye": [CARGO_X, 1.62, GZ1 - 3], "yaw": 0, "min": [GX0, 0, GZ0], "max": [GX1, GH, GZ1]},
    {"name": "Reactor", "eye": [ATR[0], REACTOR_Y + 1.62, ATR[1] + 12.0], "yaw": 0, "min": [RX0, REACTOR_Y, RZ0], "max": [RX1, REACTOR_Y + 13, RZ1]},
    {"name": "Spine", "eye": [42, 1.62, SPINE_Z + 3], "yaw": -90, "min": [SPINE_X0, 0, SPINE_N], "max": [SPINE_X1, SPINE_H, SPINE_S]},
]

# Things to throw in the new districts.
EXPANSION_PROPS = {
    "crate": [(CARGO_X - 3.0 + i * 1.5, 0.4, -36.0 + (i % 2) * 1.3) for i in range(5)] + [(DOCKS_X - 16.0, 0.4, 32.0), (DOCKS_X - 14.5, 0.4, 33.2)],
    "crate_wood": [(CARGO_X + 4.0 + (i % 3) * 1.4, 0.5 + (i // 3) * 1.0, -34.0) for i in range(6)],
    "barrel": [(GX0 + 12.0, 0.6, -33.0), (GX0 + 13.2, 0.6, -33.5), (DX1 - 5.0, 0.6, 33.0)],
    "football": [(QUARTERS_X + 2.0, 0.3, MZ1 - 5.0), (DOCKS_X, 0.3, 24.0)],
    "duck": [(QUARTERS_X - 5.0, 0.6, MZ0 + 3.0), (QUARTERS_X + 11.0, 0.9, QZ1 - 8.0)],
    "cone": [(CARGO_X, 0.5, -44.5), (DOCKS_X + 6.0, 0.5, 28.0)],
}
# The Zero-G lab starts with no gravity, so everything in it hangs in the air, spread through the whole height of the room.
LAB_FLOATERS = {"football": 3, "crate": 3, "crate_wood": 2, "barrel": 2, "duck": 4, "ball": 4, "extinguisher": 1}
n = 0
for prop, count in LAB_FLOATERS.items():
    spots = EXPANSION_PROPS.setdefault(prop, [])
    for _ in range(count):
        a = math.radians(n * 137.5)
        r = 2.0 + (n * 1.7) % 5.2
        spots.append((LC[0] + math.cos(a) * r, 1.6 + (n * 2.3) % 9.5, LC[2] - math.sin(a) * r))
        n += 1
