# The room-sized things: what a space is for. furnish.py dresses a room; this gives it mass, so no floor is left bare.
# Almost all of it is simple boxes and cylinders, which cost next to nothing against the frame's triangle budget.
import bmesh as _bm


class Batch:
    """Many small boxes of a few materials as one mesh each, so a wall of books costs one draw."""

    def __init__(self, col, tag):
        self.col, self.tag, self.items = col, tag, {}

    def add(self, center, size, mat, yaw=0.0):
        self.items.setdefault(mat, []).append((center, size, yaw))

    def flush(self):
        for mat, items in self.items.items():
            mesh = bpy.data.meshes.new(f"{self.tag}_{mat}")
            b = _bm.new()
            for center, size, yaw in items:
                made = _bm.ops.create_cube(b, size=1.0)["verts"]
                _bm.ops.scale(b, vec=(size[0], size[2], size[1]), verts=made)
                if yaw:
                    _bm.ops.rotate(b, verts=made, cent=(0, 0, 0), matrix=Matrix.Rotation(math.radians(yaw), 3, "Z"))
                _bm.ops.translate(b, vec=G(*center), verts=made)
            b.to_mesh(mesh)
            b.free()
            worldkit._uv_box(mesh, 2.0)
            mesh.materials.append(M[mat])
            self.col.objects.link(bpy.data.objects.new(f"nocol_noshadow_{uid(self.tag)}_{mat}", mesh))
        self.items = {}


def turned(x, z, yaw, dx, dz):
    a = math.radians(yaw)
    return x + math.cos(a) * dx + math.sin(a) * dz, z - math.sin(a) * dx + math.cos(a) * dz


def tank(col, x, y, z, r, h, mat="hull", glow=None):
    """An upright tank on feet, banded, with a pipe out of the top."""
    cylinder(col, uid("tank"), (x, y + 0.3 + h * 0.5, z), r, h, M[mat], segments=32)
    cylinder(col, uid("nocol_tank_cap"), (x, y + 0.3 + h + 0.14, z), r * 0.72, 0.28, M[mat], segments=32, radius2=r * 0.32)
    for k in range(3):
        cylinder(col, uid("nocol_tank_band"), (x, y + 0.3 + h * (k + 1) / 4.0, z), r + 0.025, 0.09, M["rib"], segments=32)
    for k in range(4):
        a = math.radians(k * 90 + 45)
        box(col, uid("nocol_tank_foot"), (x + math.cos(a) * r * 0.7, y + 0.15, z + math.sin(a) * r * 0.7), (0.16, 0.3, 0.16), M["rib"])
    if glow:
        cylinder(col, uid("nocol_noshadow_tank_glow"), (x, y + 0.3 + h * 0.5, z), r + 0.03, 0.05, M[glow], segments=32)


def shopfront(col, x, z, w, label, tint, face=-1, d=1.2, h=3.5, y=0.0):
    """A shop built out from a wall that runs along x. face is the z direction it opens to."""
    zf = z + face * d
    zm = z + face * d * 0.5
    box(col, uid("shop_head"), (x, y + h - 0.45, zm), (w, 0.9, d), M[tint], bevel=0.02)
    for s in (-1, 1):
        box(col, uid("shop_pier"), (x + s * (w * 0.5 - 0.2), y + (h - 0.9) * 0.5, zm), (0.4, h - 0.9, d), M[tint], bevel=0.02)
    box(col, uid("shop_sill"), (x, y + 0.3, zf - face * 0.08), (w - 0.8, 0.6, 0.16), M["rib"])
    box(col, uid("noshadow_shop_glass"), (x, y + 1.45, zf - face * 0.08), (w - 0.8, 1.7, 0.03), M["glass"])
    box(col, uid("nocol_noshadow_shop_back"), (x, y + 1.45, z + face * 0.08), (w - 0.8, 2.6, 0.02), M["warm"] if tint != "paint_white" else M["panel"])
    a = 0.0 if face > 0 else 180.0
    sign(col, uid("shop_sign"), label, (x, y + h - 0.62, zf + face * 0.02), a, 0.36, M["sign"])
    b = Batch(col, "shop_goods")
    for row, ry in enumerate((0.75, 1.3, 1.85)):
        b.add((x, y + ry - 0.06, zm), (w - 1.0, 0.04, d - 0.5), "rib")
        n = int((w - 1.2) / 0.34)
        for k in range(n):
            if (k * 7 + row * 5) % 6 == 0:
                continue
            bx = x - (w - 1.2) * 0.5 + (k + 0.5) * (w - 1.2) / n
            sz = 0.16 + ((k + row) % 3) * 0.05
            b.add((bx, y + ry - 0.04 + sz * 0.5, zm), (0.24, sz, 0.3), ("paint_red", "paint_blue", "paint_white", "paint_green", "stripe")[(k * 3 + row) % 5])
    b.flush()


