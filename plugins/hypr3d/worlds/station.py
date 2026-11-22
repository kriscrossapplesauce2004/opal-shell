"""Builds the orbital station. Run: blender -b -P station.py -- OUT_DIR [--no-bake] [--only module]"""
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from worldkit import *  # noqa: E402,F403
import worldkit  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:]
OUT = pathlib.Path(args[0]).expanduser()
NO_BAKE = "--no-bake" in args
ONLY = set(args[args.index("--only") + 1].split(",")) if "--only" in args else None
OUT.mkdir(parents=True, exist_ok=True)
SIZE = int(args[args.index("--size") + 1]) if "--size" in args else 2048
SAMPLES = int(args[args.index("--samples") + 1]) if "--samples" in args else 48

SUN = {"direction": (0.72, 0.34, -0.6), "color": (1.0, 0.97, 0.92), "intensity": 14.0}
SKY_GAIN = 1.0

reset()

M = {
    "wall": plain("st_wall", (0.60, 0.62, 0.65), rough=0.58),
    "shell": plain("st_shell", (0.34, 0.36, 0.39), rough=0.5, metal=0.2),
    "rib": plain("st_rib", (0.12, 0.13, 0.15), rough=0.32, metal=0.75),
    "dark": plain("st_dark", (0.03, 0.033, 0.04), rough=0.38, metal=0.3),
    "ceiling": plain("st_ceiling", (0.5, 0.52, 0.55), rough=0.7),
    "floor": textured("st_floor", "metal_plate", tint=(0.34, 0.35, 0.38)),
    "hangar": textured("st_hangar", "hangar_concrete_floor"),
    "wood": textured("st_wood", "american_walnut_veneer", normal=0.6),
    "lam": textured("st_laminate", "laminate_floor_02"),
    "carpet": textured("st_carpet", "dirty_carpet", tint=(0.3, 0.24, 0.38)),
    "fabric": textured("st_fabric", "denim_fabric", tint=(0.2, 0.2, 0.3)),
    "marble": textured("st_marble", "granite_tile", tint=(0.34, 0.35, 0.4)),
    "tiles": textured("st_tiles", "anti_skid_tiles", tint=(0.42, 0.44, 0.5)),
    "strip": plain("st_strip", (0, 0, 0), emit=(0.72, 0.86, 1.0), strength=9.0),
    "warm": plain("st_warm", (0, 0, 0), emit=(1.0, 0.8, 0.58), strength=7.0),
    "panel": plain("st_panel", (0, 0, 0), emit=(0.9, 0.95, 1.0), strength=5.0),
    "accent": plain("st_accent", (0, 0, 0), emit=(0.45, 0.72, 1.0), strength=7.0),
    "amber": plain("st_amber", (0, 0, 0), emit=(1.0, 0.62, 0.18), strength=7.0),
    "step": plain("st_step", (0, 0, 0), emit=(0.45, 0.55, 1.0), strength=2.5),
    "glass": plain("st_glass", (0.94, 0.98, 1.0), rough=0.03, glass=1.0, ior=1.45),
    "shield": plain("st_shield", (0.75, 0.9, 1.0), rough=0.01, glass=1.0, ior=1.02),
    "hull": plain("st_hull", (0.7, 0.72, 0.75), rough=0.34, metal=0.6),
    "stripe": plain("st_stripe", (0.85, 0.6, 0.05), rough=0.5),
    "sign": plain("st_sign", (0, 0, 0), emit=(0.85, 0.93, 1.0), strength=9.0),
}

world = {
    "name": "Orbital station",
    "spawn": {"position": [0.0, 0.0, 3.5], "yaw": 0.0},
    "environment": {
        "sky": "sky.hdr",
        "sky_intensity": SKY_GAIN,
        "sky_spin": 0.02,
        "sun_direction": list(SUN["direction"]),
        "sun_color": list(SUN["color"]),
        "sun_intensity": SUN["intensity"],
        "ambient": [0.012, 0.014, 0.018],
        "exposure": 1.05,
        "bloom": 0.055,
        "saturation": 1.0,
        "contrast": 1.0,
    },
    "lights": {},
    "probes": [],
    "screens": {},
    "hotspots": {},
    "seats": {},
    "props": {},
    "gravity_zones": {},
    "modules": [],
    "pads": [],
}


def add_screen(name, center, yaw, width, height, role="work", app=None):
    world["screens"][name] = {"position": list(center), "yaw": float(yaw), "width": float(width), "height": float(height), "role": role}
    if app:
        world["screens"][name]["app"] = app


def add_hotspot(name, center, half, prompt, action):
    world["hotspots"][name] = {"center": list(center), "half": list(half), "prompt": prompt, "action": action}


def add_seat(name, eye, yaw, center, half=(0.42, 0.5, 0.42)):
    """A place to sit. eye is where the camera goes, yaw where it looks: 0 looks along -z, 90 along +x."""
    world["seats"][name] = {"eye": list(eye), "yaw": float(yaw), "center": list(center), "half": list(half)}


def model_seat_yaw(model_yaw):
    """The camera yaw that looks the way a model placed at model_yaw faces. Models face +z at yaw 0."""
    return 180.0 - model_yaw


def add_light(name, **kw):
    world["lights"][name] = kw


def add_probe(position, lo, hi):
    world["probes"].append({"position": list(position), "min": list(lo), "max": list(hi)})


def ceiling_lights(col, name, x0, x1, z0, z1, y, nx, nz, w, d, mat):
    for i in range(nx):
        for j in range(nz):
            x = x0 + (x1 - x0) * (i + 0.5) / nx
            z = z0 + (z1 - z0) * (j + 0.5) / nz
            box(col, f"nocol_noshadow_{name}_{i}_{j}", (x, y - 0.015, z), (w, 0.03, d), mat)


