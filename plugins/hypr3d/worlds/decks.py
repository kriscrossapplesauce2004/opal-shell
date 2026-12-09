# The atrium and everything stacked on it: from the bottom, the Reactor, Engineering, the main deck, the Crew deck and the Bridge.
# The light of the core runs up the middle of the shaft, and the elevator runs beside it, so every deck sees the others.
C = (ATR[0], 0, ATR[1])
CAR_R = 2.35
CAR_AT = (ATR[0], ATR[1] + 5.1)   # the car stands against the decks' south edge, and its gate faces +z, onto each landing
GATE_HALF = 12.5                  # half the gap in each deck's rail, in degrees, around 270 (+z)


def polar(r, a):
    """The point at radius r and angle a (degrees) from the atrium's centre. Angles grow towards -z."""
    ar = math.radians(a)
    return ATR[0] + math.cos(ar) * r, ATR[1] - math.sin(ar) * r


def annulus(col, name, r0, r1, y, mat, thick=0.3, tile=2.0):
    """A flat ring floor, with its top at y and its texture at real size."""
    o = ring_wall(col, name, C, r0, y - thick, y, r1 - r0, mat, segments=128, tile=tile, smooth=False)
    worldkit._uv_box(o.data, tile)
    return o


def band(col, tag, y0, y1, doors):
    """The atrium's wall for one storey. A door is (angle, half width in degrees, top)."""
    doors = sorted(doors)
    for i, (a, half, top) in enumerate(doors):
        na, nhalf, _ = doors[(i + 1) % len(doors)]
        ring_wall(col, f"{tag}_wall_{i}", C, AR, y0, y1, 0.3, M["wall"], segments=128, a0=a + half, a1=na - nhalf + (360 if i == len(doors) - 1 else 0))
        if top < y1:
            ring_wall(col, f"{tag}_lintel_{i}", C, AR, top, y1, 0.3, M["wall"], segments=64, a0=a - half, a1=a + half)
        ring_wall(col, f"nocol_noshadow_{tag}_doorlight_{i}", C, AR - 0.05, top + 0.03, top + 0.11, 0.03, M["accent"], segments=64, a0=a - half, a1=a + half)
    for k in range(24):
        a = k * 15 + 7.5
        if any(abs(((a - d[0] + 180) % 360) - 180) < d[1] + 3 for d in doors):
            continue
        x, z = polar(AR - 0.1, a)
        box(col, f"{tag}_rib_{k}", (x, (y0 + y1) * 0.5, z), (0.2, y1 - y0, 0.32), M["rib"], bevel=0.02, yaw=a)


def portal(col, tag, angle, y, width, height):
    """A short passage through the atrium's wall, from just inside it to just outside."""
    r0, r1 = AR - 0.2, AR + 1.7
    xm, zm = polar((r0 + r1) * 0.5, angle)
    ar = math.radians(angle)
    ox, oz = -math.sin(ar), -math.cos(ar)   # across the passage
    length = r1 - r0
    box(col, f"{tag}_floor", (xm, y - 0.15, zm), (length, 0.3, width + 0.6), M["floor"], yaw=angle)
    box(col, f"{tag}_roof", (xm, y + height + 0.15, zm), (length, 0.3, width + 0.6), M["rib"], yaw=angle)
    for s in (-1, 1):
        box(col, f"{tag}_jamb_{s}", (xm + ox * s * (width * 0.5 + 0.15), y + height * 0.5, zm + oz * s * (width * 0.5 + 0.15)), (length, height, 0.3), M["rib"], yaw=angle)


