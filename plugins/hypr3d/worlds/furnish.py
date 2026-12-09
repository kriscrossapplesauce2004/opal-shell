# Fills the rooms. Runs after expansion.py and decks.py, in the same namespace, so it knows where everything is.
# A model is imported once and reduced to a triangle cap, then copied. Small things get no collision, no saved light and no shadow,
# so a room can hold hundreds of them without costing the atlas, the collision trees or the frame.

M["paint_red"] = plain("st_paint_red", (0.42, 0.07, 0.05), rough=0.45)
M["paint_blue"] = plain("st_paint_blue", (0.06, 0.16, 0.34), rough=0.45)
M["paint_green"] = plain("st_paint_green", (0.09, 0.24, 0.14), rough=0.5)
M["paint_white"] = plain("st_paint_white", (0.75, 0.76, 0.77), rough=0.42)
M["steel"] = plain("st_steel", (0.5, 0.52, 0.55), rough=0.28, metal=0.9)
M["rubber"] = plain("st_rubber", (0.015, 0.015, 0.018), rough=0.85)
M["soil"] = plain("st_soil", (0.05, 0.035, 0.025), rough=0.95)
M["rug"] = textured("st_rug", "dirty_carpet", tint=(0.4, 0.26, 0.2))
M["rug_blue"] = textured("st_rug_blue", "dirty_carpet", tint=(0.2, 0.26, 0.4))
M["screen_green"] = plain("st_screen_green", (0, 0, 0), emit=(0.25, 1.0, 0.5), strength=3.5)
M["screen_red"] = plain("st_screen_red", (0, 0, 0), emit=(1.0, 0.25, 0.18), strength=3.5)
M["screen_blue"] = plain("st_screen_blue", (0, 0, 0), emit=(0.3, 0.6, 1.0), strength=3.5)
M["screen_amber"] = plain("st_screen_amber", (0, 0, 0), emit=(1.0, 0.65, 0.2), strength=3.5)
M["vend_a"] = plain("st_vend_a", (0, 0, 0), emit=(1.0, 0.5, 0.28), strength=2.6)
M["vend_b"] = plain("st_vend_b", (0, 0, 0), emit=(0.35, 0.75, 1.0), strength=2.6)
M["poster_a"] = plain("st_poster_a", (0, 0, 0), emit=(0.8, 0.28, 0.12), strength=0.9)
M["poster_b"] = plain("st_poster_b", (0, 0, 0), emit=(0.16, 0.42, 0.8), strength=0.9)
M["poster_c"] = plain("st_poster_c", (0, 0, 0), emit=(0.75, 0.12, 0.3), strength=0.9)
M["poster_d"] = plain("st_poster_d", (0, 0, 0), emit=(0.12, 0.62, 0.42), strength=0.9)

_templates = {}
_template_col = bpy.data.collections.new("templates")  # never linked to the scene, so it is not rendered or baked


def _template(asset, cap):
    """The model's meshes, in its own space, with no more than `cap` triangles in all."""
    key = (asset, cap)
    if key in _templates:
        return _templates[key]
    before = set(bpy.data.objects)
    try:
        path = assets.model(asset, "1k")
    except KeyError:
        print(f"model {asset}: no glTF to download, left out", flush=True)
        _templates[key] = []
        return []
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    world_of = {o: o.matrix_world.copy() for o in new}
    # A model's own animation would drag every copy back to where the animation puts it.
    for o in new:
        o.animation_data_clear()
    meshes = [o for o in new if o.type == "MESH"]
    total = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes)
    if total > cap:
        ratio = max(cap / total, 0.02)
        for o in meshes:
            mod = o.modifiers.new("reduce", "DECIMATE")
            mod.ratio = ratio
        dg = bpy.context.evaluated_depsgraph_get()
        for o in meshes:
            reduced = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            o.modifiers.clear()
            o.data = reduced
    parts = []
    for o in meshes:
        o.parent = None
        o.matrix_world = world_of[o]
        for c in list(o.users_collection):
            c.objects.unlink(o)
        _template_col.objects.link(o)
        parts.append((o, world_of[o]))
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o, _ in parts)
    _templates[key] = parts
    print(f"model {asset}: {total} -> {tris}", flush=True)
    return parts


_placed = [0]


def put(col, asset, x, y, z, yaw=0.0, scale=1.0, cap=5000, solid=False, big=False):
    """Places a copy of a model. Small things by default. big keeps saved light and shadow; solid also adds collision."""
    _placed[0] += 1
    n = _placed[0]
    prefix = "" if solid else ("nocol_" if big else "nocol_noshadow_")
    at = Matrix.Translation(G(x, y, z)) @ Matrix.Rotation(math.radians(yaw), 4, "Z") @ Matrix.Scale(scale, 4)
    out = []
    for i, (t, mat) in enumerate(_template(asset, cap)):
        o = t.copy()
        o.data = t.data.copy()
        o.name = f"{prefix}f{n}_{asset}_{i}"
        o.matrix_world = at @ mat
        col.objects.link(o)
        out.append(o)
    return out


def rug(col, x, y, z, w, d, mat="rug", yaw=0.0):
    box(col, f"nocol_noshadow_rug_{_rugs()}", (x, y + 0.008, z), (w, 0.016, d), M[mat], tile=1.4, yaw=yaw)


_rug_n = [0]


def _rugs():
    _rug_n[0] += 1
    return _rug_n[0]


_uid = [0]


def uid(tag):
    _uid[0] += 1
    return f"{tag}_{_uid[0]}"


def counter(col, x, y, z, w, d, h=1.05, yaw=0.0, top="wood", body="dark"):
    box(col, uid("counter"), (x, y + h * 0.5 - 0.02, z), (w, h - 0.04, d), M[body], bevel=0.015, yaw=yaw)
    box(col, uid("counter_top"), (x, y + h - 0.02, z), (w + 0.08, 0.04, d + 0.08), M[top], tile=1.2, bevel=0.008, yaw=yaw)


def vending(col, x, y, z, yaw, mat):
    """A vending machine, with a lit front. yaw 0 faces +z."""
    a = math.radians(yaw)
    fx, fz = math.sin(a), math.cos(a)
    rx, rz = math.cos(a), -math.sin(a)
    box(col, uid("vend"), (x, y + 1.0, z), (1.0, 2.0, 0.8), M["paint_white"] if mat == "vend_b" else M["paint_red"], bevel=0.02, yaw=yaw)
    box(col, uid("nocol_noshadow_vend_front"), (x + fx * 0.405 - rx * 0.12, y + 1.25, z + fz * 0.405 - rz * 0.12), (0.62, 1.2, 0.012), M[mat], yaw=yaw)
    box(col, uid("nocol_noshadow_vend_slot"), (x + fx * 0.405 - rx * 0.12, y + 0.34, z + fz * 0.405 - rz * 0.12), (0.62, 0.24, 0.012), M["dark"], yaw=yaw)
    box(col, uid("nocol_noshadow_vend_keys"), (x + fx * 0.405 + rx * 0.33, y + 1.3, z + fz * 0.405 + rz * 0.33), (0.18, 0.5, 0.012), M["dark"], yaw=yaw)


def planter(col, x, y, z, w, d, plant, count=1, h=0.55, scale=1.0, mat="wood"):
    """A raised bed with soil and plants in it."""
    box(col, uid("planter"), (x, y + h * 0.5, z), (w, h, d), M[mat], tile=1.0, bevel=0.02)
    box(col, uid("nocol_noshadow_soil"), (x, y + h + 0.002, z), (w - 0.14, 0.01, d - 0.14), M["soil"])
    for i in range(count):
        t = (i + 0.5) / count - 0.5
        px, pz = (x + t * w, z) if w >= d else (x, z + t * d)
        put(col, plant, px, y + h, pz, yaw=i * 73.0, scale=scale, cap=9000, big=True)


def crates(col, x, y, z, layout, yaw=0.0):
    """A stack from a list of (asset, dx, dy, dz, yaw)."""
    a = math.radians(yaw)
    for asset, dx, dy, dz, ry in layout:
        put(col, asset, x + math.cos(a) * dx + math.sin(a) * dz, y + dy, z - math.sin(a) * dx + math.cos(a) * dz, yaw=yaw + ry, cap=1500, big=True)


def container(col, x, y, z, yaw, mat, label=None, size=(6.0, 2.6, 2.4)):
    """A freight container: ribbed sides, with its number on them."""
    box(col, uid("container"), (x, y + size[1] * 0.5, z), size, M[mat], bevel=0.03, yaw=yaw)
    a = math.radians(yaw)
    rx, rz = math.cos(a), -math.sin(a)
    nx, nz = math.sin(a), math.cos(a)
    for s in (-1, 1):
        for k in range(7):
            t = (k - 3) * size[0] / 7.0
            box(col, uid("nocol_noshadow_container_rib"), (x + rx * t + nx * s * (size[2] * 0.5 + 0.015), y + size[1] * 0.5, z + rz * t + nz * s * (size[2] * 0.5 + 0.015)), (0.09, size[1] - 0.2, 0.03), M["rib"], yaw=yaw)
    if label:
        sign(col, uid("container_label"), label, (x + nx * (size[2] * 0.5 + 0.03), y + size[1] * 0.62, z + nz * (size[2] * 0.5 + 0.03)), yaw, 0.34, M["paint_white"])


def equipment_rack(col, x, y, z, yaw, tint="screen_green"):
    """A tall cabinet with rows of status lights. yaw 0 faces +z."""
    a = math.radians(yaw)
    fx, fz = math.sin(a), math.cos(a)
    rx, rz = math.cos(a), -math.sin(a)
    box(col, uid("rack"), (x, y + 1.05, z), (0.9, 2.1, 0.7), M["dark"], bevel=0.012, yaw=yaw)
    for k in range(9):
        ry = y + 0.35 + k * 0.19
        box(col, uid("nocol_noshadow_rack_slot"), (x + fx * 0.355, ry, z + fz * 0.355), (0.76, 0.14, 0.008), M["rib"], yaw=yaw)
        for j in range(5):
            if (k * 3 + j * 7) % 4 == 0:
                continue
            mat = tint if (k + j) % 5 else "screen_amber"
            t = -0.32 + j * 0.05
            box(col, uid("nocol_noshadow_rack_led"), (x + fx * 0.36 + rx * t, ry, z + fz * 0.36 + rz * t), (0.018, 0.018, 0.006), M[mat], yaw=yaw)