# --- corridors ---------------------------------------------------------------
corr = collection("corridors")
CW, CH = 3.0, 3.0
HUB_R = 9.0
for name, a, b in (
    ("c_office", (0, -8.7), (0, -17)),
    ("c_cinema", (8.7, 0), (15, 0)),
    ("c_observatory", (0, 8.7), (0, 16.3)),
    ("c_hangar", (-8.7, 0), (-15, 0)),
    ("c_lab", (6.15, 6.15), (17.8, 17.8)),
):
    corridor(corr, name, a, b, CW, CH, M["floor"], M["ceiling"], M["wall"], M["rib"], M["strip"])
add_probe((0, 1.5, -13), (-1.6, 0, -17), (1.6, 3, -8.7))
add_probe((12, 1.5, 0), (8.7, 0, -1.6), (15, 3, 1.6))
add_probe((0, 1.5, 12.5), (-1.6, 0, 8.7), (1.6, 3, 16.3))
add_probe((-12, 1.5, 0), (-15, 0, -1.6), (-8.7, 3, 1.6))

# --- hub ---------------------------------------------------------------------
hub = collection("hub")
HH = 6.5
disc_floor(hub, "hub_floor", (0, 0, 0), HUB_R + 0.3, 0.0, M["marble"], segments=96, tile=3.0, thickness=0.3)
# Five doors in the ring. Angle 0 is +x; angles grow towards -z.
DOORS = [0, 45, 90, 180, 270, 315]
GAP = 11.0
marks = sorted(DOORS)
for i, a in enumerate(marks):
    nxt = marks[(i + 1) % len(marks)] + (360 if i == len(marks) - 1 else 0)
    ring_wall(hub, f"hub_wall_{i}", (0, 0, 0), HUB_R, 0, HH, 0.3, M["wall"], segments=96, a0=a + GAP, a1=nxt - GAP)
    ring_wall(hub, f"hub_lintel_{i}", (0, 0, 0), HUB_R, CH, HH, 0.3, M["wall"], segments=96, a0=a - GAP, a1=a + GAP)
    # A lit ring above every door frame.
    ring_wall(hub, f"nocol_noshadow_hub_doorlight_{i}", (0, 0, 0), HUB_R - 0.06, CH + 0.02, CH + 0.1, 0.04, M["accent"], segments=96, a0=a - GAP, a1=a + GAP)
ring_wall(hub, "nocol_noshadow_hub_cove", (0, 0, 0), HUB_R - 0.18, HH - 0.5, HH - 0.42, 0.16, M["strip"], segments=96)
ring_wall(hub, "hub_skirt", (0, 0, 0), HUB_R - 0.1, 0, 0.12, 0.1, M["rib"], segments=96, a0=GAP, a1=360 - GAP - 45 + 0)
# Ceiling with an open sky ring.
ring_wall(hub, "hub_roof", (0, 0, 0), 4.2, HH, HH + 0.3, HUB_R - 4.2 + 0.3, M["ceiling"], segments=96)
ring_wall(hub, "hub_oculus_frame", (0, 0, 0), 4.0, HH - 0.3, HH + 0.5, 0.25, M["rib"], segments=64)
dome(hub, "noshadow_hub_oculus", (0, 0, 0), 4.05, HH + 0.45, M["glass"], segments=48, rings=8)
for i in range(8):
    a = math.radians(i * 45 + 22.5)
    box(hub, f"hub_strut_{i}", (math.cos(a) * 6.6, HH - 0.12, -math.sin(a) * 6.6), (4.8, 0.24, 0.2), M["rib"], bevel=0.02, yaw=i * 45 + 22.5)
for i in range(16):
    a = i * 22.5 + 11.25
    if any(abs(((a - d + 180) % 360) - 180) < 12 for d in DOORS):
        continue
    ar = math.radians(a)
    box(hub, f"hub_column_{i}", (math.cos(ar) * (HUB_R - 0.16), HH * 0.5, -math.sin(ar) * (HUB_R - 0.16)), (0.22, HH, 0.36), M["rib"], bevel=0.02, yaw=a)
# The floor pad and light ring at the centre, where the world picker's pad sits.
disc_floor(hub, "hub_pad", (0, 0, 0), 2.1, 0.09, M["rib"], segments=64, thickness=0.09)
ring_wall(hub, "nocol_noshadow_hub_padring", (0, 0, 0), 2.05, 0.09, 0.1, 0.09, M["accent"], segments=64)
ring_wall(hub, "nocol_noshadow_hub_floorring", (0, 0, 0), 6.1, 0.0, 0.012, 0.06, M["strip"], segments=96)
# Benches between the doors.
for i, a in enumerate((135, 225)):
    ar = math.radians(a)
    x, z = math.cos(ar) * 7.3, -math.sin(ar) * 7.3
    box(hub, f"hub_bench_{i}", (x, 0.3, z), (2.6, 0.12, 0.7), M["wood"], tile=1.0, bevel=0.015, yaw=a + 90)
    box(hub, f"hub_bench_leg_{i}", (x, 0.13, z), (2.2, 0.26, 0.3), M["rib"], yaw=a + 90)
    # Two places on each bench, looking at the centre of the hub.
    for s, side in enumerate((-0.65, 0.65)):
        sx, sz = x + math.sin(ar) * side, z + math.cos(ar) * side
        add_seat(f"hub_bench_{i}_{s}", (sx, 1.08, sz), math.degrees(math.atan2(-math.cos(ar), -math.sin(ar))), (sx, 0.4, sz), (0.42, 0.35, 0.42))
    place_model(hub, "potted_plant_02", (math.cos(ar + 0.42) * 7.5, 0, -math.sin(ar + 0.42) * 7.5), scale=1.4, name=f"nocol_plant{i}")