def pavilion(col, x, z, w, d, label, tint, y=0.0, h=3.2):
    """A freestanding booth, open on its counters, with a roof and a sign on each long side."""
    for sx in (-1, 1):
        for sz in (-1, 1):
            box(col, uid("pav_post"), (x + sx * (w * 0.5 - 0.1), y + h * 0.5, z + sz * (d * 0.5 - 0.1)), (0.14, h, 0.14), M["rib"], bevel=0.01)
    box(col, uid("pav_roof"), (x, y + h + 0.1, z), (w + 0.5, 0.2, d + 0.5), M[tint], bevel=0.03)
    box(col, uid("pav_core"), (x, y + 1.2, z), (w * 0.45, 2.4, d * 0.4), M["wood_wall"], tile=1.2, bevel=0.02)
    for s in (-1, 1):
        counter(col, x, y, z + s * (d * 0.5 - 0.4), w - 0.5, 0.7, top="wood", body=tint)
        sign(col, uid("pav_sign"), label, (x, y + h - 0.45, z + s * (d * 0.5 - 0.02)), 0.0 if s > 0 else 180.0, 0.32, M["sign"])
        box(col, uid("nocol_pav_fascia"), (x, y + h - 0.3, z + s * (d * 0.5 - 0.08)), (w - 0.2, 0.6, 0.08), M["dark"])
    box(col, uid("nocol_noshadow_pav_lamp"), (x, y + h - 0.02, z), (w - 0.6, 0.03, d - 0.6), M["warm"])


def runabout(col, x, y, z, s, yaw, name, tint="hull"):
    """A small parked craft on landing legs. Its nose points along local -x."""
    def part(tag, dx, dy, dz, size, mat, bevel=0.1):
        px, pz = turned(x, z, yaw, dx * s, dz * s)
        box(col, uid(f"craft_{tag}"), (px, y + dy * s, pz), (size[0] * s, size[1] * s, size[2] * s), M[mat], bevel=bevel * s, yaw=yaw)
    part("hull", 0, 1.8, 0, (6.5, 1.7, 2.5), tint, 0.25)
    part("nose", -4.0, 1.65, 0, (1.9, 1.2, 1.9), tint, 0.4)
    part("tail", 3.9, 1.95, 0, (1.3, 1.3, 2.0), "rib", 0.15)
    part("fin", 3.5, 3.3, 0, (1.5, 1.4, 0.16), tint, 0.04)
    part("canopy", -3.0, 2.65, 0, (1.7, 0.5, 1.5), "dark", 0.15)
    for side in (-1, 1):
        part(f"wing_{side}", 0.8, 1.4, side * 2.5, (3.4, 0.14, 2.6), tint, 0.04)
        part(f"pod_{side}", 2.2, 1.45, side * 3.2, (2.6, 0.75, 0.75), "rib", 0.12)
        part(f"strut_a_{side}", -2.2, 0.45, side * 0.95, (0.16, 0.9, 0.16), "rib", 0.01)
        part(f"strut_b_{side}", 2.2, 0.45, side * 1.1, (0.16, 0.9, 0.16), "rib", 0.01)
        part(f"foot_a_{side}", -2.2, 0.05, side * 0.95, (0.5, 0.1, 0.5), "rib", 0.01)
        part(f"foot_b_{side}", 2.2, 0.05, side * 1.1, (0.5, 0.1, 0.5), "rib", 0.01)
    px, pz = turned(x, z, yaw, 4.57 * s, 0)
    box(col, uid("nocol_noshadow_craft_thrust"), (px, y + 1.95 * s, pz), (0.03, 0.8 * s, 1.5 * s), M["accent"], yaw=yaw)
    px, pz = turned(x, z, yaw, 0, 1.27 * s)
    sign(col, uid("craft_name"), name, (px, y + 1.95 * s, pz), yaw, 0.34 * s, M["dark"], depth=0.01)


def table_set(col, x, y, z, seats=4, tag="set"):
    put(col, "round_wooden_table_02", x, y, z, cap=2000, big=True)
    for k in range(seats):
        a = k * 360.0 / seats + 20.0
        ar = math.radians(a)
        cx, cz = x + math.cos(ar) * 0.95, z - math.sin(ar) * 0.95
        put(col, "dining_chair_02", cx, y, cz, yaw=a - 90.0 + 180.0, cap=1500, big=True)
        add_seat(uid(f"{tag}_chair"), (cx, y + 1.16, cz), a - 90.0, (cx, y + 0.45, cz), (0.3, 0.45, 0.3))