def bench_seat(col, tag, x, z, yaw, y=0.0, seats=3):
    """A slatted bench with room to sit. yaw is the way the sitter faces: 0 looks along -z."""
    a = math.radians(yaw)
    rx, rz = math.cos(a), math.sin(a)
    box(col, uid(f"{tag}_bench"), (x, y + 0.44, z), (2.4, 0.08, 0.6), M["wood"], tile=1.0, bevel=0.015, yaw=-yaw)
    box(col, uid(f"{tag}_bench_leg"), (x, y + 0.2, z), (2.0, 0.4, 0.2), M["rib"], yaw=-yaw)
    for s in range(seats):
        t = (s - (seats - 1) * 0.5) * 0.75
        add_seat(uid(f"{tag}_seat"), (x + rx * t, y + 1.24, z + rz * t), yaw, (x + rx * t, y + 0.45, z + rz * t), (0.36, 0.45, 0.4))


def overhead(col, tag, text, x, y, z, yaw, size=0.4, width=None):
    """A hanging sign, dark with lit letters."""
    w = width or (len(text) * size * 0.72 + 0.6)
    box(col, uid(f"nocol_{tag}_sign_board"), (x, y, z), (w, size * 1.7, 0.1), M["dark"], yaw=yaw, bevel=0.01)
    a = math.radians(yaw)
    sign(col, uid(f"{tag}_sign"), text, (x + math.sin(a) * 0.06, y - size * 0.4, z + math.cos(a) * 0.06), yaw, size, M["sign"])


def conduit_x(col, tag, x0, x1, y, z, size=0.34, mat="rib"):
    box(col, uid(f"nocol_{tag}_conduit"), ((x0 + x1) * 0.5, y, z), (x1 - x0, size, size), M[mat], bevel=0.03)


def conduit_z(col, tag, z0, z1, y, x, size=0.34, mat="rib"):
    box(col, uid(f"nocol_{tag}_conduit"), (x, y, (z0 + z1) * 0.5), (size, size, z1 - z0), M[mat], bevel=0.03)


# --- hub: the crossroads. A café, a directory, somewhere to wait ---------------------------------------------------------------
put(hub, "CoffeeCart_01", -3.9, 0.0, -6.7, yaw=30.0, cap=9000, solid=True)
for i, (x, z) in enumerate(((-5.9, -5.0), (-6.8, -3.3))):
    put(hub, "bar_chair_round_01", x, 0.0, z, yaw=20.0 * i, cap=2500, big=True)
put(hub, "metal_trash_can", -4.4, 0.0, 7.6, cap=1500, big=True)
put(hub, "metal_trash_can", 5.9, 0.0, 6.1, cap=1500, big=True)
for a in (112, 248, 203, 22):
    ar = math.radians(a)
    x, z = math.cos(ar) * 8.4, -math.sin(ar) * 8.4
    planter(hub, x, 0.0, z, 0.9, 0.9, "potted_plant_02" if a % 2 else "calathea_orbifolia_01", h=0.5, scale=1.3)
# A directory pillar beside the pad, with a lit map face.
box(hub, "hub_directory", (5.2, 1.1, 5.2), (1.5, 2.2, 0.18), M["dark"], bevel=0.02, yaw=45.0)
box(hub, "nocol_noshadow_hub_directory_face", (5.13, 1.25, 5.13), (1.3, 1.5, 0.01), M["screen_blue"], yaw=45.0)
put(hub, "wall_clock", math.cos(math.radians(112)) * 8.75, 3.6, -math.sin(math.radians(112)) * 8.75, yaw=180.0 + 22.0, cap=1500)
for a in (67, 157, 292):
    ar = math.radians(a)
    put(hub, "security_camera_01", math.cos(ar) * 8.5, 4.6, -math.sin(ar) * 8.5, yaw=a - 90, cap=1500)

# --- corridors: services run along them ------------------------------------------------------------------------------------
for tag, a, b in (("office", (1.2, -8.7), (1.2, -17)), ("observatory", (1.2, 8.7), (1.2, 16.3))):
    conduit_z(corr, tag, a[1], b[1], 2.65, a[0], 0.14, "steel")
    conduit_z(corr, tag, a[1], b[1], 2.42, a[0], 0.09, "paint_red")
for tag, a, b, z in (("cinema", 8.7, 15.0, -1.2), ("hangar", -15.0, -8.7, 1.2)):
    conduit_x(corr, tag, a, b, 2.65, z, 0.14, "steel")
    conduit_x(corr, tag, a, b, 2.42, z, 0.09, "paint_blue")
put(corr, "korean_fire_extinguisher_01", -1.3, 0.0, 12.0, cap=1500)
put(corr, "korean_fire_extinguisher_01", 11.5, 0.0, 1.3, cap=1500)
put(corr, "fire_alarm", -1.45, 1.5, -13.0, yaw=90.0, cap=800)

# --- office: a place someone actually works ---------------------------------------------------------------------------------
rug(office, -6.6, 0.0, -27.9, 6.6, 4.4, "rug")
rug(office, 0.0, 0.0, -24.4, 5.4, 3.8, "rug_blue")
rug(office, 7.0, 0.0, -28.4, 5.6, 4.2, "rug")
put(office, "chess_set", -6.6, 0.44, -27.1, yaw=25.0, cap=9000)
put(office, "decorative_book_set_01", 7.1, 0.42, -29.7, yaw=10.0, cap=1500)
put(office, "tea_set_01", 6.6, 0.42, -29.9, yaw=-30.0, cap=4000)
put(office, "throw_pillows_01", 7.0, 0.42, -27.95, yaw=180.0, cap=3000)
put(office, "binder_notebook", 1.45, 0.765, -25.25, yaw=-15.0, cap=1200)
put(office, "stationery_supplies", -1.05, 0.765, -25.2, yaw=20.0, cap=3000)
put(office, "office_notepads", 0.85, 0.765, -25.3, yaw=40.0, cap=1500)
put(office, "alarm_clock_01", -1.45, 0.765, -25.45, yaw=20.0, cap=1200)
put(office, "vintage_stapler", 1.7, 0.765, -25.45, yaw=-40.0, cap=1200)
put(office, "wooden_bookshelf_worn", -11.5, 0.0, -24.5 + 7.8, yaw=90.0, cap=6000, solid=True)
put(office, "modern_wooden_cabinet", 11.4, 0.0, -30.2, yaw=-90.0, cap=4000, solid=True)
put(office, "book_encyclopedia_set_01", 11.4, 0.92, -30.4, yaw=-90.0, cap=2500)
put(office, "marble_bust_01", 11.4, 0.92, -29.7, yaw=-120.0, cap=4000)
put(office, "side_table_tall_01", -3.2, 0.0, -29.6, cap=2000, big=True)
put(office, "bronze_whale_statue", -3.2, 0.72, -29.6, yaw=40.0, cap=3000)
put(office, "vintage_telephone_wall_clock", -11.75, 1.9, -22.6, yaw=90.0, cap=3000)
for i, (asset, x, y) in enumerate((("fancy_picture_frame_01", -9.4, 2.5), ("hanging_picture_frame_02", 9.4, 2.5))):
    put(office, asset, x, y, -17.15, yaw=180.0, cap=800)
put(office, "metal_trash_can", 2.6, 0.0, -24.9, cap=1500, big=True)
put(office, "pachira_aquatica_01", -10.7, 0.0, -17.9, scale=1.0, cap=9000, big=True)

# --- cinema: a real one, with a stand and a projector ---------------------------------------------------------------------
box(cinema, "cinema_stand", (16.3, 0.45, -8.8), (1.2, 0.9, 3.6), M["dark"], bevel=0.02)
box(cinema, "cinema_stand_top", (16.3, 0.92, -8.8), (1.3, 0.04, 3.7), M["wood"], tile=1.0)
box(cinema, "nocol_noshadow_cinema_stand_glow", (16.92, 0.5, -8.8), (0.01, 0.16, 3.4), M["vend_a"])
put(cinema, "CashRegister_01", 16.2, 0.94, -9.8, yaw=90.0, cap=3000)
put(cinema, "wicker_basket_01", 16.2, 0.94, -8.6, cap=2000)
put(cinema, "wine_bottles_01", 16.2, 0.94, -7.7, yaw=20.0, cap=2500)
box(cinema, "cinema_projector_stand", (18.0, 1.3, 0.0), (0.8, 1.0, 0.8), M["dark"], bevel=0.02)
put(cinema, "filmstrip_projector_8mm", 18.0, 1.8, 0.0, yaw=90.0, cap=5000)
for z in (-6.2, 6.2):
    box(cinema, f"cinema_speaker_{z}", (35.6, 1.5, z + (z > 0) * 2.2 - (z < 0) * 2.2), (0.9, 3.0, 1.1), M["dark"], bevel=0.04)
for z in (CZ0 + 0.35, CZ1 - 0.35):
    for i in range(7):
        box(cinema, uid("nocol_cinema_curtain"), (CX1 - 0.9 - i * 0.14, CHT * 0.5, z - (i * 0.14 if z > 0 else -i * 0.14)), (0.13, CHT - 0.3, 0.13), M["paint_red"])
for i, x in enumerate((19.0, 23.5, 28.0, 32.5)):
    for z, yaw in ((CZ0 + 0.2, 0.0), (CZ1 - 0.2, 180.0)):
        box(cinema, uid("cinema_poster"), (x, 2.5, z), (1.3, 1.9, 0.06), M["dark"], bevel=0.008)
        nz = 1 if yaw == 0.0 else -1
        box(cinema, uid("nocol_noshadow_cinema_poster"), (x, 2.5, z + nz * 0.035), (1.14, 1.72, 0.005), (M["poster_a"], M["poster_b"], M["poster_c"], M["poster_d"])[i], yaw=0.0)
for tier, x in ((0, 21.9), (1, 17.4)):
    for k, z in enumerate((-2.6, 2.6)):
        put(cinema, "side_table_01", x + 2.0, (0.4, 0.8)[tier], z, cap=1500, big=True)
        put(cinema, "brass_goblets", x + 2.0, (0.4, 0.8)[tier] + 0.55, z, cap=1200)
put(cinema, "metal_trash_can", 16.0, 0.8, 8.8, cap=1500, big=True)