for text, a in (("CINEMA", 0), ("OFFICE", 90), ("HANGAR", 180), ("OBSERVATORY", 270), ("ZERO-G LAB", 315), ("TRANSIT", 45)):
    ar = math.radians(a)
    r = HUB_R - 0.18
    sign(hub, f"hub_sign_{a}", text, (math.cos(ar) * r, CH + 0.45, -math.sin(ar) * r), a + 90 + 180, 0.32, M["sign"])
add_probe((0, 2.2, 0), (-HUB_R, 0, -HUB_R), (HUB_R, HH + 3, HUB_R))
add_light("hub_key", type="spot", position=[0, HH - 0.2, 0], direction=[0, -1, 0], color=[0.86, 0.92, 1.0], intensity=70.0, range=12.0, inner=38.0, outer=62.0, shadow=True)

# --- office ------------------------------------------------------------------
office = collection("office")
OX0, OX1, OZ0, OZ1, OH = -12.0, 12.0, -32.0, -17.0, 4.6
box(office, "office_floor", (0, -0.15, (OZ0 + OZ1) * 0.5), (OX1 - OX0 + 0.6, 0.3, OZ1 - OZ0 + 1.2), M["lam"], tile=2.4)
box(office, "office_ceiling", (0, OH + 0.15, (OZ0 + OZ1) * 0.5), (OX1 - OX0 + 0.6, 0.3, OZ1 - OZ0 + 1.2), M["ceiling"])
wall_with_gaps(office, "office_wall_s", (OX0, OZ1 + 0.15), (OX1, OZ1 + 0.15), 0, OH, 0.3, M["wall"], [((OX1 - OX0) * 0.5, CW + 0.2, 0, CH)])
wall(office, "office_wall_w", (OX0 - 0.15, OZ0 - 0.6), (OX0 - 0.15, OZ1), 0, OH, 0.3, M["wall"])
wall(office, "office_wall_e", (OX1 + 0.15, OZ0 - 0.6), (OX1 + 0.15, OZ1), 0, OH, 0.3, M["wall"])
# The panoramic window, with its sill and frame.
wall(office, "office_sill", (OX0, OZ0 - 0.15), (OX1, OZ0 - 0.15), 0, 0.3, 0.45, M["rib"])
wall(office, "office_header", (OX0, OZ0 - 0.15), (OX1, OZ0 - 0.15), OH - 0.35, OH, 0.45, M["rib"])
for i in range(9):
    x = OX0 + (OX1 - OX0) * i / 8
    box(office, f"office_mullion_{i}", (x, OH * 0.5, OZ0 - 0.15), (0.16, OH, 0.4), M["rib"], bevel=0.02)
wall(office, "noshadow_office_glass", (OX0, OZ0 - 0.2), (OX1, OZ0 - 0.2), 0.3, OH - 0.35, 0.05, M["glass"])
for x, nrm, a, b in ((OX0, (1, 0), (OX0, OZ1), (OX0, OZ0)), (OX1, (-1, 0), (OX1, OZ0), (OX1, OZ1))):
    panels(office, f"office_panel_{'w' if x < 0 else 'e'}", a, b, 0.1, OH - 0.3, nrm, M["shell"], spacing=3.0)
    box(office, f"nocol_noshadow_office_cove_{x}", (x + nrm[0] * 0.09, OH - 0.2, (OZ0 + OZ1) * 0.5), (0.03, 0.03, OZ1 - OZ0), M["warm"])
for i in range(5):
    z = OZ0 + 1.5 + i * 3.0
    box(office, f"office_beam_{i}", (0, OH - 0.1, z), (OX1 - OX0, 0.2, 0.16), M["wood"], tile=1.0)
ceiling_lights(office, "office_light", -8.0, 8.0, -29.5, -19.0, OH, 3, 3, 3.2, 0.5, M["warm"])
# The main desk, with three displays facing the chair.
DESK = (0.0, -25.6)
box(office, "desk_top", (DESK[0], 0.74, DESK[1]), (4.2, 0.05, 1.05), M["wood"], tile=1.2, bevel=0.012)
box(office, "desk_rear", (DESK[0], 0.4, DESK[1] - 0.46), (3.6, 0.66, 0.05), M["dark"])
for sx in (-1.95, 1.95):
    box(office, f"desk_leg_{sx}", (DESK[0] + sx, 0.36, DESK[1]), (0.07, 0.72, 0.92), M["dark"], bevel=0.008)
box(office, "nocol_noshadow_desk_glow", (DESK[0], 0.7, DESK[1] - 0.42), (3.5, 0.015, 0.015), M["accent"])
for name, x, z, yaw, w, h, role in (
    ("desk_main", 0.0, -25.95, 0.0, 1.62, 0.92, "work"),
    ("desk_left", -1.72, -25.72, 24.0, 1.1, 0.64, "work"),
    ("desk_right", 1.72, -25.72, -24.0, 1.1, 0.64, "work"),
):
    y = 1.36 if name == "desk_main" else 1.22
    screen_housing(office, f"office_{name}", (x, y, z), yaw, w, h, M["dark"], stand=0.765, stand_mat=M["rib"])
    add_screen(name, (x, y, z), yaw, w, h, role)