def deck_edge(col, tag, y):
    """The edge of a deck over the shaft: a glass rail with a gap at the elevator."""
    ring_wall(col, f"noshadow_{tag}_rail_glass", C, AV, y, y + 1.02, 0.03, M["glass"], segments=128, a0=270 + GATE_HALF, a1=270 - GATE_HALF + 360)
    ring_wall(col, f"nocol_{tag}_rail_top", C, AV - 0.03, y + 1.02, y + 1.08, 0.09, M["rib"], segments=128, a0=270 + GATE_HALF, a1=270 - GATE_HALF + 360)
    ring_wall(col, f"nocol_noshadow_{tag}_rail_kick", C, AV + 0.05, y + 0.02, y + 0.06, 0.03, M["accent"], segments=128, a0=270 + GATE_HALF, a1=270 - GATE_HALF + 360)
    for k in range(24):
        a = k * 15 + 7.5
        if abs(a - 270) < GATE_HALF:
            continue
        x, z = polar(AV + 0.01, a)
        box(col, f"nocol_{tag}_post_{k}", (x, y + 0.53, z), (0.05, 1.06, 0.05), M["rib"], yaw=a)
    # The landing: amber edge at the gate, so it is plain where the car comes.
    x, z = polar(AV + 0.22, 270)
    box(col, f"nocol_noshadow_{tag}_landing", (x, y + 0.008, z), (3.3, 0.012, 0.16), M["stripe"])
    for s in (-1, 1):
        px = ATR[0] + s * 1.72
        pz = ATR[1] + AV + 0.02
        box(col, f"{tag}_gatepost_{s}", (px, y + 0.6, pz), (0.14, 1.2, 0.14), M["rib"], bevel=0.015)
        box(col, f"nocol_noshadow_{tag}_gatelight_{s}", (px, y + 1.22, pz), (0.1, 0.03, 0.1), M["amber"])


# --- the atrium -----------------------------------------------------------------------------------------------------------
atrium = collection("atrium")
annulus(atrium, "eng_floor", AV, AR + 0.3, ENG_Y, M["floor"], tile=3.0)
annulus(atrium, "main_floor", AV, AR + 0.3, 0.0, M["marble"], tile=3.0)
annulus(atrium, "crew_floor", AV, AR + 0.3, CREW_Y, M["lam"], tile=2.4)
for tag, y in (("eng", ENG_Y), ("main", 0.0), ("crew", CREW_Y)):
    deck_edge(atrium, tag, y)
band(atrium, "eng", -17.0, -0.3, [(90, 11.0, ENG_Y + 3.4), (0, 11.0, ENG_Y + 3.4)])
band(atrium, "main", -0.3, CREW_Y - 0.3, [(225, 8.0, CH), (0, 11.5, 4.2)])
band(atrium, "crew", CREW_Y - 0.3, BRIDGE_Y - 0.3, [(90, 9.0, CREW_Y + 3.0), (180, 9.0, CREW_Y + 3.0)])
portal(atrium, "eng_door_n", 90, ENG_Y, 4.4, 3.4)
portal(atrium, "eng_door_e", 0, ENG_Y, 4.4, 3.4)
portal(atrium, "crew_door_n", 90, CREW_Y, 3.6, 3.0)
portal(atrium, "crew_door_w", 180, CREW_Y, 3.6, 3.0)
# Under each deck a cove of light follows the shaft, and one follows the wall, so the storeys read from the car.
for tag, y in (("eng", ENG_Y), ("main", 0.0), ("crew", CREW_Y), ("bridge", BRIDGE_Y)):
    ring_wall(atrium, f"nocol_noshadow_{tag}_undercove", C, AV + 0.12, y - 0.34, y - 0.3, 0.05, M["strip"] if tag != "crew" else M["warm"], segments=128)
    ring_wall(atrium, f"nocol_noshadow_{tag}_wallcove", C, AR - 0.14, y - 0.5, y - 0.44, 0.05, M["warm"] if tag == "crew" else M["strip"], segments=128)
# The light of the core, in a glass sleeve, held by struts at each deck.
TOP = BRIDGE_Y + 18.0
cylinder(atrium, "nocol_beam", (ATR[0], (REACTOR_Y + 2.0 + TOP) * 0.5, ATR[1]), 0.95, TOP - REACTOR_Y - 2.0, M["core"], segments=48)
ring_wall(atrium, "noshadow_nocol_beam_glass", C, 1.45, -17.0, BRIDGE_Y + 5.0, 0.03, M["glass"], segments=64)
for i in range(16):
    y = -16.0 + i * 2.7
    ring_wall(atrium, f"nocol_noshadow_beam_ring_{i}", C, 1.5, y, y + 0.09, 0.03, M["core_dim"], segments=48)
for tag, y in (("eng", ENG_Y), ("main", 0.0), ("crew", CREW_Y), ("bridge", BRIDGE_Y)):
    ring_wall(atrium, f"{tag}_collar", C, 1.5, y - 0.45, y - 0.05, 0.22, M["rib"], segments=48)
    for a in (30, 150, 90):
        x, z = polar((1.6 + AV) * 0.5, a)
        box(atrium, f"{tag}_strut_{a}", (x, y - 0.25, z), (AV - 1.6, 0.3, 0.26), M["rib"], bevel=0.02, yaw=a)