def bookwall(col, x0, x1, z, y, h, face, shelves=4, d=0.34):
    """A long low bookcase along x. face is the z direction it looks."""
    w = x1 - x0
    xm = (x0 + x1) * 0.5
    box(col, uid("bookcase"), (xm, y + h * 0.5, z - face * d * 0.42), (w, h, d * 0.16), M["wood"], tile=1.0)
    box(col, uid("bookcase_top"), (xm, y + h, z), (w + 0.05, 0.04, d + 0.04), M["wood"], tile=1.0)
    for k in range(int(w / 1.1) + 1):
        box(col, uid("bookcase_side"), (x0 + k * w / int(w / 1.1), y + h * 0.5, z), (0.04, h, d), M["wood"], tile=1.0)
    b = Batch(col, "books")
    for s in range(shelves):
        sy = y + 0.05 + s * (h - 0.1) / shelves
        b.add((xm, sy, z), (w, 0.03, d), "wood")
        cursor = x0 + 0.05
        n = 0
        while cursor < x1 - 0.12:
            n += 1
            bw = 0.03 + (n * 7 % 5) * 0.012
            bh = (h - 0.1) / shelves * (0.62 + (n * 13 % 7) * 0.04)
            if (n * 11 + s * 3) % 17 != 0:
                b.add((cursor + bw * 0.5, sy + 0.015 + bh * 0.5, z + face * 0.02), (bw, bh, d * 0.72), ("paint_red", "paint_blue", "paint_green", "dark", "paint_white", "stripe", "rib")[(n * 3 + s) % 7])
            cursor += bw + 0.006
    b.flush()


def forklift(col, x, y, z, yaw):
    def part(tag, dx, dy, dz, size, mat, bevel=0.03):
        px, pz = turned(x, z, yaw, dx, dz)
        box(col, uid(f"fork_{tag}"), (px, y + dy, pz), size, M[mat], bevel=bevel, yaw=yaw)
    part("body", 0, 0.6, 0, (2.0, 0.8, 1.1), "stripe", 0.08)
    part("seatbase", 0.3, 1.1, 0, (0.8, 0.3, 0.9), "dark")
    for s in (-0.5, 0.5):
        part(f"mast_{s}", -1.05, 1.3, s, (0.09, 2.6, 0.09), "rib", 0.01)
        part(f"cage_{s}", 0.1, 1.5, s, (0.06, 1.5, 0.06), "rib", 0.01)
        part(f"cage_b_{s}", 0.9, 1.5, s, (0.06, 1.5, 0.06), "rib", 0.01)
        part(f"fork_{s}", -1.75, 0.15, s, (1.3, 0.05, 0.12), "rib", 0.01)
        part(f"wheel_f_{s}", -0.65, 0.28, s * 1.1, (0.56, 0.56, 0.22), "rubber", 0.08)
        part(f"wheel_r_{s}", 0.7, 0.24, s * 1.1, (0.46, 0.46, 0.2), "rubber", 0.07)
    part("roof", 0.5, 2.28, 0, (1.0, 0.06, 1.0), "rib", 0.01)


# --- hub ---------------------------------------------------------------------------------------------------------------------
for k, a in enumerate((22.5, 112.5, 202.5, 292.5)):
    ring_wall(hub, f"hub_bed_{k}", (0, 0, 0), 3.0, 0.0, 0.46, 0.55, M["wood"], segments=64, a0=a - 32, a1=a + 32, tile=1.2)
    ring_wall(hub, f"nocol_noshadow_hub_bed_soil_{k}", (0, 0, 0), 3.05, 0.462, 0.47, 0.45, M["soil"], segments=64, a0=a - 30, a1=a + 30)
    ar = math.radians(a)
    put(hub, "calathea_orbifolia_01", math.cos(ar) * 3.28, 0.46, -math.sin(ar) * 3.28, yaw=a, scale=1.5, cap=9000, big=True)
    for s in (-20, 20):
        br = math.radians(a + s)
        put(hub, "potted_plant_02", math.cos(br) * 3.28, 0.46, -math.sin(br) * 3.28, yaw=a * 2, scale=0.9, cap=9000, big=True)