place_model(office, "modern_arm_chair_01", (0, 0, -24.35), yaw=180, scale=1.0, name="nocol_office_chair")
# Sitting leans in towards the displays.
add_seat("desk_chair", (0.0, 1.16, -24.72), 0.0, (0.0, 0.5, -24.35))
place_model(office, "desk_lamp_arm_01", (-1.8, 0.765, -25.25), yaw=-30, name="nocol_noshadow_lamp")
place_model(office, "mid_century_lounge_chair", (-8.0, 0, -28.3), yaw=30, name="lounge_a")
place_model(office, "mid_century_lounge_chair", (-5.2, 0, -28.9), yaw=-20, name="lounge_b")
add_seat("lounge_a", (-8.0, 1.02, -28.3), model_seat_yaw(30), (-8.0, 0.45, -28.3))
add_seat("lounge_b", (-5.2, 1.02, -28.9), model_seat_yaw(-20), (-5.2, 0.45, -28.9))
place_model(office, "modern_coffee_table_01", (-6.6, 0, -27.1), name="coffee")
place_model(office, "sofa_02", (7.0, 0, -28.0), yaw=180, name="sofa")
# The sofa looks out of the window, so its table stands between them.
place_model(office, "modern_coffee_table_02", (7.0, 0, -29.7), name="coffee2")
for s, x in enumerate((6.3, 7.0, 7.7)):
    add_seat(f"office_sofa_{s}", (x, 1.08, -27.95), 0.0, (x, 0.45, -28.0), (0.36, 0.5, 0.48))
place_model(office, "potted_plant_01", (-10.8, 0, -30.8), scale=1.8, name="nocol_plant_a")
place_model(office, "potted_plant_04", (10.7, 0, -30.8), scale=1.5, name="nocol_plant_b")
# Shelving along the east wall with the stereo and books.
for i, z in enumerate((-21.0, -19.0)):
    place_model(office, "steel_frame_shelves_01", (11.55, 0, z), yaw=90, scale=0.1, name=f"shelf_{i}")
# A drawer cabinet that opens Files, and a cabinet under the west displays.
place_model(office, "drawer_cabinet", (-11.25, 0, -20.0), yaw=-90, name="cabinet")
add_hotspot("files", (-11.2, 0.55, -20.0), (0.6, 0.65, 0.6), "Open Files", {"exec": "xdg-open ~"})
place_model(office, "boombox", (11.2, 1.25, -21.0), yaw=90, scale=1.0, name="nocol_noshadow_stereo")
add_hotspot("stereo", (11.2, 1.3, -21.0), (0.4, 0.3, 0.45), "Play or pause music", {"exec": "playerctl play-pause"})
add_hotspot("terminal_key", (0.0, 0.8, -25.2), (0.5, 0.1, 0.25), "Open Terminal", {"app": "terminal"})
# Wall displays.
screen_housing(office, "office_wall_east", (11.82, 2.5, -25.5), -90, 4.4, 2.5, M["dark"])
add_screen("wall_east", (11.82, 2.5, -25.5), -90, 4.4, 2.5, "work")
screen_housing(office, "office_wall_west", (-11.82, 2.5, -25.5), 90, 4.4, 2.5, M["dark"])
add_screen("wall_west", (-11.82, 2.5, -25.5), 90, 4.4, 2.5, "work")
for name, x, role in (("clock", -6.0, "clock"), ("now_playing", 6.0, "now_playing"), ("system", -2.8, "system"), ("calendar", 2.8, "calendar")):
    screen_housing(office, f"office_info_{name}", (x, 2.5, OZ1 - 0.03), 180, 2.0, 1.2, M["dark"])
    add_screen(name, (x, 2.5, OZ1 - 0.03), 180, 2.0, 1.2, role)
add_probe((0, 1.8, -25), (OX0, 0, OZ0), (OX1, OH, OZ1))
add_light("office_desk", type="spot", position=[0, OH - 0.1, -25], direction=[0, -1, 0], color=[1, 0.86, 0.68], intensity=26.0, range=7.0, inner=28.0, outer=52.0, shadow=True)
add_hotspot("office_lights", (11.75, 1.3, -18.2), (0.12, 0.2, 0.2), "Switch the desk light", {"light": "office_desk"})
box(office, "office_switch", (11.85, 1.3, -18.2), (0.04, 0.16, 0.1), M["dark"], bevel=0.008)
box(office, "nocol_noshadow_office_switch_led", (11.82, 1.36, -18.2), (0.01, 0.015, 0.015), M["amber"])

# --- cinema ------------------------------------------------------------------
cinema = collection("cinema")
CX0, CX1, CZ0, CZ1, CHT = 15.0, 37.0, -11.0, 11.0, 8.5
room(cinema, "cinema", CX0, CX1, CZ0, CZ1, CHT, M["carpet"], M["dark"], M["fabric"], {"w": [((CZ1 - CZ0) * 0.5, CW + 0.2, 0, CH)]})
for z, nz in ((CZ0, 1), (CZ1, -1)):
    a, b = (CX0, z), (CX1, z)
    panels(cinema, f"cinema_acoustic_{z}", a, b, 0.2, CHT - 0.2, (0, nz), M["fabric"], spacing=2.75, depth=0.12)
    for i in range(7):
        x = CX0 + 1.5 + i * 3.1
        box(cinema, f"nocol_noshadow_cinema_sconce_{z}_{i}", (x, 3.2, z + nz * 0.15), (0.05, 1.4, 0.03), M["step"])
# Stepped seating rises towards the door.
for i, (x0, x1, y) in enumerate(((22.0, 25.5, 0.4), (17.5, 22.0, 0.8))):
    box(cinema, f"cinema_tier_{i}", ((x0 + x1) * 0.5, y * 0.5, 0), (x1 - x0, y, 15.0), M["carpet"], tile=2.0)
    box(cinema, f"nocol_noshadow_cinema_tierstrip_{i}", (x1 - 0.0, y + 0.01, 0), (0.03, 0.015, 15.0), M["step"]) if i == 0 else None