# The rails the car runs on, from the Reactor's floor to the Bridge.
RAIL_H = BRIDGE_Y + 3.6 - REACTOR_Y
for s in (-1, 1):
    x = CAR_AT[0] + s * (CAR_R + 0.28)
    box(atrium, f"nocol_car_rail_{s}", (x, REACTOR_Y + RAIL_H * 0.5, CAR_AT[1]), (0.22, RAIL_H, 0.34), M["rib"], bevel=0.02)
    box(atrium, f"nocol_noshadow_car_rail_lit_{s}", (x, REACTOR_Y + RAIL_H * 0.5, CAR_AT[1] + 0.18), (0.04, RAIL_H, 0.02), M["accent"])
# Which deck this is, on the wall the car's gate looks at, so it can be read on the way past.
for tag, y, text in (("eng", ENG_Y, "ENGINEERING"), ("main", 0.0, "MAIN DECK"), ("crew", CREW_Y, "CREW")):
    sign(atrium, f"{tag}_deck_sign", text, (ATR[0], y + 4.4, ATR[1] + AR - 0.2), 180, 0.62, M["sign"])
sign(atrium, "main_sign_spine", "SPINE", (ATR[0] + AR - 0.25, 4.7, ATR[1]), -90, 0.42, M["sign"])
sign(atrium, "main_sign_hub", "HUB", (polar(AR - 0.25, 225)[0], CH + 0.5, polar(AR - 0.25, 225)[1]), 45, 0.36, M["sign"])
sign(atrium, "eng_sign_machine", "MACHINE HALL", (ATR[0], ENG_Y + 3.95, ATR[1] - AR + 0.25), 0, 0.34, M["sign"])
sign(atrium, "eng_sign_workshop", "WORKSHOP", (ATR[0] + AR - 0.25, ENG_Y + 3.95, ATR[1]), -90, 0.34, M["sign"])
sign(atrium, "crew_sign_canteen", "CANTEEN", (ATR[0], CREW_Y + 3.5, ATR[1] - AR + 0.25), 0, 0.34, M["sign"])
sign(atrium, "crew_sign_gym", "GYM", (ATR[0] - AR + 0.25, CREW_Y + 3.5, ATR[1]), 90, 0.34, M["sign"])
for lo, hi, x in ((ENG_Y, -0.5, 0), (0.0, CREW_Y - 0.5, 0), (CREW_Y, BRIDGE_Y - 0.5, 0)):
    add_probe((ATR[0] - 10.0, lo + 2.2, ATR[1]), (ATR[0] - AR, lo, ATR[1] - AR), (ATR[0] + AR, hi, ATR[1] + AR))
for i, y in enumerate((-8.0, 4.0, 12.0, 24.0)):
    add_light(f"beam_{i}", type="point", position=[ATR[0], y, ATR[1]], color=[0.35, 0.78, 1.0], intensity=170.0, range=16.0, shadow=False)
for i, a in enumerate((60, 180, 300)):
    x, z = polar(10.2, a)
    add_light(f"atrium_main_{i}", type="spot", position=[x, CREW_Y - 0.5, z], direction=[0, -1, 0], color=[1, 0.9, 0.78], intensity=46.0, range=11.0, inner=48.0, outer=76.0, shadow=False)
    add_light(f"atrium_crew_{i}", type="spot", position=[x, BRIDGE_Y - 0.5, z], direction=[0, -1, 0], color=[1, 0.84, 0.64], intensity=40.0, range=10.0, inner=48.0, outer=76.0, shadow=False)
    add_light(f"atrium_eng_{i}", type="spot", position=[x, -0.6, z], direction=[0, -1, 0], color=[0.82, 0.92, 1.0], intensity=70.0, range=15.0, inner=48.0, outer=76.0, shadow=False)

# --- the Reactor: a hall at the bottom of the shaft, with the core under the light -------------------------------------------------
reactor = collection("reactor")
RY = REACTOR_Y
RX0, RX1, RZ0, RZ1 = ATR[0] - 22.0, ATR[0] + 22.0, ATR[1] - 22.0, ATR[1] + 22.0
RH = 13.0
box(reactor, "reactor_floor", (ATR[0], RY - 0.15, ATR[1]), (RX1 - RX0 + 0.6, 0.3, RZ1 - RZ0 + 0.6), M["floor"], tile=3.0)
# The ceiling has the shaft's opening in the middle.
HOLE = 8.0
for tag, cx, cz, sx, sz in (("n", ATR[0], (RZ0 + ATR[1] - HOLE) * 0.5, RX1 - RX0, ATR[1] - HOLE - RZ0), ("s", ATR[0], (RZ1 + ATR[1] + HOLE) * 0.5, RX1 - RX0, RZ1 - ATR[1] - HOLE),
                            ("w", (RX0 + ATR[0] - HOLE) * 0.5, ATR[1], ATR[0] - HOLE - RX0, HOLE * 2), ("e", (RX1 + ATR[0] + HOLE) * 0.5, ATR[1], RX1 - ATR[0] - HOLE, HOLE * 2)):
    box(reactor, f"reactor_ceiling_{tag}", (cx, RY + RH + 0.15, cz), (sx, 0.3, sz), M["rib"], tile=3.0)