# --- observatory: instruments and a star table ------------------------------------------------------------------------------
put(obs, "vintage_spacecraft_instrument", OBC[0] + 3.2, 0.0, OBC[2] + 3.2, yaw=225.0, cap=6000, big=True)
counter(obs, OBC[0] - 3.6, 0.0, OBC[2] - 3.4, 2.2, 1.1, h=0.92, yaw=45.0, body="rib")
put(obs, "binoculars", OBC[0] - 3.9, 0.92, OBC[2] - 3.1, yaw=40.0, cap=2500)
put(obs, "seadogs_compass", OBC[0] - 3.2, 0.92, OBC[2] - 3.7, cap=2000)
put(obs, "decorative_book_set_01", OBC[0] - 4.1, 0.92, OBC[2] - 3.8, yaw=45.0, cap=1500)
put(obs, "vintage_microscope", OBC[0] - 2.9, 0.92, OBC[2] - 3.0, yaw=225.0, cap=3000)
put(obs, "standing_chalkboard_01", OBC[0] + 4.3, 0.0, OBC[2] - 3.6, yaw=-45.0, cap=2000, big=True)
for i, (a, rock) in enumerate(((60, "moon_rock_01"), (120, "moon_rock_03"), (300, "moon_rock_06"), (240, "moon_rock_05"))):
    ar = math.radians(a)
    x, z = OBC[0] + math.cos(ar) * 8.6, OBC[2] - math.sin(ar) * 8.6
    box(obs, f"obs_plinth_{i}", (x, 0.45, z), (0.8, 0.9, 0.8), M["rib"], bevel=0.02, yaw=a)
    box(obs, f"nocol_noshadow_obs_plinth_glow_{i}", (x, 0.905, z), (0.72, 0.008, 0.72), M["accent"], yaw=a)
    put(obs, rock, x, 0.92, z, yaw=a, scale=0.12, cap=4000)

# --- hangar: a working bay ---------------------------------------------------------------------------------------------------
for x, z in ((-37.5, -3.4), (-28.5, -3.4), (-37.5, 3.4), (-28.5, 3.4)):
    for k in range(2):
        box(hangar, uid("gantry_post"), (x, 2.8, z + (k - 0.5) * 2.4), (0.14, 5.6, 0.14), M["stripe"], bevel=0.01)
    box(hangar, uid("gantry_deck"), (x, 4.55, z), (0.9, 0.08, 2.8), M["rib"])
    box(hangar, uid("gantry_top"), (x, 5.6, z), (0.14, 0.14, 2.8), M["stripe"], bevel=0.01)
box(hangar, "gantry_beam_n", (-33.0, 5.6, -3.4), (9.3, 0.18, 0.18), M["stripe"], bevel=0.01)
box(hangar, "gantry_beam_s", (-33.0, 5.6, 3.4), (9.3, 0.18, 0.18), M["stripe"], bevel=0.01)
for side, z in (("n", -16.7), ("s", 16.7)):
    for i, x in enumerate((-46.0, -42.5)):
        container(hangar, x, 0.0, z, 0.0, ("paint_red", "paint_blue")[i], f"OP-{410 + i}", size=(3.2, 2.6, 2.4))
counter(hangar, -24.0, 0.0, -17.0, 6.0, 1.0, h=0.9, top="steel", body="rib")
put(hangar, "bench_vice_01", -26.1, 0.9, -17.0, yaw=180.0, cap=3000)
put(hangar, "metal_toolbox", -24.9, 0.9, -17.0, cap=2000)
put(hangar, "retro_multimeter", -23.8, 0.9, -17.0, yaw=20.0, cap=2000)
put(hangar, "pipe_wrench", -23.0, 0.9, -16.8, yaw=70.0, cap=1200)
put(hangar, "ratchet_wrench", -22.4, 0.9, -17.1, yaw=30.0, cap=1200)
put(hangar, "spray_paint_bottles", -21.7, 0.9, -17.1, cap=1500)
put(hangar, "drill_press_01", -19.6, 0.0, -17.0, yaw=180.0, cap=5000, solid=True)
put(hangar, "portable_welding_cart", -28.8, 0.0, -16.5, yaw=20.0, cap=5000, solid=True)
put(hangar, "ladder_sectioned_01", -31.4, 0.0, -17.45, yaw=180.0, cap=2500, big=True)
put(hangar, "propane_tank", -34.2, 0.0, -17.0, cap=2000, big=True)
put(hangar, "propane_tank", -35.1, 0.0, -17.3, cap=2000, big=True)
put(hangar, "old_military_compressor", -38.0, 0.0, -16.5, yaw=15.0, cap=6000, solid=True)
for i, (x, z) in enumerate(((-19.2, -9.5), (-18.6, -8.5), (-18.8, -7.4))):
    put(hangar, "metal_jerrycan" if i != 1 else "metal_jerrycan_green", x, 0.0, z, yaw=i * 41.0, cap=1500, big=True)
for i, z in enumerate((-5.5, -4.9)):
    put(hangar, "old_tyre", -17.3, 0.0 + i * 0.28, 8.2, yaw=i * 30.0, cap=2500, big=True)
put(hangar, "hand_truck", -24.5, 0.0, 12.5, yaw=80.0, cap=2500, big=True)
crates(hangar, -44.0, 0.0, 12.0, [("old_military_crate", 0.0, 0.0, 0.0, 0.0), ("old_military_crate", 1.25, 0.0, 0.1, 6.0), ("wooden_military_crate", 0.6, 0.62, 0.05, -5.0)])
crates(hangar, -44.5, 0.0, -11.0, [("wooden_crate_02", 0.0, 0.0, 0.0, 10.0), ("wooden_crate_02", 1.2, 0.0, 0.2, -12.0), ("wooden_crate_01", 0.5, 0.95, 0.1, 25.0)])
put(hangar, "portable_searchlight", -20.5, 0.0, -2.8, yaw=120.0, cap=4000, big=True)
put(hangar, "portable_searchlight", -20.5, 0.0, 2.8, yaw=60.0, cap=4000, big=True)
for k, (x, z) in enumerate(((-27.2, -1.9), (-27.2, 1.9), (-38.8, -1.9), (-38.8, 1.9))):
    box(hangar, uid("wheel_chock"), (x, 0.09, z), (0.3, 0.18, 0.2), M["stripe"], bevel=0.015)
conduit_x(hangar, "hangar", HX0, HX1, 10.8, HZ0 + 0.65, 0.5, "hull")
conduit_x(hangar, "hangar", HX0, HX1, 10.0, HZ0 + 0.55, 0.26, "paint_red")
conduit_x(hangar, "hangar", HX0, HX1, 10.8, HZ1 - 0.65, 0.5, "hull")

# --- zero-G lab: benches fixed to the walls, for experiments that float ------------------------------------------------------
for i, a in enumerate((205, 245, 285, 325, 25, 65)):
    ar = math.radians(a)
    x, z = LC[0] + math.cos(ar) * 7.9, LC[2] - math.sin(ar) * 7.9
    counter(lab, x, 0.0, z, 2.6, 0.9, h=0.92, yaw=a + 90, top="steel", body="paint_white")
    tops = (("chemistry_set", "bunsen_burner"), ("industrial_microscope", "circuit_board"), ("retro_multimeter", "vintage_microscope"), ("magnifying_glass_01", "lightbulb_01"), ("medical_box", "all_purpose_cleaner"), ("vintage_radio_transceiver", "clipboard"))[i]
    for k, asset in enumerate(tops):
        t = -0.6 + k * 1.2
        put(lab, asset, x - math.sin(ar) * t, 0.92, z - math.cos(ar) * t, yaw=a + 90, cap=3000)
for i, a in enumerate((165, 345)):
    ar = math.radians(a)
    equipment_rack(lab, LC[0] + math.cos(ar) * 8.3, 0.0, LC[2] - math.sin(ar) * 8.3, a - 90.0, "screen_blue")
put(lab, "standing_chalkboard_01", LC[0] + 1.0, 0.0, LC[2] - 5.0, yaw=0.0, cap=2000, big=True)
cylinder(lab, "lab_rig_base", (LC[0], 0.25, LC[2]), 1.4, 0.5, M["rib"], segments=48)
ring_wall(lab, "nocol_lab_rig_ring", (LC[0], 0, LC[2]), 2.3, 6.6, 6.75, 0.14, M["hull"], segments=64)
for k in range(3):
    ar = math.radians(k * 120 + 40)
    box(lab, f"nocol_lab_rig_arm_{k}", (LC[0] + math.cos(ar) * 2.35, 3.4, LC[2] - math.sin(ar) * 2.35), (0.08, 6.5, 0.08), M["rib"], yaw=k * 120)
ring_wall(lab, "nocol_noshadow_lab_rig_glow", (LC[0], 0, LC[2]), 2.28, 6.5, 6.56, 0.03, M["accent"], segments=64)

# --- the atrium: the middle of the station, so the main deck is somewhere to be --------------------------------------------------
for a in (130, 160, 195, 305, 335):
    x, z = polar(9.4, a)
    bench_seat(atrium, "atrium", x, z, 270.0 - a, seats=3)
for a in (112, 178, 320):
    x, z = polar(11.8, a)
    planter(atrium, x, 0.0, z, 1.3, 1.3, "pachira_aquatica_01", h=0.5, scale=1.1)
for a in (112, 318):
    x, z = polar(11.8, a)
    planter(atrium, x, CREW_Y, z, 1.1, 1.1, "potted_plant_01", h=0.4, scale=1.3)
# A coffee bar against the wall on the main deck, with stools.
x, z = polar(11.2, 145)
counter(atrium, x, 0.0, z, 3.6, 0.8, yaw=145 + 90, top="wood")
x2, z2 = polar(12.3, 145)
box(atrium, "atrium_bar_back", (x2, 1.5, z2), (3.8, 3.0, 0.3), M["wood_wall"], tile=1.2, yaw=145 + 90)
box(atrium, "nocol_noshadow_atrium_bar_glow", (polar(12.1, 145)[0], 2.6, polar(12.1, 145)[1]), (3.2, 0.05, 0.03), M["warm"], yaw=145 + 90)
put(atrium, "vintage_electric_kettle", polar(11.3, 138)[0], 1.05, polar(11.3, 138)[1], yaw=30.0, cap=2500)
put(atrium, "plastic_thermos", polar(11.1, 148)[0], 1.05, polar(11.1, 148)[1], cap=1500)
for i, a in enumerate((133, 141, 149, 157)):
    x, z = polar(10.1, a)
    put(atrium, "bar_chair_round_01", x, 0.0, z, yaw=a + 90.0, cap=2500, big=True)
for a, tag in ((48, "a"), (70, "b"), (290, "c")):
    x, z = polar(12.35, a)
    vending(atrium, x, 0.0, z, 270.0 - a, "vend_a" if tag != "b" else "vend_b")