# --- office ----------------------------------------------------------------------------------------------------------------------
bookwall(office, -11.2, -2.6, -17.3, 0.0, 1.75, -1, shelves=5)
bookwall(office, 2.6, 11.2, -17.3, 0.0, 1.75, -1, shelves=5)
box(office, "office_table", (7.2, 0.74, -21.4), (5.4, 0.06, 1.7), M["wood"], tile=1.2, bevel=0.012)
for s in (-2.3, 0.0, 2.3):
    box(office, uid("office_table_leg"), (7.2 + s, 0.36, -21.4), (0.1, 0.72, 1.3), M["dark"])
for k, s in enumerate((-1.8, 0.0, 1.8)):
    for nz, yaw_model, face in ((-1.2, 0.0, 180.0), (1.2, 180.0, 0.0)):
        put(office, "modern_arm_chair_01", 7.2 + s, 0.0, -21.4 + nz, yaw=yaw_model, cap=3500, big=True)
        add_seat(uid("office_table_seat"), (7.2 + s, 1.14, -21.4 + nz), face, (7.2 + s, 0.5, -21.4 + nz))
    put(office, "binder_notebook", 7.2 + s + 0.2, 0.77, -21.1 if k % 2 else -21.7, yaw=k * 40.0, cap=1200)
put(office, "metal_office_desk", -7.8, 0.0, -21.5, yaw=30.0, cap=3500, solid=True)
put(office, "classic_laptop", -7.8, 0.78, -21.5, yaw=210.0, cap=2500)
put(office, "modern_arm_chair_01", -7.1, 0.0, -20.5, yaw=210.0, cap=3500, big=True)
rug(office, -7.6, 0.0, -21.2, 4.0, 3.2, "rug_blue", yaw=30.0)
planter(office, -3.1, 0.0, -18.6, 1.0, 1.0, "potted_plant_01", h=0.45, scale=1.2)

# --- cinema ---------------------------------------------------------------------------------------------------------------------
for k, z in enumerate((-5.2, 0.0, 5.2)):
    put(cinema, "sofa_02", 28.4, 0.0, z, yaw=90.0, scale=1.4, cap=5000, solid=True)
    for s, side in enumerate((-0.95, 0.0, 0.95)):
        add_seat(uid("cinema_front"), (28.45, 1.3, z + side), 90.0, (28.4, 0.55, z + side), (0.6, 0.55, 0.46))
    put(cinema, "side_table_01", 28.8, 0.0, z + 2.6 if k < 2 else z - 2.6, cap=1500, big=True)
box(cinema, "nocol_noshadow_cinema_aisle_n", (30.0, 0.008, -8.6), (12.0, 0.012, 1.2), M["rug"], tile=1.4)
box(cinema, "nocol_noshadow_cinema_aisle_s", (30.0, 0.008, 8.6), (12.0, 0.012, 1.2), M["rug"], tile=1.4)
rug(cinema, 31.5, 0.0, 0.0, 5.0, 15.0, "rug")

# --- hangar ---------------------------------------------------------------------------------------------------------------------
runabout(hangar, -25.0, 0.0, 13.6, 0.8, 0.0, "OP-3", "paint_white")
runabout(hangar, -40.0, 0.0, -14.0, 0.75, 180.0, "OP-5", "hull")
for k, x in enumerate((-19.0, -17.0)):
    tank(hangar, x, 0.0, 15.8, 0.8, 3.2, "paint_red" if k else "hull")
b = Batch(hangar, "hangar_upper")
# An upper walkway along both long walls, seen from the floor.
for z, zs in ((HZ0 + 1.6, 1), (HZ1 - 1.6, -1)):
    b.add(((HX0 + HX1) * 0.5, 6.2, z), (HX1 - HX0, 0.1, 2.6), "rib")
    b.add(((HX0 + HX1) * 0.5, 7.25, z + zs * 1.28), (HX1 - HX0, 0.06, 0.06), "rib")
    b.add(((HX0 + HX1) * 0.5, 6.75, z + zs * 1.28), (HX1 - HX0, 0.04, 0.04), "rib")
    for k in range(12):
        x = HX0 + 1.5 + k * 3.0
        b.add((x, 6.75, z + zs * 1.28), (0.05, 1.1, 0.05), "rib")
        b.add((x, 3.1, z + zs * 1.2), (0.1, 6.2, 0.1), "rib")
b.flush()