annulus(reactor, "reactor_ceiling_ring", AV, HOLE * 1.45, RY + RH + 0.3, M["rib"], tile=3.0)
wall(reactor, "reactor_n", (RX0, RZ0 - 0.15), (RX1, RZ0 - 0.15), RY, RY + RH, 0.3, M["shell"])
wall(reactor, "reactor_s", (RX0, RZ1 + 0.15), (RX1, RZ1 + 0.15), RY, RY + RH, 0.3, M["shell"])
wall(reactor, "reactor_w", (RX0 - 0.15, RZ0), (RX0 - 0.15, RZ1), RY, RY + RH, 0.3, M["shell"])
wall(reactor, "reactor_e", (RX1 + 0.15, RZ0), (RX1 + 0.15, RZ1), RY, RY + RH, 0.3, M["shell"])
# The core, on a stepped plinth, with the light going up through the ceiling.
cylinder(reactor, "core_base", (ATR[0], RY + 0.6, ATR[1]), 2.55, 1.2, M["rib"], segments=64)
cylinder(reactor, "core_step", (ATR[0], RY + 0.15, ATR[1]), 2.7, 0.3, M["hull"], segments=64)
ring_wall(reactor, "noshadow_nocol_core_glass", C, 1.7, RY + 1.2, RY + RH, 0.04, M["glass"], segments=64)
for k in range(12):
    x, z = polar(2.05, k * 30)
    box(reactor, f"core_bar_{k}", (x, RY + 1.2 + (RH - 1.2) * 0.5, z), (0.16, RH - 1.2, 0.16), M["rib"], bevel=0.02)
for i, y in enumerate((2.5, 5.0, 7.5, 10.0, 12.2)):
    ring_wall(reactor, f"nocol_noshadow_core_ring_{i}", C, 2.14, RY + y, RY + y + 0.14, 0.05, M["core_dim"], segments=64)
ring_wall(reactor, "nocol_noshadow_core_floor", C, 11.0, RY, RY + 0.012, 0.08, M["red"], segments=96)
# Coolant runs overhead from the core to the walls, on every side but the elevator's.
for k in range(6):
    a = k * 60 + 30
    if a == 270:
        continue
    length = 16.0
    x, z = polar(2.2 + length * 0.5, a)
    box(reactor, f"pipe_{k}", (x, RY + 9.0, z), (length, 0.7, 0.7), M["hull"], bevel=0.1, yaw=a)
    x, z = polar(2.2 + length + 0.6, a)
    box(reactor, f"pipe_drop_{k}", (x, RY + 4.75, z), (0.7, 9.2, 0.7), M["hull"], bevel=0.1, yaw=a)
    box(reactor, f"nocol_noshadow_pipe_glow_{k}", (x, RY + 4.6, z), (0.72, 0.1, 0.72), M["core_dim"], yaw=a)
sign(reactor, "reactor_sign", "REACTOR", (ATR[0], RY + 10.8, RZ1 - 0.1), 180, 1.0, M["sign"])
panels(reactor, "reactor_panel_n", (RX0, RZ0), (RX1, RZ0), RY + 0.3, RY + RH - 0.2, (0, 1), M["wall"], spacing=3.4, depth=0.1)
panels(reactor, "reactor_panel_s", (RX1, RZ1), (RX0, RZ1), RY + 0.3, RY + RH - 0.2, (0, -1), M["wall"], spacing=3.4, depth=0.1)
panels(reactor, "reactor_panel_w", (RX0, RZ1), (RX0, RZ0), RY + 0.3, RY + RH - 0.2, (1, 0), M["wall"], spacing=3.4, depth=0.1)
panels(reactor, "reactor_panel_e", (RX1, RZ0), (RX1, RZ1), RY + 0.3, RY + RH - 0.2, (-1, 0), M["wall"], spacing=3.4, depth=0.1)
for i, x in enumerate((ATR[0] - 8.0, ATR[0] + 8.0)):
    screen_housing(reactor, f"reactor_console_{i}", (x, RY + 2.4, RZ0 + 0.3), 0, 5.0, 2.8, M["dark"])
    add_screen(f"reactor_console_{i}", (x, RY + 2.4, RZ0 + 0.3), 0, 5.0, 2.8, "system")