# Engineering's balcony: gear waiting to go somewhere.
crates(atrium, polar(11.0, 200)[0], ENG_Y, polar(11.0, 200)[1], [("plastic_crate_02", 0.0, 0.0, 0.0, 0.0), ("plastic_crate_03", 0.7, 0.0, 0.1, 11.0), ("plastic_crate_02", 0.3, 0.32, 0.05, 8.0)])
put(atrium, "tool_cart", polar(11.3, 140)[0], ENG_Y, polar(11.3, 140)[1], yaw=40.0, cap=4000, big=True)
put(atrium, "hand_truck", polar(11.5, 320)[0], ENG_Y, polar(11.5, 320)[1], yaw=120.0, cap=2500, big=True)
equipment_rack(atrium, polar(12.4, 45)[0], ENG_Y, polar(12.4, 45)[1], 225.0)
equipment_rack(atrium, polar(12.4, 330)[0], ENG_Y, polar(12.4, 330)[1], 300.0)
equipment_rack(atrium, polar(12.4, 135)[0], ENG_Y, polar(12.4, 135)[1], 135.0)
# Crew balcony: a few armchairs and books, looking at the light.
for a in (20, 45, 315, 225):
    x, z = polar(9.3, a)
    put(atrium, "ArmChair_01", x, CREW_Y, z, yaw=a - 90.0, cap=4000, big=True)
    add_seat(uid("crew_balcony"), (x, CREW_Y + 1.12, z), 270.0 - a, (x, CREW_Y + 0.5, z))
rug(atrium, polar(9.9, 32)[0], CREW_Y, polar(9.9, 32)[1], 3.0, 2.2, "rug", yaw=32.0)
put(atrium, "wooden_bookshelf_worn", polar(12.4, 345)[0], CREW_Y, polar(12.4, 345)[1], yaw=255.0, cap=6000, solid=True)

# --- spine: a street, not a corridor. Something every twelve metres ----------------------------------------------------------
Z = SPINE_Z
# A service run along the south wall, cable tray above it, and a painted line down each side.
conduit_x(spine, "spine", SPINE_X0, SPINE_X1, SPINE_H - 0.9, SPINE_S - 0.55, 0.5, "hull")
conduit_x(spine, "spine", SPINE_X0, SPINE_X1, SPINE_H - 1.5, SPINE_S - 0.42, 0.18, "paint_red")
conduit_x(spine, "spine", SPINE_X0, SPINE_X1, SPINE_H - 1.8, SPINE_S - 0.42, 0.12, "paint_blue")
box(spine, "nocol_noshadow_spine_line_n", ((SPINE_X0 + SPINE_X1) * 0.5, 0.006, Z - 3.6), (SPINE_X1 - SPINE_X0, 0.012, 0.1), M["stripe"])
box(spine, "nocol_noshadow_spine_line_s", ((SPINE_X0 + SPINE_X1) * 0.5, 0.006, Z + 3.6), (SPINE_X1 - SPINE_X0, 0.012, 0.1), M["stripe"])
# Benches under the north windows, looking out at the ring.
for i, x in enumerate(range(44, 140, 8)):
    if abs(x - QUARTERS_X) < 5 or abs(x - CARGO_X) < 7:
        continue
    bench_seat(spine, "spine_window", float(x), SPINE_N + 1.0, 0.0, seats=3)
# Islands down the middle, leaving a clear lane on each side.
planter(spine, 44.0, 0.0, Z, 2.4, 2.4, "pachira_aquatica_01", h=0.6, scale=1.5)
# 56: a noodle stand.
box(spine, "stall_a_body", (56.0, 0.55, Z), (3.2, 1.1, 1.3), M["paint_red"], bevel=0.02)
box(spine, "stall_a_top", (56.0, 1.12, Z), (3.4, 0.05, 1.5), M["wood"], tile=1.0)
for s in (-1.5, 1.5):
    box(spine, uid("stall_a_post"), (56.0 + s, 1.75, Z - 0.6), (0.07, 1.3, 0.07), M["rib"])
box(spine, "stall_a_roof", (56.0, 2.46, Z), (3.8, 0.1, 2.3), M["paint_red"], bevel=0.02)
overhead(spine, "stall_a", "NOODLES", 56.0, 2.9, Z + 0.4, 0.0, 0.26)
put(spine, "brass_pot_01", 55.2, 1.14, Z - 0.2, cap=2000)
put(spine, "brass_pot_02", 56.0, 1.14, Z - 0.25, cap=2000)
put(spine, "wooden_bowl_01", 56.8, 1.14, Z + 0.2, cap=1500)
put(spine, "wooden_bowl_02", 57.1, 1.14, Z - 0.1, cap=1500)
for s in (-1.1, 0.0, 1.1):
    put(spine, "metal_stool_02", 56.0 + s, 0.0, Z + 1.2, yaw=180.0, cap=1500, big=True)
# 72: planted seats, by the quarters' door.
planter(spine, 72.0, 0.0, Z, 3.6, 1.4, "shrub_01", count=3, h=0.55, scale=0.45)
bench_seat(spine, "spine_mid", 72.0, Z - 1.05, 0.0)
bench_seat(spine, "spine_mid", 72.0, Z + 1.05, 180.0)
# 84: vending.
for i, (s, m) in enumerate(((-1.1, "vend_a"), (0.0, "vend_b"), (1.1, "vend_a"))):
    vending(spine, 84.0 + s, 0.0, Z, 0.0, m)
put(spine, "metal_trash_can", 86.2, 0.0, Z + 0.1, cap=1500, big=True)
put(spine, "korean_public_payphone_01", 82.2, 0.0, Z - 0.1, yaw=0.0, cap=4000, big=True)
# 96: the docks' departure board and a coffee cart.
box(spine, "spine_board_pole", (96.0, 2.2, Z), (0.2, 4.4, 0.2), M["rib"])
box(spine, "spine_board", (96.0, 4.1, Z), (3.6, 1.4, 0.2), M["dark"], bevel=0.02)
for s, nz, yaw in ((1, 1, 0.0), (-1, -1, 180.0)):
    for k in range(4):
        box(spine, uid("nocol_noshadow_spine_board_row"), (96.0, 4.45 - k * 0.24, Z + nz * 0.11), (3.2, 0.13, 0.005), M["screen_amber"] if k % 2 else M["screen_green"], yaw=yaw)
put(spine, "CoffeeCart_01", 97.9, 0.0, Z - 0.3, yaw=90.0, cap=9000, solid=True)
# 108: parts stall.
box(spine, "stall_b_body", (108.0, 0.55, Z), (3.2, 1.1, 1.3), M["paint_blue"], bevel=0.02)
box(spine, "stall_b_top", (108.0, 1.12, Z), (3.4, 0.05, 1.5), M["steel"])
for s in (-1.5, 1.5):
    box(spine, uid("stall_b_post"), (108.0 + s, 1.75, Z - 0.6), (0.07, 1.3, 0.07), M["rib"])
box(spine, "stall_b_roof", (108.0, 2.46, Z), (3.8, 0.1, 2.3), M["paint_blue"], bevel=0.02)
overhead(spine, "stall_b", "PARTS", 108.0, 2.9, Z + 0.4, 0.0, 0.26)
put(spine, "metal_toolbox", 107.2, 1.14, Z, yaw=20.0, cap=2000)
put(spine, "circuit_board", 108.0, 1.14, Z + 0.1, cap=1500)
put(spine, "vintage_radio_transceiver", 108.8, 1.14, Z - 0.1, yaw=-20.0, cap=3000)
put(spine, "lightbulb_led", 109.3, 1.14, Z + 0.25, cap=800)
# 120: more green.
planter(spine, 120.0, 0.0, Z, 2.4, 2.4, "pachira_aquatica_01", h=0.6, scale=1.5)
# 136: freight on its way to cargo.
crates(spine, 136.0, 0.0, Z - 0.3, [("wooden_crate_02", 0.0, 0.0, 0.0, 8.0), ("wooden_crate_02", 1.25, 0.0, 0.1, -6.0), ("wooden_crate_01", 0.6, 0.95, 0.05, 20.0), ("old_military_crate", -1.3, 0.0, 0.1, 80.0)])
put(spine, "hand_truck", 138.4, 0.0, Z + 0.5, yaw=70.0, cap=2500, big=True)
# District signs over the lanes, readable from either way.
for x, text in ((QUARTERS_X, "QUARTERS"), (DOCKS_X, "DOCKS"), (CARGO_X, "CARGO"), (SPINE_X0 + 3.0, "ATRIUM")):
    side = Z if text == "ATRIUM" else (Z - 3.1 if text in ("QUARTERS", "CARGO") else Z + 3.1)
    for yaw, off in ((90.0, 0.06), (-90.0, -0.06)):
        overhead(spine, uid("district"), text, x - 7.0 + off if text != "ATRIUM" else x + 2.0 + off, SPINE_H - 0.95, side, yaw, 0.3)
for i, x in enumerate(range(50, 145, 18)):
    put(spine, "security_camera_02", float(x) + 3.0, SPINE_H - 0.55, SPINE_S - 0.3, yaw=180.0, cap=1500)
    put(spine, "korean_fire_extinguisher_01", float(x) + 6.0, 0.0, SPINE_S - 0.34, yaw=180.0, cap=1500)
put(spine, "WetFloorSign_01", 90.0, 0.0, Z + 3.7, yaw=30.0, cap=1500)

# --- quarters: people live here. No two cabins are the same ------------------------------------------------------------------
for i in range(6):
    z = QZ1 - 3.0 - i * 6.2
    rug(quarters, QUARTERS_X, 0.0, z, 2.2, 3.8, "rug" if i % 2 else "rug_blue")
    put(quarters, ("hanging_picture_frame_01", "hanging_picture_frame_03", "fancy_picture_frame_02")[i % 3], QX0 + 0.04, 1.75, z + 1.4, yaw=90.0, cap=800)
    put(quarters, ("hanging_picture_frame_02", "fancy_picture_frame_01", "hanging_picture_frame_01")[i % 3], QX1 - 0.04, 1.75, z - 1.4, yaw=-90.0, cap=800)
put(quarters, "painted_wooden_bench", QX0 + 0.5, 0.0, QZ1 - 8.6, yaw=90.0, cap=3000, big=True)
put(quarters, "rubber_boots", QX0 + 0.42, 0.0, QZ1 - 6.8, yaw=70.0, cap=2000)
put(quarters, "vintage_suitcase", QX1 - 0.45, 0.0, QZ1 - 7.6, yaw=-80.0, cap=2500, big=True)
put(quarters, "metal_trash_can", QX1 - 0.4, 0.0, QZ1 - 3.8, cap=1500, big=True)
put(quarters, "side_table_01", QX1 - 0.42, 0.0, QZ1 - 20.2, cap=1500, big=True)
put(quarters, "antique_ceramic_vase_01", QX1 - 0.42, 0.55, QZ1 - 20.2, cap=2000)
put(quarters, "wicker_basket_02", QX0 + 0.42, 0.0, QZ1 - 27.5, cap=2000)