wedge(cinema, "cinema_ramp_a", 22.0, 25.5, 7.5, 10.4, 0.8, 0.4, M["carpet"]) if False else None
wedge(cinema, "cinema_ramp_n", 25.5 - 3.5, 25.5, -10.6, -7.5, 0.4, 0.0, M["carpet"])
wedge(cinema, "cinema_ramp_s", 25.5 - 3.5, 25.5, 7.5, 10.6, 0.4, 0.0, M["carpet"])
wedge(cinema, "cinema_ramp_n2", 17.5, 22.0, -10.6, -7.5, 0.8, 0.4, M["carpet"])
wedge(cinema, "cinema_ramp_s2", 17.5, 22.0, 7.5, 10.6, 0.8, 0.4, M["carpet"])
for tier, (x, y) in enumerate(((23.7, 0.4), (19.6, 0.8))):
    for k, z in enumerate((-5.2, 0.0, 5.2)):
        place_model(cinema, "sofa_02", (x, y, z), yaw=90, scale=1.4, name=f"seat_{tier}_{k}")
        for s, side in enumerate((-0.95, 0.0, 0.95)):
            add_seat(f"cinema_{tier}_{k}_{s}", (x + 0.05, y + 1.3, z + side), 90.0, (x, y + 0.55, z + side), (0.6, 0.55, 0.46))
SCREEN_X = CX1 - 0.25
box(cinema, "cinema_frame", (SCREEN_X + 0.14, 4.3, 0), (0.1, 7.3, 13.4), M["dark"], bevel=0.02)
add_screen("cinema", (SCREEN_X, 4.3, 0), -90, 12.8, 7.2, "cinema")
add_probe((26, 3, 0), (CX0, 0, CZ0), (CX1, CHT, CZ1))
for i, z in enumerate((-7.0, 0.0, 7.0)):
    add_light(f"cinema_{i}", type="spot", position=[26.0, CHT - 0.2, z], direction=[0, -1, 0], color=[1, 0.88, 0.74], intensity=260.0, range=16.0, inner=40.0, outer=70.0, shadow=i == 1)
    box(cinema, f"nocol_noshadow_cinema_can_{i}", (26.0, CHT - 0.03, z), (0.5, 0.06, 0.5), M["warm"])
add_hotspot("cinema_lights", (15.25, 1.3, 2.3), (0.15, 0.2, 0.2), "Dim the cinema lights", {"lights": ["cinema_0", "cinema_1", "cinema_2"]})
box(cinema, "cinema_switch", (15.13, 1.3, 2.3), (0.06, 0.2, 0.14), M["rib"], bevel=0.008)
box(cinema, "nocol_noshadow_cinema_switch_led", (15.17, 1.36, 2.3), (0.01, 0.015, 0.015), M["amber"])

# --- observatory -------------------------------------------------------------
obs = collection("observatory")
OBC = (0, 0, 26.3)
OR = 10.0
disc_floor(obs, "obs_floor", OBC, OR + 0.3, 0.0, M["marble"], segments=96, tile=3.0, thickness=0.3)
ring_wall(obs, "obs_low", OBC, OR, 0.0, 1.05, 0.35, M["rib"], segments=96, a0=90 + 9, a1=360 + 90 - 9)
for y0, y1, name in ((1.05, 2.9, "a"),):
    for k in range(12):
        a = k * 30 + 15
        if abs(((a - 90 + 180) % 360) - 180) < 12:
            continue
        ar = math.radians(a)
        box(obs, f"obs_post_{k}", (OBC[0] + math.cos(ar) * (OR + 0.1), 2.0, OBC[2] - math.sin(ar) * (OR + 0.1)), (0.26, 1.9, 0.18), M["rib"], bevel=0.015, yaw=a)
ring_wall(obs, "noshadow_obs_lower_glass", OBC, OR + 0.08, 1.05, 2.95, 0.04, M["glass"], segments=96, a0=90 + 9, a1=360 + 90 - 9)
ring_wall(obs, "obs_collar", OBC, OR - 0.05, 2.95, 3.25, 0.5, M["rib"], segments=96, a0=90 + 9, a1=360 + 90 - 9)
ring_wall(obs, "obs_door_header", OBC, OR, CH, 3.25, 0.35, M["rib"], segments=96, a0=90 - 9, a1=90 + 9)
dome(obs, "noshadow_obs_dome", OBC, OR + 0.1, 3.2, M["glass"], segments=64, rings=14)
# The dome's meridian ribs are thin arcs.
for k in range(8):
    az = math.radians(k * 45)
    for seg in range(14):
        e0 = math.radians(seg * 90 / 14)
        e1 = math.radians((seg + 1) * 90 / 14)
        r = OR + 0.02
        a = (OBC[0] + math.cos(az) * r * math.cos(e0), OBC[2] - math.sin(az) * r * math.cos(e0))
        b = (OBC[0] + math.cos(az) * r * math.cos(e1), OBC[2] - math.sin(az) * r * math.cos(e1))
        ym = 3.2 + r * (math.sin(e0) + math.sin(e1)) * 0.5
        dh = math.hypot(a[0] - b[0], a[1] - b[1])
        dv = r * (math.sin(e1) - math.sin(e0))
        length = math.hypot(dh, dv)
        if dh < 1e-3:
            continue
        o = box(obs, f"obs_rib_{k}_{seg}", (0, 0, 0), (length * 1.03, 0.11, 0.09), M["rib"])
        # Each piece tilts along the dome's curve.
        o.matrix_world = Matrix.Translation(G((a[0] + b[0]) * 0.5, ym, (a[1] + b[1]) * 0.5)) @ Matrix.Rotation(az, 4, "Z") @ Matrix.Rotation(-math.atan2(dv, -dh), 4, "Y")