# --- spine: a street of shops ---------------------------------------------------------------------------------------------------
for x, w, label, tint in ((58.5, 8.0, "TEA ROOM", "paint_green"), (68.0, 7.0, "TAILOR", "paint_blue"), (78.0, 8.0, "CLINIC", "paint_white"), (89.0, 7.0, "POST", "paint_red"),
                          (110.0, 7.0, "BOOKS", "wood"), (124.0, 8.0, "HYDRO", "paint_green"), (134.0, 7.0, "REPAIRS", "rib")):
    shopfront(spine, x, SPINE_S - 0.3, w, label, tint, face=-1)
for x in (63.0, 83.5, 118.0, 129.0):
    planter(spine, x, 0.0, SPINE_S - 0.9, 1.0, 1.0, "potted_plant_04", h=0.45, scale=1.2)
# Banners down the middle of the roof.
for k, x in enumerate(range(48, 145, 12)):
    box(spine, uid("nocol_noshadow_spine_banner"), (float(x), SPINE_H - 1.5, SPINE_Z), (0.05, 2.2, 1.0), M[("paint_blue", "paint_red", "paint_green", "stripe")[k % 4]])

# --- quarters: the player's own room, in three parts ---------------------------------------------------------------------------------
PZ = MZ1 - 5.4
box(quarters, "my_partition", (MX1 - 4.5, 1.35, PZ), (8.6, 2.7, 0.16), M["wood_wall"], tile=1.2, bevel=0.01)
bookwall(quarters, MX1 - 8.6, MX1 - 0.4, PZ - 0.27, 0.0, 2.2, -1, shelves=6)
counter(quarters, QUARTERS_X - 7.0, 0.0, MZ0 + 9.0, 5.0, 1.0, top="wood", body="wood_wall")
for k in range(4):
    put(quarters, "bar_chair_round_01", QUARTERS_X - 8.8 + k * 1.2, 0.0, MZ0 + 10.0, yaw=k * 40.0, cap=2500, big=True)
put(quarters, "vintage_electric_kettle", QUARTERS_X - 8.4, 1.05, MZ0 + 9.0, cap=2500)
put(quarters, "tea_set_01", QUARTERS_X - 7.0, 1.05, MZ0 + 9.0, yaw=30.0, cap=4000)
put(quarters, "bananas", QUARTERS_X - 5.6, 1.05, MZ0 + 9.1, cap=2500)
table_set(quarters, QUARTERS_X + 1.6, 0.0, MZ0 + 8.6, seats=4, tag="my_table")
put(quarters, "vintage_oil_lamp", QUARTERS_X + 1.6, 0.76, MZ0 + 8.6, cap=2500)
rug(quarters, QUARTERS_X + 1.6, 0.0, MZ0 + 8.6, 4.0, 4.0, "rug_blue")
put(quarters, "pachira_aquatica_01", QUARTERS_X - 1.5, 0.0, MZ0 + 1.2, cap=9000, big=True)
put(quarters, "sofa_03", QUARTERS_X - 9.2, 0.0, MZ0 + 3.0, yaw=90.0, scale=1.1, cap=5000, solid=True)
put(quarters, "modern_ceiling_lamp_01", QUARTERS_X + 1.6, MH - 0.05, MZ0 + 8.6, cap=2500)

# --- docks: a terminal, not a car park ---------------------------------------------------------------------------------------------------
pavilion(docks, DOCKS_X - 6.5, 28.5, 7.0, 4.4, "SUPPLY", "paint_blue")
pavilion(docks, DOCKS_X + 6.5, 28.5, 7.0, 4.4, "PROVISIONS", "paint_green")
# The arrivals board, four sided, high in the middle of the hall.
box(docks, "docks_pylon", (DOCKS_X, 3.0, 12.0), (0.5, 6.0, 0.5), M["rib"], bevel=0.03)
box(docks, "docks_pylon_head", (DOCKS_X, 6.4, 12.0), (4.2, 2.2, 4.2), M["dark"], bevel=0.05)
for s in (-1, 1):
    for k in range(5):
        box(docks, uid("nocol_noshadow_docks_row"), (DOCKS_X, 7.15 - k * 0.38, 12.0 + s * 2.11), (3.6, 0.24, 0.005), M["screen_amber"] if k % 2 else M["screen_green"])
        box(docks, uid("nocol_noshadow_docks_row"), (DOCKS_X + s * 2.11, 7.15 - k * 0.38, 12.0), (0.005, 0.24, 3.6), M["screen_blue"] if k % 2 else M["screen_amber"])