CABIN_FLAVOUR = [
    # Each: a wardrobe, what stands on the desk, what stands by the bed, and something of their own.
    ("painted_wooden_cabinet", ("classic_laptop", "binder_notebook"), "alarm_clock_01", ("Ukulele_01", 0.0, 0.8)),
    ("modern_wooden_cabinet", ("vintage_microscope", "decorative_book_set_01"), "vintage_telephone_wall_clock", ("vintage_suitcase", 0.0, 0.0)),
    ("painted_wooden_cabinet_02", ("cassette_player", "tea_set_01"), "alarm_clock_01", ("standing_picture_frame_01", 0.0, 0.0)),
    ("vintage_cabinet_01", ("gaming_console", "gamepad"), "antique_ceramic_vase_01", ("old_tyre", 0.0, 0.0)),
    ("painted_wooden_cabinet", ("chess_set", "vintage_stapler"), "lantern_chandelier_01", ("wooden_stool_01", 0.0, 0.0)),
    ("modern_wooden_cabinet", ("Television_01", "binoculars"), "alarm_clock_01", ("wicker_basket_01", 0.0, 0.0)),
]
flavour = 0
for row in range(3):
    z1 = QZ1 - 1.5 - row * CABIN_D
    z0 = z1 - CABIN_D + 0.6
    for side in ("w", "e"):
        x0, x1 = (QX0 - 0.3 - CABIN_W, QX0 - 0.3) if side == "w" else (QX1 + 0.3, QX1 + 0.3 + CABIN_W)
        hall = x1 if side == "w" else x0          # the wall with the door
        far = x0 if side == "w" else x1           # the window
        inward = 1 if side == "w" else -1         # from the window into the room
        wardrobe, desk_items, by_bed, own = CABIN_FLAVOUR[flavour]
        flavour += 1
        mid = (x0 + x1) * 0.5
        bedx = far + inward * 1.6
        out = -inward                             # from the room towards the window
        # The wardrobe stands against the door's wall, north of the door.
        put(quarters, wardrobe, hall + (0.42 if side == "e" else -0.42), 0.0, z0 + 1.3, yaw=-90.0 if side == "w" else 90.0, cap=3500, solid=True)
        put(quarters, "painted_wooden_nightstand", bedx + inward * 1.35, 0.0, z0 + 0.5, cap=2000, big=True)
        put(quarters, by_bed if by_bed != "lantern_chandelier_01" else "wooden_candlestick", bedx + inward * 1.35, 0.55, z0 + 0.5, yaw=inward * 20.0, cap=2000)
        rug(quarters, mid + inward * 0.6, 0.0, (z0 + z1) * 0.5 + 0.2, 3.0, 2.2, "rug" if flavour % 2 else "rug_blue")
        for k, asset in enumerate(desk_items):
            put(quarters, asset, mid + (k - 0.5) * 1.4, 0.765, z1 - 0.48, yaw=180.0, cap=3500)
        asset, _, dy = own
        put(quarters, asset, hall + (0.5 if side == "e" else -0.5), dy, z1 - 1.5, yaw=-90.0 if side == "w" else 90.0, cap=2500, big=asset != "Ukulele_01")
        put(quarters, ("hanging_picture_frame_02", "hanging_picture_frame_03")[flavour % 2], bedx, 1.9, z0 + 0.03, cap=800)

# The player's own room.
rug(quarters, QUARTERS_X - 5.0, 0.0, MZ0 + 3.8, 6.8, 5.0, "rug")
rug(quarters, MX1 - 3.0, 0.0, MZ1 - 5.4, 4.0, 2.4, "rug_blue")
put(quarters, "chess_set", QUARTERS_X - 5.0, 0.44, MZ0 + 3.0, yaw=15.0, cap=9000)
put(quarters, "throw_pillows_01", QUARTERS_X - 5.0, 0.42, MZ0 + 5.0, cap=3000)
put(quarters, "wooden_bookshelf_worn", MX1 - 0.42, 0.0, MZ0 + 8.5, yaw=-90.0, cap=6000, solid=True)
put(quarters, "book_encyclopedia_set_01", MX1 - 0.5, 0.0, MZ0 + 6.2, yaw=-90.0, cap=2500)
put(quarters, "vintage_grandfather_clock_01", MX1 - 0.4, 0.0, MZ0 + 10.8, yaw=-90.0, cap=5000, solid=True)
put(quarters, "Ukulele_01", MX1 - 0.32, 0.9, MZ0 + 6.2, yaw=-90.0, cap=2000)
put(quarters, "painted_wooden_nightstand", MX1 - 0.65, 0.0, MZ1 - 1.2, cap=2000, big=True)
put(quarters, "vintage_telephone_wall_clock", MX1 - 0.65, 0.55, MZ1 - 1.2, yaw=-90.0, cap=2500)
put(quarters, "fancy_picture_frame_01", MX1 - 3.0, 2.6, MZ1 - 0.18, yaw=180.0, cap=800)
put(quarters, "vintage_day_bed", QUARTERS_X + 8.0, 0.0, MZ0 + 1.5, yaw=0.0, cap=6000, solid=True)
put(quarters, "side_table_tall_01", QUARTERS_X + 5.2, 0.0, MZ0 + 2.0, cap=2000, big=True)
put(quarters, "binoculars", QUARTERS_X + 5.2, 0.72, MZ0 + 2.0, yaw=60.0, cap=2500)
put(quarters, "binder_notebook", QUARTERS_X - 6.6, 0.765, MZ1 - 0.7, yaw=10.0, cap=1200)
put(quarters, "stationery_supplies", QUARTERS_X - 5.0, 0.765, MZ1 - 0.5, yaw=-20.0, cap=3000)
put(quarters, "pachira_aquatica_01", MX0 + 1.2, 0.0, MZ1 - 1.4, scale=1.0, cap=9000, big=True)
put(quarters, "gaming_console", QUARTERS_X - 1.0, 0.0, MZ0 + 6.2, yaw=90.0, cap=2500)

# --- docks: a terminal with people's things in it ---------------------------------------------------------------------------
# A check-in row across the hall, with a board above each desk.
for i, x in enumerate((DOCKS_X - 14.0, DOCKS_X - 7.0, DOCKS_X + 7.0, DOCKS_X + 14.0)):
    z = 4.0
    counter(docks, x, 0.0, z, 4.4, 0.9, top="wood", body="paint_white")
    box(docks, uid("docks_desk_pole"), (x, 1.9, z - 0.3), (0.12, 3.8, 0.12), M["rib"])
    box(docks, uid("docks_desk_board"), (x, 3.3, z - 0.3), (2.2, 0.8, 0.1), M["dark"], bevel=0.015)
    box(docks, uid("nocol_noshadow_docks_desk_face"), (x, 3.3, z - 0.24), (2.0, 0.62, 0.005), M["screen_blue"] if i % 2 else M["screen_amber"])
    put(docks, "classic_laptop", x - 1.1, 1.05, z, yaw=180.0, cap=2500)
    put(docks, "clipboard", x + 0.9, 1.05, z + 0.1, yaw=170.0, cap=1200)
    put(docks, "metal_stool_01", x - 1.1, 0.0, z - 1.0, cap=1500, big=True)
# Queue posts in front of the desks.
for i, x in enumerate((DOCKS_X - 14.0, DOCKS_X + 14.0)):
    for k in range(4):
        for j in range(2):
            cylinder(docks, uid("nocol_docks_queue_post"), (x - 2.0 + j * 4.0, 0.48, 6.6 + k * 1.3), 0.03, 0.96, M["steel"], segments=12)
            cylinder(docks, uid("nocol_docks_queue_foot"), (x - 2.0 + j * 4.0, 0.012, 6.6 + k * 1.3), 0.14, 0.024, M["steel"], segments=16)
        if k < 3:
            for j in range(2):
                box(docks, uid("nocol_noshadow_docks_queue_tape"), (x - 2.0 + j * 4.0, 0.92, 7.25 + k * 1.3), (0.012, 0.05, 1.3), M["paint_blue"])
# Luggage, waiting by the seats.
for i, (x, z, yaw) in enumerate(((DOCKS_X - 15.6, 13.2, 30.0), (DOCKS_X - 9.0, 13.1, -20.0), (DOCKS_X + 10.0, 19.2, 70.0), (DOCKS_X + 15.0, 20.9, 15.0), (DOCKS_X - 13.0, 20.9, 110.0))):
    put(docks, "vintage_suitcase", x, 0.0, z, yaw=yaw, cap=2500, big=True)
put(docks, "hand_truck", DOCKS_X + 5.8, 0.0, 12.0, yaw=200.0, cap=2500, big=True)
put(docks, "vintage_suitcase", DOCKS_X + 5.8, 0.15, 12.25, yaw=200.0, cap=2500, big=True)
put(docks, "life_jacket", DX0 + 0.5, 1.8, 24.0, yaw=90.0, cap=2500)
put(docks, "lifebuoy", DX0 + 0.18, 2.2, 27.0, yaw=90.0, cap=2000)
put(docks, "lifebuoy", DX1 - 0.18, 2.2, 27.0, yaw=-90.0, cap=2000)
put(docks, "korean_public_payphone_01", DX0 + 0.5, 0.0, 20.0, yaw=90.0, cap=4000, big=True)
put(docks, "korean_public_payphone_01", DX0 + 0.5, 0.0, 21.2, yaw=90.0, cap=4000, big=True)
vending(docks, DX1 - 0.7, 0.0, 20.0, -90.0, "vend_a")
vending(docks, DX1 - 0.7, 0.0, 21.2, -90.0, "vend_b")
# A café under the balcony.
counter(docks, DOCKS_X - 15.0, 0.0, DZ0 + 3.0, 7.0, 1.0, top="wood", body="wood_wall")
for i in range(5):
    put(docks, "bar_chair_round_01", DOCKS_X - 18.0 + i * 1.5, 0.0, DZ0 + 4.1, yaw=165.0 + i * 10.0, cap=2500, big=True)
put(docks, "vintage_electric_kettle", DOCKS_X - 17.2, 1.05, DZ0 + 3.0, cap=2500)
put(docks, "plastic_thermos", DOCKS_X - 16.2, 1.05, DZ0 + 3.1, cap=1500)
put(docks, "carrot_cake", DOCKS_X - 14.8, 1.05, DZ0 + 3.0, cap=2500)
put(docks, "strawberry_chocolate_cake", DOCKS_X - 13.6, 1.05, DZ0 + 3.0, cap=2500)
put(docks, "croissant", DOCKS_X - 12.6, 1.05, DZ0 + 3.1, cap=1500)
overhead(docks, "docks_cafe", "GALLEY", DOCKS_X - 15.0, 3.6, DZ0 + 3.8, 0.0, 0.3)
# Freight stacked by each berth, and containers along the walls.
for i, (x, z, yaw, mat, label) in enumerate(((DX0 + 4.0, 31.0, 90.0, "paint_red", "OP-112"), (DX0 + 4.0, 37.0, 90.0, "paint_blue", "OP-207"), (DX1 - 4.0, 31.0, 90.0, "paint_green", "OP-318"), (DX1 - 4.0, 37.0, 90.0, "paint_red", "OP-096"))):
    container(docks, x, 0.0, z, yaw, mat, label)