# The telescope: a tube on a fork mount.
cylinder(obs, "tele_base", (OBC[0], 0.45, OBC[2]), 0.85, 0.9, M["rib"], segments=48)
cylinder(obs, "tele_post", (OBC[0], 1.35, OBC[2]), 0.28, 0.95, M["dark"], segments=32)
tube = cylinder(obs, "tele_tube", (0, 0, 0), 0.34, 3.1, M["hull"], segments=48)
tube.matrix_world = Matrix.Translation(G(OBC[0], 2.35, OBC[2])) @ Matrix.Rotation(math.radians(58), 4, "X") @ Matrix.Rotation(math.radians(25), 4, "Y")
for i, a in enumerate((20, 80, 150, 210, 270, 330)):
    ar = math.radians(a)
    r = 6.8
    place_model(obs, "modern_arm_chair_01", (OBC[0] + math.cos(ar) * r, 0, OBC[2] - math.sin(ar) * r), yaw=a + 90, name=f"obs_chair_{i}")
    sx, sz = OBC[0] + math.cos(ar) * r, OBC[2] - math.sin(ar) * r
    add_seat(f"obs_chair_{i}", (sx, 1.12, sz), model_seat_yaw(a + 90), (sx, 0.5, sz))
ring_wall(obs, "nocol_noshadow_obs_floorring", OBC, 5.0, 0.0, 0.012, 0.05, M["accent"], segments=96)
add_probe((OBC[0], 2.2, OBC[2]), (OBC[0] - OR, 0, OBC[2] - OR), (OBC[0] + OR, 14, OBC[2] + OR))
add_hotspot("telescope", (OBC[0], 1.8, OBC[2]), (1.1, 1.6, 1.1), "Look at the sky picture of the day", {"exec": "xdg-open https://apod.nasa.gov/apod/astropix.html"})

# --- hangar ------------------------------------------------------------------
hangar = collection("hangar")
HX0, HX1, HZ0, HZ1, HHT = -50.0, -15.0, -18.0, 18.0, 15.0
box(hangar, "hangar_floor", ((HX0 + HX1) * 0.5, -0.15, 0), (HX1 - HX0 + 0.6, 0.3, HZ1 - HZ0 + 0.6), M["hangar"], tile=4.0)
box(hangar, "hangar_ceiling", ((HX0 + HX1) * 0.5, HHT + 0.15, 0), (HX1 - HX0 + 0.6, 0.3, HZ1 - HZ0 + 0.6), M["shell"], tile=4.0)
wall_with_gaps(hangar, "hangar_wall_e", (HX1 + 0.15, HZ0), (HX1 + 0.15, HZ1), 0, HHT, 0.3, M["shell"], [((HZ1 - HZ0) * 0.5, CW + 0.2, 0, CH)])
wall(hangar, "hangar_wall_n", (HX0, HZ0 - 0.15), (HX1, HZ0 - 0.15), 0, HHT, 0.3, M["shell"])
wall(hangar, "hangar_wall_s", (HX0, HZ1 + 0.15), (HX1, HZ1 + 0.15), 0, HHT, 0.3, M["shell"])
for z, nz in ((HZ0, 1), (HZ1, -1)):
    panels(hangar, f"hangar_panel_{z}", (HX0, z), (HX1, z), 0.3, HHT - 0.3, (0, nz), M["wall"], spacing=3.5, depth=0.1)
    for i in range(8):
        x = HX0 + 2.2 + i * 4.4
        box(hangar, f"hangar_column_{z}_{i}", (x, HHT * 0.5, z + nz * 0.25), (0.5, HHT, 0.5), M["rib"], bevel=0.03)
# The open bay with its energy curtain.
box(hangar, "hangar_bay_top", (HX0 - 0.3, HHT - 1.0, 0), (0.6, 2.0, HZ1 - HZ0 + 0.6), M["rib"])
box(hangar, "hangar_bay_low", (HX0 - 0.3, 0.15, 0), (0.6, 0.3, HZ1 - HZ0 + 0.6), M["rib"])
for z in (HZ0, HZ1):
    box(hangar, f"hangar_bay_side_{z}", (HX0 - 0.3, HHT * 0.5, z), (0.6, HHT, 0.5), M["rib"])
box(hangar, "noshadow_hangar_shield", (HX0 - 0.1, (HHT - 2.0) * 0.5 + 0.15, 0), (0.05, HHT - 2.3, HZ1 - HZ0), M["shield"])
box(hangar, "nocol_noshadow_hangar_shield_lip", (HX0 + 0.25, 0.31, 0), (0.08, 0.02, HZ1 - HZ0 - 0.6), M["accent"])
box(hangar, "nocol_noshadow_hangar_shield_top", (HX0 + 0.25, HHT - 2.05, 0), (0.08, 0.02, HZ1 - HZ0 - 0.6), M["accent"])
# Roof trusses and strip lights.
for i in range(7):
    x = HX0 + 2.5 + i * 5.0
    box(hangar, f"hangar_truss_{i}", (x, HHT - 0.55, 0), (0.35, 0.5, HZ1 - HZ0), M["rib"], bevel=0.02)
    box(hangar, f"nocol_noshadow_hangar_lamp_{i}", (x + 2.5, HHT - 0.06, 0), (0.5, 0.05, HZ1 - HZ0 - 4), M["panel"])