# A lounge on the west side, with its own carpet.
rug(docks, DX0 + 9.0, 0.0, 26.0, 9.0, 8.0, "rug")
for x, z, yaw in ((DX0 + 6.0, 23.5, 90.0), (DX0 + 6.0, 28.5, 90.0), (DX0 + 12.0, 23.5, -90.0), (DX0 + 12.0, 28.5, -90.0)):
    put(docks, "sofa_03", x, 0.0, z, yaw=yaw, scale=1.1, cap=5000, solid=True)
put(docks, "modern_coffee_table_01", DX0 + 9.0, 0.0, 23.5, cap=2500, big=True)
put(docks, "modern_coffee_table_02", DX0 + 9.0, 0.0, 28.5, cap=2500, big=True)
planter(docks, DX0 + 9.0, 0.0, 31.4, 7.0, 1.0, "potted_plant_04", count=3, h=0.45, scale=1.4)
# Freight on the east side: pallets in rows, and a forklift among them.
for r, x in enumerate((DX1 - 14.0, DX1 - 10.0)):
    for c, z in enumerate((16.0, 20.0, 24.0)):
        box(docks, uid("pallet"), (x, 0.07, z), (2.4, 0.14, 2.4), M["wood"], tile=1.0)
        container(docks, x, 0.14, z, 0.0, ("paint_blue", "paint_red", "paint_green", "paint_white", "stripe", "paint_red")[r * 3 + c], None, size=(2.2, 1.4 + ((r + c) % 3) * 0.4, 2.2))
forklift(docks, DX1 - 12.0, 0.0, 12.5, 90.0)
# A gantry crane over the berths, and banners in the height of the hall.
for x in (DX0 + 1.0, DX1 - 1.0):
    box(docks, uid("docks_gantry_leg"), (x, 5.5, 30.0), (0.6, 11.0, 0.6), M["stripe"], bevel=0.05)
box(docks, "nocol_docks_gantry", (DOCKS_X, 11.0, 30.0), (DX1 - DX0 - 2.0, 1.0, 0.9), M["stripe"], bevel=0.06)
box(docks, "nocol_docks_trolley", (DOCKS_X - 6.0, 10.2, 30.0), (2.4, 0.7, 1.4), M["rib"], bevel=0.04)
box(docks, "nocol_docks_cable", (DOCKS_X - 6.0, 7.4, 30.0), (0.05, 5.0, 0.05), M["steel"])
box(docks, "nocol_docks_load", (DOCKS_X - 6.0, 4.4, 30.0), (3.0, 1.6, 2.0), M["paint_red"], bevel=0.04)
for k, x in enumerate((DX0 + 6.0, DX0 + 15.0, DX1 - 15.0, DX1 - 6.0)):
    box(docks, uid("nocol_noshadow_docks_banner"), (x, 10.2, 8.0), (2.2, 6.0, 0.05), M[("paint_blue", "paint_red", "paint_green", "paint_blue")[k]])
    sign(docks, uid("docks_banner_sign"), "OPAL", (x, 11.2, 8.04), 0.0, 0.42, M["sign"])

# --- cargo -----------------------------------------------------------------------------------------------------------------------------
forklift(cargo, CARGO_X + 3.0, 0.0, -49.0, 0.0)
forklift(cargo, CARGO_X - 3.0, 0.0, -61.0, 180.0)
container(cargo, CARGO_X + 9.0, 0.0, GZ1 - 11.0, 0.0, "paint_green", "OP-650")
container(cargo, CARGO_X - 9.0, 0.0, GZ1 - 7.5, 0.0, "paint_red", "OP-702")
container(cargo, CARGO_X - 9.0, 2.62, GZ1 - 7.5, 0.0, "paint_green", "OP-719")

# --- atrium: tables on the main deck -----------------------------------------------------------------------------------------------------
for a in (22, 44, 66, 95, 245):
    x, z = polar(10.3, a)
    table_set(atrium, x, 0.0, z, seats=3, tag="atrium_table")

# --- reactor: tanks and a catwalk around the core ---------------------------------------------------------------------------------------
y = REACTOR_Y
for a in (20, 70, 110, 160, 200, 340):
    x, z = polar(19.0, a)
    if abs(x - ATR[0]) < 20.5 and abs(z - ATR[1]) < 20.5:
        tank(reactor, x, y, z, 1.6, 7.0, "hull", glow="core_dim")
for a in (25, 65, 115, 155, 205, 335):
    x, z = polar(14.0, a)
    tank(reactor, x, y, z, 0.8, 3.0, "rib", glow="core_dim")