container(docks, DX0 + 4.0, 2.62, 34.0, 90.0, "paint_green", "OP-441")
container(docks, DX1 - 4.0, 2.62, 34.0, 90.0, "paint_blue", "OP-523")
crates(docks, DOCKS_X - 19.0, 0.0, 26.0, [("wooden_crate_02", 0.0, 0.0, 0.0, 5.0), ("wooden_crate_02", 1.25, 0.0, 0.1, -8.0), ("wooden_crate_01", 0.6, 0.95, 0.0, 15.0)])
crates(docks, DOCKS_X + 18.0, 0.0, 25.0, [("plastic_crate_03", 0.0, 0.0, 0.0, 0.0), ("plastic_crate_02", 0.7, 0.0, 0.1, 9.0), ("plastic_crate_03", 0.3, 0.32, 0.05, -7.0)])
# The balcony has tables, and something to look at the ships from.
for i, x in enumerate((DOCKS_X - 16.0, DOCKS_X - 8.5, DOCKS_X + 8.5, DOCKS_X + 16.0)):
    put(docks, "round_wooden_table_01", x, BY, DZ0 + 4.0, cap=2500, big=True)
    put(docks, "dining_chair_02", x - 0.9, BY, DZ0 + 4.0, yaw=90.0, cap=2500, big=True)
    put(docks, "dining_chair_02", x + 0.9, BY, DZ0 + 4.0, yaw=-90.0, cap=2500, big=True)
    planter(docks, x + 3.4, BY, DZ0 + 1.0, 1.0, 1.0, "potted_plant_04", h=0.4, scale=1.2)
for i, x in enumerate((DOCKS_X - 10.0, DOCKS_X + 10.0)):
    bench_seat(docks, "docks_view", x, 28.0, 180.0)
put(docks, "portable_searchlight", DOCKS_X - 7.0, 0.0, 36.5, yaw=200.0, cap=4000, big=True)
put(docks, "portable_searchlight", DOCKS_X + 7.0, 0.0, 36.5, yaw=160.0, cap=4000, big=True)
for s in (-1, 1):
    box(docks, uid("docks_gate_arch_l"), (DOCKS_X + s * 12.0 - 1.9, 2.0, 38.4), (0.3, 4.0, 0.3), M["rib"], bevel=0.02)
    box(docks, uid("docks_gate_arch_r"), (DOCKS_X + s * 12.0 + 1.9, 2.0, 38.4), (0.3, 4.0, 0.3), M["rib"], bevel=0.02)
    box(docks, uid("docks_gate_arch_top"), (DOCKS_X + s * 12.0, 4.1, 38.4), (4.1, 0.4, 0.3), M["rib"], bevel=0.02)
    box(docks, uid("nocol_noshadow_docks_gate_lit"), (DOCKS_X + s * 12.0, 3.86, 38.25), (3.6, 0.04, 0.01), M["amber"])

# --- cargo: a working warehouse -------------------------------------------------------------------------------------------
# The foreman's desk by the door.
put(cargo, "metal_office_desk", GX0 + 15.0 - 11.0, 0.0, GZ1 - 4.5, yaw=90.0, cap=3500, solid=True)
put(cargo, "classic_laptop", GX0 + 3.9, 0.78, GZ1 - 4.5, yaw=90.0, cap=2500)
put(cargo, "clipboard", GX0 + 4.1, 0.78, GZ1 - 3.9, yaw=70.0, cap=1200)
put(cargo, "modified_thermos", GX0 + 3.8, 0.78, GZ1 - 5.2, cap=1500)
put(cargo, "plastic_monobloc_chair_01", GX0 + 2.8, 0.0, GZ1 - 4.5, yaw=90.0, cap=2500, big=True)
put(cargo, "metal_trash_can", GX0 + 2.6, 0.0, GZ1 - 6.4, cap=1500, big=True)
equipment_rack(cargo, GX0 + 0.5, 0.0, GZ1 - 2.2, 90.0, "screen_amber")
screen_housing(cargo, "cargo_manifest", (GX0 + 0.14, 2.4, GZ1 - 6.4), 90, 3.2, 1.8, M["dark"])
add_screen("cargo_manifest", (GX0 + 0.14, 2.4, GZ1 - 6.4), 90, 3.2, 1.8, "work")
# Freight in the middle aisle, and pallets at the rack ends.
AISLE = [(CARGO_X - 1.8, -40.5), (CARGO_X + 1.8, -46.0), (CARGO_X - 1.5, -52.0), (CARGO_X + 1.6, -58.0), (CARGO_X, -64.0)]
for i, (x, z) in enumerate(AISLE):
    box(cargo, uid("pallet"), (x, 0.07, z), (2.2, 0.14, 2.2), M["wood"], tile=1.0)
    crates(cargo, x - 0.6, 0.14, z - 0.2, ([("wooden_crate_02", 0.0, 0.0, 0.0, 6.0), ("wooden_crate_02", 1.2, 0.0, 0.1, -5.0), ("wooden_crate_01", 0.6, 0.95, 0.0, 15.0)], [("old_military_crate", 0.0, 0.0, 0.0, 0.0), ("old_military_crate", 1.25, 0.0, 0.05, 3.0), ("wooden_military_crate", 0.6, 0.62, 0.0, 0.0)], [("plastic_crate_02", 0.0, 0.0, 0.0, 0.0), ("plastic_crate_03", 0.7, 0.0, 0.0, 8.0), ("cardboard_box_01", 0.2, 0.32, 0.05, 15.0), ("cardboard_box_01", 0.8, 0.32, 0.1, -10.0)])[i % 3])
put(cargo, "hand_truck", CARGO_X + 3.8, 0.0, -41.0, yaw=30.0, cap=2500, big=True)
put(cargo, "hand_truck", CARGO_X - 3.6, 0.0, -56.0, yaw=210.0, cap=2500, big=True)
put(cargo, "industrial_storage_cart", CARGO_X - 3.8, 0.0, -44.5, yaw=90.0, cap=4000, big=True)
put(cargo, "ladder_sectioned_01", GX0 + 7.45 - 1.1, 0.0, GZ1 - 15.2, yaw=90.0, cap=2500, big=True)
for i, x in enumerate((GX1 - 3.0, GX1 - 2.1, GX1 - 1.2)):
    put(cargo, "barrel_03", x, 0.0, GZ1 - 3.0, yaw=i * 40.0, cap=2500, big=True)
put(cargo, "metal_jerrycan_green", GX1 - 1.6, 0.0, GZ1 - 4.1, yaw=30.0, cap=1500, big=True)
put(cargo, "propane_tank", GX1 - 0.8, 0.0, GZ1 - 5.0, cap=2000, big=True)
container(cargo, CARGO_X + 9.0, 0.0, GZ1 - 7.5, 0.0, "paint_blue", "OP-633")
container(cargo, CARGO_X + 9.0, 2.62, GZ1 - 7.5, 0.0, "paint_red", "OP-604")
for i, x in enumerate((CARGO_X - 3.4, CARGO_X + 3.4)):
    box(cargo, f"nocol_noshadow_cargo_lane_{i}", (x, 0.006, (GZ0 + GZ1) * 0.5), (0.14, 0.012, GZ1 - GZ0 - 2.0), M["stripe"])
for i, z in enumerate((GZ0 + 6.0, GZ0 + 18.0, GZ0 + 30.0)):
    put(cargo, "security_light", GX0 + 0.2, 8.0, z, yaw=90.0, cap=1500)
    put(cargo, "security_light", GX1 - 0.2, 8.0, z, yaw=-90.0, cap=1500)

# --- bridge: the people who fly this thing use it -----------------------------------------------------------------------------
y = BRIDGE_Y
for i, a in enumerate((68, 90, 112)):
    x, z = polar(10.1, a)
    put(bridge, "metal_stool_03", x, y, z, yaw=a, cap=1500, big=True)
put(bridge, "vintage_radio_transceiver", polar(11.2, 72)[0], y + 0.9, polar(11.2, 72)[1], yaw=162.0, cap=3000)
put(bridge, "seadogs_compass", polar(11.2, 90)[0], y + 0.9, polar(11.2, 90)[1], cap=2000)
put(bridge, "binoculars", polar(11.2, 108)[0], y + 0.9, polar(11.2, 108)[1], yaw=20.0, cap=2500)
put(bridge, "clipboard", polar(11.1, 62)[0], y + 0.9, polar(11.1, 62)[1], yaw=150.0, cap=1200)
counter(bridge, polar(10.8, 200)[0], y, polar(10.8, 200)[1], 3.0, 1.2, h=0.92, yaw=110.0, top="wood")
put(bridge, "decorative_book_set_01", polar(10.8, 205)[0], y + 0.92, polar(10.8, 205)[1], yaw=20.0, cap=1500)
put(bridge, "magnifying_glass_01", polar(10.8, 196)[0], y + 0.92, polar(10.8, 196)[1], cap=1500)
for a in (160, 20):
    x, z = polar(11.5, a)
    planter(bridge, x, y, z, 1.0, 1.0, "potted_plant_01", h=0.4, scale=1.5)
for a in (235, 305):
    x, z = polar(10.3, a)
    put(bridge, "ArmChair_01", x, y, z, yaw=a - 90.0, cap=4000, big=True)
    add_seat(uid("bridge_lounge"), (x, y + 1.12, z), 270.0 - a, (x, y + 0.5, z))
put(bridge, "vintage_spacecraft_instrument", polar(11.0, 340)[0], y, polar(11.0, 340)[1], yaw=250.0, cap=6000, big=True)
put(bridge, "marble_bust_01", polar(12.3, 180)[0], y + 1.05, polar(12.3, 180)[1], yaw=90.0, cap=4000)

# --- reactor: everything around the core is there to keep it running --------------------------------------------------------
y = REACTOR_Y
for i, (x, z, yaw) in enumerate(((RX0 + 0.6, ATR[1] - 12.0, 90.0), (RX0 + 0.6, ATR[1] - 6.0, 90.0), (RX0 + 0.6, ATR[1], 90.0), (RX0 + 0.6, ATR[1] + 6.0, 90.0), (RX1 - 0.6, ATR[1] - 12.0, -90.0), (RX1 - 0.6, ATR[1] - 6.0, -90.0), (RX1 - 0.6, ATR[1], -90.0), (RX1 - 0.6, ATR[1] + 6.0, -90.0))):
    equipment_rack(reactor, x, y, z, yaw, "screen_blue" if i % 3 else "screen_green")