# Floor markings around the landing square.
for i, (cx, cz, sx, sz) in enumerate(((-33, -9.5, 22, 0.2), (-33, 9.5, 22, 0.2), (-44, 0, 0.2, 19.2), (-22, 0, 0.2, 19.2))):
    box(hangar, f"nocol_noshadow_hangar_line_{i}", (cx, 0.006, cz), (sx, 0.012, sz), M["stripe"])
# The shuttle, built from simple parts.
SX, SZ = -33.0, 0.0
def sh(name, center, size, mat, bevel=0.06):
    return box(hangar, f"shuttle_{name}", (SX + center[0], center[1], SZ + center[2]), size, mat, bevel=bevel)
sh("hull", (0, 2.2, 0), (11.0, 2.6, 3.3), M["hull"], 0.28)
sh("nose", (-6.6, 2.05, 0), (2.4, 1.8, 2.5), M["hull"], 0.45)
sh("engine", (6.2, 2.35, 0), (1.8, 2.0, 2.8), M["rib"], 0.22)
sh("spine", (0.5, 3.65, 0), (6.5, 0.4, 1.1), M["dark"], 0.1)
sh("wing_l", (1.2, 1.7, -3.5), (5.4, 0.2, 4.2), M["hull"], 0.08)
sh("wing_r", (1.2, 1.7, 3.5), (5.4, 0.2, 4.2), M["hull"], 0.08)
sh("fin", (5.8, 4.4, 0), (2.3, 2.4, 0.2), M["hull"], 0.06)
for i, z in enumerate((-1.05, 1.05)):
    sh(f"gear_{i}", (-3.5, 0.45, z), (0.35, 0.9, 0.35), M["rib"], 0.03)
    sh(f"gearb_{i}", (3.5, 0.45, z * 1.6), (0.35, 0.9, 0.35), M["rib"], 0.03)
box(hangar, "noshadow_shuttle_canopy", (SX - 6.7, 2.85, SZ), (1.9, 0.72, 2.0), M["glass"], bevel=0.2)
box(hangar, "nocol_noshadow_shuttle_thrust", (SX + 7.15, 2.35, SZ), (0.05, 1.3, 2.2), M["accent"])
for i, z in enumerate((-1.68, 1.68)):
    sign(hangar, f"shuttle_name_{i}", "OPAL 1", (SX + 0.5, 2.5, SZ + z), 0 if z > 0 else 180, 0.6, M["dark"], depth=0.01)
# Work gear along the south wall.
for i, (asset, x, z, yaw) in enumerate((("tool_cart", -20.0, 15.8, 0), ("metal_tool_chest", -23.0, 16.6, 180), ("portable_generator", -26.0, 16.0, 30), ("industrial_storage_cart", -30.0, 15.9, 0), ("metal_tool_chest", -35.0, 16.6, 180), ("tool_cart", -38.0, 16.0, 200))):
    place_model(hangar, asset, (x, 0, z), yaw=yaw, name=f"gear_{i}")
place_model(hangar, "overhead_crane", (-40.0, 10.5, -8.0), yaw=90, name="crane")
add_probe((-33, 4, 0), (HX0, 0, HZ0), (HX1, HHT, HZ1))
add_hotspot("bay_lights", (-15.3, 1.3, 2.5), (0.15, 0.2, 0.2), "Switch the floodlights", {"lights": ["bay_0", "bay_1"]})
box(hangar, "hangar_switch", (-15.2, 1.3, 2.5), (0.06, 0.2, 0.14), M["rib"], bevel=0.008)
for i, z in enumerate((-8.0, 8.0)):
    add_light(f"bay_{i}", type="spot", position=[-22.0, HHT - 0.5, z], direction=[-0.5, -1, 0], color=[1, 0.95, 0.85], intensity=300.0, range=30.0, inner=30.0, outer=52.0, shadow=True)

# --- zero-G lab --------------------------------------------------------------
lab = collection("lab")
LC = (24.0, 0, 24.0)
LR = 9.0
LH = 14.0
disc_floor(lab, "lab_floor", LC, LR + 0.3, 0.0, M["tiles"], segments=96, tile=2.0, thickness=0.3)
ring_wall(lab, "lab_wall", LC, LR, 0, LH, 0.3, M["wall"], segments=96, a0=135 + 11, a1=360 + 135 - 11)
ring_wall(lab, "lab_lintel", LC, LR, CH, LH, 0.3, M["wall"], segments=96, a0=135 - 11, a1=135 + 11)
ring_wall(lab, "lab_roof", LC, 0.0, LH, LH + 0.3, LR + 0.3, M["ceiling"], segments=96)
for i, y in enumerate((3.2, 6.6, 10.0)):
    ring_wall(lab, f"nocol_noshadow_lab_ring_{i}", LC, LR - 0.08, y, y + 0.1, 0.06, M["accent"] if i != 1 else M["strip"], segments=96)
for k in range(12):
    a = k * 30 + 15
    if abs(((a - 135 + 180) % 360) - 180) < 14:
        continue
    ar = math.radians(a)
    box(lab, f"lab_rib_{k}", (LC[0] + math.cos(ar) * (LR - 0.1), LH * 0.5, LC[2] - math.sin(ar) * (LR - 0.1)), (0.2, LH, 0.3), M["rib"], bevel=0.02, yaw=a)