add_probe((ATR[0] + 12.0, RY + 4.0, ATR[1]), (RX0, RY, RZ0), (RX1, RY + RH, RZ1))
add_light("reactor_core", type="point", position=[ATR[0], RY + 6.5, ATR[1]], color=[0.35, 0.78, 1.0], intensity=1500.0, range=36.0, shadow=False)
add_hotspot("reactor_dim", (ATR[0], RY + 1.5, ATR[1]), (2.8, 1.5, 2.8), "Switch the core glow", {"light": "reactor_core"})

# --- Engineering: a machine hall to the north, a workshop to the east ------------------------------------------------------
engineering = collection("engineering")
MACHINE = (ATR[0] - 18.0, ATR[0] + 18.0, -66.0, ATR[1] - AR - 1.0)
room(engineering, "machine", MACHINE[0], MACHINE[1], MACHINE[2], MACHINE[3], 7.0, M["hangar"], M["rib"], M["shell"], {"s": [(18.0, 4.4, ENG_Y, ENG_Y + 3.4)]}, floor_y=ENG_Y, tile_floor=4.0)
WORKSHOP = (ATR[0] + AR + 1.0, 64.0, ATR[1] - 10.0, ATR[1] + 10.0)
room(engineering, "workshop", WORKSHOP[0], WORKSHOP[1], WORKSHOP[2], WORKSHOP[3], 6.0, M["tiles"], M["ceiling"], M["wall"], {"w": [(10.0, 4.4, ENG_Y, ENG_Y + 3.4)]}, floor_y=ENG_Y)
for i in range(6):
    x = MACHINE[0] + 3.0 + i * 6.0
    box(engineering, f"nocol_machine_truss_{i}", (x, ENG_Y + 6.6, (MACHINE[2] + MACHINE[3]) * 0.5), (0.3, 0.5, MACHINE[3] - MACHINE[2]), M["rib"], bevel=0.02)
    box(engineering, f"nocol_noshadow_machine_lamp_{i}", (x + 3.0, ENG_Y + 6.94, (MACHINE[2] + MACHINE[3]) * 0.5), (0.4, 0.04, MACHINE[3] - MACHINE[2] - 3.0), M["panel"]) if i < 5 else None
for i in range(3):
    x = WORKSHOP[0] + 4.0 + i * 7.5
    box(engineering, f"nocol_noshadow_workshop_lamp_{i}", (x, ENG_Y + 5.97, ATR[1]), (0.5, 0.04, 15.0), M["panel"])
add_probe((ATR[0], ENG_Y + 3.0, (MACHINE[2] + MACHINE[3]) * 0.5), (MACHINE[0], ENG_Y, MACHINE[2]), (MACHINE[1], ENG_Y + 7, MACHINE[3]))
add_probe(((WORKSHOP[0] + WORKSHOP[1]) * 0.5, ENG_Y + 2.5, ATR[1]), (WORKSHOP[0], ENG_Y, WORKSHOP[2]), (WORKSHOP[1], ENG_Y + 6, WORKSHOP[3]))
for i, z in enumerate((MACHINE[2] + 7.0, MACHINE[3] - 7.0)):
    add_light(f"machine_{i}", type="spot", position=[ATR[0], ENG_Y + 6.6, z], direction=[0, -1, 0], color=[0.85, 0.93, 1.0], intensity=240.0, range=18.0, inner=52.0, outer=80.0, shadow=i == 0)
add_light("workshop", type="spot", position=[(WORKSHOP[0] + WORKSHOP[1]) * 0.5, ENG_Y + 5.7, ATR[1]], direction=[0, -1, 0], color=[1, 0.9, 0.78], intensity=170.0, range=15.0, inner=56.0, outer=82.0, shadow=True)
switch(engineering, "workshop_lights", (WORKSHOP[0] + 0.1, ENG_Y + 1.3, ATR[1] + 3.2), (1, 0), "Switch the workshop light", {"light": "workshop"})