b = Batch(reactor, "reactor_catwalk")
ring_wall(reactor, "nocol_reactor_catwalk", C, 11.2, y + 5.0, y + 5.12, 1.4, M["floor"], segments=96, tile=2.0)
ring_wall(reactor, "nocol_reactor_catwalk_rail", C, 11.2, y + 6.0, y + 6.06, 0.05, M["rib"], segments=96)
ring_wall(reactor, "nocol_reactor_catwalk_rail2", C, 12.6, y + 6.0, y + 6.06, 0.05, M["rib"], segments=96)
for k in range(16):
    x, z = polar(11.22, k * 22.5 + 11.25)
    b.add((x, y + 5.55, z), (0.05, 0.95, 0.05), "rib")
    x, z = polar(12.6, k * 22.5 + 11.25)
    b.add((x, y + 2.5, z), (0.12, 5.0, 0.12), "rib")
b.flush()

# --- machine hall -----------------------------------------------------------------------------------------------------------------------
y = ENG_Y
x0, x1, z0, z1 = MACHINE
for k in range(7):
    z = z0 + 3.5 + k * 3.5
    tank(engineering, x0 + 1.5, y, z, 1.05, 4.6, "hull" if k % 2 else "paint_blue", glow="core_dim")
    tank(engineering, x1 - 1.5, y, z, 1.05, 4.6, "hull" if k % 2 else "paint_green", glow="core_dim")
    box(engineering, uid("nocol_machine_feed"), (x0 + 2.6, y + 5.6, z), (1.4, 0.26, 0.26), M["hull"], bevel=0.03)
    box(engineering, uid("nocol_machine_feed"), (x1 - 2.6, y + 5.6, z), (1.4, 0.26, 0.26), M["hull"], bevel=0.03)
conduit_z(engineering, "machine", z0 + 1.0, z1 - 1.0, y + 5.6, x0 + 3.3, 0.5, "hull")
conduit_z(engineering, "machine", z0 + 1.0, z1 - 1.0, y + 5.6, x1 - 3.3, 0.5, "hull")
# A turbine in the middle of the hall, with the walkway going round it.
TX, TZ = ATR[0], z0 + 13.5
box(engineering, "turbine_bed", (TX, y + 0.2, TZ), (2.6, 0.4, 6.4), M["rib"], bevel=0.04)
for k in range(5):
    r = 1.05 + 0.1 * abs(k - 2)
    box(engineering, uid("turbine_ring"), (TX, y + 1.7, TZ - 2.4 + k * 1.2), (r * 2.0, r * 2.0, 0.9), M["hull"] if k % 2 else M["paint_blue"], bevel=0.3)
box(engineering, "turbine_shaft", (TX, y + 1.7, TZ), (0.5, 0.5, 7.0), M["steel"], bevel=0.1)
box(engineering, "nocol_noshadow_turbine_glow", (TX, y + 3.05, TZ), (0.08, 0.02, 5.6), M["core_dim"])
equipment_rack(engineering, TX + 2.1, y, TZ + 2.4, -90.0, "screen_blue")
equipment_rack(engineering, TX - 2.1, y, TZ - 2.4, 90.0, "screen_amber")

# --- workshop ---------------------------------------------------------------------------------------------------------------------------
x0, x1, z0, z1 = WORKSHOP
runabout(engineering, x1 - 7.0, y + 0.0, ATR[1], 0.62, 90.0, "OP-7", "paint_white")
for sx, sz in ((-2.2, -1.5), (2.2, -1.5), (-2.2, 1.5), (2.2, 1.5)):
    box(engineering, uid("workshop_stand"), (x1 - 7.0 + sx, y + 0.25, ATR[1] + sz), (0.5, 0.5, 0.5), M["stripe"], bevel=0.02)
counter(engineering, x0 + 7.5, y, ATR[1], 7.0, 1.4, h=0.92, top="steel", body="rib")
for k, asset in enumerate(("circuit_board", "retro_multimeter", "vintage_radio_transceiver", "metal_toolbox", "bunsen_burner", "power_box_01")):
    put(engineering, asset, x0 + 4.8 + k * 1.05, y + 0.92, ATR[1] + ((-1) ** k) * 0.2, yaw=k * 33.0, cap=2500)