# The gravity panel by the door. The door is at 135 degrees, so it stands to one side of it, on the wall, facing the room.
PANEL_A = math.radians(135 - 28)
PANEL = (LC[0] + math.cos(PANEL_A) * (LR - 0.22), 1.4, LC[2] - math.sin(PANEL_A) * (LR - 0.22))
box(lab, "lab_gravity_frame", PANEL, (1.5, 1.0, 0.06), M["rib"], bevel=0.015, yaw=135 - 28 + 90)
# It faces the middle of the room. Dark with lit lettering, because a wall of light would drown its own label.
FACING = math.degrees(math.atan2(-math.cos(PANEL_A), math.sin(PANEL_A)))
box(lab, "nocol_noshadow_lab_gravity_edge", (PANEL[0] - math.cos(PANEL_A) * 0.04, PANEL[1] - 0.42, PANEL[2] + math.sin(PANEL_A) * 0.04), (1.3, 0.02, 0.02), M["accent"], yaw=135 - 28 + 90)
sign(lab, "lab_gravity_sign", "GRAVITY", (PANEL[0] - math.cos(PANEL_A) * 0.05, PANEL[1], PANEL[2] + math.sin(PANEL_A) * 0.05), FACING, 0.24, M["sign"])
add_hotspot("gravity_off", PANEL, (0.8, 0.6, 0.8), "Change the gravity", {"gravity_cycle": "lab"})
world["gravity_zones"]["lab"] = {"min": [LC[0] - LR, 0.0, LC[2] - LR], "max": [LC[0] + LR, LH, LC[2] + LR], "levels": [0.0, 0.17, 1.0], "start": 0}
add_probe((LC[0], 3, LC[2]), (LC[0] - LR, 0, LC[2] - LR), (LC[0] + LR, LH, LC[2] + LR))
add_light("lab_key", type="spot", position=[LC[0], LH - 0.3, LC[2]], direction=[0, -1, 0], color=[0.82, 0.92, 1.0], intensity=180.0, range=18.0, inner=40.0, outer=62.0, shadow=True)

# Things to carry, throw and float. They live in their own files.
PROPS = {
    "football": ("football", [(2.5, 0.3, 3.0), (-3.0, 0.3, 4.5)]),
    "crate": ("plastic_crate_01", [(-26.0, 0.3, -10.0), (-24.5, 0.3, -11.2), (-27.2, 0.3, -11.5)]),
    "crate_wood": ("wooden_crate_01", [(-20.0, 0.45, -13.0), (-22.0, 0.45, -14.0)]),
    "barrel": ("barrel_03", [(-19.0, 0.6, 11.0)]),
    "duck": ("rubber_duck_toy", [(LC[0] + 1.0, 2.5, LC[2]), (0.9, 0.9, -24.9)]),
    "ball": ("baseball_01", [(LC[0] - 1.5, 3.5, LC[2] + 1.0), (LC[0] + 2.0, 5.0, LC[2] - 1.5)]),
    "cone": ("WetFloorSign_01", [(-20.0, 0.5, 6.0)]),
    "extinguisher": ("korean_fire_extinguisher_01", [(LC[0] - 2.0, 4.5, LC[2] + 2.0)]),
}

exec(compile((pathlib.Path(__file__).parent / "expansion.py").read_text(), "expansion.py", "exec"))
exec(compile((pathlib.Path(__file__).parent / "furnish.py").read_text(), "furnish.py", "exec"))
exec(compile((pathlib.Path(__file__).parent / "furnish_big.py").read_text(), "furnish_big.py", "exec"))
exec(compile((pathlib.Path(__file__).parent / "doors.py").read_text(), "doors.py", "exec"))
for prop, spots in EXPANSION_PROPS.items():
    PROPS[prop][1].extend(spots)

# The lab corridor runs diagonally. Its box is checked last, so the rooms keep their own.
add_probe((12, 1.5, 12), (5, 0, 5), (19, 3, 19))

# --- build -------------------------------------------------------------------
sky_path = str(OUT / "sky.hdr")
order = ["office", "hub", "observatory", "corridors", "cinema", "lab", "hangar", "transit", "spine", "quarters", "docks", "cargo", "atrium", "reactor", "engineering", "crew", "bridge", "outside"]
ATLAS = {"office": 2048, "hub": 1536, "observatory": 1024, "corridors": 1024, "cinema": 1024, "lab": 1024, "hangar": 1536,
         "transit": 512, "spine": 2048, "quarters": 2048, "docks": 1536, "cargo": 1536, "atrium": 2048, "reactor": 1536, "engineering": 1536, "crew": 1536, "bridge": 1024, "outside": 512}
lamps = [{"position": L["position"], "color": L["color"], "intensity": L["intensity"]} for L in world["lights"].values()]
for name in order:
    col = bpy.data.collections[name]
    if not ONLY or name in ONLY:
        lightmap_uvs(col)
        if not NO_BAKE:
            atlas = SIZE if "--size" in args else ATLAS[name]
            bake_module(col, OUT, sky_path, SKY_GAIN, SUN, lamps, size=atlas, samples=SAMPLES)
            print(f"baked {name}", flush=True)
        export_module(col, OUT)
    world["modules"].append({"name": name, "glb": f"{name}.glb", "lightmap": f"{name}.hdr"})

# The moving parts carry no saved light. They are lit in real time wherever they are.
for name in sorted({car["glb"][:-4] for car in world["vehicles"].values()}):
    col = bpy.data.collections[name]
    lightmap_uvs(col)
    export_module(col, OUT)

for prop, (asset, spots) in PROPS.items():
    path, size = export_prop(asset, OUT, name=f"prop_{prop}")
    world["props"][prop] = {"glb": f"prop_{prop}.glb", "spots": [list(s) for s in spots]}

(OUT / "world.lua").write_text("return " + to_lua(world) + "\n")
print("world written", flush=True)