# --- the Crew deck: the canteen, the bunks behind it, and the gym -------------------------------------------------------------
crew = collection("crew")
CH_CREW = 3.8
CANTEEN = (ATR[0] - 13.0, ATR[0] + 13.0, ATR[1] - AR - 19.0, ATR[1] - AR - 1.0)
BUNKS = (ATR[0] - 8.0, ATR[0] + 13.0, CANTEEN[2] - 15.3, CANTEEN[2] - 0.3)
GYM = (ATR[0] - AR - 17.5, ATR[0] - AR - 1.0, ATR[1] - 8.0, ATR[1] + 8.0)
y = CREW_Y
room(crew, "canteen", CANTEEN[0], CANTEEN[1], CANTEEN[2], CANTEEN[3], CH_CREW, M["lam"], M["wood"], M["wood_wall"],
     {"s": [(13.0, 3.6, y, y + 3.0)], "n": [(19.5, 2.4, y, y + 2.6)], "w": [(9.0, 13.0, y + 0.9, y + 3.2)], "e": [(9.0, 13.0, y + 0.9, y + 3.2)]}, floor_y=y, tile_floor=2.4)
wall(crew, "noshadow_canteen_glass_w", (CANTEEN[0] - 0.15, CANTEEN[2] + 2.5), (CANTEEN[0] - 0.15, CANTEEN[3] - 2.5), y + 0.9, y + 3.2, 0.04, M["glass"])
wall(crew, "noshadow_canteen_glass_e", (CANTEEN[1] + 0.15, CANTEEN[2] + 2.5), (CANTEEN[1] + 0.15, CANTEEN[3] - 2.5), y + 0.9, y + 3.2, 0.04, M["glass"])
room(crew, "bunks", BUNKS[0], BUNKS[1], BUNKS[2], BUNKS[3], 3.4, M["lam"], M["ceiling"], M["wood_wall"], {"s": [(14.5, 2.4, y, y + 2.6)]}, floor_y=y, tile_floor=2.4)
room(crew, "gym", GYM[0], GYM[1], GYM[2], GYM[3], CH_CREW, M["tiles"], M["ceiling"], M["wall"], {"e": [(8.0, 3.6, y, y + 3.0)], "w": [(8.0, 11.0, y + 0.7, y + 3.3)]}, floor_y=y)
wall(crew, "noshadow_gym_glass", (GYM[0] - 0.15, GYM[2] + 2.5), (GYM[0] - 0.15, GYM[3] - 2.5), y + 0.7, y + 3.3, 0.04, M["glass"])
for i in range(4):
    z = CANTEEN[2] + 2.5 + i * 4.3
    box(crew, f"nocol_noshadow_canteen_lamp_{i}", (ATR[0], y + CH_CREW - 0.015, z), (18.0, 0.03, 0.4), M["warm"])
for i in range(3):
    box(crew, f"nocol_noshadow_bunks_lamp_{i}", ((BUNKS[0] + BUNKS[1]) * 0.5, y + 3.385, BUNKS[2] + 2.5 + i * 5.0), (6.0, 0.03, 0.3), M["warm"])
for i in range(3):
    box(crew, f"nocol_noshadow_gym_lamp_{i}", (GYM[0] + 3.0 + i * 5.2, y + CH_CREW - 0.015, ATR[1]), (0.4, 0.03, 12.0), M["panel"])
add_probe((ATR[0], y + 1.9, (CANTEEN[2] + CANTEEN[3]) * 0.5), (CANTEEN[0], y, CANTEEN[2]), (CANTEEN[1], y + CH_CREW, CANTEEN[3]))
add_probe(((BUNKS[0] + BUNKS[1]) * 0.5, y + 1.7, (BUNKS[2] + BUNKS[3]) * 0.5), (BUNKS[0], y, BUNKS[2]), (BUNKS[1], y + 3.4, BUNKS[3]))
add_probe(((GYM[0] + GYM[1]) * 0.5, y + 1.9, ATR[1]), (GYM[0], y, GYM[2]), (GYM[1], y + CH_CREW, GYM[3]))
for i, z in enumerate((CANTEEN[2] + 5.0, CANTEEN[3] - 5.0)):
    add_light(f"canteen_{i}", type="spot", position=[ATR[0], y + CH_CREW - 0.1, z], direction=[0, -1, 0], color=[1, 0.82, 0.62], intensity=70.0, range=13.0, inner=56.0, outer=82.0, shadow=i == 0)