for i, (a, asset) in enumerate(((45, "power_box_01"), (135, "utility_box_01"), (225, "power_box_01"), (315, "utility_box_02"))):
    x, z = polar(16.0, a)
    box(reactor, f"reactor_block_{i}", (x, y + 1.3, z), (3.2, 2.6, 2.2), M["hull"], bevel=0.08, yaw=a + 90)
    box(reactor, f"nocol_noshadow_reactor_block_glow_{i}", (x, y + 2.63, z), (2.8, 0.01, 1.8), M["core_dim"], yaw=a + 90)
# Consoles facing the core, and a place to stand guard.
counter(reactor, ATR[0] - 8.0, y, RZ0 + 4.5, 6.0, 1.0, h=0.95, top="steel")
counter(reactor, ATR[0] + 8.0, y, RZ0 + 4.5, 6.0, 1.0, h=0.95, top="steel")
for x in (ATR[0] - 10.0, ATR[0] - 6.0, ATR[0] + 6.0, ATR[0] + 10.0):
    box(reactor, uid("nocol_noshadow_reactor_console_face"), (x, y + 0.965, RZ0 + 4.5), (1.8, 0.008, 0.7), M["screen_blue"])
    put(reactor, "metal_stool_02", x, y, RZ0 + 5.6, yaw=180.0, cap=1500, big=True)
put(reactor, "retro_multimeter", ATR[0] - 11.0, y + 0.97, RZ0 + 4.2, yaw=180.0, cap=2000)
put(reactor, "clipboard", ATR[0] + 11.0, y + 0.97, RZ0 + 4.3, yaw=170.0, cap=1200)
for x, z in ((ATR[0] - 15.0, ATR[1] + 16.0), (ATR[0] + 15.0, ATR[1] + 16.0)):
    put(reactor, "portable_searchlight", x, y, z, yaw=180.0, cap=4000, big=True)
    crates(reactor, x + 1.5, y, z - 1.2, [("metal_jerrycan", 0.0, 0.0, 0.0, 0.0), ("metal_jerrycan_green", 0.5, 0.0, 0.1, 18.0), ("old_military_crate", 1.4, 0.0, 0.0, 5.0)])
put(reactor, "korean_fire_extinguisher_01", RX0 + 0.5, y, ATR[1] + 13.0, yaw=90.0, cap=1500)
put(reactor, "korean_fire_extinguisher_01", RX1 - 0.5, y, ATR[1] + 13.0, yaw=-90.0, cap=1500)
for i in range(4):
    a = i * 90 + 45
    x, z = polar(6.4, a)
    box(reactor, f"nocol_reactor_warn_{i}", (x, y + 1.1, z), (0.1, 2.2, 0.1), M["rib"])
    box(reactor, f"nocol_noshadow_reactor_warn_lit_{i}", (x, y + 2.26, z), (0.2, 0.12, 0.2), M["red"])

# --- machine hall: big things that turn -----------------------------------------------------------------------------------------
y = ENG_Y
x0, x1, z0, z1 = MACHINE
# Four generators in two rows, with a walkway down the middle.
for i, (x, z) in enumerate(((ATR[0] - 10.5, z0 + 8.0), (ATR[0] + 10.5, z0 + 8.0), (ATR[0] - 10.5, z0 + 19.0), (ATR[0] + 10.5, z0 + 19.0))):
    box(engineering, f"gen_bed_{i}", (x, y + 0.2, z), (5.6, 0.4, 3.6), M["rib"], bevel=0.04)
    box(engineering, f"gen_body_{i}", (x, y + 1.5, z), (4.6, 2.2, 2.6), M["hull"] if i % 2 else M["paint_blue"], bevel=0.25)
    box(engineering, f"gen_top_{i}", (x, y + 2.75, z), (3.2, 0.3, 1.5), M["rib"], bevel=0.05)
    box(engineering, f"nocol_noshadow_gen_glow_{i}", (x, y + 1.5, z + 1.31), (2.6, 0.3, 0.01), M["core_dim"])
    box(engineering, f"nocol_noshadow_gen_glow_b_{i}", (x, y + 1.5, z - 1.31), (2.6, 0.3, 0.01), M["core_dim"])
    box(engineering, f"nocol_gen_pipe_{i}", (x, y + 4.6, z), (0.5, 3.4, 0.5), M["hull"], bevel=0.06)
    box(engineering, f"nocol_gen_pipe_h_{i}", ((x + ATR[0]) * 0.5, y + 6.1, z), (abs(x - ATR[0]), 0.5, 0.5), M["hull"], bevel=0.06)
    equipment_rack(engineering, x + (3.6 if x < ATR[0] else -3.6), y, z, 90.0 if x < ATR[0] else -90.0, "screen_green")
box(engineering, "machine_main", (ATR[0], y + 6.1, (z0 + z1) * 0.5), (0.8, 0.8, z1 - z0), M["hull"], bevel=0.1)
put(engineering, "old_military_compressor", x0 + 2.0, y, z1 - 3.0, yaw=60.0, cap=6000, solid=True)
put(engineering, "portable_generator", x1 - 2.0, y, z1 - 3.0, yaw=-60.0, cap=4000, solid=True)
put(engineering, "tool_cart", ATR[0] + 3.5, y, z1 - 6.5, yaw=20.0, cap=4000, big=True)
put(engineering, "metal_tool_chest", x1 - 0.8, y, z0 + 2.0, yaw=-90.0, cap=3000, solid=True)
put(engineering, "metal_tool_chest", x0 + 0.8, y, z0 + 2.0, yaw=90.0, cap=3000, solid=True)
for i, x in enumerate((ATR[0] - 3.0, ATR[0] + 3.0)):
    box(engineering, f"nocol_noshadow_machine_lane_{i}", (x, y + 0.006, (z0 + z1) * 0.5), (0.12, 0.012, z1 - z0 - 2.0), M["stripe"])
screen_housing(engineering, "machine_status", (ATR[0], y + 3.0, z0 + 0.14), 0, 5.0, 2.8, M["dark"])
add_screen("machine_status", (ATR[0], y + 3.0, z0 + 0.14), 0, 5.0, 2.8, "system")
# A raised catwalk along the north wall.
box(engineering, "machine_catwalk", (ATR[0], y + 3.6, z0 + 1.2), (x1 - x0 - 1.0, 0.12, 2.4), M["floor"], tile=2.0)
box(engineering, "nocol_machine_catwalk_rail", (ATR[0], y + 4.6, z0 + 2.38), (x1 - x0 - 1.0, 0.06, 0.05), M["rib"])
for i in range(8):
    box(engineering, uid("nocol_machine_catwalk_post"), (x0 + 2.0 + i * 4.6, y + 1.8, z0 + 2.34), (0.12, 3.6, 0.12), M["rib"])

# --- workshop: benches, a lathe's worth of clutter ------------------------------------------------------------------------------
x0, x1, z0, z1 = WORKSHOP
rows = (z0 + 2.0, z1 - 2.0)
for r, z in enumerate(rows):
    for i, x in enumerate((x0 + 5.0, x0 + 12.0, x0 + 19.0)):
        counter(engineering, x, y, z, 5.0, 1.2, h=0.92, top="steel", body="rib")
tops = [("bench_vice_01", "metal_toolbox", "pipe_wrench"), ("retro_multimeter", "circuit_board", "flathead_screwdriver"), ("cross_pein_hammer", "tongue_groove_pliers", "measuring_tape_01"),
        ("vintage_hand_drill", "hand_plane_no4", "rusted_hacksaw"), ("adjustable_wrench", "combination_wrench", "lubricant_spray"), ("spray_paint_bottles_02", "small_oil_can_01", "oil_tin")]
n = 0
for z in rows:
    for x in (x0 + 5.0, x0 + 12.0, x0 + 19.0):
        for k, asset in enumerate(tops[n]):
            put(engineering, asset, x - 1.6 + k * 1.6, y + 0.92, z, yaw=20.0 + k * 35.0, cap=2500)
        n += 1
put(engineering, "old_drill_press", x0 + 8.5, y, ATR[1] - 2.5, yaw=90.0, cap=6000, solid=True)
put(engineering, "drill_press_01", x0 + 15.5, y, ATR[1] + 2.5, yaw=-90.0, cap=5000, solid=True)
put(engineering, "portable_welding_cart", x1 - 1.5, y, ATR[1] - 2.0, yaw=-90.0, cap=5000, solid=True)
put(engineering, "wooden_ladder", x1 - 0.32, y, ATR[1] + 3.0, yaw=-90.0, cap=2500, big=True)
put(engineering, "steel_frame_shelves_03", x1 - 0.6, y, ATR[1] + 6.2, yaw=-90.0, cap=5000, solid=True)
equipment_rack(engineering, x1 - 0.55, y, ATR[1] - 5.0, -90.0, "screen_amber")
put(engineering, "metal_jerrycan", x0 + 2.0, y, ATR[1] + 6.8, cap=1500, big=True)
put(engineering, "plastic_monobloc_chair_01", x0 + 5.0, y, z0 + 3.2, yaw=180.0, cap=2500, big=True)
put(engineering, "metal_stool_01", x0 + 12.0, y, z1 - 3.2, cap=1500, big=True)
put(engineering, "metal_stool_02", x0 + 19.0, y, z1 - 3.2, cap=1500, big=True)
screen_housing(engineering, "workshop_wall", (x1 - 0.14, y + 3.0, ATR[1]), -90, 4.0, 2.25, M["dark"])
add_screen("workshop_wall", (x1 - 0.14, y + 3.0, ATR[1]), -90, 4.0, 2.25, "work")

# --- canteen: the room with the most in it ------------------------------------------------------------------------------------
y = CREW_Y
x0, x1, z0, z1 = CANTEEN
# The kitchen line along the north wall.
counter(crew, ATR[0] - 3.5, y, z0 + 1.2, 15.0, 1.0, h=0.95, top="steel", body="paint_white")
for i, (asset, x, dz) in enumerate((("vintage_microwave", -10.0, 0.0), ("electric_stove", -7.5, 0.0), ("brass_pot_01", -7.8, 0.0), ("pot_enamel_01", -7.1, 0.1), ("wooden_cutting_board", -5.2, 0.05), ("yellow_onion", -5.3, 0.0), ("lemon", -4.9, 0.1), ("bananas", -3.0, 0.0), ("food_apple_01", -2.2, 0.0), ("food_pears_asian_01", -1.8, 0.1), ("vintage_electric_kettle", 0.3, 0.0), ("jug_01", 1.2, 0.0), ("hamburger_buns", 2.8, 0.0))):
    put(crew, asset, ATR[0] + x, y + 0.95, z0 + 1.2 + dz, yaw=i * 23.0, cap=3000)