b = Batch(engineering, "pegboard")
b.add((x0 + 12.0, y + 2.0, z0 + 0.06), (12.0, 1.8, 0.03), "dark")
for k in range(44):
    tx = x0 + 6.4 + (k % 22) * 0.52
    ty = y + 1.45 + (k // 22) * 0.75
    b.add((tx, ty, z0 + 0.1), (0.05 + (k % 3) * 0.05, 0.5 - (k % 4) * 0.08, 0.02), ("steel", "paint_red", "steel", "paint_blue", "stripe")[k % 5])
b.flush()

# --- canteen ----------------------------------------------------------------------------------------------------------------------------
y = CREW_Y
x0, x1, z0, z1 = CANTEEN
for z in (z0 + 6.5, z0 + 11.5):
    table_set(crew, ATR[0], y, z, seats=4, tag="canteen_round")
for k, x in enumerate((ATR[0] - 8.0, ATR[0] - 3.0, ATR[0] + 3.0, ATR[0] + 8.0)):
    for z in (z0 + 6.5, z0 + 11.5):
        put(crew, "hanging_industrial_lamp", x, y + 3.75, z, cap=1500)
for c, x in enumerate((ATR[0] - 8.4, ATR[0] + 8.4)):
    z = z0 + 15.4
    box(crew, uid("canteen_short"), (x, y + 0.74, z), (4.0, 0.06, 1.1), M["wood"], tile=1.0, bevel=0.01)
    for s in (-1.6, 1.6):
        box(crew, uid("canteen_short_leg"), (x + s, y + 0.36, z), (0.1, 0.72, 0.9), M["rib"])
    for s in (-1.2, 0.0, 1.2):
        put(crew, "dining_chair_02", x + s, y, z - 0.85, yaw=0.0, cap=1500, big=True)
box(crew, "canteen_menu", (ATR[0] - 3.5, y + 2.75, z0 + 0.1), (9.0, 1.3, 0.06), M["dark"])
for k in range(3):
    for j in range(6):
        box(crew, uid("nocol_noshadow_canteen_menu"), (ATR[0] - 7.4 + k * 3.0 + j * 0.0, y + 3.2 - j * 0.17, z0 + 0.135), (2.5, 0.08, 0.004), M["vend_a"] if j == 0 else M["paint_white"])

# --- bunks: two more columns, a full dormitory ---------------------------------------------------------------------------------------------
x0, x1, z0, z1 = BUNKS
for i in range(4):
    z = z0 + 1.9 + i * 3.3
    for j, x in enumerate((x0 + 5.6, x1 - 5.6)):
        for lv, by in enumerate((0.45, 1.75)):
            box(crew, uid("bunk_frame"), (x, y + by, z), (2.2, 0.1, 1.0), M["steel"], bevel=0.01)
            bed(crew, f"bunk_b_{i}_{j}_{lv}", x, y + by + 0.05, z, 90.0 if j == 0 else -90.0, width=0.95, length=2.05, duvet=(i + j + lv) % 4, frame=False)
        for sx in (-1.05, 1.05):
            for sz in (-0.44, 0.44):
                box(crew, uid("bunk_post"), (x + sx, y + 1.25, z + sz), (0.05, 2.5, 0.05), M["steel"])

# --- gym: machines along the window, mats, a rack -------------------------------------------------------------------------------------------
x0, x1, z0, z1 = GYM
for k in range(4):
    z = z0 + 3.0 + k * 3.2
    x = x0 + 2.4
    box(crew, uid("tread_deck"), (x, y + 0.14, z), (2.0, 0.28, 0.8), M["rubber"], bevel=0.03)
    for s in (-0.34, 0.34):
        box(crew, uid("tread_post"), (x - 0.86, y + 0.75, z + s), (0.07, 1.25, 0.07), M["steel"])
    box(crew, uid("tread_head"), (x - 0.86, y + 1.38, z), (0.16, 0.34, 0.8), M["dark"], bevel=0.02)
    box(crew, uid("nocol_noshadow_tread_face"), (x - 0.77, y + 1.4, z), (0.01, 0.22, 0.5), M["screen_green"])
for k in range(3):
    x = x1 - 4.0 - k * 3.0
    box(crew, uid("gym_mat"), (x, y + 0.03, ATR[1] + 2.0), (2.4, 0.06, 1.4), M["paint_blue"] if k % 2 else M["paint_green"], bevel=0.015)
box(crew, "gym_rig_a", (x0 + 8.0, y + 1.25, ATR[1] - 0.6), (0.1, 2.5, 0.1), M["steel"])
box(crew, "gym_rig_b", (x0 + 11.0, y + 1.25, ATR[1] - 0.6), (0.1, 2.5, 0.1), M["steel"])
box(crew, "gym_rig_top", (x0 + 9.5, y + 2.45, ATR[1] - 0.6), (3.1, 0.08, 0.08), M["steel"])
barbell(crew, x0 + 9.5, y + 0.22, ATR[1] + 2.0)

print(f"furnished, both passes: {_placed[0]} placements", flush=True)