add_light("bunks", type="spot", position=[(BUNKS[0] + BUNKS[1]) * 0.5, y + 3.3, (BUNKS[2] + BUNKS[3]) * 0.5], direction=[0, -1, 0], color=[1, 0.8, 0.58], intensity=48.0, range=11.0, inner=56.0, outer=82.0, shadow=False)
add_light("gym", type="spot", position=[(GYM[0] + GYM[1]) * 0.5, y + CH_CREW - 0.1, ATR[1]], direction=[0, -1, 0], color=[0.92, 0.96, 1.0], intensity=80.0, range=12.0, inner=56.0, outer=82.0, shadow=True)
switch(crew, "canteen_lights", (CANTEEN[1] - 2.0, y + 1.3, CANTEEN[3] - 0.1), (0, -1), "Switch the canteen lights", {"lights": ["canteen_0", "canteen_1"]})
switch(crew, "gym_lights", (GYM[1] - 0.1, y + 1.3, ATR[1] + 3.0), (-1, 0), "Switch the gym light", {"light": "gym"})

# --- the Bridge: the top of the shaft, under a dome ---------------------------------------------------------------------------
bridge = collection("bridge")
BC = (ATR[0], BRIDGE_Y, ATR[1])
annulus(bridge, "bridge_floor", AV, AR + 0.3, BRIDGE_Y, M["wood"], tile=2.0)
deck_edge(bridge, "bridge", BRIDGE_Y)
ring_wall(bridge, "bridge_low", C, AR, BRIDGE_Y, BRIDGE_Y + 1.05, 0.35, M["rib"], segments=128)
ring_wall(bridge, "noshadow_bridge_glass", C, AR + 0.05, BRIDGE_Y + 1.05, BRIDGE_Y + 5.0, 0.04, M["glass"], segments=128)
ring_wall(bridge, "bridge_collar", C, AR - 0.05, BRIDGE_Y + 4.95, BRIDGE_Y + 5.25, 0.4, M["rib"], segments=128)
dome(bridge, "noshadow_bridge_dome", C, AR + 0.1, BRIDGE_Y + 5.2, M["glass"], segments=64, rings=12)
for k in range(12):
    x, z = polar(AR + 0.08, k * 30 + 15)
    box(bridge, f"bridge_post_{k}", (x, BRIDGE_Y + 3.0, z), (0.2, 3.9, 0.16), M["rib"], bevel=0.015, yaw=k * 30 + 15)
# Three desks in a curve facing north, each with a display, in front of the command chair.
for i, a in enumerate((68, 90, 112)):
    x, z = polar(11.2, a)
    yaw = a - 90
    box(bridge, f"bridge_console_{i}", (x, BRIDGE_Y + 0.45, z), (4.2, 0.9, 0.9), M["dark"], bevel=0.04, yaw=yaw)
    box(bridge, f"nocol_noshadow_bridge_console_glow_{i}", (x, BRIDGE_Y + 0.93, z), (4.0, 0.015, 0.7), M["core_dim"], yaw=yaw)
    sx, sz = polar(11.42, a)
    screen_housing(bridge, f"bridge_screen_{i}", (sx, BRIDGE_Y + 1.5, sz), yaw, 2.5, 1.1, M["dark"])
    add_screen(f"bridge_screen_{i}", (sx, BRIDGE_Y + 1.5, sz), yaw, 2.5, 1.1, "work")
place_model(bridge, "modern_arm_chair_01", (ATR[0], BRIDGE_Y, ATR[1] - 8.6), yaw=180, scale=1.2, name="nocol_bridge_chair")
add_seat("bridge_chair", (ATR[0], BRIDGE_Y + 1.2, ATR[1] - 8.8), 0.0, (ATR[0], BRIDGE_Y + 0.5, ATR[1] - 8.6))
ring_wall(bridge, "nocol_noshadow_bridge_ring", C, AR - 0.5, BRIDGE_Y, BRIDGE_Y + 0.012, 0.05, M["accent"], segments=128)
sign(bridge, "bridge_deck_sign", "BRIDGE", (ATR[0], BRIDGE_Y + 2.5, ATR[1] + AR - 0.3), 180, 0.6, M["sign"])
add_probe((ATR[0] - 10.0, BRIDGE_Y + 2.0, ATR[1]), (ATR[0] - AR, BRIDGE_Y, ATR[1] - AR), (ATR[0] + AR, BRIDGE_Y + 19, ATR[1] + AR))
for i, a in enumerate((90, 210, 330)):
    x, z = polar(10.2, a)
    add_light(f"bridge_{i}", type="spot", position=[x, BRIDGE_Y + 5.0, z], direction=[0, -1, 0], color=[1, 0.88, 0.72], intensity=46.0, range=10.0, inner=44.0, outer=74.0, shadow=False)