box(crew, "canteen_fridge", (ATR[0] + 6.4, y + 1.05, z0 + 0.6), (1.4, 2.1, 0.9), M["paint_white"], bevel=0.04)
box(crew, "nocol_noshadow_canteen_fridge_seam", (ATR[0] + 6.4, y + 1.35, z0 + 1.06), (1.36, 0.012, 0.005), M["rib"])
vending(crew, ATR[0] + 8.2, y, z0 + 0.55, 0.0, "vend_b")
put(crew, "wooden_display_shelves_01", ATR[0] + 11.0, y, z0 + 0.5, cap=5000, solid=True)
put(crew, "wine_bottles_01", ATR[0] + 11.0, y + 1.0, z0 + 0.45, cap=2500)
overhead(crew, "canteen", "GALLEY", ATR[0] - 3.5, y + 3.2, z0 + 2.4, 0.0, 0.3)
# Long tables with benches, things left on them.
for r, z in enumerate((z0 + 6.5, z0 + 11.5)):
    for c, x in enumerate((ATR[0] - 6.5, ATR[0] + 6.5)):
        box(crew, uid("canteen_table"), (x, y + 0.74, z), (6.4, 0.06, 1.3), M["wood"], tile=1.0, bevel=0.01)
        for s in (-2.8, 2.8):
            box(crew, uid("canteen_table_leg"), (x + s, y + 0.36, z), (0.1, 0.72, 1.1), M["rib"])
        for nz, face in ((-0.95, 180.0), (0.95, 0.0)):
            box(crew, uid("canteen_bench"), (x, y + 0.45, z + nz), (6.0, 0.06, 0.42), M["wood"], tile=1.0, bevel=0.01)
            box(crew, uid("canteen_bench_leg"), (x, y + 0.21, z + nz), (5.6, 0.42, 0.14), M["rib"])
            for s in range(4):
                sx = x + (s - 1.5) * 1.4
                add_seat(uid("canteen_seat"), (sx, y + 1.22, z + nz), face, (sx, y + 0.46, z + nz), (0.36, 0.42, 0.3))
        stuff = (("wooden_bowl_01", -1.8, 0.1), ("brass_goblets", -0.6, -0.1), ("food_kiwi_01", 0.5, 0.15), ("wooden_spoon", 1.5, -0.1), ("carved_wooden_plate", 2.2, 0.1))
        for k, (asset, dx, dz) in enumerate(stuff):
            if (r + c + k) % 2 == 0:
                put(crew, asset, x + dx, y + 0.77, z + dz, yaw=k * 50.0, cap=2000)
# Armchairs by the east window, and a board of notices.
for z in (z0 + 4.0, z0 + 8.0, z0 + 12.0):
    put(crew, "gallinera_chair", x1 - 1.0, y, z, yaw=-90.0, cap=3000, big=True)
box(crew, "canteen_noticeboard", (x0 + 2.6, y + 1.7, z1 - 0.08), (2.8, 1.5, 0.05), M["wood"], tile=0.8)
for k, (dx, dy) in enumerate(((-0.8, 0.3), (-0.1, -0.1), (0.7, 0.28), (0.3, 0.45), (-0.5, -0.35))):
    box(crew, uid("nocol_noshadow_canteen_note"), (x0 + 2.6 + dx, y + 1.7 + dy, z1 - 0.112), (0.42, 0.52, 0.004), M["paint_white"])
put(crew, "dartboard", x1 - 3.0, y + 1.75, z1 - 0.1, yaw=180.0, cap=2500)
put(crew, "metal_trash_can", x1 - 1.0, y, z1 - 1.0, cap=1500, big=True)
put(crew, "metal_trash_can", x0 + 1.0, y, z1 - 1.0, cap=1500, big=True)
planter(crew, x0 + 1.0, y, z0 + 4.0, 1.0, 1.0, "potted_plant_02", h=0.4, scale=1.3)

# --- bunks: two rows, lockers, somebody's boots --------------------------------------------------------------------------------
x0, x1, z0, z1 = BUNKS
for i in range(4):
    z = z0 + 1.9 + i * 3.3
    for j, x in enumerate((x0 + 1.5, x1 - 1.5)):
        for lv, by in enumerate((0.45, 1.75)):
            box(crew, uid("bunk_frame"), (x, y + by, z), (2.2, 0.1, 1.0), M["steel"], bevel=0.01)
            # The long axis runs along x, with the pillows toward the wall the bunk stands against.
            bed(crew, f"bunk_{i}_{j}_{lv}", x, y + by + 0.05, z, 90.0 if j == 0 else -90.0, width=0.95, length=2.05, duvet=(i + j + lv) % 4, frame=False)
        for sx in (-1.05, 1.05):
            box(crew, uid("bunk_post"), (x + sx, y + 1.25, z + 0.44), (0.05, 2.5, 0.05), M["steel"])
            box(crew, uid("bunk_post"), (x + sx, y + 1.25, z - 0.44), (0.05, 2.5, 0.05), M["steel"])
        add_seat(uid("bunk"), (x, y + 1.08, z), 90.0 if j == 0 else -90.0, (x, y + 0.55, z), (0.9, 0.35, 0.42))
# Lockers along the middle of the north wall.
for i in range(8):
    x = (x0 + x1) * 0.5 - 3.4 + i * 0.97
    box(crew, uid("locker"), (x, y + 0.95, z0 + 0.3), (0.92, 1.9, 0.5), M["paint_blue"] if i % 3 else M["paint_green"], bevel=0.012)
    box(crew, uid("nocol_noshadow_locker_handle"), (x + 0.32, y + 1.05, z0 + 0.56), (0.03, 0.14, 0.02), M["steel"])
    box(crew, uid("nocol_noshadow_locker_vent"), (x, y + 1.65, z0 + 0.555), (0.5, 0.12, 0.005), M["dark"])
put(crew, "rubber_boots", x0 + 3.2, y, z0 + 1.0, yaw=20.0, cap=2000)
put(crew, "vintage_suitcase", x1 - 3.2, y, z0 + 1.1, yaw=-10.0, cap=2500, big=True)
put(crew, "life_jacket", (x0 + x1) * 0.5 + 4.2, y + 1.3, z0 + 0.1, cap=2500)
rug(crew, (x0 + x1) * 0.5, y, (z0 + z1) * 0.5, 4.2, 9.5, "rug_blue")

# --- gym: built here, since nobody sells barbells as a model -------------------------------------------------------------------
x0, x1, z0, z1 = GYM
rug(crew, x0 + 4.0, y, z0 + 8.0, 4.8, 12.0, "rug_blue")


def barbell(col, x, by, z, rot=0.0):
    a = math.radians(rot)
    box(col, uid("nocol_barbell"), (x, by, z), (1.9, 0.035, 0.035), M["steel"], yaw=rot)
    for s in (-0.8, -0.7, 0.7, 0.8):
        bx, bz = x + math.cos(a) * s, z - math.sin(a) * s
        box(col, uid("nocol_barbell_plate"), (bx, by, bz), (0.06, 0.42 if abs(s) < 0.75 else 0.32, 0.42 if abs(s) < 0.75 else 0.32), M["rubber"], bevel=0.02, yaw=rot)


# Two benches with racks.
for i, x in enumerate((x1 - 5.0, x1 - 10.0)):
    z = z0 + 3.2
    box(crew, uid("gym_bench"), (x, y + 0.42, z + 0.3), (0.42, 0.1, 1.5), M["rubber"], bevel=0.03)
    box(crew, uid("gym_bench_leg"), (x, y + 0.2, z + 0.3), (0.2, 0.4, 1.3), M["steel"])
    for s in (-0.62, 0.62):
        box(crew, uid("gym_rack"), (x + s, y + 0.75, z - 0.44), (0.07, 1.5, 0.07), M["steel"])
    barbell(crew, x, y + 1.45, z - 0.44)
    add_seat(uid("gym_bench_seat"), (x, y + 1.2, z + 0.5), 0.0, (x, y + 0.42, z + 0.3), (0.3, 0.35, 0.75))
# A dumbbell rack on the south wall.
box(crew, "gym_db_rack", (x1 - 7.5, y + 0.4, z1 - 0.55), (6.5, 0.08, 0.6), M["steel"])
box(crew, "gym_db_rack_b", (x1 - 7.5, y + 0.85, z1 - 0.48), (6.5, 0.08, 0.5), M["steel"])
for s in (-3.1, 0.0, 3.1):
    box(crew, uid("gym_db_rack_leg"), (x1 - 7.5 + s, y + 0.45, z1 - 0.5), (0.07, 0.9, 0.5), M["rib"])
for lv, ry in enumerate((0.47, 0.92)):
    for i in range(11):
        dx = x1 - 10.2 + i * 0.54
        size = 0.09 + i * 0.008
        box(crew, uid("nocol_noshadow_dumbbell_bar"), (dx, y + ry + size * 0.5, z1 - 0.52), (0.3, 0.03, 0.03), M["steel"])
        for s in (-0.13, 0.13):
            box(crew, uid("nocol_noshadow_dumbbell_end"), (dx + s, y + ry + size * 0.5, z1 - 0.52), (0.07, size, size), M["rubber"], bevel=0.01)
# A heavy bag and a mirror.
box(crew, "gym_bag_arm", (x1 - 2.4, y + 3.55, z0 + 3.0), (0.1, 0.1, 1.6), M["rib"])
cylinder(crew, "gym_bag", (x1 - 2.4, y + 1.6, z0 + 3.5), 0.22, 1.2, M["paint_red"], segments=24)
box(crew, "nocol_gym_bag_chain", (x1 - 2.4, y + 2.85, z0 + 3.5), (0.02, 1.3, 0.02), M["steel"])
box(crew, "noshadow_gym_mirror", (x1 - 0.1, y + 1.55, z0 + 5.5), (0.03, 2.4, 3.6), M["steel"])
put(crew, "metal_stool_01", x1 - 1.2, y, z0 + 8.0, cap=1500, big=True)
put(crew, "old_tyre", x0 + 2.0, y, z1 - 2.0, cap=2500, big=True)
put(crew, "old_tyre", x0 + 2.0, y + 0.26, z1 - 2.0, yaw=40.0, cap=2500, big=True)
put(crew, "metal_stool_02", x1 - 12.5, y, z1 - 1.6, cap=1500, big=True)
put(crew, "football", x0 + 3.4, y, z1 - 2.3, cap=2500)
put(crew, "plastic_thermos", x1 - 1.1, y + 0.45, z0 + 8.1, cap=1500)
put(crew, "wall_clock", x1 - 0.12, y + 2.9, z0 + 11.0, yaw=-90.0, cap=1500)

print(f"furnished: {_placed[0]} placements, {len(_templates)} models", flush=True)