# --- the elevator: an open car, so the trip is the point. These move, so they carry no saved light ----------------------------
M["car_floor"] = textured("st_car_floor", "metal_plate", tint=(0.42, 0.43, 0.46))
car = collection("car_pod")
O = (0, 0, 0)
GATE_A = 36.0  # half the car's gate, in degrees, around 270 (+z)
disc_floor(car, "car_floor", O, CAR_R, 0.0, M["car_floor"], segments=64, tile=2.0, thickness=0.16)
ring_wall(car, "car_skirt", O, CAR_R - 0.02, -0.32, -0.14, 0.04, M["rib"], segments=64)
ring_wall(car, "car_edge_lit", O, CAR_R - 0.14, 0.004, 0.012, 0.06, M["accent"], segments=64)
ring_wall(car, "car_rail_low", O, CAR_R - 0.05, 0.0, 1.05, 0.03, M["glass"], segments=64, a0=270 + GATE_A, a1=270 - GATE_A + 360)
ring_wall(car, "car_rail_top", O, CAR_R - 0.08, 1.02, 1.09, 0.1, M["rib"], segments=64, a0=270 + GATE_A, a1=270 - GATE_A + 360)
# The frame carries the top ring and the lamp, and leaves the view open all round.
for k, a in enumerate((270 - GATE_A, 270 + GATE_A, 0, 180, 90 - 40, 90 + 40)):
    ar = math.radians(a)
    box(car, f"car_post_{k}", (math.cos(ar) * (CAR_R - 0.05), 1.42, -math.sin(ar) * (CAR_R - 0.05)), (0.09, 2.84, 0.09), M["rib"], bevel=0.012, yaw=a)
ring_wall(car, "car_top", O, CAR_R - 0.14, 2.8, 2.9, 0.14, M["rib"], segments=64)
ring_wall(car, "car_top_lit", O, CAR_R - 0.16, 2.78, 2.8, 0.12, M["warm"], segments=64)
for s in (-1, 1):
    box(car, f"car_shoe_{s}", (s * (CAR_R + 0.08), 0.05, 0), (0.26, 0.5, 0.5), M["rib"], bevel=0.02)
    box(car, f"car_shoe_top_{s}", (s * (CAR_R + 0.08), 2.7, 0), (0.26, 0.4, 0.5), M["rib"], bevel=0.02)
# The panel: a dark board at the back of the car, for the deck list.
box(car, "car_panel", (0, 1.35, -1.72), (0.86, 1.2, 0.1), M["dark"], bevel=0.015)
box(car, "car_panel_stand", (0, 0.4, -1.74), (0.3, 0.8, 0.14), M["rib"])
box(car, "car_panel_trim", (0, 1.98, -1.69), (0.8, 0.02, 0.02), M["accent"])
door = collection("car_pod_door")
ring_wall(door, "car_gate_glass", O, CAR_R - 0.05, 0.0, 1.05, 0.03, M["glass"], segments=64, a0=270 - GATE_A, a1=270 + GATE_A)
ring_wall(door, "car_gate_top", O, CAR_R - 0.08, 1.02, 1.09, 0.1, M["rib"], segments=64, a0=270 - GATE_A, a1=270 + GATE_A)
gate = collection("car_gate")
box(gate, "gate_glass", (0, 0.52, AV - 5.1 + 0.02), (3.3, 1.04, 0.03), M["glass"])
box(gate, "gate_top", (0, 1.06, AV - 5.1 + 0.02), (3.34, 0.07, 0.09), M["rib"], bevel=0.01)
STOPS = [("Bridge", BRIDGE_Y), ("Crew deck", CREW_Y), ("Main deck", 0.0), ("Engineering", ENG_Y), ("Reactor", REACTOR_Y)]
world["vehicles"] = {"pod": {"glb": "car_pod.glb", "position": [0.0, -500.0, 0.0]}, "pod_door": {"glb": "car_pod_door.glb", "position": [0.0, -500.0, 0.0]}}
for i in range(len(STOPS)):
    world["vehicles"][f"gate_{i}"] = {"glb": "car_gate.glb", "position": [0.0, -500.0, 0.0]}
world["pods"] = [{"name": n, "at": [CAR_AT[0], y, CAR_AT[1]], "yaw": 0.0} for n, y in STOPS]
